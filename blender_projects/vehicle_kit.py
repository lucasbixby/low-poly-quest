"""Shared helpers for the low-poly ride-on vehicles (bicycle/, chopper/).

The vehicle scripts add this folder to sys.path and `import vehicle_kit as vk`.
Conventions are the Vespa's (vespa/make_vespa.py): Blender Z up, the vehicle
faces -Y, the origin is on the floor right under the rider's seat, chimp units
(the chimp is 1.26 m tall), so the .glb gets the chimp's 2.5x scale in Godot.

Texturing: one small painted atlas per vehicle. A PALETTE of flat colours
(each one a whole cell, every face using it samples the cell's centre) plus
optional PAINTED cells drawn with numpy, which faces get planar-projected onto
(see make_part's rules).
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
UP = lambda n: n.z > 0.6
DOWN = lambda n: n.z < -0.6
LEFT = lambda n: n.x > 0.5          # rider's left (+X)
RIGHT = lambda n: n.x < -0.5
SIDE = lambda n: abs(n.x) > 0.5
FRONT = lambda n: n.y < -0.5
BACK = lambda n: n.y > 0.5
ANY = lambda n: True

CELL, GRID = 128, 6                 # 768 px atlas, 36 cells


class Atlas:
    """colours: {name: (r, g, b)} flat cells; painted: {name: fn(size) -> HxWx3}."""

    def __init__(self, name, colours, painted=None):
        self.name = name
        self.colours = dict(colours)
        self.painted = dict(painted or {})
        keys = list(self.colours) + list(self.painted)
        assert len(keys) <= GRID * GRID, "atlas full"
        self.cell = {k: (i // GRID, i % GRID) for i, k in enumerate(keys)}
        self.image = None

    def build(self, tex_dir):
        size = CELL * GRID
        atlas = np.ones((size, size, 4), dtype=np.float32)
        for key, (r, c) in self.cell.items():
            if key in self.colours:
                px = np.empty((CELL, CELL, 3), dtype=np.float32)
                px[:] = self.colours[key]
            else:
                px = self.painted[key](CELL)
            atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL, :3] = px
        img = bpy.data.images.new(self.name, size, size, alpha=False)
        img.pixels.foreach_set(atlas[::-1].ravel())
        img.filepath_raw = os.path.join(tex_dir, self.name + ".png")
        img.file_format = 'PNG'
        img.save()
        self.image = img
        return img

    def uv(self, key, u=0.5, v=0.5, inset=3):
        """u, v in 0..1 (v = 1 at the top of the cell) -> atlas uv."""
        r, c = self.cell[key]
        span = CELL - 2 * inset
        x = c * CELL + inset + u * span
        y = r * CELL + inset + (1 - v) * span
        n = CELL * GRID
        return (x / n, 1 - y / n)


# ---- mesh helpers --------------------------------------------------------------
def ring(center, ax_u, ax_v, ru, rv, n=10, p=2.0, start=0.0):
    """Superellipse ring around center in the plane of ax_u / ax_v."""
    pts = []
    for i in range(n):
        a = start + 2 * math.pi * i / n
        cu, sv = math.cos(a), math.sin(a)
        u = math.copysign(abs(cu) ** (2 / p), cu) * ru
        v = math.copysign(abs(sv) ** (2 / p), sv) * rv
        pts.append(center + ax_u * u + ax_v * v)
    return pts


def loft(rings, cap_start=True, cap_end=True):
    verts, faces = [], []
    n = len(rings[0])
    for r in rings:
        verts += [Vector(p) for p in r]
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        for i in range(n):
            j = (i + 1) % n
            faces.append((a + i, a + j, b + j, b + i))
    if cap_start:
        faces.append(tuple(reversed(range(n))))
    if cap_end:
        last = (len(rings) - 1) * n
        faces.append(tuple(range(last, last + n)))
    return verts, faces


def box(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = [Vector(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return v, f


def frame_of(d):
    d = d.normalized()
    u = d.orthogonal().normalized()
    return u, d.cross(u)


def tube(p0, p1, r, n=6, r1=None):
    p0, p1 = Vector(p0), Vector(p1)
    u, v = frame_of(p1 - p0)
    r1 = r if r1 is None else r1
    return loft([ring(p0, u, v, r, r, n), ring(p1, u, v, r1, r1, n)])


def path_tube(points, r, n=6):
    """A bent tube through points (rings mitred at the joints)."""
    pts = [Vector(p) for p in points]
    rings = []
    u_prev = None
    for i, p in enumerate(pts):
        if i == 0:
            d = pts[1] - p
        elif i == len(pts) - 1:
            d = p - pts[i - 1]
        else:
            d = (pts[i + 1] - p).normalized() + (p - pts[i - 1]).normalized()
        d = d.normalized()
        if u_prev is None:
            u = d.orthogonal().normalized()
        else:       # parallel transport keeps the rings from twisting
            u = (u_prev - d * u_prev.dot(d)).normalized()
        u_prev = u
        rings.append(ring(p, u, d.cross(u), r, r, n))
    return loft(rings)


def disc(center, axis, r, depth, n=12):
    axis = Vector(axis).normalized()
    u, v = frame_of(axis)
    c = Vector(center)
    return loft([ring(c - axis * depth / 2, u, v, r, r, n), ring(c + axis * depth / 2, u, v, r, r, n)])


def lathe(center, axis, profile, n=12, caps=True):
    """Revolve [(along_axis, radius), ...] around axis. Returns verts, faces
    and, per face, the index of the profile segment it came from (-1 = caps)."""
    axis = Vector(axis).normalized()
    u, v = frame_of(axis)
    c = Vector(center)
    verts, faces, seg = [], [], []
    m = len(profile)
    for i in range(n):
        a = 2 * math.pi * i / n
        radial = u * math.cos(a) + v * math.sin(a)
        for h, r in profile:
            verts.append(c + axis * h + radial * r)
    for i in range(n):
        j = (i + 1) % n
        for k in range(m - 1):
            faces.append((i * m + k, i * m + k + 1, j * m + k + 1, j * m + k))
            seg.append(k)
    if caps and profile[0][1] > 1e-6:
        faces.append(tuple(i * m for i in range(n)))
        seg.append(-1)
    if caps and profile[-1][1] > 1e-6:
        faces.append(tuple(reversed([i * m + m - 1 for i in range(n)])))
        seg.append(-1)
    return verts, faces, seg


def mirror_x(verts, faces):
    return [Vector((-p.x, p.y, p.z)) for p in verts], [tuple(reversed(f)) for f in faces]


def make_part(atlas, name, verts, faces, rules, recalc=True):
    """rules: [(test(normal) -> bool, key, u_axis, v_axis)] or a list of keys,
    one per face. The first matching rule textures the face. Flat colours use
    their cell's centre; painted cells are planar-projected over the bounds of
    the faces that use them."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    if recalc:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)   # outward, for Godot's culling
        bm.to_mesh(me)
        bm.free()
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    groups = {}
    if rules and isinstance(rules[0], str):          # one key per face
        for poly in me.polygons:
            groups.setdefault(rules[poly.index], []).append(poly)
        rules = [(None, k, X, Z) for k in groups]
        groups = {i: groups[r[1]] for i, r in enumerate(rules)}
    else:
        for poly in me.polygons:
            for i, (test, key, ax_u, ax_v) in enumerate(rules):
                if test(poly.normal):
                    groups.setdefault(i, []).append(poly)
                    break
    for i, polys in groups.items():
        _, key, ax_u, ax_v = rules[i]
        if key in atlas.colours:
            for poly in polys:
                for li in poly.loop_indices:
                    uv.data[li].uv = atlas.uv(key)
            continue
        cos = [me.vertices[me.loops[li].vertex_index].co for p in polys for li in p.loop_indices]
        us = [c.dot(ax_u) for c in cos]
        vs = [c.dot(ax_v) for c in cos]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        for poly in polys:
            for li in poly.loop_indices:
                c = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = atlas.uv(key, (c.dot(ax_u) - u0) / max(u1 - u0, 1e-6),
                                          (c.dot(ax_v) - v0) / max(v1 - v0, 1e-6))
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def wheel(atlas, name, center, profile, keys, spokes=0, spoke_r=0.004, hub_r=0.025,
          hub_w=0.05, rim_r=None, spoke_key="chrome", n=16):
    """A wheel spinning about X: profile [(x, radius)] revolved, keys = colour
    per profile segment (inside of the rim last). Thin spokes from the hub to
    rim_r if spokes > 0. Origin is put on the axle by the caller."""
    c = Vector(center)
    closed = (profile[0] == profile[-1])     # a ring tyre: no end caps
    v, f, seg = lathe(c, X, profile, n, caps=not closed)
    face_keys = [keys[s] if s >= 0 else keys[-1] for s in seg]
    parts = [make_part(atlas, name, v, f, face_keys, recalc=False)]
    if spokes:
        hv, hf = disc(c, X, hub_r, hub_w, 8)
        parts.append(make_part(atlas, "hub", hv, hf, [(ANY, spoke_key, X, Z)]))
        for i in range(spokes):
            a = 2 * math.pi * (i + 0.5 * (i % 2)) / spokes
            side = hub_w / 2 * (1 if i % 2 else -1)
            # spokes lace tangentially a little, like a real wheel
            a2 = a + (0.35 if i % 2 else -0.35)
            p0 = c + Vector((side, math.cos(a2) * hub_r, math.sin(a2) * hub_r))
            p1 = c + Vector((0, math.cos(a) * rim_r, math.sin(a) * rim_r))
            sv, sf = tube(p0, p1, spoke_r, 3)
            parts.append(make_part(atlas, "spoke", sv, sf, [(ANY, spoke_key, X, Z)]))
    return join(parts, name)


# ---- assembly ------------------------------------------------------------------
def join(parts, name):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = obj.data.name = name
    return obj


def set_origin(obj, mw):
    """Give obj the world matrix mw without moving its geometry."""
    obj.data.transform(mw.inverted() @ obj.matrix_world)
    obj.matrix_world = mw


def parent_keep(child, parent):
    mw = child.matrix_world.copy()
    child.parent = parent
    child.matrix_world = mw


def make_materials(img, prefix):
    """Paint (most of it) and Metal (chrome) materials sharing the atlas."""
    mats = {}
    for kind, metal, rough in (("Paint", 0.0, 0.6), ("Metal", 0.9, 0.3)):
        mat = bpy.data.materials.new(prefix + kind)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.location = (-400, 200)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        mats[kind] = mat
    return mats


def assign_materials(obj, mats, atlas, metal_keys):
    """Faces whose uv sits in a metal_keys cell get the Metal material."""
    obj.data.materials.clear()
    obj.data.materials.append(mats["Paint"])
    obj.data.materials.append(mats["Metal"])
    uv = obj.data.uv_layers[0].data
    n = CELL * GRID
    metal_cells = {atlas.cell[k] for k in metal_keys if k in atlas.cell}
    for p in obj.data.polygons:
        u, v = uv[p.loop_indices[0]].uv
        cell = (int((1 - v) * n) // CELL, int(u * n) // CELL)
        p.material_index = 1 if cell in metal_cells else 0
        p.use_smooth = False


def tri_count(objs):
    return sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)


def render_previews(render_dir, prefix, target, shots, ortho=1.5, res=700):
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = res
    if not scene.world:
        scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.76, 0.70, 1)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = ortho
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector(target)
    for name, off in shots.items():
        cam.location = target + Vector(off)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(render_dir, "%s_%s.png" % (prefix, name))
        bpy.ops.render.render(write_still=True)
    for o in (sun, cam):
        bpy.data.objects.remove(o)


PREVIEW_SHOTS = {"front_quarter": (-2.4, -3.0, 1.0), "rear_quarter": (2.4, 3.0, 1.0),
                 "side": (-4, 0, 0.1), "front": (0, -4, 0.2), "top": (0, 0.01, 4)}


def export(here, name, objs):
    for i in bpy.data.images:
        i.pack()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(here, name + ".blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(here, name + ".glb"),
                              export_format='GLB', use_selection=False,
                              export_apply=True)
