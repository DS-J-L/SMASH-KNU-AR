"""Refresh the five practice packages using procedural maps and their existing meshes.

Run from the repository root with Python, numpy and Pillow.
Pass --source-rev to read the input GLBs from the pre-detail Git revision.
"""
import argparse
import io
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
BUILDINGS = Path("web/public/assets/buildings")

# The older practice packages use the source's material names verbatim. Their
# prefix identifies each finish regardless of its index in the fragment GLB.
PROFILES = {
    "knu-it1-v3": {"M_IT1V3_Facade": "it1", "M_IT1V3_Roof": "roof",
                  "M_IT1V3_Stone": "concrete"},
    "knu-main-v2": {"M_MainV2_Facade": "main", "M_MainV2_Roof": "copper",
                   "M_MainV2_Stone": "ashlar"},
    "knu-global-practice-v1": {"M_v13_GlobalPanels": "tower", "M_v13_Recess": "recess",
                              "M_v13_Glazing": "lobby", "v7 |": "roof",
                              "M_v13_LowerRoof": "roof"},
    "knu-library-practice-v1": {"M_v13_LibraryWindows": "library",
                               "M_v13_Photovoltaic": "solar", "v8 |": "roof",
                               "M_v13_LowerRoof": "roof"},
    "knu-it5-practice-v1": {"PhotoIT5415": "it5", "M_IT5_WarmPanel": "it5", "v7 |": "roof"},
}

# sRGB base colors. Roughness is stored in the green channel of the data map.
FRAME = (146, 155, 155)


def offset(color, amount):
    return tuple(max(0, min(255, channel + amount)) for channel in color)


class Tile:
    def __init__(self, base, size=256, roughness=207):
        self.size = size
        self.color = Image.new("RGB", (size, size), base)
        self.surface = Image.new("RGB", (size, size), (255, roughness, 0))
        self.depth = Image.new("L", (size, size), 160)
        self.color_draw = ImageDraw.Draw(self.color)
        self.surface_draw = ImageDraw.Draw(self.surface)
        self.depth_draw = ImageDraw.Draw(self.depth)

    def rect(self, box, color, roughness, depth=160, ao=255):
        x0, y0, x1, y1 = box
        pixels = (x0, y0, x1 - 1, y1 - 1)
        self.color_draw.rectangle(pixels, fill=color)
        self.surface_draw.rectangle(pixels, fill=(ao, roughness, 0))
        self.depth_draw.rectangle(pixels, fill=depth)

    def window(self, box, glass, frame=FRAME, mullions=2, transom=False, sill=True):
        x0, y0, x1, y1 = box
        self.rect(box, offset(frame, -33), 159, 122, 219)
        self.rect((x0 + 2, y0 + 2, x1 - 2, y1 - 2), frame, 135, 177)
        self.rect((x0 + 5, y0 + 5, x1 - 5, y1 - 5), glass, 55, 123, 238)
        for index in range(1, mullions):
            x = round(x0 + index * (x1 - x0) / mullions)
            self.rect((x - 1, y0 + 4, x + 2, y1 - 4), frame, 145, 177)
        if transom:
            y = (y0 + y1) // 2
            self.rect((x0 + 4, y - 1, x1 - 4, y + 2), frame, 145, 180)
        if sill:
            self.rect((x0, y1 - 2, x1, y1 + 1), offset(frame, 14), 171, 183)


def facade(style):
    if style == "it5":
        # Five storeys across the elevation. Bright slightly warm panels, a
        # glazed ground level, ochre inserts and charcoal louver panels reflect
        # the observed material contrasts in the campus source and entry photo.
        tile = Tile((184, 175, 158), 512)
        for floor in range(5):
            y = 20 + floor * 94
            tile.rect((0, y - 4, 512, y), (143, 140, 130), 200, 146)
            for bay in range(8):
                x = bay * 64
                tile.rect((x, y, x + 2, y + 88), (154, 148, 135), 202, 147)
                base = floor == 4
                tint = offset((43, 66, 75), (floor * 13 + bay * 11) % 21 - 10)
                if bay in (1, 2) and floor in (2, 3):
                    tile.rect((x + 7, y + 13, x + 56, y + 67), (142, 109, 68), 181, 169)
                elif bay in (4, 7) and not base:
                    tile.rect((x + 6, y + 14, x + 58, y + 66), (68, 73, 70), 160, 160)
                    for louver in range(y + 17, y + 66, 6):
                        tile.rect((x + 8, louver, x + 56, louver + 2), (39, 44, 42), 159, 152)
                else:
                    tile.window((x + 7, y + (9 if base else 15), x + 57, y + (101 if base else 67)),
                                tint, (130, 134, 129), mullions=2, transom=base)
        return tile

    tile = Tile({"it1": (195, 194, 186), "main": (159, 157, 144),
                 "library": (207, 207, 193)}[style])
    if style == "it1":
        tile.rect((0, 0, 256, 5), (151, 153, 147), 209, 140)
        tile.rect((0, 0, 3, 256), (161, 163, 155), 210, 140)
        tile.rect((0, 204, 256, 207), (169, 170, 161), 209, 152)
        tile.window((15, 66, 241, 175), (55, 70, 76), (148, 150, 142), mullions=4)
    elif style == "main":
        masonry(tile, (148, 147, 133), columns=2, rows=8)
        tile.window((56, 40, 200, 219), (43, 55, 61), (119, 121, 110),
                    transom=True)
    else:
        # Light structural piers and horizontal slab edges around a full bay.
        tile.rect((0, 0, 18, 256), (185, 185, 172), 214, 177)
        tile.rect((0, 0, 256, 16), (182, 184, 170), 215, 156)
        tile.rect((0, 17, 256, 24), (218, 218, 200), 209, 179)
        tile.window((31, 41, 247, 222), (54, 74, 80), (177, 179, 165),
                    mullions=3, transom=True)
    return tile


def masonry(tile, base, columns, rows, stagger=True):
    rng = np.random.default_rng(39)
    width, height = tile.size // columns, tile.size // rows
    tile.rect((0, 0, tile.size, tile.size), offset(base, -25), 224, 142)
    for row in range(rows):
        start = -width // 2 if stagger and row % 2 else 0
        for x in range(start, tile.size, width):
            tint = offset(base, int(rng.integers(-8, 9)))
            tile.rect((x + 1, row * height + 1, x + width - 1,
                       (row + 1) * height - 1), tint, 216, 166)


def curtain_wall(style):
    if style != "tower":
        tile = Tile((46, 61, 69), roughness=157)
        tile.window((5, 7, 251, 246), (44, 69, 87) if style == "lobby" else (31, 51, 62),
                    (94, 112, 119), mullions=3, transom=True, sill=False)
        return tile

    tile = Tile((92, 119, 138), roughness=119)
    rng = np.random.default_rng(498)
    for row in range(4):
        for col in range(4):
            x, y = col * 64, row * 64
            glass = offset((43, 80, 114), int(rng.integers(-7, 8)))
            tile.rect((x + 2, y + 2, x + 63, y + 52), glass, 48, 118, 245)
            tile.rect((x + 2, y + 52, x + 63, y + 63), offset(glass, -15), 111, 152)
            tile.rect((x + 30, y + 2, x + 32, y + 52), (77, 106, 130), 111, 152)
    return tile


def finish(style):
    if style in {"it1", "it5", "main", "library"}:
        return facade(style)
    if style in {"tower", "recess", "lobby"}:
        return curtain_wall(style)
    if style == "solar":
        tile = Tile((104, 117, 129), roughness=140)
        for row in range(6):
            for col in range(3):
                x, y = col * 85, row * 42
                tile.rect((x + 3, y + 2, x + 83, y + 40),
                          offset((34, 55, 80), (row * 7 + col * 13) % 13), 84)
        return tile

    base = {"ashlar": (157, 156, 140), "concrete": (192, 192, 181),
            "roof": (231, 232, 228), "copper": (80, 116, 94)}[style]
    tile = Tile(base)
    if style == "copper":
        for y in range(0, 256, 64):
            tile.rect((0, y, 256, y + 2), offset(base, -15), 196)
        for x in range(0, 256, 32):
            tile.rect((x, 0, x + 2, 256), offset(base, -33), 170, 168)
            tile.rect((x + 2, 0, x + 4, 256), offset(base, 13), 178, 169)
    else:
        masonry(tile, base, columns=2 if style == "ashlar" else 4,
                rows=4 if style == "ashlar" else 2, stagger=style == "ashlar")
    return tile


def encode(image, kind):
    buffer = io.BytesIO()
    if kind == "jpeg":
        image.save(buffer, format="JPEG", quality=91, subsampling=0)
    else:
        image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def make_maps(style):
    tile = finish(style)
    colors = np.array(tile.color, dtype=np.int16)
    grain = np.random.default_rng(131).integers(-3, 4, (tile.size, tile.size, 1))
    albedo = Image.fromarray(np.clip(colors + grain, 0, 255).astype(np.uint8))
    return tile, encode(albedo, "jpeg"), encode(tile.surface, "png")


def normal_map(tile):
    depth = np.array(tile.depth, dtype=np.float32) / 255
    for axis in (0, 1):
        depth = (np.roll(depth, 1, axis) + depth * 2 + np.roll(depth, -1, axis)) / 4
    dy, dx = np.gradient(depth)
    normal = np.stack((-dx * 4, dy * 4, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return encode(Image.fromarray(np.round((normal + 1) * 127.5).astype(np.uint8)), "png")


def unpack(raw):
    magic, version, size, json_length, chunk = struct.unpack_from("<4sIII4s", raw)
    if (magic, version, size, chunk) != (b"glTF", 2, len(raw), b"JSON"):
        raise ValueError("Expected a glTF 2 binary container")
    return json.loads(raw[20:20 + json_length]), raw[28 + json_length:]


def pack(doc, data):
    binary = bytearray()
    for view, payload in zip(doc["bufferViews"], data, strict=True):
        binary.extend(b"\0" * (-len(binary) % 4))
        view.update(byteOffset=len(binary), byteLength=len(payload))
        binary.extend(payload)
    doc["buffers"][0]["byteLength"] = len(binary)
    binary.extend(b"\0" * (-len(binary) % 4))
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(text) + len(binary), len(text), b"JSON")
            + text + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def set_map(doc, data, existing, payload, name, kind):
    if existing:
        info = existing.copy()
        image = doc["images"][doc["textures"][info["index"]]["source"]]
        data[image["bufferView"]] = payload
        image.update(name=name, mimeType=f"image/{kind}")
        return info

    index = len(doc["textures"])
    doc["textures"].append({"source": len(doc["images"])})
    doc["images"].append({"name": name, "mimeType": f"image/{kind}",
                          "bufferView": len(data)})
    doc["bufferViews"].append({"buffer": 0})
    data.append(payload)
    return {"index": index}


def array(doc, data, accessor_index, width):
    accessor = doc["accessors"][accessor_index]
    view = doc["bufferViews"][accessor["bufferView"]]
    if accessor["componentType"] != 5126:
        raise ValueError("Expected a float32 vertex attribute")
    return np.ndarray((accessor["count"], width), dtype="<f4",
                      buffer=data[accessor["bufferView"]], offset=accessor.get("byteOffset", 0),
                      strides=(view.get("byteStride", width * 4), 4))


def project(doc, data, styles, height):
    """Use the same world-space projection on intact and rest-position shards."""
    replacements = {}
    for node in doc["nodes"]:
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            style = styles.get(primitive["material"])
            if style not in {"it5", "tower", "roof"}:
                continue
            attrs = primitive["attributes"]
            index = attrs["TEXCOORD_0"]
            if style == "tower":
                uv = array(doc, data, index, 2) / 4
            else:
                position = array(doc, data, attrs["POSITION"], 3).copy()
                position += node.get("translation", (0, 0, 0))
                normals = array(doc, data, attrs["NORMAL"], 3)
                dominant = np.argmax(abs(normals), axis=1)
                along = np.where(dominant == 0, position[:, 2], position[:, 0])
                if style == "it5":
                    # Horizontal undersides sample the blank strip below the windows.
                    vertical = np.where(dominant == 1, .986 + position[:, 2] * .012,
                                        1 - position[:, 1] / height)
                    uv = np.column_stack((along / 2.84 + .5, vertical))
                else:
                    across = np.where(dominant == 1, position[:, 2], position[:, 1])
                    uv = np.column_stack((along, across)) / .48
            payload = np.asarray(uv, dtype="<f4").tobytes()
            if index in replacements and replacements[index] != payload:
                raise ValueError("One UV accessor is used by differently projected primitives")
            replacements[index] = payload
    for index, payload in replacements.items():
        accessor = doc["accessors"][index]
        view = doc["bufferViews"][accessor["bufferView"]]
        if accessor.get("byteOffset", 0) or view.get("byteStride", 8) != 8:
            raise ValueError("Expected a dedicated, tightly packed UV buffer")
        data[accessor["bufferView"]] = payload


def update(raw, profile, height, maps):
    doc, binary = unpack(raw)
    data = [binary[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]]
            for view in doc["bufferViews"]]
    styles = {}
    for index, material in enumerate(doc["materials"]):
        style = next((style for prefix, style in profile.items()
                      if material["name"].startswith(prefix)), None)
        if style is None:
            continue  # Fracture faces keep the original interior finish.
        styles[index] = style
        tile, base, orm = maps[style]
        pbr = material["pbrMetallicRoughness"]
        pbr["baseColorTexture"] = set_map(doc, data, pbr.get("baseColorTexture"),
                                          base, f"T_{style}_BaseColor", "jpeg")
        surface = set_map(doc, data, pbr.get("metallicRoughnessTexture"),
                          orm, f"T_{style}_ORM", "png")
        pbr["metallicRoughnessTexture"] = surface
        material["occlusionTexture"] = {**surface, "strength": .48}
        pbr.update(metallicFactor=0.0, roughnessFactor=1.0)
        if style != "roof":
            pbr.pop("baseColorFactor", None)
        if "normalTexture" in material:
            material["normalTexture"] = set_map(doc, data, material["normalTexture"],
                                                normal_map(tile), f"T_{style}_Normal", "png")
    project(doc, data, styles, height)
    return pack(doc, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-rev", help="Git revision containing the base meshes")
    source.add_argument("--export-dir", type=Path, help="Folder containing one newly exported GLB pair")
    parser.add_argument("--building", choices=PROFILES, help="Process a single building")
    parser.add_argument("--check", action="store_true", help="Check existing GLBs without writing")
    args = parser.parse_args()
    if args.export_dir is not None and args.building is None:
        parser.error("--export-dir requires --building")
    profiles = {args.building: PROFILES[args.building]} if args.building else PROFILES
    styles = {style for profile in profiles.values() for style in profile.values()}
    maps = {style: make_maps(style) for style in styles}

    for package, profile in profiles.items():
        folder = BUILDINGS / package
        meta = json.loads((ROOT / folder / "manifest.json").read_text(encoding="utf-8"))
        for asset in ("intact", "fragments"):
            path = folder / meta["assets"][asset]
            raw = ((args.export_dir / path.name).read_bytes() if args.export_dir else
                   subprocess.check_output(["git", "show", f"{args.source_rev}:{path.as_posix()}"],
                                           cwd=ROOT))
            output = update(raw, profile, meta["dimensions_m"][1], maps)
            if args.check:
                if (ROOT / path).read_bytes() != output:
                    raise SystemExit(f"Generated asset differs from {path}")
            else:
                (ROOT / path).write_bytes(output)
            print(f"{path}: {len(raw):,} -> {len(output):,} bytes")


if __name__ == "__main__":
    main()
