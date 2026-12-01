"""Extract distinct UI, subtitle and terminal occurrences from the decoded locale."""

import argparse
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Tools" / "localization"))
from workflow_resource_occurrences import export_occurrences


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.reader(handle, strict=True))
    if table[0] != ["Context", "Key", "", "English"] or any(len(row) != 4 for row in table):
        raise ValueError(f"Unexpected localization table layout: {path}")
    return table


def cue_parts(path):
    text = path.read_text(encoding="utf-8-sig")
    for block in re.split(r"\n[ \t]*\n", text.strip("\n")):
        number, timing, message = block.split("\n", 2)
        # Preserve game data verbatim, including the shipped short timestamp in cue 8.
        if not number.isdecimal() or " --> " not in timing:
            raise ValueError(f"Unexpected subtitle block in {path}: {number} {timing}")
        yield number, timing, message


def terminal_parts(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = next(handle)
        if header.rstrip("\r\n") != "#localization_key#text#speed#speedvariation#pause#prependblank":
            raise ValueError(f"Unexpected terminal file header: {path}")
        for line in handle:
            if not line.strip():
                continue
            key, content = line.split("#", 1)
            message, speed, variation, pause, blank = content.rsplit("#", 4)
            yield key, message, (speed, variation, pause, blank)


def table_resource(group, key):
    return "translations.csv#value=" + json.dumps([group, key], ensure_ascii=False, separators=(",", ":"))


def extract(locale, output):
    context_file = output.with_suffix(".context.json")
    if context_file.exists():
        raise FileExistsError(context_file)
    records, contexts = [], {}

    def add(text, resource, group, note):
        if text.strip():
            records.append({"source": text, "resource": resource})
            contexts[str(len(records))] = {"resource": resource, "group": group, "note": note}

    for group, key, _reserved, text in read_table(locale / "translations.csv")[1:]:
        add(text, table_resource(group, key), group.partition("/")[0], f"游戏主语言表。分类 {group}，资源键 {key}")
    table_count = len(records)

    for path in sorted((locale / "Captions").rglob("*.txt")):
        relative = path.relative_to(locale).as_posix()
        for number, timing, message in cue_parts(path):
            add(message, f"{relative}#cue={number}", "Captions", f"语音字幕第 {number} 段。文件 {relative}，时间码 {timing.strip()}")
    caption_count = len(records) - table_count

    for path in sorted((locale / "Plot").rglob("*.txt")):
        relative = path.relative_to(locale).as_posix()
        for key, message, _playback in terminal_parts(path):
            if message == "> crs.taxi.req":
                continue
            add(message, f"{relative}#line={key}", "Plot", f"剧情终端对话。保留提示符及控制标记。资源键 {key}")

    count = export_occurrences(records, output, output.with_suffix(".mapping.json"))
    context_file.write_text(json.dumps(contexts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"table": table_count, "captions": caption_count,
                      "terminal": count - table_count - caption_count, "total": count}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("locale", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    extract(args.locale, args.output)
