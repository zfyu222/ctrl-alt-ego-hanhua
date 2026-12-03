"""Rebuild a new zh-CN locale directory from occurrence-aligned translations."""

import argparse
import codecs
import csv
import io
import json
from pathlib import Path
import re

from extract_locale import cue_parts, read_table, table_resource, terminal_parts
from workflow_resource_occurrences import project_resolutions


FONT_NAMES = (
    "Share Tech Mono", "Share Tech Mono Clone", "a dripping marker",
    "Just Another Hand", "Hurricane", "aaaiight!",
)


def formatted(source, text, newline=None):
    data = source.read_bytes()
    if newline is None:
        newline = "\r\n" if b"\r\n" in data else "\n"
    prefix = codecs.BOM_UTF8 if data.startswith(codecs.BOM_UTF8) else b""
    normal = text.replace("\r\n", "\n").replace("\r", "\n")
    return prefix + normal.replace("\n", newline).encode("utf-8")


def build(project, locale, translated, out, source=None):
    if out.exists() or out.resolve().is_relative_to(locale.resolve()):
        raise ValueError("Use a new output directory outside the input locale")
    if source is None:
        source = project / "ctrl-alt-ego_text.csv"
    sound_cues = json.loads(Path(__file__).with_name("caption_sound_cues.json").read_text(encoding="utf-8"))
    resolver = project_resolutions(project, source, translated)
    payload = {p.relative_to(locale): p.read_bytes() for p in locale.rglob("*") if p.is_file()}

    table = locale / "translations.csv"
    rows = read_table(table)
    rows[0][-1] = "Simplified Chinese"
    for row in rows[1:]:
        group, key, _reserved, text = row
        if text.strip():
            row[-1] = resolver.resolve(table_resource(group, key), text)
            if group.startswith("Captions/"):
                row[-1] = render_sound_cues(row[-1], sound_cues)
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    payload[Path("translations.csv")] = formatted(table, buffer.getvalue(), "\n")

    for path in sorted((locale / "Captions").rglob("*.txt")):
        relative = path.relative_to(locale)
        cues = []
        for number, timing, message in cue_parts(path):
            resource = f"{relative.as_posix()}#cue={number}"
            translated_message = resolver.resolve(resource, message) if message.strip() else message
            translated_message = render_sound_cues(translated_message, sound_cues)
            if re.search(r"\n[ \t]*\n", translated_message.replace("\r\n", "\n")):
                raise ValueError(f"Subtitle translation contains a cue separator: {resource}")
            cues.append(f"{number}\n{timing}\n{translated_message}")
        payload[relative] = formatted(path, "\n\n".join(cues) + "\n")

    for path in sorted((locale / "Plot").rglob("*.txt")):
        relative = path.relative_to(locale)
        lines = ["#localization_key#text#speed#speedvariation#pause#prependblank\n"]
        for key, message, controls in terminal_parts(path):
            resource = f"{relative.as_posix()}#line={key}"
            if message.strip() and message != "> crs.taxi.req":
                rendered = resolver.resolve(resource, message)
                if any(character in rendered for character in "#\r\n"):
                    raise ValueError(f"Terminal translation contains a record separator: {resource}")
                if message.startswith("> ") and not rendered.startswith("> "):
                    raise ValueError(f"Terminal translation is missing its prompt: {resource}")
                message = rendered
            lines.append("#".join((key, message, *controls)))
        payload[relative] = formatted(path, "".join(lines))

    resolver.finish()
    locale_info = "display-name = 简体中文 (Simplified Chinese)\napi-codes = schinese\nauthor = 子非鱼汉化\n"
    payload[Path(".locale.info")] = locale_info.encode("utf-8")
    font = locale / "FontMap.txt"
    font_rules = "".join(f"${name},NotepadFont\n" for name in FONT_NAMES)
    font_rules += "$WideCharacter/Begin,19968\n$WideCharacter/End,195103\n$WideCharacter/Width,2.22\n"
    payload[Path("FontMap.txt")] = formatted(font, font_rules)

    for relative, data in payload.items():
        target = out / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"Rebuilt {len(payload)} locale files at {out}")


def render_sound_cues(message, sound_cues):
    # Caption authors use brackets for audible events as well as rich-text tags.
    for cue, rendered in sound_cues.items():
        message = message.replace(cue, rendered)
    return message


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("decoded_locale", type=Path)
    parser.add_argument("translated_csv", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--source", type=Path, help="Use a locally extracted source CSV and its adjacent mapping")
    args = parser.parse_args()
    build(args.project, args.decoded_locale, args.translated_csv, args.out, args.source)
