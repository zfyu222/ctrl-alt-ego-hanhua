"""Extend the stock monospaced NotepadFont with glyphs required by the locale."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from unicodedata import category

from fontTools.misc.roundTools import otRound
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
import UnityPy


ASSET = "sharedassets0.assets"
FONT_ID = 1687


def required_glyphs(translated):
    with translated.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    if not rows or any(len(row) != 1 for row in rows):
        raise ValueError("Expected one text per row in the translated CSV")
    sound_cues = json.loads(Path(__file__).with_name("caption_sound_cues.json").read_text(encoding="utf-8"))
    rows.extend((cue,) for cue in sound_cues.values())
    return {
        ord(char) for (line,) in rows for char in line
        if not char.isspace() and category(char) not in {"Cc", "Cf"}
    }


def extend_font(original, fallback, required):
    stock = TTFont(BytesIO(original), recalcTimestamp=False)
    existing = stock.getBestCmap().copy()
    added = sorted(required - existing.keys())
    if not added:
        return original, added
    supplement = TTFont(fallback)
    if "fvar" in supplement:
        instantiateVariableFont(supplement, {"wght": 400}, inplace=True)
    supplemental_cmap = supplement.getBestCmap()
    missing = set(added) - supplemental_cmap.keys()
    if missing:
        raise ValueError("Missing required glyphs: " + ", ".join(f"U+{n:04X}" for n in sorted(missing)))
    if any(n > 0xFFFF for n in added):
        raise ValueError("Supplemental glyphs must be in the Basic Multilingual Plane")

    glyph_set = supplement.getGlyphSet()
    scale = stock["head"].unitsPerEm / supplement["head"].unitsPerEm
    names = stock.getGlyphOrder().copy()
    metrics = stock["hmtx"].metrics.copy()
    cmap = stock["cmap"]
    for codepoint in added:
        donor = supplemental_cmap[codepoint]
        glyph_name = f"zh{codepoint:04X}"
        if glyph_name in metrics:
            raise ValueError(f"Glyph name already exists: {glyph_name}")
        recording = DecomposingRecordingPen(glyph_set)
        glyph_set[donor].draw(recording)
        pen = TTGlyphPen(None)
        recording.replay(TransformPen(pen, (scale, 0, 0, scale, 0, 0)))
        stock["glyf"][glyph_name] = pen.glyph()
        stock["hmtx"].metrics[glyph_name] = tuple(otRound(n * scale) for n in supplement["hmtx"][donor])
        names.append(glyph_name)
        for table in cmap.tables:
            if table.isUnicode() and table.format in {4, 12}:
                table.cmap[codepoint] = glyph_name
    stock.setGlyphOrder(names)
    buffer = BytesIO()
    stock.save(buffer)
    content = buffer.getvalue()

    restored = TTFont(BytesIO(content))
    final_cmap = restored.getBestCmap()
    # The stock font uses a post table that assigns names by glyph index.
    # Compare IDs, metrics and outlines so existing Latin and game icons survive.
    original_font = TTFont(BytesIO(original))
    for codepoint, name in existing.items():
        final_name = final_cmap[codepoint]
        if (restored.getGlyphID(final_name) != original_font.getGlyphID(name)
                or restored["hmtx"][final_name] != metrics[name]
                or restored["glyf"][final_name].compile(restored["glyf"])
                != original_font["glyf"][name].compile(original_font["glyf"])):
            raise ValueError(f"Stock glyph changed at U+{codepoint:04X}")
    if required - final_cmap.keys():
        raise ValueError("Font round-trip dropped required glyphs")
    return content, added


def build(data, translated, fallback, out):
    if out.exists() or out.resolve().is_relative_to(data.resolve()):
        raise ValueError("Use a new output directory outside the game data")
    original = (data / ASSET).read_bytes()
    env = UnityPy.load(original)
    container = next(iter(env.files.values()))
    obj = container.objects[FONT_ID]
    font = obj.read()
    if obj.type.name != "Font" or font.m_Name != "cae.NotepadFont":
        raise ValueError("The expected stock NotepadFont is missing")
    content, added = extend_font(bytes(font.m_FontData), fallback, required_glyphs(translated))
    if not added:
        return []
    old = {o.path_id: sha256(o.get_raw_data()).digest() for o in env.objects if o.path_id != FONT_ID}
    font.m_FontData = content
    font.save()
    rebuilt = container.save()
    new = {o.path_id: o for o in UnityPy.load(rebuilt).objects}
    if set(new) != set(old) | {FONT_ID}:
        raise ValueError("The serialized object inventory changed")
    if any(sha256(new[key].get_raw_data()).digest() != digest for key, digest in old.items()):
        raise ValueError("An unrelated serialized object changed")
    if bytes(new[FONT_ID].read().m_FontData) != content:
        raise ValueError("The font serialization did not round-trip")
    out.mkdir(parents=True)
    (out / ASSET).write_bytes(rebuilt)
    (out / "texture_assets.json").write_text(json.dumps({"files": [{
        "asset": ASSET,
        "original_sha256": sha256(original).hexdigest(),
        "patched_sha256": sha256(rebuilt).hexdigest(),
        "font_path_ids": [FONT_ID],
        "added_glyphs": [f"U+{n:04X}" for n in added],
    }]}, indent=2) + "\n", encoding="utf-8")
    return added


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("translated_csv", type=Path)
    parser.add_argument("fallback_font", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = build(args.data, args.translated_csv, args.fallback_font, args.out)
    print(f"Verified {len(result)} added glyphs")
