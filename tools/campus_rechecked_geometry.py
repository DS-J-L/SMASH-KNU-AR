"""Build reviewed campus geometry from ground photographs and public map outlines."""
from mathutils import Vector


def narae_hall(spec, grade, mesh, materials):
    """Two perpendicular accommodation wings with a light plinth and glazed stairs."""
    outline = [Vector(p) for p in spec["outline_xy_m"]]
    ring, finish = [], []
    for index, a in enumerate(outline):
        b = outline[(index + 1) % len(outline)]
        edge = b - a
        # Only the long accommodation wings carry the contrasting stair and infill panels.
        sections = [(0, 0)]
        if edge.length > 24:
            sections = [(0, 0), (.17, 2), (.29, 0), (.56, 1), (.80, 0)]
        elif 7 < edge.length < 17:
            sections = [(0, 1)]
        for fraction, material_index in sections:
            ring.append(a + edge * fraction)
            finish.append(material_index)
    height = spec["registered_height_m"]
    levels = (grade - .15, grade + height / 9, grade + height - .24, grade + height)
    points = [(*p, z) for z in levels for p in ring]
    count = len(ring)
    faces = [tuple(reversed(range(count)))]
    indices = [3]
    for layer in range(3):
        for i, wall in enumerate(finish):
            j = (i + 1) % count
            lo = layer * count
            faces.append((lo+i, lo+j, lo+count+j, lo+count+i))
            indices.append((4, wall, 3)[layer])
    faces.append(tuple(range(3*count, 4*count)))
    indices.append(3)
    return mesh("Ground review | Narae", points, faces, materials, indices)


def stadium_stand(outline, height, grade, mesh, materials):
    """Sweep one closed stepped section around the field side of the mapped grandstand."""
    rear, front = (2, 3, 4, 5), (0, 8, 7, 6)
    if len(outline) != 9:
        raise ValueError("Check the stadium boundary stations against the revised OSM outline")
    # The four paired corners follow the straight sideline and the south bend.
    # Row count and tread/riser proportions are visual approximations.
    sections = []
    for outside, inside in zip(rear, front, strict=True):
        a, b = Vector(outline[outside]), Vector(outline[inside])
        section = [(*a, grade-.15), (*b, grade-.15), (*b, grade+.85)]
        rows = 12
        for row in range(1, rows + 1):
            xy = b.lerp(a, row / rows)
            z = grade + .85 + (height-.85) * (row-1) / (rows-1)
            section.append((*xy, z))
            if row < rows:
                section.append((*xy, z+(height-.85)/(rows-1)))
        # Finish at the rear edge without a doubled-back vertical face.
        sections.append(section)
    points = [point for section in sections for point in section]
    width = len(sections[0])
    faces = [tuple(reversed(range(width)))]
    indices = [0]
    for i in range(len(sections)-1):
        for j in range(width):
            k = (j+1) % width
            faces.append((i*width+j, (i+1)*width+j, (i+1)*width+k, i*width+k))
            indices.append(1 if 2 <= j < width-1 and j % 2 == 0 else 0)
    faces.append(tuple(range(len(points)-width, len(points))))
    indices.append(0)
    return mesh("Ground review | stadium", points, faces, materials, indices)



def hip_roof(roof, mesh, mat):
    """A low four-slope roof for the freestanding court-side service building."""
    u, v = .22/roof.length, .22/roof.width
    corn = [roof.xy(a,b) for a,b in ((-u,-v),(1+u,-v),(1+u,1+v),(-u,1+v))]
    inset = min(.38, .5*roof.width/roof.length)
    z = roof.z
    points = [(*p,z-.04) for p in corn] + [(*p,z+.10) for p in corn]
    points += [(*roof.xy(t,.5), z+1.25) for t in (inset,1-inset)]
    faces = [(3,2,1,0), (4,5,9,8), (5,6,9), (6,7,8,9), (7,4,8)]
    faces.extend((i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4))
    return mesh("Street facade | court-side hipped roof", points, faces, [mat])
