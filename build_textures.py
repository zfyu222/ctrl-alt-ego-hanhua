"""Build Unity assets from visually approved, source-bound replacement PNGs."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys

import UnityPy
from UnityPy.enums import TextureFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Tools" / "image_text"))
from core import digest, load_image, pixel_hash, read_json, write_json


def replace_texture(obj, origin, image_id, replacement):
    if obj.type.name != "Texture2D":
        raise ValueError(f"Expected Texture2D at Path ID {obj.path_id}")
    texture = obj.read()
    original = texture.image.convert("RGBA")
    if (
        texture.m_Name != origin["texture_name"]
        or original.size != replacement.size
        or pixel_hash(original) != image_id
    ):
        raise ValueError(f"Original texture does not match the reviewed image: {origin}")
    texture.set_image(
        replacement,
        target_format=TextureFormat.RGBA32,
        mipmap_count=max(1, texture.m_MipCount or 1),
    )
    texture.save()


def build(data, patch_manifest, inventory_manifest, out):
    if out.exists() or out.resolve().is_relative_to(data.resolve()):
        raise ValueError("Use a new output directory outside the game data")
    patch = read_json(patch_manifest)
    if patch.get("mode") != "texture" or patch.get("visual_review", {}).get("status") != "static_pass":
        raise ValueError("Final image review must pass before Unity import")
    inventory = read_json(inventory_manifest)
    sources = {image["image_id"]: image["sources"] for image in inventory["images"]}
    patch_root = patch_manifest.parent.resolve()
    by_asset = defaultdict(dict)
    for file in patch["files"]:
        image_id = file["image_id"]
        path = (patch_root / file["path"]).resolve()
        if not path.is_relative_to(patch_root) or digest(path.read_bytes()) != file["sha256"]:
            raise ValueError(f"Approved texture PNG changed: {file['path']}")
        replacement = load_image(path)
        for row in sources[image_id]:
            origin = row["provenance"]
            asset, path_id = origin["asset"], origin["path_id"]
            if Path(asset).name != asset or not asset.endswith(".assets"):
                raise ValueError(f"Invalid Unity asset filename: {asset}")
            if path_id in by_asset[asset]:
                raise ValueError(f"Duplicate texture binding: {asset}#{path_id}")
            by_asset[asset][path_id] = (origin, image_id, replacement)
    if not by_asset:
        raise ValueError("The approved manifest contains no replacement textures")

    payload = {}
    for asset, replacements in by_asset.items():
        source = data / asset
        original_hash = digest(source.read_bytes())
        env = UnityPy.load(str(source))
        container = env.files[str(source)]
        original_objects = {
            o.path_id: digest(o.get_raw_data()) for o in container.objects.values()
            if o.path_id not in replacements
        }
        for path_id, (origin, image_id, replacement) in replacements.items():
            replace_texture(container.objects[path_id], origin, image_id, replacement)
        rebuilt = container.save()
        restored = {o.path_id: o for o in UnityPy.load(rebuilt).objects}
        if set(restored) != set(container.objects):
            raise ValueError(f"Asset object inventory changed: {asset}")
        if any(digest(restored[k].get_raw_data()) != value for k, value in original_objects.items()):
            raise ValueError(f"An unrelated object changed: {asset}")
        for path_id, (_, _, replacement) in replacements.items():
            if restored[path_id].read().image.convert("RGBA").tobytes() != replacement.tobytes():
                raise ValueError(f"Serialized texture differs from the approved image: {asset}#{path_id}")
        payload[asset] = rebuilt, {
            "asset": asset, "original_sha256": original_hash, "patched_sha256": digest(rebuilt),
            "path_ids": sorted(replacements),
        }

    out.mkdir(parents=True, exist_ok=False)
    for asset, (data, _) in payload.items():
        (out / asset).write_bytes(data)
    write_json(out / "texture_assets.json", {"files": [row for _, row in payload.values()]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("patch_manifest", type=Path)
    parser.add_argument("inventory_manifest", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build(args.data, args.patch_manifest, args.inventory_manifest, args.out)
