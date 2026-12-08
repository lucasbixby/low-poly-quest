"""Build a low-poly blue duffle bag (the "package" the chimp carries), texture
it from the product photo in ./refs, then save duffle_bag.blend and export
two .glb files for Godot.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_duffle_bag.py
Optional `-- --render` also renders preview shots into renders/.

Units are the chimp's (the chimp is ~1.16 m tall in Blender, 2.5x in Godot).
At SIZE 1.3 the bag is 0.39 long, 0.19 tall, 0.17 deep.

Outputs
  duffle_bag.glb       the bag held by its handles: the origin is the middle of
                       the padded grip, length along X, top up (+Z), the zip
                       pocket side facing -Y. Godot hangs it from the right hand.
  duffle_bag_worn.glb  the bag slung on the chimp's back plus the shoulder strap
                       over its right shoulder and under its left arm, modelled
                       around chimp.blend's rest pose (armature space). Godot
                       parents it to the chest bone with the inverse of that
                       bone's rest transform, so it sits where it was modelled.

Texture: refs/duffle_photo.png is perspective-corrected into a 1024 atlas
(textures/duffle_atlas.png): front panel, top, end cap and a strip of the
webbing for the handles and the shoulder strap. The back panel reuses the
front (mirrored), the left end reuses the right end.
"""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/duffle_bag"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
REFS = os.path.join(HERE, "refs")
TEX_DIR = os.path.join(HERE, "textures")
RENDER_DIR = os.path.join(HERE, "renders")
CHIMP_BLEND = os.path.join(HERE, "..", "monkey", "chimp.blend")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

# ---- size (chimp units) --------------------------------------------------------
SIZE = 1.3                        # overall size; 1.0 = 0.30 long
L, H, D = 0.30 * SIZE, 0.145 * SIZE, 0.13 * SIZE   # length (X), height (Z), depth (Y)
CORNER = 0.035 * SIZE             # rounded long edges
BULGE = 0.07                      # the middle is this much fatter than the ends
HANDLE_X = (-0.068 * SIZE, 0.046 * SIZE)   # where the handle webbing meets the top (from the photo)
HANDLE_H = 0.065 * SIZE           # handle arch height above the top
WEB_W, WEB_T = 0.026 * SIZE, 0.005 * SIZE  # webbing width / thickness

# ---- atlas (1024 px), regions x0, y0, x1, y1 measured from the top-left ---------
ATLAS = 1024
REG = {
    "front": (0, 0, 1024, 512),
    "top": (0, 512, 1024, 640),
    "end": (0, 640, 256, 896),
    "web": (256, 640, 320, 896),
    "bottom": (512, 640, 1024, 768),
}
# photo quads, (TL, TR, BR, BL) in photo pixels, from duffle_photo.png (814x630)
QUAD = {
    "front": ((85, 205), (700, 195), (695, 575), (55, 478)),
    "fabric": ((522, 208), (640, 206), (640, 298), (522, 300)),   # plain panel
    "end": ((700, 195), (765, 215), (780, 525), (695, 575)),
    "web": ((470, 250), (505, 248), (507, 468), (472, 470)),
}


def load_top_down(path):
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    return arr[::-1].copy()


def homography(src, dst):
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    h = np.linalg.solve(np.array(a, float), np.array(b, float))
    return np.append(h, 1).reshape(3, 3)


def warp(photo, quad, w, h):
    """Sample the photo quad into a w x h patch (bilinear)."""
    dst = [(0, 0), (w, 0), (w, h), (0, h)]
    hm = homography(dst, quad)          # patch -> photo
    yy, xx = np.mgrid[0:h, 0:w] + 0.5
    pts = np.stack([xx.ravel(), yy.ravel(), np.ones(xx.size)])
    px, py, pw = hm @ pts
    px, py = px / pw - 0.5, py / pw - 0.5
    ph, pwid = photo.shape[:2]
    x0 = np.clip(np.floor(px).astype(int), 0, pwid - 2)
    y0 = np.clip(np.floor(py).astype(int), 0, ph - 2)
    fx = np.clip(px - x0, 0, 1)[:, None]
    fy = np.clip(py - y0, 0, 1)[:, None]
    out = (photo[y0, x0] * (1 - fx) * (1 - fy) + photo[y0, x0 + 1] * fx * (1 - fy) +
           photo[y0 + 1, x0] * (1 - fx) * fy + photo[y0 + 1, x0 + 1] * fx * fy)
    return out.reshape(h, w, 4)


def build_atlas():
    photo = load_top_down(os.path.join(REFS, "duffle_photo.png"))
    atlas = np.zeros((ATLAS, ATLAS, 4), dtype=np.float32)
    atlas[..., :3] = (0.16, 0.29, 0.62)
    atlas[..., 3] = 1
    for key in ("front", "end", "web"):
        x0, y0, x1, y1 = REG[key]
        atlas[y0:y1, x0:x1] = warp(photo, QUAD[key], x1 - x0, y1 - y0)
    # top and bottom: the photo only shows the top edge-on, so tile a plain
    # patch of the panel fabric (the bottom a bit darker, it's in shadow)
    patch = warp(photo, QUAD["fabric"], 256, 128)
    for key, gain in (("top", 1.0), ("bottom", 0.8)):
        x0, y0, x1, y1 = REG[key]
        for x in range(x0, x1, 256):
            atlas[y0:y1, x:x + 256] = patch[: y1 - y0, : min(256, x1 - x)] * gain
    atlas[..., 3] = 1
    img = bpy.data.images.new("duffle_atlas", ATLAS, ATLAS)
    img.pixels[:] = atlas[::-1].ravel()
    img.filepath_raw = os.path.join(TEX_DIR, "duffle_atlas.png")
    img.file_format = 'PNG'
    img.save()
    return img


def reg_uv(key, u, v, inset=2):
    """u, v in 0..1 inside a region (v = 0 at the region's bottom edge)."""
    x0, y0, x1, y1 = REG[key]
    x0 += inset; y0 += inset; x1 -= inset; y1 -= inset
    u = min(max(u, 0.0), 1.0)
    v = min(max(v, 0.0), 1.0)
    return ((x0 + u * (x1 - x0)) / ATLAS, 1 - (y1 - v * (y1 - y0)) / ATLAS)


# ---- geometry ----------------------------------------------------------------------
def profile():
    """Rounded-rectangle cross-section in (y, z), z from 0 (bottom) to H, going
    front-bottom -> front-top -> back-top -> back-bottom. Each point carries the
    side it's on and how far along that side it is (0..1)."""
    pts = []
    hy, r = D / 2, CORNER
    corners = [((-hy + r, H - r), 180, 90), ((hy - r, H - r), 90, 0),
               ((hy - r, r), 0, -90), ((-hy + r, r), -90, -180)]
    for (cy, cz), a0, a1 in corners:
        for i in range(3):
            a = math.radians(a0 + (a1 - a0) * i / 2)
            pts.append((cy + r * math.cos(a), cz + r * math.sin(a)))
    return pts   # 12 points: indices 0-2 front-top corner, 3-5 back-top, ...


def side_uv(y, z, x, side):
    """UV for a vertex on a given side of the body."""
    u = (x + L / 2) / L
    if side == "front":
        return reg_uv("front", u, z / H)
    if side == "back":
        return reg_uv("front", 1 - u, z / H)
    if side == "top":
        return reg_uv("top", u, (y + D / 2) / D)
    return reg_uv("bottom", u, (y + D / 2) / D)


def body_mesh(bm):
    prof = profile()
    n = len(prof)
    xs = [-L / 2 + L * i / 6 for i in range(7)]
    rows = []
    for x in xs:
        k = 1 + BULGE * (1 - (2 * x / L) ** 2)
        row = []
        for (y, z) in prof:
            row.append(bm.verts.new((x, y * k, H / 2 + (z - H / 2) * k)))
        rows.append(row)
    uv = bm.loops.layers.uv.verify()
    # which side each profile segment (i -> i+1) belongs to
    def seg_side(i):
        y = (prof[i][0] + prof[(i + 1) % n][0]) / 2
        z = (prof[i][1] + prof[(i + 1) % n][1]) / 2
        dy, dz = y, z - H / 2
        if abs(dy) / (D / 2) > abs(dz) / (H / 2):
            return "back" if dy > 0 else "front"
        return "top" if dz > 0 else "bottom"
    for j in range(len(xs) - 1):
        for i in range(n):
            i2 = (i + 1) % n
            vs = [rows[j][i], rows[j + 1][i], rows[j + 1][i2], rows[j][i2]]
            f = bm.faces.new(vs)
            side = seg_side(i)
            for loop in f.loops:
                pi = i if loop.vert in (rows[j][i], rows[j + 1][i]) else i2
                vy, vz = prof[pi]
                loop[uv].uv = side_uv(vy, vz, xs[j] if loop.vert in rows[j] else xs[j + 1], side)
    # end caps (planar); +X end is the one in the photo, -X reuses it mirrored
    for row, sign in ((rows[0], -1), (rows[-1], 1)):
        vs = row[::-1] if sign > 0 else row
        f = bm.faces.new(vs)
        for loop, (y, z) in zip(f.loops, [prof[row.index(v)] for v in vs]):
            u = (y + D / 2) / D
            loop[uv].uv = reg_uv("end", u if sign > 0 else 1 - u, z / H)
    return rows


def ribbon(bm, path, normals, width, thick, uv_key="web"):
    """A flat strap along path; normals say which way is 'out' of the strap."""
    uv = bm.loops.layers.uv.verify()
    secs = []
    total = sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))
    s = 0.0
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        nrm = normals[i]
        side = t.cross(nrm).normalized() * (width / 2)
        out = nrm.normalized() * (thick / 2)
        if i:
            s += (p - path[i - 1]).length
        secs.append(([bm.verts.new(p + side + out), bm.verts.new(p - side + out),
                      bm.verts.new(p - side - out), bm.verts.new(p + side - out)], s / total))
    for (a, va), (b, vb) in zip(secs, secs[1:]):
        for k in range(4):
            k2 = (k + 1) % 4
            f = bm.faces.new([a[k], a[k2], b[k2], b[k]])
            for loop in f.loops:
                kk = (a + b).index(loop.vert) % 4
                vv = va if loop.vert in a else vb
                loop[uv].uv = reg_uv(uv_key, 0.0 if kk in (0, 3) else 1.0, vv)
    for cap in (secs[0][0], secs[-1][0][::-1]):
        f = bm.faces.new(cap)
        for loop in f.loops:
            loop[uv].uv = reg_uv(uv_key, 0.5, 0.5)


def handles(bm, height, pinch=0.45):
    """Two webbing arches (front and back) meeting in a padded grip."""
    xa, xb = HANDLE_X
    xm = (xa + xb) / 2
    top = H * (1 + BULGE * 0.6)
    for ys in (-1, 1):
        y0 = ys * (D / 2 - 0.022)
        path, nrms = [], []
        for i in range(13):
            t = i / 12
            lift = math.sin(math.pi * t) ** 0.55
            x = xa + (xb - xa) * t
            x = xm + (x - xm) * (1 - pinch * lift)     # pinch toward the grip
            lean = 0.8 if pinch > 0 else 0.0
            p = Vector((x, y0 * (1 - lean * lift), top - 0.004 + height * lift))
            path.append(p)
        for i, p in enumerate(path):
            tng = (path[min(i + 1, 12)] - path[max(i - 1, 0)]).normalized()
            nrms.append(Vector((0, 1, 0)).cross(tng).normalized())   # flat side faces out of the arch
        ribbon(bm, path, nrms, WEB_W, WEB_T)
    # padded grip wrapped round both handles at the top
    if pinch <= 0:
        return Vector((xm, 0, top - 0.004 + height))   # laid flat: no grip
    gl = 0.075 * SIZE * (1 - pinch)
    gz = top - 0.004 + height
    path = [Vector((xm + gl * (i / 4 - 0.5), 0, gz - 0.002)) for i in range(5)]
    ribbon(bm, path, [Vector((0, 0, 1))] * 5, 0.024 * SIZE, 0.013 * SIZE)
    return Vector((xm, 0, gz))


def end_tabs(bm):
    """Small webbing tabs + rings where the shoulder strap clips on."""
    for sx in (-1, 1):
        x = sx * (L / 2 + 0.004)
        path = [Vector((x, 0, H * 0.62)), Vector((x + sx * 0.006, 0, H * 0.78)),
                Vector((x + sx * 0.012, 0, H * 0.9))]
        ribbon(bm, path, [Vector((sx, 0, 0))] * 3, 0.02, 0.006)


def bag_object(name, mat, handle_h, tabs=True, pinch=0.45):
    bm = bmesh.new()
    body_mesh(bm)
    grip = handles(bm, handle_h, pinch)
    if tabs:
        end_tabs(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob, grip


# ---- shoulder strap around the chimp's chest --------------------------------------
SHOULDER = Vector((-0.115, 0.0, 1.075))   # over the right shoulder (chimp's right = -X)
ARMPIT = Vector((0.165, 0.0, 0.77))       # under the left arm, low on the ribs
STRAP_GAP = 0.012                         # strap floats this far off the fur
BACK_CENTRE = (0.02, 0.70)                # (x, z) of the bag's middle on the lower back
WORN_TILT_DEG = 20                        # the bag's right end sits this much higher
WORN_SQUASH = 0.75                        # a worn bag flattens against the back
WORN_SAG = 0.035                          # its middle droops this much below its ends
BACK_GAP = -0.008


def chimp_bvh():
    with bpy.data.libraries.load(CHIMP_BLEND, link=False) as (src, dst):
        dst.meshes = ["Chimp"] if "Chimp" in src.meshes else src.meshes[:1]
    me = dst.meshes[0]
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices],
                               [tuple(p.vertices) for p in me.polygons])
    bpy.data.meshes.remove(me)
    return bvh


def strap_loop(bvh, n=56):
    """Points of a sash in the plane through SHOULDER, ARMPIT and the front-back
    axis, found by casting rays out from the middle of the chest."""
    q = (SHOULDER + ARMPIT) / 2
    u = (ARMPIT - SHOULDER).normalized()
    v = Vector((0, 1, 0))
    pts, nrms = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        d = (u * math.cos(a) + v * math.sin(a)).normalized()
        hit = bvh.ray_cast(q, d, 1.0)
        dist = hit[3] if hit[0] is not None else 0.12
        pts.append(dist)
    # smooth the radii (the torso is low-poly) and never dip inside the fur
    rs = []
    for i in range(n):
        rs.append(max(pts[i], (pts[i - 1] + 2 * pts[i] + pts[(i + 1) % n]) / 4))
    path = []
    for i in range(n):
        a = 2 * math.pi * i / n
        d = (u * math.cos(a) + v * math.sin(a)).normalized()
        path.append(q + d * (rs[i] + STRAP_GAP))
    for i in range(n):
        tng = (path[(i + 1) % n] - path[i - 1]).normalized()
        out = (path[i] - q)
        nrms.append((out - tng * out.dot(tng)).normalized())
    return path, nrms, q, u, v, rs


def back_surface_y(bvh, x, z):
    hit = bvh.ray_cast(Vector((x, 0.0, z)), Vector((0, 1, 0)), 1.0)
    return hit[0].y if hit[0] is not None else 0.1


def worn_objects(mat):
    bvh = chimp_bvh()
    path, nrms, q, u, v, rs = strap_loop(bvh)
    n = len(path)

    # handles laid flat over the top (they'd flop down when worn)
    bag, grip = bag_object("Duffle_Worn", mat, 0.006, tabs=True, pinch=0.0)
    # the bag hangs low on the back: its length runs across the back, tilted
    # (right end up, toward the shoulder the strap goes over), zip pocket out
    tilt = math.radians(WORN_TILT_DEG)
    ax = Vector((-math.cos(tilt), 0, math.sin(tilt)))   # bag +X: up toward the right shoulder
    out = Vector((0, 1, 0))                   # bag -Y faces out (away from the back)
    zz = ax.cross(-out).normalized()
    half_d = D * (1 + BULGE) / 2 * WORN_SQUASH
    cx, cz = BACK_CENTRE
    centre = Vector((cx, back_surface_y(bvh, cx, cz) + half_d + BACK_GAP, cz))
    rot = Matrix((ax, -out, zz)).transposed().to_4x4()
    body_centre = Vector((0, 0, H / 2))
    squash = Matrix.Diagonal((1, WORN_SQUASH, 1, 1))
    bag.data.transform(squash @ Matrix.Translation(-body_centre))
    # sag: hanging from the strap at both ends, the middle drops
    for vtx in bag.data.vertices:
        t = max(0.0, 1 - (2 * vtx.co.x / L) ** 2)
        vtx.co.z -= WORN_SAG * t
    bag.matrix_world = Matrix.Translation(centre) @ rot

    # strap: hugs the chest from the back of the right shoulder, over it,
    # across the front and under the left arm, then runs down the back to
    # the rings on the bag's ends
    ring_r = bag.matrix_world @ Vector((L / 2 + 0.014, 0, H * 0.4))
    ring_l = bag.matrix_world @ Vector((-L / 2 - 0.014, 0, H * 0.4))
    idx = [k % n for k in range(int(n * 0.44), int(n * 1.06) + 1)]
    body = [path[k] for k in idx]
    body_n = [nrms[k] for k in idx]

    def drop(p0, p1, steps=7):
        pts = []
        for i in range(1, steps):
            t = i / steps
            p = p0.lerp(p1, t)
            p.y = max(p.y, back_surface_y(bvh, p.x, p.z) + STRAP_GAP)
            pts.append(p)
        return pts

    pts = [ring_r] + drop(ring_r, body[0]) + body + drop(body[-1], ring_l) + [ring_l]
    nm = []
    for i, p in enumerate(pts):
        tng = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        base = body_n[i - 7] if 7 <= i < 7 + len(body) else Vector((0, 1, 0))
        nm.append((base - tng * base.dot(tng)).normalized())
    bm = bmesh.new()
    ribbon(bm, pts, nm, 0.028, 0.006)
    me = bpy.data.meshes.new("Duffle_Strap")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    strap = bpy.data.objects.new("Duffle_Strap", me)
    bpy.context.scene.collection.objects.link(strap)
    return bag, strap


def make_material(img):
    mat = bpy.data.materials.new("DuffleMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    return mat


def export(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, name), export_format='GLB',
                              use_selection=True, export_apply=True)


def render_previews(carry, worn):
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = 600
    if not scene.world:
        scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.8, 0.8, 1)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.type = 'ORTHO'
    scene.collection.objects.link(cam)
    scene.camera = cam
    for o in worn:
        o.hide_render = True
    cam.data.ortho_scale = 0.5
    target = Vector((0, 0, -0.14))
    for name, off in {"photo_angle": (0.9, -2.2, 0.9), "back": (-1.2, 2.2, 0.6)}.items():
        cam.location = target + Vector(off)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(RENDER_DIR, "duffle_%s.png" % name)
        bpy.ops.render.render(write_still=True)
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img = build_atlas()
    mat = make_material(img)
    carry, grip = bag_object("Duffle_Bag", mat, HANDLE_H)
    # origin = the middle of the grip, where the hand holds it
    carry.data.transform(Matrix.Translation(-grip))
    worn = worn_objects(mat)
    tris = sum(len(p.vertices) - 2 for o in (carry,) + worn for p in o.data.polygons)
    print("DUFFLE tris (carry + worn):", tris)
    img.pack()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "duffle_bag.blend"),
                                relative_remap=True)
    export([carry], "duffle_bag.glb")
    export(list(worn), "duffle_bag_worn.glb")
    if RENDER:
        render_previews(carry, worn)


main()
