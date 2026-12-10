"""Street-level finishes for the second pass over the campus.

Texture one bay and one storey in facade-local metres. Only opaque wall fields
listed in the observation table are eligible. Roof plans and observed window
art are on other material slots and keep their original UVs.
"""
import math

import bpy
import numpy as np
from mathutils import Vector

from enhance_buildings import image


# Pixel colours are sRGB intent. The generated images contain no photo pixels.
PALETTE = {
    "chalk": "#d7d5c9", "ivory": "#cfc6ae", "sand": "#bead91",
    "concrete": "#aaa9a1", "silver": "#b0b8ba", "white": "#d9dcda",
    "graphite": "#667074", "blue": "#688399", "sage": "#869a87",
    "clay": "#ac705c", "brick": "#995f4e", "umber": "#825d50",
    "salmon": "#bd8b79", "ochre": "#b29466", "wood": "#97684c",
    "oliveglass": "#8da69c", "blueglass": "#718b99", "slate": "#737776",
}
GLASS = {"cool": "#577384", "green": "#617e76", "dark": "#4e5c60",
         "pale": "#81959b", "blue": "#506e8a"}
WINDOWS = {
    # left, right, sill, head, number of panes
    "lab_bays": (.23, .77, .18, .65, 2),
    "pairs": (.16, .84, .23, .78, 2),
    "pale_pairs": (.24, .76, .19, .78, 2),
    "banded_pairs": (.18, .82, .22, .77, 2),
    "ribbon": (.035, .965, .27, .77, 4),
    "narrow": (.34, .66, .18, .83, 1),
    "service": (.32, .68, .53, .81, 2),
    "clerestory": (.07, .93, .59, .84, 4),
    "grid": (.055, .945, .10, .91, 3),
}


def rgb(code):
    return np.array([int(code[i:i + 2], 16) for i in (1, 3, 5)]) / 255


def swatch(finish, colour, layout, glazing, output):
    """Base colour and shared-scale roughness, with the same physical joint layout."""
    base = rgb(PALETTE[colour])
    n = 256
    yy, xx = np.mgrid[:n, :n]
    x, y = (xx + .5) / n, (yy + .5) / n
    rough = {"brick": .90, "stone": .82, "render": .89, "panel": .64,
             "ribbed": .65, "glazing": .32, "timber": .74, "tile": .74}[finish]
    rng = np.random.default_rng(114)
    grain = rng.normal(0, .007, (n, n))
    albedo = np.broadcast_to(base, (n, n, 3)).copy()
    microsurface = np.full((n, n), rough)
    if finish in {"brick", "stone", "tile", "panel"}:
        nx, ny = {"brick": (14, 36), "stone": (4, 7), "tile": (9, 15),
                  "panel": (3, 3)}[finish]
        row = np.floor(y * ny).astype(int)
        u = x * nx + (row % 2) * (.5 if finish in {"brick", "stone"} else 0)
        v = y * ny
        index = np.floor(u).astype(int) % nx
        values = rng.uniform(-1, 1, (ny, nx))[row, index]
        albedo += values[:, :, None] * (.047 if finish == "brick" else .017)
        mortar = (u % 1 < nx / n * (1.3 if finish == "brick" else 1.6)) | (v % 1 < ny / n)
        albedo[mortar] = (base * .58 + .30) if finish == "brick" else base * .80
        microsurface[mortar] = .91
    elif finish == "ribbed":
        wave = np.cos(2 * np.pi * x * 25)
        albedo += (.022 * wave - .042 * (wave < -.8))[:, :, None]
        microsurface += wave * .048
    elif finish == "glazing":
        bars = (x % .25 < .012) | (y % .5 < .014)
        albedo += (.035 * y + .02 * np.cos(2 * np.pi * x))[:, :, None]
        albedo[bars] = (.67, .70, .69)
        microsurface[bars] = .64
    elif finish == "timber":
        wave = np.sin(2 * np.pi * (x * 13 + .12 * np.sin(2 * np.pi * y)))
        albedo += (.023 * wave)[:, :, None]
    if layout == "lab_bays":
        beam = (x < .065) | (x > .935) | (y > .85)
        albedo[beam] = rgb("#d9d7cd")
        pitch = .64 + .15 * (1 - np.abs(x-.5)/.30)
        lintel = (np.abs(x-.5) < .30) & (np.abs(y-pitch) < .036)
        albedo[lintel] = rgb("#847d76")
    if layout == "banded_pairs":
        albedo[(y > .025) & (y < .18)] = rgb("#c39285")
    if layout in WINDOWS:
        left, right, sill, head, panes = WINDOWS[layout]
        frame = (x > left) & (x < right) & (y > sill) & (y < head)
        glass = ((x > left + .018) & (x < right - .018) &
                 (y > sill + .023) & (y < head - .023))
        t = np.clip((x - left) / (right - left), 0, .999)
        divided = (t * panes % 1 < .034) | (abs(y - (sill + .69 * (head - sill))) < .007)
        glass &= ~divided
        albedo[frame] = rgb("#d0cbc0") if layout == "pale_pairs" else base * .42 + .07
        microsurface[frame] = .55
        pane = np.floor(t * panes)
        tint = (y - .5) * .085 + np.cos(np.pi * pane) * .031
        albedo[glass] = rgb(GLASS[glazing]) + tint[glass, None]
        microsurface[glass] = .25
        sill_edge = (x > left - .01) & (x < right + .01) & (y < sill) & (y > sill - .023)
        albedo[sill_edge] = rgb("#c9c1ae") if layout == "pale_pairs" else base * .84
    elif layout == "garage":
        # The street-side bays are shaded rolling doors, set between light piers.
        inset = (x > .055) & (x < .945) & (y < .82)
        slat = (.036 * (np.cos(2*np.pi*y*24) + 1))[:, :, None]
        albedo[inset] = (rgb("#555e60") + slat)[inset]
        microsurface[inset] = .59
    elif layout == "kiosk":
        lower = (y > .32) & (y < .62)
        upper = (y >= .62) & (y < .91)
        albedo[lower] = (.27, .34, .35)
        albedo[upper] = (.54, .65, .60)
        frame = (lower | upper) & ((x < .028) | (abs(y - .62) < .015))
        albedo[frame] = (.32, .32, .31)
        microsurface[lower | upper] = .30
    elif layout == "belt":
        albedo[y < .10] = base * .37 + .48
    elif layout == "seams":
        albedo[(x < .012) | (y > .972)] = base * .65
    albedo += grain[:, :, None]
    microsurface += grain * 1.4
    key = f"Street_{finish}_{colour}_{layout}_{glazing}"
    mat = bpy.data.materials.new(key)
    mat.diffuse_color = (*base, 1)
    bsdf = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    for channel, pixels, noncolor in [
        ("Base Color", albedo, False),
        ("Roughness", np.repeat(microsurface[:, :, None], 3, axis=2), True),
    ]:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = image(key + ("_rough" if noncolor else "_colour"), pixels, output, noncolor=noncolor)
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs[channel])
    return mat


def finish_fields(obj, rules, cache, config, ground, storey, origin, output):
    slots = {i: rule for rule in rules for i, slot in enumerate(obj.material_slots)
             if slot.material and slot.material.name in rule["materials"]}
    matrix = obj.matrix_world.copy()
    normal_matrix = matrix.to_3x3().inverted().transposed()
    fields = []
    for face in obj.data.polygons:
        rule = slots.get(face.material_index)
        if rule is None:
            continue
        n = (normal_matrix @ face.normal).normalized()
        if abs(n.z) < .57 and face.area > .00001:
            fields.append((face.index, n, rule))
    if not fields:
        return 0
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    uv = obj.data.uv_layers.active or obj.data.uv_layers.new(name="Facade")
    indices = {}
    for face_id, normal, rule in fields:
        bearing = math.degrees(math.atan2(normal.x, normal.y)) % 360
        surface = next((side["surface"] for side in rule.get("aspects", [])
                        if abs((bearing-side["outward_degrees"]+180) % 360-180)
                        <= side["half_angle"]), rule["surface"])
        finish, colour, layout = surface
        glass = config["glass"] if layout in WINDOWS else "dark"
        spec = (finish, colour, layout, glass)
        if spec not in cache:
            cache[spec] = swatch(*spec, output)
        if spec not in indices:
            indices[spec] = len(obj.data.materials)
            obj.data.materials.append(cache[spec])
        face = obj.data.polygons[face_id]
        face.material_index = indices[spec]
        tangent = Vector((-normal.y, normal.x, 0)).normalized()
        for i in face.loop_indices:
            p = matrix @ obj.data.vertices[obj.data.loops[i].vertex_index].co
            uv.data[i].uv = (tangent.dot(p - origin) / config["bay_m"], (p.z - ground) / storey)
    return len(fields)


def apply_street_facades(root, cores, owned, previous, rows):
    if set(rows) != set(cores) - previous:
        raise ValueError("Street facade inventory must exactly cover the remaining campus buildings")
    output = root / "data/local/campus-all/generated-textures"
    output.mkdir(exist_ok=True, parents=True)
    cache, result = {}, {}
    for key, row in rows.items():
        record = dict(evidence=row["evidence"], observation=row["observation"], sources=row["sources"])
        if status := row.get("site_status"):
            record["site_status"] = status
        if status in ("demolished", "not_visible_on_site"):
            result[key] = dict(record, body_faces=0, detail_faces=0)
            continue
        body = cores[key]
        corners = [body.matrix_world @ Vector(v) for v in body.bound_box]
        ground = body.get("v10 지반 추정_m", min(p.z for p in corners))
        height = max((body.matrix_world @ v.co).z for v in body.data.vertices) - ground
        floors = row.get("storeys") or body.get("knu_2019_floors") or max(1, round(height / 3.8))
        storey = max(.8, height / max(1, floors))
        origin = sum(corners, Vector((0, 0, 0))) / len(corners)
        count = finish_fields(body, row["walls"], cache, row, ground, storey, origin, output)
        if count == 0:
            raise ValueError(f"{body.name}: no opaque street facade fields")
        detail_faces = 0
        for obj in owned[key]:
            if row.get("details"):
                detail_faces += finish_fields(obj, row["details"], cache, row, ground, storey, origin, output)
        if row.get("replace_generic_windows"):
            for obj in owned[key]:
                if "창 근사" in obj.name:
                    bpy.data.objects.remove(obj, do_unlink=True)
        body["street_facade_evidence"] = row["evidence"]
        body["street_facade_note"] = row["observation"]
        result[key] = dict(record, body_faces=count, detail_faces=detail_faces)
    return result

