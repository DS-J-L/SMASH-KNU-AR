"""Rebuild photo-observed roof features on the 123-building campus model.

Run in Blender on knu-campus-v71-123-group2-r1.blend. Read the project root's
docs/CAMPUS_V71_123.md for evidence and limits. Output uses metres and retains
the source's georeferencing and district IDs.
"""
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_campus_assets import ROOT, export, write
from campus_facade_finishes import apply_finishes
from campus_street_facades import apply_street_facades
from campus_rechecked_geometry import hip_roof, narae_hall, stadium_stand
from campus_street_details import gate_shell, greenhouse_cap, street_overhang

SOURCE = "knu-campus-v71-123-group2-r1.blend"
OUTPUT = "knu-campus-map-geometry"
REFERENCE = ROOT / "assets/reference"
OUT = ROOT / "docs/asset-validation/campus-map-geometry"

# These buildings have the short curved roofs seen in the north-gate aerial.
# Keep the covered passages separate from the glazed growing rooms.
GREENHOUSES = {"vw/18", "vw/21", "vw/52", "vw/79", "vw/130", "vw/163", "vw/166"}
VAULTS = GREENHOUSES | {"524161868"}

# U runs along the long roof edge in the direction of positive east (or north
# on a north-south building). V runs perpendicular, to the left of U.
# The extent is relative to the roof deck. Positions and rises are estimates,
# based on the visible arrangement in the aerial image, including parallax.
# Each component is (kind, u center, v center, fraction long, fraction short, rise m).
FEATURES = {
    "468931857": [("penthouse", .48, .48, .20, .49, 2.0),
                  ("vent_bank", .20, .65, .13, .19, .70),
                  ("vent_bank", .77, .58, .12, .18, .70)],
    "468931889": [("penthouse", .81, .49, .16, .65, 1.25)],
    "468931913": [("service", .82, .54, .18, .34, 1.35)],
    "468931871": [("penthouse", .51, .62, .15, .39, 1.3)],
    "468931877": [("vent_bank", .54, .68, .24, .23, .85)],
    "468931892": [("service", .56, .66, .29, .18, .75)],
    "468931922": [("penthouse", .51, .71, .19, .23, 1.1)],
    "468931888": [("solar", .55, .50, .53, .33, .18)],
    "468931896": [("service", .57, .52, .28, .38, .75)],
    "468931920": [("service", .39, .48, .20, .20, 1.15)],
    "473687810": [("solar", .33, .46, .37, .46, .15),
                  ("penthouse", .67, .70, .18, .22, 1.05)],
    "468931930": [("penthouse", .62, .65, .13, .27, 1.12)],
    "468931912": [("vent_bank", .68, .56, .34, .28, .80)],
    "468931916": [("solar", .77, .50, .29, .46, .15),
                  ("solar", .23, .50, .24, .43, .15)],
    "468931854": [("service", .23, .55, .20, .31, .65)],
    "1026072764": [("solar", .71, .48, .36, .57, .16),
                   ("solar", .28, .50, .27, .52, .16)],
    "524172305": [("solar", .37, .55, .42, .30, .16)],
    "1107268251": [("solar", .30, .54, .30, .23, .16),
                   ("service", .63, .56, .22, .29, 1.20)],
    "1300033666": [("service", .23, .30, .18, .21, 1.00)],
    "469843173": [("service", .54, .42, .12, .16, .75)],
    "576254849": [("vent_bank", .55, .55, .29, .26, .65)],
    "576358734": [("vent_bank", .50, .56, .32, .28, .55)],
    "972016220": [("solar", .51, .46, .46, .30, .16)],
    "vw/147": [("solar", .62, .52, .51, .39, .17)],
    "524021470": [("skylight", .54, .45, .22, .25, .45)],
}

OBSCURED = {
    "vw/8", "vw/20", "vw/62", "vw/95", "vw/110", "vw/111", "vw/165",
    "vw/22", "vw/33",
}
FACADE_REBUILD = {"1107268251", "524172305", "vw/147"}

AERIAL = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
KNU_MAP = "https://en.knu.ac.kr/intro/map04.htm"
IT5_NEWS = ("https://www.knu.ac.kr/wbbs/wbbs/bbs/btin/viewBtin.action?"
            "bbs_cde=28&btin.doc_no=1317256&menu_idx=202")
IT5_COURT = ((74.5, -245.6), (104.2, -245.9), (105.3, -234.4), (74.8, -233.8))
IT5_COURT_FLOOR = 1.90


def identity(obj):
    key = str(obj.get("osm_way", obj.get("source_id", "")))
    return key if "osm_way" in obj or key.startswith("vw/") else ""


def material(label, color, roughness):
    mat = bpy.data.materials.new(f"Campus map geometry | {label}")
    mat.diffuse_color = (*color, 1.0)
    bsdf = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = mat.diffuse_color
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def bounds(obj):
    pts = [obj.matrix_world @ Vector(point) for point in obj.bound_box]
    return tuple(tuple(fn(point[i] for point in pts) for i in range(3))
                 for fn in (min, max))


def mesh(name, points, faces, mats, indices=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    for mat in mats:
        data.materials.append(mat)
    if indices is not None:
        for face, index in zip(data.polygons, indices, strict=True):
            face.material_index = index
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if any(not edge.is_manifold for edge in bm.edges) or any(
            face.calc_area() < 1e-7 for face in bm.faces):
        bm.free()
        raise ValueError(f"Invalid closed detail {name}")
    bm.to_mesh(data)
    bm.free()
    data.update()
    ob = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def prism(corners, bottom, top):
    n = len(corners)
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces.extend((i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n))
    return [(*p, z) for z in (bottom, top) for p in corners], faces


def cuboid(name, corners, bottom, top, sides, cap):
    points, faces = prism(corners, bottom, top)
    return mesh(name, points, faces, [sides, cap], [0, 1] + [0] * len(corners))


def annotate(obj, owner, kind):
    obj["building_osm"] = owner
    obj["map_geometry_feature"] = kind
    obj["reference"] = AERIAL
    obj["accuracy"] = "Visible roof arrangement. Position, rise and detail proportions estimated."


class Roof:
    def __init__(self, body):
        vertices = [body.matrix_world @ vertex.co for vertex in body.data.vertices]
        self.bvh = BVHTree.FromPolygons(vertices, [list(p.vertices) for p in body.data.polygons])
        self.top = max(p.z for p in vertices)
        normal_matrix = body.matrix_world.to_3x3().inverted().transposed()
        levels = {}
        for face in body.data.polygons:
            normal = (normal_matrix @ face.normal).normalized()
            if normal.z < .995:
                continue
            z = round(vertices[face.vertices[0]].z, 2)
            if z < self.top - 6:
                continue
            level = levels.setdefault(z, [0, []])
            level[0] += face.area
            level[1].extend(vertices[i].xy for i in face.vertices)
        if not levels:
            raise ValueError("roof is non-flat")
        self.z, (_, points) = max(levels.items(), key=lambda kv: kv[1][0])
        contour = [points[index] for index in convex_hull_2d(points)]
        boxes = []
        for a, b in zip(contour, contour[1:] + contour[:1]):
            u = (b - a).normalized()
            v = Vector((-u.y, u.x))
            lu = [p.dot(u) for p in contour]
            lv = [p.dot(v) for p in contour]
            boxes.append(((max(lu) - min(lu)) * (max(lv) - min(lv)), u, v))
        _, u, v = min(boxes, key=lambda box: box[0])

        def limits(axis):
            values = [p.dot(axis) for p in contour]
            return min(values), max(values)

        a, b = limits(u)
        c, d = limits(v)
        if b - a < d - c:
            u, v = v, -u
        if u.x < -1e-6 or (abs(u.x) < 1e-6 and u.y < 0):
            u, v = -u, -v
        self.u, self.v = u, v
        self.umin, umax = limits(u)
        self.vmin, vmax = limits(v)
        self.length = umax - self.umin
        self.width = vmax - self.vmin
        if min(self.length, self.width) < 1:
            raise ValueError("roof deck too small")

    def xy(self, u, v):
        return (self.u * (self.umin + u * self.length)
                + self.v * (self.vmin + v * self.width))

    def support(self, u, v):
        x, y = self.xy(u, v)
        hit, *_ = self.bvh.ray_cast((x, y, self.top + 5), (0, 0, -1))
        return hit is not None and abs(hit.z - self.z) < .028

    def pad(self, u0, v0, u1, v1):
        sample = (0, .125, .25, .375, .5, .625, .75, .875, 1)
        return all(self.support(u0 + (u1 - u0) * a, v0 + (v1 - v0) * b)
                   for a in sample for b in sample)


def rect_xy(roof, u0, v0, u1, v1):
    return [roof.xy(u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]


def over_other_mesh(corners, roof, supplemental):
    # Existing detached roof objects carry decorations such as solar arrays and
    # parapets. Keep the new components away from those volumes.
    x0, y0 = (min(p[i] for p in corners) for i in range(2))
    x1, y1 = (max(p[i] for p in corners) for i in range(2))
    return any(hi[2] > roof.z + .04 and lo[2] < roof.z + 3.1
               and x0 < hi[0] and x1 > lo[0] and y0 < hi[1] and y1 > lo[1]
               for lo, hi in supplemental)


def feature(body, identity_, roof, spec, nearby, mats, index):
    kind, u, v, lu, lv, rise = spec
    for size in (1, .86, .72):
        a, b, c, d = u - lu * size / 2, v - lv * size / 2, u + lu * size / 2, v + lv * size / 2
        corners = rect_xy(roof, a, b, c, d)
        if min(b, a) < .01 or max(c, d) > .99:
            continue
        if roof.pad(a, b, c, d) and not over_other_mesh(corners, roof, nearby):
            break
    else:
        return None
    name = f"Map roof | {body.name} | {kind} {index}"
    z = roof.z
    sides, top = mats[kind]
    ob = cuboid(name, corners, z - .025, z + rise, sides, top)
    annotate(ob, identity_, kind)
    details = [ob]

    if kind == "solar":
        # The grid is contained inside the border frame and follows the long bank.
        # Slim modelled divisions remain legible in an oblique campus view.
        columns = min(15, max(4, round((c - a) * roof.length / 2.0)))
        rows = min(4, max(2, round((d - b) * roof.width / 1.7)))
        u_pad, v_pad = (c - a) * .025, (d - b) * .045
        du, dv = ((c - a) - 2 * u_pad) / columns, ((d - b) - 2 * v_pad) / rows
        verts, faces = [], []
        for col in range(columns):
            for row in range(rows):
                x, y = a + u_pad + col * du, b + v_pad + row * dv
                p = rect_xy(roof, x + .035 * du, y + .07 * dv,
                            x + .965 * du, y + .93 * dv)
                start = len(verts)
                verts.extend((*p_, z + rise + h) for h in (-.012, .022) for p_ in p)
                faces.extend(tuple(start + i for i in f) for f in [
                    (3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                    (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        cells = mesh(name + " | cells", verts, faces, [mats["cell"]])
        annotate(cells, identity_, "solar cells")
        details.append(cells)
    return details


def vaulted_roof(body, key, roof, mats):
    # Leave the lower wall and terrain anchors in place. The translucent-looking
    # ribbed cap follows the mapped roof orientation and closes against its deck.
    for inset in (.045, .075, .11):
        if roof.pad(inset, inset, 1 - inset, 1 - inset):
            break
    else:
        return []
    greenhouse = key in GREENHOUSES
    rise = min(1.45, roof.width * (.20 if greenhouse else .14))
    arcs = 8
    divisions = max(5, min(23, round(roof.length / (.85 if greenhouse else 2.5))))
    points, faces, indices = [], [], []
    for i in range(divisions + 1):
        u = inset + (1 - 2 * inset) * i / divisions
        for j in range(arcs + 1):
            v = inset + (1 - 2 * inset) * j / arcs
            height = rise * math.sin(math.pi * j / arcs)
            points.append((*roof.xy(u, v), roof.z + height - .022))
    for i in range(divisions):
        for j in range(arcs):
            a = i * (arcs + 1) + j
            b = a + arcs + 1
            faces.append((a, b, b + 1, a + 1))
            indices.append(int(i % 3 == 0))
    end = divisions * (arcs + 1)
    faces.extend((tuple(range(arcs, -1, -1)), tuple(end + i for i in range(arcs + 1))))
    indices.extend((1, 1))
    faces.append(tuple([i * (arcs + 1) for i in range(divisions + 1)]
                       + [i * (arcs + 1) + arcs for i in reversed(range(divisions + 1))]))
    indices.append(1)
    ob = mesh(f"Map roof | {body.name} | barrel canopy", points, faces,
              mats["greenhouse" if greenhouse else "canopy"], indices)
    annotate(ob, key, "arched greenhouse roof" if greenhouse else "barrel canopy")
    return [ob]


def boolean(body, cutter, operation):
    modifier = body.modifiers.new("Campus map massing", "BOOLEAN")
    modifier.operation = operation
    modifier.object = cutter
    modifier.solver = "EXACT"
    with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body]):
        if bpy.ops.object.modifier_apply(modifier=modifier.name) != {"FINISHED"}:
            raise RuntimeError(f"{body.name}: {operation} did not apply")


def it5_courtyard(body):
    # The campus announcement identifies a central open courtyard. The aerial
    # locates the gap between the rear wing and the higher southern wing.
    # Cut a recessed court above grade because lower floor depths are unknown.
    walls = material("IT5 courtyard concrete", (.33, .35, .35), .82)
    floor = material("IT5 courtyard terrace", (.23, .26, .25), .88)
    court = cuboid("IT5 courtyard volume", IT5_COURT, IT5_COURT_FLOOR, 16.5, walls, floor)
    for mat in (walls, floor):
        body.data.materials.append(mat)
    boolean(body, court, "DIFFERENCE")
    bpy.data.objects.remove(court, do_unlink=True)
    body["map_geometry_feature"] = "Open courtyard between IT5's two wings; approximate upper floor depth."
    body["map_geometry_reference"] = IT5_NEWS


def model_owner(obj, names, keys):
    for field in ("building_osm", "detail_owner_id", "building_id", "v10 건물 ID"):
        key = str(obj.get(field, "")).removeprefix("osm/")
        if key in keys:
            return key
    if obj.name.endswith("]"):
        key = obj.name.rsplit("[", 1)[-1][:-1].removeprefix("osm/")
        if key in keys:
            return key
    return next((names[part] for part in obj.name.split(" | ") if part in names), None)


def seat_replacement(body, terrain, grade):
    """Keep the replacement foundation below the rendered ground along each wall."""
    base = [v for v in body.data.vertices if v.co.z < grade]
    base_ids = {v.index for v in base}
    bottom = grade - .15
    for edge in body.data.edges:
        i, j = edge.vertices
        if i not in base_ids or j not in base_ids:
            continue
        a, b = (body.data.vertices[k].co for k in (i, j))
        count = max(1, math.ceil((a - b).length / 2))
        for step in range(count + 1):
            xy = a.lerp(b, step / count)
            hit, *_ = terrain.ray_cast((xy.x, xy.y, 100), (0, 0, -1))
            if hit is None:
                raise ValueError(f"Terrain missing beneath {body.name}")
            bottom = min(bottom, hit.z - .03)
    for vertex in base:
        vertex.co.z = bottom
    body.data.update()


def rescale_above_grade(body, owned, height):
    ground = body["v10 지반 추정_m"]
    high = max(bounds(obj)[1][2] for obj in (body, *owned))
    if high - ground < 2:
        raise ValueError(f"{body.name}: registered height has no usable baseline")
    scale = height / (high - ground)
    for obj in (body, *owned):
        # Fixed terrain contacts below the existing grade datum. Transform the
        # source vertices in world space so every attached detail tracks its body.
        matrix = obj.matrix_world.copy()
        inverse = matrix.inverted()
        obj.data = obj.data.copy()
        for vertex in obj.data.vertices:
            point = matrix @ vertex.co
            if point.z > ground:
                point.z = ground + (point.z - ground) * scale
                vertex.co = inverse @ point
        obj.data.update()
    return round(high - ground, 3)


def facade_edges(body, points, minimum_eave):
    normal_matrix = body.matrix_world.to_3x3().inverted().transposed()
    walls = {}
    for face in body.data.polygons:
        n = (normal_matrix @ face.normal).normalized().xy
        if n.length < .99:
            continue
        n.normalize()
        high = max(points[index].z for index in face.vertices)
        if high < minimum_eave:
            continue
        eave = [points[index].xy for index in face.vertices if abs(points[index].z - high) < .03]
        if len(eave) != 2:
            continue
        plane = n.dot(sum(eave, Vector((0, 0))) / 2)
        key = (round(n.x, 3), round(n.y, 3), round(plane, 2))
        _, tangent, _, segments = walls.setdefault(
            key, (n, Vector((-n.y, n.x)), plane, []))
        a, b = sorted(p.dot(tangent) for p in eave)
        segments.append((a, b))

    for normal, along, plane, segments in walls.values():
        merged = []
        for a, b in sorted(segments):
            if merged and a <= merged[-1][1] + .032:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        for a, b in merged:
            if b - a > 3:
                yield along * a + normal * plane, along * b + normal * plane, normal


def coarse_facade(body, key, floors, mats):
    """Retile existing approximate windows after a large registered height change."""
    pts = [body.matrix_world @ v.co for v in body.data.vertices]
    bvh = BVHTree.FromPolygons(pts, [list(p.vertices) for p in body.data.polygons])
    ground = body["v10 지반 추정_m"]
    roof = Roof(body)
    storey = (roof.z - ground) / floors
    verts, faces, face_mats = [], [], []
    nurse = key == "1107268251"
    agriculture = key == "524172305"
    porch_direction = Vector((.76, -.65)).normalized()
    placed = []

    def overlaps(a, b):
        # Interior tests along the two axes of each rectangular panel. Offset
        # wall segments can still meet across sharp corners or roof steps.
        for poly in (a, b):
            for axis in (poly[1] - poly[0], poly[3] - poly[0]):
                axis = axis.normalized()
                one = [p.dot(axis) for p in a]
                two = [p.dot(axis) for p in b]
                if max(one) <= min(two) + 1e-4 or max(two) <= min(one) + 1e-4:
                    return False
        return True

    def add_panel(corners, bottom, top, mat_index):
        if any(bottom <= existing_top + 1e-4 and top >= existing_bottom - 1e-4
               and overlaps(corners, existing_corners)
               for existing_corners, existing_bottom, existing_top in placed):
            return
        points, local_faces = prism(corners, bottom, top)
        off = len(verts)
        verts.extend(points)
        faces.extend(tuple(off + index for index in face) for face in local_faces)
        face_mats.extend([mat_index] * len(local_faces))
        placed.append((corners, bottom, top))

    for a, b, outward in facade_edges(body, pts, ground + storey):
        along = (b - a).normalized()
        a, b = a + along * .25, b - along * .25
        length = (b - a).length
        bays = max(1, round(length / 3.35))
        bay = length / bays
        for floor in range(floors):
            front = outward.dot(porch_direction) >= .48 and length > 14
            glass_band = (nurse and front and 1 <= floor <= 4
                          or agriculture and front and floor < 2)
            bottom = ground + (floor + (.12 if glass_band else .27)) * storey
            top = ground + (floor + (.86 if glass_band else .73)) * storey
            for index in range(bays):
                center = a + along * (index + .5) * bay
                start = center + outward * .42
                hit, *_ = bvh.ray_cast((*start, (bottom + top) / 2), (*-outward, 0), .8)
                if hit is None or (hit.xy - center).length > .08:
                    continue
                ratio = (.42 if index % 4 in (0, 3) else .495) if glass_band else .35
                if nurse and floor == floors - 1:
                    ratio = .22
                left, right = hit.xy - along * bay * ratio, hit.xy + along * bay * ratio
                corners = [left - outward * .025, right - outward * .025,
                           right + outward * .105, left + outward * .105]
                add_panel(corners, bottom, top, int(glass_band))
                if front and (floor == 0 and agriculture or floor in (0, 2) and nurse):
                    rail_left = hit.xy - along * bay * .495
                    rail_right = hit.xy + along * bay * .495
                    rail = [rail_left - outward * .025, rail_right - outward * .025,
                            rail_right + outward * .18, rail_left + outward * .18]
                    add_panel(rail, top + .04, top + .22 * storey,
                              2 if nurse else 3)
    if not verts:
        raise ValueError(f"{body.name}: missing facade support")
    ob = mesh(f"Map facade | {body.name} | {floors} storeys", verts, faces,
              [mats["facade"], mats["facade_glass"], mats["facade_bronze"], mats["facade_graphite"]],
              face_mats)
    annotate(ob, key, "registered storey layout")
    ob["accuracy"] = "Register storey count; glazing bays and bands approximate the ground-photo finish."
    return ob


def build_materials():
    stone = material("warm concrete enclosure", (.55, .55, .49), .84)
    cap = material("concrete slab tops", (.63, .63, .58), .88)
    metal = material("grey equipment shell", (.33, .37, .37), .66)
    grille = material("equipment grille", (.14, .18, .20), .76)
    dark = material("solar framework", (.16, .20, .23), .72)
    cell = material("solar cell", (.045, .085, .130), .29)
    glass = material("skylight glass", (.20, .37, .40), .34)
    greenhouse = material("ribbed horticultural glazing", (.30, .44, .39), .43)
    rib = material("horticultural framing", (.46, .55, .49), .69)
    canvas = material("pale canopy", (.65, .72, .69), .55)
    frame = material("canopy seams", (.56, .62, .59), .62)
    return dict(penthouse=(stone, cap), service=(metal, cap), vent_bank=(metal, grille),
                solar=(metal, dark), cell=cell, skylight=(stone, glass),
                greenhouse=[greenhouse, rib], canopy=[canvas, frame],
                facade=material("academic facade glazing", (.095, .18, .21), .39),
                facade_glass=material("blue grey curtain wall", (.035, .105, .160), .29),
                facade_bronze=material("warm bronze entrance fascia", (.30, .17, .105), .67),
                facade_graphite=material("graphite entrance fascia", (.095, .115, .126), .62))


def main():
    if Path(bpy.data.filepath).name != SOURCE:
        raise ValueError(f"Open {SOURCE} before running this script")
    catalog = json.loads((ROOT / "web/public/assets/buildings/catalog.json").read_text(encoding="utf-8"))
    district = {key: zone["id"] for zone in catalog["campus_focus"] for key in [*zone["building_ids"], *zone.get("former_building_ids", [])]}
    osm = {row["id"]: row for row in json.loads(
        (REFERENCE / "map-review-2026-11-02/osm-buildings.json").read_text(encoding="utf-8"))}
    height_review = json.loads(
        (REFERENCE / "campus-map-height-review.json").read_text(encoding="utf-8"))
    heights = height_review["buildings"]
    cores = {key: obj for obj in bpy.context.scene.objects if obj.type == "MESH"
             if (key := identity(obj))}
    assert len(cores) == 123 and set(district) == set(cores)
    assert len(osm) == 94 and set(osm) <= set(cores)

    core_objects = set(cores.values())
    names = {obj.name: key for key, obj in cores.items()}
    owned = {key: [] for key in cores}
    supplemental = []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj not in core_objects:
            key = model_owner(obj, names, cores)
            if key is not None:
                owned[key].append(obj)
            supplemental.append(bounds(obj))
    mats = build_materials()
    report = []
    for key, body in cores.items():
        before_bounds = bounds(body)
        z0, z1 = before_bounds[0][2], before_bounds[1][2]
        body["map_check_footprint"] = "OSM snapshot" if key in osm else "Existing VWorld-derived outline"
        body["map_check_aerial"] = "obscured/unconfirmed" if key in OBSCURED else "visually reviewed"
        if key == "468931897":
            it5_courtyard(body)
        parts, skipped = [], []
        features = FEATURES.get(key, [])
        if key in VAULTS or features:
            try:
                roof = Roof(body)
            except ValueError as e:
                skipped.append(str(e))
            else:
                if key in VAULTS:
                    parts.extend(vaulted_roof(body, key, roof, mats))
                    if not parts:
                        skipped.append("vault: insufficient roof support")
                # Keep roof components away from other clips/details and existing
                # sloped or inset sections of the main body.
                nearby = [(lo, hi) for lo, hi in supplemental
                          if hi[2] > roof.z + .04 and lo[2] < roof.z + 3.1]
                for index, spec in enumerate(features):
                    placed = feature(body, key, roof, spec, nearby, mats, index + 1)
                    if placed:
                        parts.extend(placed)
                        nearby.extend(bounds(obj) for obj in placed)
                    else:
                        skipped.append(spec[0] + ": occupied or unsupported roof")
        novel_height, facade = None, None
        if key in heights:
            record = heights[key]
            novel_height = rescale_above_grade(body, [*owned[key], *parts], record["height_m"])
            body["map_register_height_m"] = record["height_m"]
            body["map_register_above_ground_floors"] = record["floors"]
            if key in FACADE_REBUILD:
                facade = coarse_facade(body, key, record["floors"], mats)
                for obj in owned[key]:
                    if "창 근사" in obj.name:
                        bpy.data.objects.remove(obj, do_unlink=True)
        after_bounds = bounds(body)
        assert max(abs(before_bounds[i][j] - after_bounds[i][j])
                   for i in range(2) for j in range(2)) < .002, (key, before_bounds, after_bounds)
        assert abs(z0 - after_bounds[0][2]) < .002, (key, "foundation shifted")
        report.append({
            "id": key, "building": body.name, "district": district[key],
            "footprint_source": body["map_check_footprint"], "aerial": body["map_check_aerial"],
            "existing_ground_estimate_m": body.get("v10 지반 추정_m"),
            "existing_structure_range_m": [round(z0, 3), round(z1, 3)],
            "documented_height_m": heights[key]["height_m"] if key in heights else body.get("v10 대장 높이_m"),
            "previous_top_above_grade_m": novel_height,
            "registered_storey_facade": facade.name if facade is not None else None,
            "part_names": [o.name for o in parts],
            "new_volume": "IT5 upper courtyard" if key == "468931897" else None,
            "unplaced_features": skipped,
        })
    finishes = apply_finishes(ROOT, cores, owned)
    previous = set(finishes) | set(heights) | {r["id"] for r in report if r["part_names"] or r["new_volume"]}
    street_config = json.loads((REFERENCE / "campus-street-facades.json").read_text(encoding="utf8"))
    street_meshes = gate_shell(cores, material, mesh)
    ground_mesh = bpy.data.objects["SM_CampusTerrain_v11"]
    terrain = BVHTree.FromPolygons([ground_mesh.matrix_world @ v.co for v in ground_mesh.data.vertices],
                                   [list(p.vertices) for p in ground_mesh.data.polygons])
    greenhouse_glass = [material("glasshouse glazing", (.43,.55,.55), .35),
                        material("glasshouse light frame", (.70,.72,.70), .50)]
    greenhouse_film = [material("glasshouse diffuse cover", (.66,.73,.71), .56), greenhouse_glass[1]]
    for key, item in street_config["buildings"].items():
        if item.get("site_status") in ("demolished", "not_visible_on_site"):
            continue
        if item.get("replacement"):
            for obj in owned[key]:
                bpy.data.objects.remove(obj, do_unlink=True)
            owned[key].clear()
            body = cores[key]
            grade = body["v10 지반 추정_m"]
            if item["replacement"] == "narae":
                mats_new = [material(label, tone, .75) for label, tone in (
                    ("Narae brick", (.35,.16,.13)), ("Narae buff infill", (.70,.62,.46)),
                    ("Narae stair glass", (.20,.35,.39)), ("Narae roof", (.62,.63,.61)),
                    ("Narae plinth", (.52,.51,.47)))]
                replacement = narae_hall(item, grade, mesh, mats_new)
                body.name = item["display_name"]
            elif item["replacement"] == "grandstand":
                ring = osm[key]["polygon"]
                if ring[0] == ring[-1]:
                    ring = ring[:-1]
                mats_new = [material("Stand concrete", (.44,.45,.43), .92),
                            material("Stand treads", (.59,.61,.59), .88)]
                replacement = stadium_stand(ring, item["registered_height_m"], grade, mesh, mats_new)
            else:
                raise ValueError(f"Unknown replacement for {key}")
            seat_replacement(replacement, terrain, grade)
            for field in ("v8 층수 근거", "v8 높이 한계", "roof_source", "wall_accuracy"):
                if field in body:
                    del body[field]
            body["accuracy"] = item["observation"]
            body["v11_contact"] = "Flat foundation seated below the lowest sampled terrain along the footprint."
            replacement.data.transform(body.matrix_world.inverted())
            body.data = replacement.data
            bpy.data.objects.remove(replacement, do_unlink=True)
            body["map_register_height_m"] = item["registered_height_m"]
            body["map_register_above_ground_floors"] = item["storeys"]
            body["map_check_footprint"] = item["outline_reference"]
        elif height := item.get("registered_height_m"):
            rescale_above_grade(cores[key], owned[key], height)
            cores[key]["map_register_height_m"] = height
            cores[key]["map_register_above_ground_floors"] = item["storeys"]
        elif height := item.get("estimated_height_m"):
            rescale_above_grade(cores[key], owned[key], height)
            cores[key]["street_height_estimate_m"] = height
        if settings := item.get("greenhouse_roof"):
            roof_parts = {"glass": greenhouse_glass, "film": greenhouse_film}
            roof_mats = roof_parts.get(item.get("roof_finish"), mats["greenhouse"])
            ob = greenhouse_cap(cores[key], key, Roof(cores[key]), mesh, roof_mats, **settings)
            if ridge := item.get("registered_ridge_m"):
                rescale_above_grade(cores[key], [*owned[key], ob], ridge)
            street_meshes.append((key, ob))
        if item.get("hip_roof"):
            ob = hip_roof(Roof(cores[key]), mesh, material("muted red roof", (.30,.13,.10), .85))
            street_meshes.append((key, ob))
        if spec := item.get("overhang"):
            ob = street_overhang(cores[key], key, spec, facade_edges, prism, mesh, mats["service"][1])
            street_meshes.append((key, ob))
    bpy.context.view_layer.update()
    street = apply_street_facades(ROOT, cores, owned, previous, street_config["buildings"])
    for key, ob in street_meshes:
        ob["building_osm"] = key
        ob["reference"] = street[key]["sources"][0]
        ob["accuracy"] = "Street-visible form; dimensions estimated."
        street[key].setdefault("new_meshes", []).append(ob.name)
    inactive = {key for zone in catalog["campus_focus"] for key in zone.get("former_building_ids", [])}
    if inactive != {key for key, row in street.items() if row.get("site_status") in
                    ("demolished", "not_visible_on_site")}:
        raise ValueError("The display inventory must match the reviewed site records")
    for key in inactive:
        for obj in [cores[key], *owned[key]]:
            bpy.data.objects.remove(obj, do_unlink=True)
    for row in report:
        key = row["id"]
        item = street_config["buildings"].get(key, {})
        if key not in inactive:
            row["building"] = cores[key].name
        if review := item.get("recheck"):
            row["current_display"] = key not in inactive
            row["review_action"] = review["action"]
            if "registered_height_m" in item:
                row["documented_height_m"] = item["registered_height_m"]
            if "outline_reference" in item:
                row["footprint_source"] = item["outline_reference"]
        row["street_facade_review"] = street.get(row["id"])
        row["ground_facade_review"] = finishes.get(row["id"])
    (ROOT / "assets/source").mkdir(exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "assets/source" / f"{OUTPUT}.blend"), compress=True)
    export(ROOT / "web/public/assets/campus" / f"{OUTPUT}.glb")
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "coverage.json", {
        "baseline": SOURCE, "campus_map": KNU_MAP, "aerial_source": AERIAL,
        "building_count": len(report), "current_display_count": len(report) - len(inactive), "osm_count": len(osm),
        "register_height_groups_updated": len(heights),
        "ground_facade_groups_updated": len(finishes),
        "first_pass_buildings_changed": len(previous),
        "street_facade_buildings_changed": len(street),
        "total_buildings_changed": len(previous | set(street)),
        "roof_groups_changed": sum(bool(row["part_names"]) for row in report),
        "buildings": sorted(report, key=lambda row: (row["district"], row["id"])),
    })


if __name__ == "__main__":
    main()
