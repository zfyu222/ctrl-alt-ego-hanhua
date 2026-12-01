"""Export likely lettering textures with their original Unity asset identities."""

import argparse
import json
from pathlib import Path
import re

import UnityPy


LETTERING = re.compile(
    r"sign|poster|decal|letter|label|logo|screen|escToExit|banner|warning|"
    r"notice|placard|brochure|book|billboard|credit|sticker|graffiti|badge|"
    r"terminal|keyboard|advert|caption|lettering|manual|help",
    re.IGNORECASE,
)
MATERIAL_CHANNEL = re.compile(
    r"(?:^|[._ -])(?:normal(?:map)?|nrm|n|roughness|metallic(?:smoothness)?|"
    r"bumpmap|parallaxmap|occlusionmap|maskmap|mixedao|height|ao|occlusion)(?:$|[._ -])",
    re.IGNORECASE,
)
COLOR_MAP = re.compile(r"mini[_ .-]?map|map[_ .-]?(?:room|layout)", re.IGNORECASE)


def candidate(name: str) -> bool:
    if MATERIAL_CHANNEL.search(name):
        return False
    return bool(LETTERING.search(name) or COLOR_MAP.search(name))


def export(data: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    images = out / "images"
    images.mkdir()
    provenance = {}
    inventory = []
    failures = []

    for asset in sorted(data.glob("*.assets")):
        env = UnityPy.load(str(asset))
        for obj in env.objects:
            if obj.type.name != "Texture2D":
                continue
            name = obj.peek_name() or ""
            source = {"asset": asset.name, "path_id": obj.path_id, "texture_name": name}
            inventory.append(source)
            if not candidate(name):
                continue
            slug = re.sub(r"[^a-zA-Z0-9_.-]+", "_", name).strip(".")[:64]
            filename = f"{asset.stem}_{obj.path_id}_{slug}.png"
            try:
                obj.read().image.save(images / filename)
            except (OSError, ValueError, RuntimeError, NotImplementedError) as error:
                failures.append({**source, "error": str(error)})
                continue
            provenance[filename] = source

    (out / "provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report = {"textures": len(inventory), "exported": len(provenance), "failures": failures}
    (out / "inventory.json").write_text(
        json.dumps({**report, "sources": inventory}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(args.data, args.out)
