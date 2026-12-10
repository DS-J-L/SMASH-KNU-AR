"""Street-visible forms on the main-gate facilities and service buildings."""
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def gate_shell(cores, material, mesh):
    # The two small adjoining OSM outlines share a single curved metal casing.
    keys = ("584385630", "584386432")
    front, back = (cores[k] for k in keys)
    points = []
    centers = []
    grade = min(o["v10 지반 추정_m"] for o in (front, back))
    for body in (front, back):
        body.data = body.data.copy()
        matrix = body.matrix_world
        inverse = matrix.inverted()
        pts = [matrix @ v.co for v in body.data.vertices]
        centers.append(sum((p.xy for p in pts), Vector((0, 0))) / len(pts))
        points.extend(p.xy for p in pts)
        old_height = max(p.z for p in pts) - grade
        for vertex, p in zip(body.data.vertices, pts, strict=True):
            if p.z > grade:
                p.z = grade + (p.z - grade) * 3.25 / old_height
                vertex.co = inverse @ p
        body.data.update()
    axis = (centers[1] - centers[0]).normalized()
    across = Vector((-axis.y, axis.x))
    a, b = min(p.dot(axis) for p in points) - .14, max(p.dot(axis) for p in points) + .14
    c, d = min(p.dot(across) for p in points) - .19, max(p.dot(across) for p in points) + .19
    radius, top, thickness = .82, 4.62, .19
    profile = [(a, grade - .055, -1, 0)]
    for cx, angles in ((a + radius, range(180, 89, -10)), (b - radius, range(90, -1, -10))):
        for angle in angles:
            nx, nz = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            profile.append((cx + radius * nx, grade + top - radius + radius * nz, nx, nz))
    profile.append((b, grade - .055, 1, 0))
    vs, faces = [], []
    for x, z, nx, nz in profile:
        for u, inset in ((c, 0), (d, 0), (d, thickness), (c, thickness)):
            p = axis * (x - nx * inset) + across * u
            vs.append((*p, z - nz * inset))
    for i in range(len(profile)-1):
        for j in range(4):
            k = 4*i
            faces.append((k+j,k+(j+1)%4,k+4+(j+1)%4,k+4+j))
    faces.extend([(3,2,1,0),tuple(range(len(vs)-4,len(vs)))])
    graphite = material("main gate curved satin metal", (.24,.24,.24), .48)
    shell = mesh("Street facade | main gate | curved metal casing", vs, faces, [graphite])
    # The round red surround is visible from the approach on the southern end.
    vs, faces = [], []
    for i in range(48):
        theta = math.tau*i/48
        for distance, radius in ((.045,.76),(.045,.57),(-.025,.57),(-.025,.76)):
            y = (c+d)/2 + radius*math.cos(theta)
            p = axis*(a-distance) + across*y
            vs.append((*p, grade+2.12+radius*math.sin(theta)))
    for i in range(48):
        for j in range(4):
            faces.append((4*i+j,4*i+(j+1)%4,4*((i+1)%48)+(j+1)%4,4*((i+1)%48)+j))
    emblem = mesh("Street facade | main gate | circular red surround",vs,faces,
                  [material("gate red enamel",(.42,.055,.085),.49)])
    return [(keys[0], shell), (keys[0], emblem)]


def street_overhang(body, key, spec, facade_edges, prism, mesh, mat):
    """Build a projecting strip on a verified exterior wall, inset at both ends."""
    points = [body.matrix_world @ v.co for v in body.data.vertices]
    ground = body["v10 지반 추정_m"]
    peak = max(v.z for v in points)
    bvh = BVHTree.FromPolygons(points, [list(p.vertices) for p in body.data.polygons])
    pan = math.radians(spec["pan"])
    toward_camera = Vector((-math.sin(pan), -math.cos(pan)))
    choices = []
    for a, b, n in facade_edges(body, points, ground + 1):
        if n.dot(toward_camera) > .40:
            choices.append(((b-a).length*n.dot(toward_camera)**2, a, b, n))
    for _, a, b, n in sorted(choices, key=lambda segment:-segment[0]):
        along = (b-a).normalized()
        width = min((b-a).length-.35, spec["width"])
        if width < 2:
            continue
        center = (a+b)/2
        bottom = min(peak-.40, ground+spec["height"])
        half = along*width/2
        supported = True
        for p in (center-half, center, center+half):
            hit,*_ = bvh.ray_cast((*(p+n*.18),bottom+.04),(*-n,0),.40)
            if hit is None or (hit.xy-p).length>.09:
                supported=False
                break
        if not supported:
            continue
        near, far = center-n*.045, center+n*spec["depth"]
        vs,faces=prism([near-half,near+half,far+half,far-half],bottom,bottom+spec["thickness"])
        return mesh(f"Street facade | {key} | projecting fascia", vs,faces,[mat])
    raise ValueError(f"{body.name}: no supported exterior edge for street fascia")


def greenhouse_cap(body, key, roof, mesh, mats, bays, arched):
    """Low ridges and narrow frame strips over a contiguous supported roof pad."""
    # A projecting wing can occupy just one end of the bounding rectangle.
    # Inset each end separately so the rest of a long greenhouse stays covered.
    spans = [(lo, hi) for lo in (.025, .11, .21, .24, .35) for hi in (.975, .89, .79, .76, .65)]
    candidates = sorted(((a, c, b, d) for a, b in spans for c, d in spans),
                        key=lambda p: -(p[2]-p[0])*(p[3]-p[1]))
    for u0, v0, u1, v1 in candidates:
        if roof.pad(u0, v0, u1, v1):
            break
    else:
        raise ValueError(f"{body.name}: greenhouse roof lacks a continuous footprint")
    # Put a narrow frame strip between the larger infill panels.
    length = (u1-u0) * roof.length
    panels = max(3, round(length / 2.1))
    station = [0.]
    for i in range(1, panels):
        station.extend([(i-.025)/panels, (i+.025)/panels])
    station.append(1.)
    slices = bays * (8 if arched else 2)
    rise = min(1.65, (v1-v0) * roof.width / bays * .22)
    vs, faces, indices = [], [], []
    for t in station:
        u = u0 + t*(u1-u0)
        for j in range(slices+1):
            v = j/slices
            phase = (v*bays) % 1
            h = math.sin(math.pi*phase) if arched else 1-abs(2*phase-1)
            vs.append((*roof.xy(u,v0+v*(v1-v0)),roof.z+.065+rise*h))
        for v in (v1,v0):
            vs.append((*roof.xy(u,v),roof.z-.024))
    width = slices+3
    for i in range(len(station)-1):
        for j in range(width):
            a, b = i*width+j, i*width+(j+1)%width
            faces.append((a,a+width,b+width,b))
            indices.append(1 if i%2 or j>slices else 0)
    faces.extend([tuple(reversed(range(width))),tuple(range(len(vs)-width,len(vs)))])
    indices.extend([0,0])
    return mesh(f"Street facade | {key} | greenhouse roof",vs,faces,mats,indices)

