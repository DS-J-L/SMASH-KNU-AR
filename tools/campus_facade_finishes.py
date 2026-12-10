"""Procedural wall finishes authored from the ground-photo observations."""
import json

import bpy
import numpy as np

from enhance_buildings import image

PRESETS = {
    # columns, rows, repeated size in metres, joint pixels, roughness
    "ceramic": (4, 6, (2.4, 2.4), 2, .68),
    "limestone": (3, 5, (3.0, 2.45), 2, .82),
    "running_brick": (4, 16, (.96, 1.08), 2, .88),
    "brick_bands": (4, 44, (.96, 4.17), 1, .88),
    "cladding": (4, 4, (4.8, 3.2), 2, .70),
    "glazed": (4, 4, (6.4, 11.5), 2, .28),
    "louvers": (1, 12, (3.6, 2.2), 2, .55),
    "mosaic": (8, 6, (15.0, 9.3), 2, .67),
}


def finish_material(name, spec, output):
    rgb = np.array(spec["rgb"], dtype=float)
    columns, rows, repeat, joint, roughness = PRESETS[spec["pattern"]]
    n = 256
    y, x = np.mgrid[:n, :n]
    row, py = np.divmod(y * rows, n)
    shift = (row % 2) * (n // (columns * 2)) if spec["pattern"] in {"running_brick", "brick_bands"} else 0
    col, px = np.divmod((x + shift) * columns, n)
    col %= columns
    rng = np.random.default_rng(918)
    values = rng.uniform(-.035, .035, (rows, columns))[row, col]
    colors = rgb + values[:, :, None] + rng.normal(0, .005, (n, n, 1))
    seam = (px < joint * columns) | (py < joint * rows)
    colors[seam] = spec["joint_rgb"]
    if spec["pattern"] == "mosaic":
        alternate = (col * 3 + row * 5) % 7 < 2
        colors[alternate & ~seam] = np.array(spec["accent_rgb"]) + values[alternate & ~seam, None]
    if spec["pattern"] == "glazed":
        spandrel = (py > 211) & ~seam
        colors[spandrel] *= .80
    if spec["pattern"] == "brick_bands":
        colors[(y < 7) | (y > 252)] = (.73, .70, .61)
    texture = image("T_" + name, np.clip(colors, 0, 1), output)
    mat = bpy.data.materials.new("M_" + name)
    mat.diffuse_color = (*rgb, 1.0)
    bsdf = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = mat.diffuse_color
    bsdf.inputs["Roughness"].default_value = roughness
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = texture
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat, repeat


def apply_to_object(obj, entries, material_cache, profile_specs, output):
    old_materials = [m.name if m else "" for m in obj.data.materials]
    rules = [(tuple(rule["materials"]), rule["finish"]) for rule in entries]
    mapping = {index: finish for index, name in enumerate(old_materials)
               for prefixes, finish in rules if name.startswith(prefixes)}
    if not mapping:
        return 0
    matrix = obj.matrix_world
    normal_matrix = matrix.to_3x3().inverted().transposed()
    selected = [(face.index, mapping[face.material_index], normal_matrix @ face.normal)
                for face in obj.data.polygons if face.material_index in mapping
                if abs((normal_matrix @ face.normal).normalized().z) < .57]
    if not selected:
        return 0
    obj.data = obj.data.copy()
    uv = obj.data.uv_layers.active or obj.data.uv_layers.new(name="UVMap")
    slots = {}
    for face_index, finish, n in selected:
        if finish not in material_cache:
            material_cache[finish] = finish_material(finish, profile_specs[finish], output)
        mat, repeat = material_cache[finish]
        if finish not in slots:
            slots[finish] = len(obj.data.materials)
            obj.data.materials.append(mat)
        face = obj.data.polygons[face_index]
        face.material_index = slots[finish]
        inv_len = 1.0 / np.hypot(n.x, n.y)
        datum = obj.get("v10 지반 추정_m", 0) if profile_specs[finish]["pattern"] == "brick_bands" else 0
        for index in face.loop_indices:
            p = matrix @ obj.data.vertices[obj.data.loops[index].vertex_index].co
            uv.data[index].uv = ((p.y * n.x - p.x * n.y) * inv_len / repeat[0], (p.z - datum) / repeat[1])
    return len(selected)


def apply_finishes(root, cores, owned):
    config = json.loads((root / "assets/reference/campus-ground-facades.json").read_text(encoding="utf-8"))
    output = root / "data/local/campus-all/generated-textures"
    output.mkdir(parents=True, exist_ok=True)
    result, cache = {}, {}
    for key, item in config["buildings"].items():
        matches = {}
        for rule in item["surfaces"]:
            target = rule.get("object_contains")
            objects = [obj for obj in owned[key] if target in obj.name] if target else [cores[key]]
            for obj in objects:
                matches.setdefault(obj, []).append(rule)
        faces = sum(apply_to_object(obj, rules, cache, config["finishes"], output)
                    for obj, rules in matches.items())
        if faces == 0:
            raise ValueError(f"{cores[key].name}: no matching ground-photo surfaces")
        cores[key]["ground_facade_reference"] = item["sources"][0]
        cores[key]["ground_facade_observation"] = item["observation"]
        result[key] = dict(sources=item["sources"], observation=item["observation"], faces=faces)
    return result
