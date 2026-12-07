"""Build a low-poly orange Vespa-style scooter sized for the chimp rider, texture
it with patches cut from the two reference shots in ./refs, then save
vespa.blend and export vespa.glb.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_vespa.py
Optional `-- --render` also renders preview shots into renders/.

Conventions (Blender, Z up), the same as the chimp: the scooter faces -Y, the
origin is on the floor right under the rider's seat, and it uses the chimp's
units (the chimp is 1.26 m tall here), so give vespa.glb the same scale in
Godot as chimp.glb (2.5x) and put the chimp at the scooter's origin to ride.
The rider's left is +X; the engine and exhaust are on the right (-X).

Objects (separate so they can be animated in Godot):
  Vespa_Body          the frame, cowls, seat, floorboard, legshield, engine
    Vespa_WheelRear   origin on the rear axle, spin about local X
    Vespa_Steering    handlebars, headlight, mirrors, fork and front mudguard;
                      origin on the steering axis, steer about local Z
                      (Godot: local Y), which leans back STEER_TILT degrees
      Vespa_WheelFront  origin on the front axle, spin about local X

Texture: refs/vespa_front_quarter.png and refs/vespa_rear_quarter.png are cut
into a 4x4 atlas (textures/vespa_atlas.png). The watermark in the top-left
corners, the licence plate and the badge/script lettering are left out.
"""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/vespa"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
REFS = os.path.join(HERE, "refs")
TEX_DIR = os.path.join(HERE, "textures")
RENDER_DIR = os.path.join(HERE, "renders")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

# ---- key dimensions (metres, chimp units). animate_chimp.py's ride clip uses
# SEAT_TOP, FLOOR_TOP and GRIP, keep them in step if these change.
WHEEL_R = 0.17
FRONT_AXLE = Vector((0, -0.60, WHEEL_R))
REAR_AXLE = Vector((0, 0.26, WHEEL_R))
SEAT_TOP = 0.485          # rider sits around y = 0.04
FLOOR_TOP = 0.19          # floorboard, y -0.45 .. -0.06
GRIP = Vector((0.215, -0.48, 0.78))       # centre of the left grip (mirror for right)
STEER_TILT = 8.0          # degrees the steering axis leans back from vertical

# ---- atlas: 4x4 cells of 256 px, cut from the references ----------------------
CELL, GRID = 256, 4
A, B = "vespa_front_quarter.png", "vespa_rear_quarter.png"
# cell: (image, x0, y0, x1, y1) in pixels measured from the top-left
CROPS = {
    "body":      (A, 565, 418, 625, 462),   # plain orange rear cowl
    "cowl_side": (A, 545, 388, 655, 498),
    "rear":      (B, 64, 404, 298, 536),    # tail light + indicator, no plate/script
    "seat_top":  (B, 205, 275, 375, 318),
    "shield_f":  (A, 186, 296, 374, 520),   # legshield front, below the badge
    "shield_b":  (B, 508, 282, 702, 636),   # legshield back with the vents
    "headlight": (A, 241, 146, 305, 200),
    "fender":    (A, 136, 486, 300, 560),
    "exhaust":   (B, 290, 655, 412, 742),
    "engine":    (A, 598, 582, 648, 636),
    "floor":     (A, 392, 562, 538, 638),
}
GAIN = {"seat_top": 0.7}        # darken the glossy highlight on the seat
ORDER = list(CROPS) + ["hub", "palette"]
CELL_OF = {k: (i // GRID, i % GRID) for i, k in enumerate(ORDER)}
# palette cell, split in quarters (row, col inside the cell): flat colours
PALETTE = {"rubber": (0, 0, (0.025, 0.025, 0.028)), "dark": (0, 1, (0.12, 0.12, 0.13)),
           "chrome": (1, 0, (0.62, 0.63, 0.65)), "orange": (1, 1, None)}


def load_top_down(name):
    img = bpy.data.images.load(os.path.join(REFS, name), check_existing=True)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    return arr[::-1]          # rows top-down, like the pixel coordinates above


def resample(arr, size):
    h, w = arr.shape[:2]
    ys = (np.arange(size) + 0.5) * h / size - 0.5
    xs = (np.arange(size) + 0.5) * w / size - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, h - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, w - 1)
    y1, x1 = np.clip(y0 + 1, 0, h - 1), np.clip(x0 + 1, 0, w - 1)
    fy = np.clip(ys - y0, 0, 1)[:, None, None]
    fx = np.clip(xs - x0, 0, 1)[None, :, None]
    top = arr[y0][:, x0] * (1 - fx) + arr[y0][:, x1] * fx
    bot = arr[y1][:, x0] * (1 - fx) + arr[y1][:, x1] * fx
    return top * (1 - fy) + bot * fy


def build_atlas():
    refs = {n: load_top_down(n) for n in (A, B)}
    size = CELL * GRID
    atlas = np.ones((size, size, 4), dtype=np.float32)
    for key, (img, x0, y0, x1, y1) in CROPS.items():
        r, c = CELL_OF[key]
        atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = \
            resample(refs[img][y0:y1, x0:x1], CELL)
        if key in GAIN:
            atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL, :3] *= GAIN[key]
    # hub: the wheel seen side-on (the photos only show it at an angle), drawn
    # in the photos' colours: chrome cap, dark five-spoke centre, silver rim
    r, c = CELL_OF["hub"]
    yy, xx = np.mgrid[0:CELL, 0:CELL]
    dx, dy = (xx + 0.5) / CELL * 2 - 1, (yy + 0.5) / CELL * 2 - 1
    rad, ang = np.hypot(dx, dy), np.arctan2(dy, dx)
    hub = np.zeros((CELL, CELL, 4), dtype=np.float32)
    hub[..., :3] = (0.025, 0.025, 0.028)
    hub[rad < 0.95, :3] = (0.62, 0.63, 0.65)
    hub[rad < 0.80, :3] = (0.10, 0.10, 0.11)
    spoke = (np.cos(5 * ang) > 0.55) & (rad < 0.80)
    hub[spoke, :3] = (0.30, 0.30, 0.32)
    hub[rad < 0.22, :3] = (0.75, 0.76, 0.78)
    hub[..., 3] = 1.0
    atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = hub
    # palette: the orange is the average of the plain cowl patch
    body = atlas[CELL_OF["body"][0] * CELL:(CELL_OF["body"][0] + 1) * CELL,
                 CELL_OF["body"][1] * CELL:(CELL_OF["body"][1] + 1) * CELL, :3]
    r, c = CELL_OF["palette"]
    half = CELL // 2
    for name, (qr, qc, col) in PALETTE.items():
        col = body.reshape(-1, 3).mean(axis=0) if col is None else col
        ys, xs = r * CELL + qr * half, c * CELL + qc * half
        atlas[ys:ys + half, xs:xs + half, :3] = col
        atlas[ys:ys + half, xs:xs + half, 3] = 1.0
    atlas[:, :, 3] = 1.0
    img = bpy.data.images.new("vespa_atlas", size, size, alpha=False)
    img.pixels.foreach_set(atlas[::-1].ravel())
    img.filepath_raw = os.path.join(TEX_DIR, "vespa_atlas.png")
    img.file_format = 'PNG'
    img.save()
    return img


def cell_uv(key, u, v, inset=3):
    """u, v in 0..1 (v = 1 at the top of the crop) -> atlas uv."""
    r, c = CELL_OF[key]
    span = CELL - 2 * inset
    x = c * CELL + inset + u * span
    y = r * CELL + inset + (1 - v) * span
    n = CELL * GRID
    return (x / n, 1 - y / n)


def palette_uv(name):
    r, c = CELL_OF["palette"]
    qr, qc, _ = PALETTE[name]
    half = CELL // 2
    x = c * CELL + qc * half + half / 2
    y = r * CELL + qr * half + half / 2
    n = CELL * GRID
    return (x / n, 1 - y / n)


# ---- mesh helpers --------------------------------------------------------------
def ring(center, ax_u, ax_v, ru, rv, n=10, p=2.4, start=0.0):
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


def tube(p0, p1, r, n=6):
    d = (p1 - p0).normalized()
    u = d.orthogonal().normalized()
    v = d.cross(u)
    return loft([ring(p0, u, v, r, r, n, 2.0), ring(p1, u, v, r, r, n, 2.0)])


def make_part(name, verts, faces, rules):
    """rules: [(test(normal) -> bool, key, u_axis, v_axis)]; key is an atlas cell
    or a palette colour. The first matching rule textures the face. Cells are
    planar-projected over the bounds of the faces that use them."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)   # outward, for Godot's culling
    bm.to_mesh(me)
    bm.free()
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    groups = {}
    for poly in me.polygons:
        for i, (test, key, ax_u, ax_v) in enumerate(rules):
            if test(poly.normal):
                groups.setdefault(i, []).append(poly)
                break
    for i, polys in groups.items():
        _, key, ax_u, ax_v = rules[i]
        if key in PALETTE:
            for poly in polys:
                for li in poly.loop_indices:
                    uv.data[li].uv = palette_uv(key)
            continue
        cos = [me.vertices[me.loops[li].vertex_index].co for p in polys for li in p.loop_indices]
        us = [c.dot(ax_u) for c in cos]
        vs = [c.dot(ax_v) for c in cos]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        for poly in polys:
            for li in poly.loop_indices:
                c = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = cell_uv(key, (c.dot(ax_u) - u0) / max(u1 - u0, 1e-6),
                                         (c.dot(ax_v) - v0) / max(v1 - v0, 1e-6))
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
UP = lambda n: n.z > 0.6
DOWN = lambda n: n.z < -0.6
LEFT = lambda n: n.x > 0.5          # rider's left (+X)
RIGHT = lambda n: n.x < -0.5
FRONT = lambda n: n.y < -0.5
BACK = lambda n: n.y > 0.5
ANY = lambda n: True


# ---- parts ---------------------------------------------------------------------
def rear_cowl():
    # (y, z centre, half width, half height): the rounded body under the seat
    secs = [(-0.10, 0.29, 0.10, 0.10), (-0.02, 0.30, 0.17, 0.12), (0.10, 0.30, 0.21, 0.12),
            (0.24, 0.31, 0.21, 0.11), (0.36, 0.33, 0.17, 0.09), (0.45, 0.35, 0.10, 0.05)]
    rings = [ring(Vector((0, y, zc)), X, Z, hw, hh, 12, 2.6) for y, zc, hw, hh in secs]
    v, f = loft(rings)
    return make_part("cowl", v, f, [
        (lambda n: n.y > 0.45, "rear", -X, Z),
        (UP, "body", X, -Y),
        (DOWN, "dark", X, Y),
        (LEFT, "cowl_side", -Y, Z),
        (RIGHT, "cowl_side", Y, Z),
        (ANY, "orange", X, Z)])


def seat():
    secs = [(-0.13, 0.445, 0.10, 0.035), (-0.08, 0.455, 0.15, 0.03), (0.10, 0.455, 0.16, 0.03),
            (0.30, 0.455, 0.15, 0.03), (0.39, 0.45, 0.10, 0.03)]
    rings = [ring(Vector((0, y, zc)), X, Z, hw, hh, 10, 3.0) for y, zc, hw, hh in secs]
    v, f = loft(rings)
    return make_part("seat", v, f, [
        (UP, "seat_top", Y, -X),
        (ANY, "rubber", X, Y)])


def floorboard():
    def trap(y):
        return [Vector((-0.14, y, FLOOR_TOP)), Vector((0.14, y, FLOOR_TOP)),
                Vector((0.10, y, 0.10)), Vector((-0.10, y, 0.10))]
    v, f = loft([trap(-0.45), trap(-0.06)])
    return make_part("floor", v, f, [
        (UP, "rubber", X, -Y),
        (lambda n: abs(n.x) > 0.5, "floor", Y, Z),
        (ANY, "orange", X, Z)])


def legshield():
    # (z, y centre, half width, half depth): the front shield, leaning back as it rises
    secs = [(0.10, -0.455, 0.15, 0.035), (0.30, -0.475, 0.17, 0.04), (0.50, -0.50, 0.15, 0.04),
            (0.64, -0.525, 0.10, 0.04), (0.71, -0.54, 0.05, 0.035)]
    rings = [ring(Vector((0, yc, z)), X, Y, hw, hd, 12, 3.0) for z, yc, hw, hd in secs]
    v, f = loft(rings)
    return make_part("legshield", v, f, [
        (lambda n: n.y < -0.3, "shield_f", X, Z),
        (lambda n: n.y > 0.3, "shield_b", -X, Z),
        (ANY, "orange", X, Z)])


def engine():
    v, f = box((-0.19, -0.02, 0.08), (-0.06, 0.20, 0.22))
    return make_part("engine", v, f, [(RIGHT, "engine", Y, Z), (ANY, "dark", X, Y)])


def exhaust():
    v, f = loft([ring(Vector((-0.11, y, 0.14)), X, Z, r, r, 8, 2.0)
                 for y, r in ((0.16, 0.03), (0.20, 0.045), (0.40, 0.045), (0.43, 0.03))])
    return make_part("exhaust", v, f, [
        (lambda n: abs(n.y) > 0.8, "chrome", X, Z),
        (ANY, "exhaust", Y, Z)])


def headset():
    # (y, z centre, half width, half height): the handlebar cover with the headlight
    secs = [(-0.625, 0.76, 0.065, 0.05), (-0.60, 0.765, 0.085, 0.065),
            (-0.52, 0.78, 0.11, 0.06), (-0.45, 0.785, 0.08, 0.04)]
    rings = [ring(Vector((0, y, zc)), X, Z, hw, hh, 10, 4.0) for y, zc, hw, hh in secs]
    v, f = loft(rings)
    head = make_part("headset", v, f, [
        (lambda n: n.y < -0.85, "headlight", X, Z),
        (UP, "body", X, -Y),
        (ANY, "orange", X, Z)])
    return head


def handlebar_parts():
    parts = []
    for s in (1, -1):
        g = Vector((s * GRIP.x, GRIP.y, GRIP.z))
        v, f = tube(Vector((s * 0.09, g.y, g.z)), Vector((s * 0.17, g.y, g.z)), 0.024, 6)
        parts.append(make_part("bar", v, f, [(ANY, "orange", X, Z)]))
        v, f = tube(Vector((s * 0.17, g.y, g.z)), Vector((s * 0.26, g.y, g.z)), 0.02, 6)
        parts.append(make_part("grip", v, f, [(ANY, "rubber", X, Z)]))
        # mirror stalk and head
        base, top = Vector((s * 0.12, -0.50, 0.80)), Vector((s * 0.20, -0.47, 0.94))
        v, f = tube(base, top, 0.008, 5)
        parts.append(make_part("stalk", v, f, [(ANY, "chrome", X, Z)]))
        v, f = box((s * 0.20 - 0.045, -0.48, 0.92), (s * 0.20 + 0.045, -0.46, 1.00))
        parts.append(make_part("mirror", v, f, [(BACK, "chrome", -X, Z), (ANY, "rubber", X, Z)]))
    return parts


def fork_and_fender():
    parts = []
    ax = FRONT_AXLE
    # mono arm on the rider's left, up from the axle into the mudguard
    v, f = box((0.055, ax.y - 0.02, ax.z), (0.085, ax.y + 0.02, 0.40))
    parts.append(make_part("fork", v, f, [(ANY, "dark", X, Z)]))
    # mudguard: an arched shell over the wheel, from behind the top round to the front
    rings = []
    for deg in (-35, -10, 15, 40, 65, 85):
        a = math.radians(deg)
        c = ax + Vector((0, -math.sin(a), math.cos(a))) * (WHEEL_R + 0.04)
        out = Vector((0, -math.sin(a), math.cos(a)))
        rings.append(ring(c, X, out, 0.08, 0.025, 8, 3.0))
    v, f = loft(rings)
    parts.append(make_part("fender", v, f, [
        (lambda n: n.y < -0.2 or n.z > 0.2, "fender", X, Z),
        (ANY, "dark", X, Z)]))
    # steering column: from the mudguard up into the legshield
    axis = steer_axis()
    v, f = tube(ax + axis * 0.27, ax + axis * 0.48, 0.035, 8)
    parts.append(make_part("column", v, f, [(ANY, "dark", X, Z)]))
    return parts


def wheel(name, center, n=16):
    # tyre profile (x, radius), revolved about X
    prof = [(-0.032, 0.10), (-0.045, 0.125), (-0.045, 0.155), (-0.03, WHEEL_R),
            (0.03, WHEEL_R), (0.045, 0.155), (0.045, 0.125), (0.032, 0.10)]
    verts, faces = [], []
    m = len(prof)
    for i in range(n):
        a = 2 * math.pi * i / n
        for x, r in prof:
            verts.append(center + Vector((x, 0, 0)) + Vector((0, math.cos(a), math.sin(a))) * r)
    for i in range(n):
        j = (i + 1) % n
        for k in range(m - 1):
            faces.append((i * m + k, i * m + k + 1, j * m + k + 1, j * m + k))
    # hub caps (n-gons) on both sides
    faces.append(tuple(i * m for i in range(n)))
    faces.append(tuple(reversed([i * m + m - 1 for i in range(n)])))
    me_obj = make_part(name, verts, faces, [(ANY, "rubber", X, Z)])
    uv = me_obj.data.uv_layers[0]
    for poly in me_obj.data.polygons:
        if len(poly.vertices) == n:          # hub cap: the rim photo, centred on the axle
            for li in poly.loop_indices:
                c = me_obj.data.vertices[me_obj.data.loops[li].vertex_index].co - center
                uv.data[li].uv = cell_uv("hub", 0.5 - 0.5 * c.y / 0.10 * math.copysign(1, poly.normal.x),
                                         0.5 + 0.5 * c.z / 0.10)
    return me_obj


def steer_axis():
    a = math.radians(STEER_TILT)
    return Vector((0, math.sin(a), math.cos(a)))


# ---- assembly ------------------------------------------------------------------
def join(parts, name):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = obj.data.name = name
    return obj


def set_origin(obj, mw):
    """Give obj the world matrix mw without moving its geometry."""
    obj.data.transform(mw.inverted() @ obj.matrix_world)
    obj.matrix_world = mw


def make_material(img):
    mat = bpy.data.materials.new("VespaMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.7
    return mat


def render_previews():
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = 700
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
    cam.data.ortho_scale = 1.5
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0, -0.12, 0.45))
    shots = {"front_quarter": (-2.4, -3.0, 1.0), "rear_quarter": (2.4, 3.0, 1.0),
             "side": (-4, 0, 0.1), "front": (0, -4, 0.2), "top": (0, 0.01, 4)}
    for name, off in shots.items():
        cam.location = target + Vector(off)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(RENDER_DIR, "vespa_%s.png" % name)
        bpy.ops.render.render(write_still=True)
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img = build_atlas()
    mat = make_material(img)

    body = join([rear_cowl(), seat(), floorboard(), legshield(), engine(), exhaust()],
                "Vespa_Body")
    steer = join([headset()] + handlebar_parts() + fork_and_fender(), "Vespa_Steering")
    wf = wheel("Vespa_WheelFront", FRONT_AXLE)
    wr = wheel("Vespa_WheelRear", REAR_AXLE)
    for o in (body, steer, wf, wr):
        o.data.materials.append(mat)
        for p in o.data.polygons:
            p.use_smooth = False

    tilt = Matrix.Rotation(math.radians(-STEER_TILT), 4, 'X')    # local Z = steer axis
    pivot = FRONT_AXLE + steer_axis() * ((GRIP.z - FRONT_AXLE.z) / steer_axis().z)
    set_origin(steer, Matrix.Translation(pivot) @ tilt)
    set_origin(wf, Matrix.Translation(FRONT_AXLE) @ tilt)
    set_origin(wr, Matrix.Translation(REAR_AXLE))
    for child, parent in ((wr, body), (steer, body), (wf, steer)):
        mw = child.matrix_world.copy()
        child.parent = parent
        child.matrix_world = mw

    tris = sum(len(p.vertices) - 2 for o in (body, steer, wf, wr) for p in o.data.polygons)
    print("VESPA tris:", tris)
    img.pack()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "vespa.blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "vespa.glb"),
                              export_format='GLB', use_selection=False,
                              export_apply=True)
    if RENDER:
        render_previews()


main()
