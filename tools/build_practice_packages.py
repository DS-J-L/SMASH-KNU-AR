"""Build individual practice props from the closed bodies in the v71 campus.

Open knu-campus-v71-123-group2-r1.blend in Blender 5.2, then run this script
with -- --building global|it5|library. Use knu-campus-map-geometry.blend to
rebuild IT5 with both wings and its recessed court.
"""
import argparse
import hashlib
import json
import math
import random
import shutil
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_campus_assets import ROOT, REPORTS, qa_check, review_shots, split_mesh
from enhance_buildings import bounds, clean_mesh, collider_points, export, mapped, solid_material, volume, wire_review

SOURCE = 'knu-campus-v71-123-group2-r1.blend'
REVIEWED_SOURCE = 'knu-campus-map-geometry.blend'
CONFIG = {
    'global': ('knu-global-practice-v1', '글로벌플라자', '468931850'),
    'it5': ('knu-it5-practice-v1', 'IT5호관', '468931897'),
    'library': ('knu-library-practice-v1', '중앙도서관', '468931852'),
}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n')


def aabb(mesh):
    return tuple(Vector([fn(v.co[i] for v in mesh.vertices) for i in range(3)]) for fn in (min, max))


def cut_pieces(mesh, interior, count=64, guide_planes=()):
    """Split the largest remaining solid with bounded, deterministic plane cuts."""
    rng = random.Random(468931)
    initial_mass = volume(mesh)
    pieces = [(mesh.copy(), initial_mass)]
    # Thin returns beside the courtyard can produce an invalid cap even if
    # both resulting meshes are closed. Accept only splits conserving volume.
    max_delta = initial_mass * 2e-6 if guide_planes else math.inf

    def fragment_mass(half):
        if not guide_planes:
            return volume(half)
        bm = bmesh.new()
        bm.from_mesh(half)
        valid = (all(f.calc_area() > 1e-9 for f in bm.faces)
                 and all(edge.is_manifold for edge in bm.edges))
        mass = abs(bm.calc_volume(signed=True)) if valid else 0
        bm.free()
        return mass

    def split(cell, mass, point, normal):
        halves = split_mesh(cell, point, normal, interior)
        if halves is None:
            return None
        for half, _ in halves:
            clean_mesh(half)
        measured = [(half, fragment_mass(half)) for half, _ in halves]
        if (min(v for _, v in measured) >= .0003
                and abs(sum(v for _, v in measured) - mass) <= max_delta):
            return measured
        for half, _ in halves:
            bpy.data.meshes.remove(half)
        return None

    for point, normal in guide_planes:
        divided = []
        for cell, mass in pieces:
            halves = split(cell, mass, point, normal)
            if halves is None:
                divided.append((cell, mass))
                continue
            divided.extend(halves)
            bpy.data.meshes.remove(cell)
        pieces = divided
    while len(pieces) < count:
        success = False
        for index in sorted(range(len(pieces)), key=lambda i: -pieces[i][1]):
            part, mass = pieces[index]
            lo, hi = aabb(part)
            size = hi - lo
            for axis in sorted(range(3), key=lambda i: -size[i]):
                point = (lo + hi) / 2
                point[axis] += size[axis] * rng.uniform(-.13, .13)
                normal = Vector([rng.uniform(-.12, .12) for _ in range(3)])
                normal[axis] = 1
                measured = split(part, mass, point, normal.normalized())
                if measured is None:
                    continue
                pieces[index:index + 1] = measured
                bpy.data.meshes.remove(part)
                success = True
                break
            if success:
                break
        if not success:
            raise RuntimeError(f'Could only split {len(pieces)} closed pieces')
    return pieces


def roundtrip(path, expected_count, expected_bounds):
    previous = bpy.context.scene
    scene = bpy.data.scenes.new('Roundtrip')
    bpy.context.window.scene = scene
    try:
        assert bpy.ops.import_scene.gltf(filepath=str(path)) == {'FINISHED'}
        meshes = [o for o in scene.objects if o.type == 'MESH']
        boxes = [bounds(o) for o in meshes]
        lo, hi = (Vector([fn(box[k][i] for box in boxes) for i in range(3)])
                  for k, fn in enumerate((min, max)))
        assert len(meshes) == expected_count, (path.name, len(meshes))
        assert max((lo - expected_bounds[0]).length, (hi - expected_bounds[1]).length) < 2e-5
        return {'objects': len(meshes), 'dimensions_m': mapped(Vector((hi.x-lo.x, lo.y-hi.y, hi.z-lo.z)))}
    finally:
        bpy.context.window.scene = previous
        for obj in list(scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.scenes.remove(scene)


def it5_game_solid(source, scene):
    """Combine the courtyard body and photographed upper wing for fracture."""
    from build_campus_map_geometry import boolean

    upper = next(obj for obj in scene.objects
                 if obj.name.endswith('estimated taller south slab')
                 and str(obj.get('building_osm', '')) == '468931897')
    body = source.copy()
    body.data = source.data.copy()
    scene.collection.objects.link(body)
    wing = upper.copy()
    wing.data = upper.data.copy()
    scene.collection.objects.link(wing)
    # Give the join a slight interior overlap and inset so the source side
    # planes do not produce sliver faces in the fracture mesh.
    pivot = sum((p.co for p in wing.data.vertices), Vector()) / len(wing.data.vertices)
    for vertex in wing.data.vertices:
        vertex.co.x = pivot.x + (vertex.co.x - pivot.x) * .995
        vertex.co.y = pivot.y + (vertex.co.y - pivot.y) * .995
    wall_slot = len(wing.data.materials)
    wall = next((m for m in source.data.materials if m.name == 'M_IT5_WarmPanel'),
                source.data.materials[0])
    wing.data.materials.append(wall)
    for face in wing.data.polygons:
        if abs(face.normal.z) < .9:
            face.material_index = wall_slot
    bpy.context.view_layer.update()
    boolean(body, wing, 'UNION')
    bpy.data.objects.remove(wing, do_unlink=True)
    clean_mesh(body.data)
    return body


def it5_court_planes(origin, scale):
    from build_campus_map_geometry import IT5_COURT, IT5_COURT_FLOOR

    corners = [(Vector((x, y, IT5_COURT_FLOOR)) - origin) * scale for x, y in IT5_COURT]
    up = Vector((0, 0, 1))
    yield corners[0] + up * .001, up
    for p, q in zip(corners, corners[1:] + corners[:1]):
        inward = up.cross(q - p).normalized()
        # Place the cut just inside the court so the original wall surfaces
        # don't coincide with two caps. This keeps convex hulls out of the void.
        yield p + inward * .001, inward


def build(key):
    package_id, label, osm = CONFIG[key]
    source_path = Path(bpy.data.filepath)
    revised_it5 = key == 'it5' and source_path.name == REVIEWED_SOURCE
    assert source_path.name == SOURCE or revised_it5, source_path
    old_scene = bpy.context.scene
    source = next(o for o in old_scene.objects if str(o.get('osm_way', '')) == osm)
    model = it5_game_solid(source, old_scene) if revised_it5 else source
    mesh = model.data.copy()
    mesh.transform(model.matrix_world)
    if revised_it5:
        bpy.data.objects.remove(model, do_unlink=True)
    lo, hi = aabb(mesh)
    source_dimensions = hi - lo
    origin = Vector(((lo.x+hi.x)/2, (lo.y+hi.y)/2, lo.z))
    scale = 2.8 / max(source_dimensions)
    mesh.transform(Matrix.Scale(scale, 4) @ Matrix.Translation(-origin))
    clean_mesh(mesh)
    scene = bpy.data.scenes.new('Single_Building_Practice')
    bpy.context.window.scene = scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1
    body = bpy.data.objects.new('Practice_Intact', mesh)
    scene.collection.objects.link(body)
    base_qa = qa_check.run(objects=[body.name], profile='print', uv=False, eps=1e-5)
    assert not base_qa['errors'], base_qa['errors']
    mesh.materials.append(solid_material('M_Practice_Interior', (.42, .39, .34), .92))
    intact_volume = volume(mesh)
    guide_planes = it5_court_planes(origin, scale) if revised_it5 else ()
    pieces = cut_pieces(mesh, len(mesh.materials)-1, guide_planes=guide_planes)
    error = abs(sum(v for _, v in pieces)-intact_volume)/intact_volume
    assert error < .0002, error

    fragments, colliders = [], []
    qa = {body.name: base_qa}
    for i, (cell, mass) in enumerate(pieces):
        pivot = sum(aabb(cell), Vector()) / 2
        cell.transform(Matrix.Translation(-pivot))
        obj = bpy.data.objects.new(f'Practice_Fragment_{i:03d}', cell)
        scene.collection.objects.link(obj)
        obj.location = pivot
        obj['fragment_id'] = i
        checked = qa_check.run(objects=[obj.name], profile='print', uv=False, eps=1e-5)
        assert not checked['errors'], (obj.name, checked['errors'])
        qa[obj.name] = checked
        fragments.append(obj)
        colliders.append({'fragment_id': i, 'node': obj.name, 'type': 'convex_hull',
            'rest_position_m': mapped(pivot), 'rest_quaternion_xyzw': [0, 0, 0, 1],
            'vertices_m': collider_points(cell), 'volume_m3': round(mass, 10),
            'density_kg_m3': 200, 'friction': .76, 'restitution': .08})

    out = ROOT/'web/public/assets/buildings'/package_id
    out.mkdir(parents=True, exist_ok=True)
    review = REPORTS/'practice-packages'/key
    review.mkdir(parents=True, exist_ok=True)
    temp = ROOT/'data/local/practice-packages'/key
    temp.mkdir(parents=True, exist_ok=True)
    review_shots.run(objects=[body.name], out=str(temp/'intact.png'), mode='material', res=384)
    center = sum(bounds(body), Vector())/2
    rest = [obj.location.copy() for obj in fragments]
    for obj, pivot in zip(fragments, rest):
        obj.location = center + (pivot-center)*1.35
    wire_review(fragments, temp/'fragments.png')
    for obj, pivot in zip(fragments, rest):
        obj.location = pivot
    for name in ['intact.png', 'fragments.png']:
        shutil.copyfile(temp/name, review/name)

    export(out/'intact.glb', [body])
    export(out/'fragments.glb', fragments)
    if revised_it5:
        for asset in ('intact.glb', 'fragments.glb'):
            shutil.copyfile(out/asset, temp/asset)
    box = bounds(body)
    roundtrips = {name: roundtrip(out/name, n, box) for name, n in [('intact.glb', 1), ('fragments.glb', len(fragments))]}
    size = box[1]-box[0]
    write(out/'manifest.json', {'schema_version': '1.0', 'building_id': package_id, 'display_name': label,
        'source_model_id': 'osm/'+osm, 'source_campus': source_path.name,
        'source_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(), 'source_object': source.name,
        'source_origin_campus_z_up_m': list(origin), 'scale_from_campus': scale,
        'source_dimensions_campus_z_up_m': list(source_dimensions), 'units': 'm', 'coordinate_frame': 'three_y_up',
        'world_coordinate_frame': 'room_z_up', 'apply_additional_axis_rotation': False, 'origin': 'bottom_center',
        'dimensions_m': [size.x,size.z,size.y], 'fragment_count': len(fragments),
        'assets': {'intact': 'intact.glb', 'fragments': 'fragments.glb', 'colliders': 'colliders.json'},
        'gameplay': {'density_kg_m3': 200, 'gravity_mps2': 9.81, 'fixed_timestep_s': 1/60, 'impact_radius_m': .65},
        'accuracy': ('Scaled IT5 building with a lower rear wing, taller south wing and recessed open courtyard. '
                     'The court depth and component dimensions are estimated.' if revised_it5 else
                     'Scaled campus building body and its materials; separate facade/roof details omitted. Not surveyed.'),
        'fragment_method': 'Deterministic bounded plane cuts, capped and closed; convex support hulls.',
        'source': 'synthetic', 'input_mode': 'keyboard_demo', 'tracking_mode': 'keyboard_demo'})
    write(out/'colliders.json', {'schema_version': '1.0', 'building_id': package_id, 'units': 'm',
        'coordinate_frame': 'three_y_up', 'intact_collider': 'compound_of_fragment_convex_hulls', 'fragments': colliders})
    for obj in fragments:
        obj.hide_set(True)
    bpy.data.scenes.remove(old_scene)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version = 0
    editable = ROOT/'assets/source/campus-v71-123'/(package_id+'.blend')
    bpy.ops.wm.save_as_mainfile(filepath=str(editable), compress=True)
    write(REPORTS/'enhancement'/(package_id+'-qa.json'), {'building_id': package_id,
        'blender': bpy.app.version_string, 'source': source_path.name, 'fragment_count': len(fragments),
        'intact_volume_m3': intact_volume, 'volume_relative_error': error, 'errors': [], 'objects': qa,
        'roundtrip': roundtrips, 'editable_source': editable.relative_to(ROOT).as_posix(),
        'review_sheets': [(review/name).relative_to(ROOT).as_posix() for name in ['intact.png', 'fragments.png']]})
    print(f'Practice package: {package_id}, {len(fragments)} fragments, volume relative error {error:.2g}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--building', required=True, choices=CONFIG)
    build(parser.parse_args(sys.argv[sys.argv.index('--')+1:]).building)
