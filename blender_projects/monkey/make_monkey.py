"""Build a low-poly, rig-friendly chimp in T-pose from the front/back reference
screenshots in ./refs, texture it by projecting those same images, then save
chimp.blend and export chimp.glb. A low-poly tail (vertex group "Tail")
comes out of the lower back.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_monkey.py
or inside Blender: Scripting tab > open this file > Run Script.

Conventions (Blender, Z up): character faces -Y (Blender's Front view), origin
at the floor between the feet, height ~1.3 m, all transforms applied.
The silhouette (front view) is traced from refs/chimp_front.png at 673 px/m.
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/monkey"
REFS = os.path.join(HERE, "refs")
TEX_DIR = os.path.join(HERE, "textures")
RENDER_DIR = os.path.join(HERE, "renders")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

# ---- reference calibration (pixels, y measured from the top) ---------------
F_CX, F_FEET, F_SCALE = 615.0, 1062.0, 673.0      # front image: world is built from this
B_CX, B_FEET = 648.0, 1083.0                       # back image (mirrored, a bit bigger)
B_SX, B_SZ = 707.0, 719.0                          # back px per metre (horizontal / vertical)
B_HEAD_SHIFT = -50.0                               # head sits left of body centre in back shot
# arms in the back shot are foreshortened differently per side: (shoulder px, fingertip px)
B_ARM_POS_X = (507.0, 18.0)     # chimp's left arm (+X) shows on the image's left
B_ARM_NEG_X = (789.0, 1196.0)
ARM_ROOT_X, ARM_TIP_X = 0.20, 0.885


def px(x, y):
    """Front-image pixel -> world (x, z) in metres."""
    return ((x - F_CX) / F_SCALE, (F_FEET - y) / F_SCALE)


# ---- skeleton for the Skin modifier -----------------------------------------
# name: (front px x, front px y, world y (depth), radius lateral, radius depth, parent)
# radii in metres. Only the +X side is listed; it is mirrored.
CENTER = [
    ("pelvis", 615, 712, 0.00, 0.160, 0.125, None),
    ("belly",  615, 615, -0.01, 0.165, 0.145, "pelvis"),
    ("chest",  615, 480, 0.00, 0.175, 0.140, "belly"),
    ("upper",  615, 390, 0.01, 0.150, 0.120, "chest"),
    ("neck",   615, 330, 0.00, 0.085, 0.085, "upper"),
    ("head",   615, 262, -0.01, 0.118, 0.118, "neck"),
    ("crown",  615, 212, 0.00, 0.085, 0.085, "head"),
]
SIDE = [
    ("shoulder", 742, 362, 0.00, 0.064, 0.064, "upper"),
    ("elbow",    930, 368, 0.00, 0.049, 0.049, "shoulder"),
    ("wrist",   1085, 374, 0.00, 0.036, 0.030, "elbow"),
    # hand, palm down: broad and fairly thick, blunt fingertips, short thumb
    ("palm",    1118, 376, 0.00, 0.046, 0.026, "wrist"),
    ("hand",    1150, 378, 0.00, 0.056, 0.024, "palm"),      # knuckles
    ("fingers", 1185, 381, 0.00, 0.050, 0.022, "hand"),
    ("tips",    1212, 385, 0.00, 0.040, 0.019, "fingers"),
    ("thumb",   1112, 392, -0.040, 0.017, 0.015, "palm"),
    ("thumbtip", 1138, 398, -0.062, 0.013, 0.012, "thumb"),
    ("hip",      683, 760, 0.00, 0.080, 0.084, "pelvis"),
    ("knee",     686, 878, 0.00, 0.066, 0.068, "hip"),
    ("ankle",    686, 1010, 0.02, 0.052, 0.056, "knee"),
    ("toes",     686, 1048, -0.13, 0.066, 0.030, "ankle"),
]


def build_skin_mesh():
    verts, radii, names, edges = [], [], [], []
    index = {}

    def add(name, x, y, depth, rl, rd, parent):
        wx, wz = px(x, y)
        index[name] = len(verts)
        verts.append((wx, depth, wz))
        radii.append((rl, rd))
        names.append(name)
        if parent:
            edges.append((index[parent], index[name]))

    for n, x, y, d, rl, rd, p in CENTER:
        add(n, x, y, d, rl, rd, p)
    for sign, tag in ((1, "L"), (-1, "R")):
        for n, x, y, d, rl, rd, p in SIDE:
            parent = p if p in ("upper", "pelvis") else p + tag
            add(n + tag, F_CX + sign * (x - F_CX), y, d, rl, rd, parent)

    me = bpy.data.meshes.new("ChimpSkeleton")
    me.from_pydata(verts, edges, [])
    obj = bpy.data.objects.new("Chimp", me)
    bpy.context.collection.objects.link(obj)
    skin = obj.modifiers.new("Skin", "SKIN")
    skin.branch_smoothing = 0.6
    for i, sv in enumerate(me.skin_vertices[0].data):
        sv.radius = radii[i]
        sv.use_root = names[i] == "pelvis"
    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier="Skin")
    bpy.ops.object.modifier_apply(modifier="Subsurf")
    return obj


# Head half-width (no ears) traced from the front reference: (px row, half px)
HEAD_PROFILE = [(180, 0), (184, 25), (190, 40), (196, 49), (204, 54), (212, 57),
                (230, 60), (250, 63), (266, 66), (280, 68), (292, 65), (304, 58)]
HEAD_TOP_Z = px(0, 180)[1]     # 1.31 m
HEAD_BASE_Z = 1.12             # below this the torso/traps are left alone
# Ear outline in the front reference: |x| 57..97 px, rows 210..275 px
EAR_X = ((57 + 97) / 2) / F_SCALE
EAR_Z = px(0, (210 + 275) / 2)[1]
EAR_HALF_W = ((97 - 57) / 2) / F_SCALE
EAR_HALF_H = ((275 - 210) / 2) / F_SCALE


def head_width(z):
    pts = [(px(0, r)[1], hw / F_SCALE) for r, hw in HEAD_PROFILE]  # z descending
    pts.sort()
    if z <= pts[0][0]:
        return pts[0][1]
    for (z0, w0), (z1, w1) in zip(pts, pts[1:]):
        if z0 <= z <= z1:
            t = (z - z0) / (z1 - z0)
            return w0 + (w1 - w0) * t
    return 0.0


def fit_head(me):
    """Stretch the head to the reference height, then match its width per row."""
    head = [v for v in me.vertices if v.co.z > HEAD_BASE_Z and abs(v.co.x) < 0.2]
    top = max(v.co.z for v in head)
    k = (HEAD_TOP_Z - HEAD_BASE_Z) / (top - HEAD_BASE_Z)
    for v in head:
        v.co.z = HEAD_BASE_Z + (v.co.z - HEAD_BASE_Z) * k
    # current half-width per 1 cm band
    bands = {}
    for v in head:
        b = int(v.co.z * 100)
        bands[b] = max(bands.get(b, 0.0), abs(v.co.x))
    for v in head:
        b = int(v.co.z * 100)
        cur = max(bands.get(b - 1, 0), bands[b], bands.get(b + 1, 0))
        if cur < 1e-4:
            continue
        s = min(max(head_width(v.co.z) / cur, 0.6), 1.8)
        # fade in above the base so the neck/shoulder join stays smooth
        f = min((v.co.z - HEAD_BASE_Z) / 0.03, 1.0)
        s = 1 + (s - 1) * f
        v.co.x *= s
        v.co.y = -0.01 + (v.co.y + 0.01) * (1 + (s - 1) * 0.6)


# ---- tail ---------------------------------------------------------------------
# Centre line, root to tip, world metres (x, y depth, z). The root sits inside
# the lower back; the tail goes out and down with a small upward curl at the tip.
# Points are evenly spaced along the length (one edge ring each) so the tail
# bends cleanly when rigged. The rig script reads this list for its tail bones.
TAIL_POINTS = [(0.0, 0.06, 0.47), (0.0, 0.117, 0.478), (0.0, 0.174, 0.481),
               (0.0, 0.23, 0.47), (0.0, 0.284, 0.451), (0.0, 0.335, 0.427),
               (0.0, 0.384, 0.397), (0.0, 0.433, 0.368), (0.0, 0.485, 0.345),
               (0.0, 0.54, 0.33), (0.0, 0.597, 0.337), (0.0, 0.648, 0.361),
               (0.0, 0.69, 0.4)]
TAIL_RINGS = len(TAIL_POINTS)   # 12 edge rings + the pointed tip vertex
TAIL_SIDES = 6
# thick for most of its length, tapering mainly in the last third
TAIL_R_ROOT, TAIL_R_TIP = 0.045, 0.024
# fur strip of the back image the tail's UVs are laid along (world z on the back)
TAIL_UV_Z = (0.70, 0.95)
TAIL_UV_HALF_PX = 14


def tail_centres():
    return [Vector(p) for p in TAIL_POINTS]


def build_tail():
    """Low-poly tube with a pointed tip, base ring buried in the lower back.
    Its verts go in a 'Tail' vertex group; UVs are set later (see uv_project)."""
    cs = tail_centres()
    bm = bmesh.new()
    rings = []
    X = Vector((1, 0, 0))
    for i, c in enumerate(cs):
        if i == len(cs) - 1:
            break
        tan = (cs[i + 1] - cs[i - 1] if i > 0 else cs[1] - cs[0]).normalized()
        n = tan.cross(X).normalized()
        t = i / (TAIL_RINGS - 1)
        r = TAIL_R_ROOT + (TAIL_R_TIP - TAIL_R_ROOT) * t ** 2.2
        ring = []
        for k in range(TAIL_SIDES):
            a = 2 * math.pi * k / TAIL_SIDES
            ring.append(bm.verts.new(c + r * (math.cos(a) * X + math.sin(a) * n)))
        rings.append(ring)
    tip = bm.verts.new(cs[-1])
    for ra, rb in zip(rings, rings[1:]):
        for k in range(TAIL_SIDES):
            k2 = (k + 1) % TAIL_SIDES
            bm.faces.new((ra[k], ra[k2], rb[k2], rb[k]))
    last = rings[-1]
    for k in range(TAIL_SIDES):
        bm.faces.new((last[k], last[(k + 1) % TAIL_SIDES], tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("Tail")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("Tail", me)
    bpy.context.collection.objects.link(obj)
    vg = obj.vertex_groups.new(name="Tail")
    vg.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
    return obj


def shape_details(obj):
    """Head fit, muzzle, brow and flat soles; then make the mesh exactly symmetric."""
    me = obj.data
    fit_head(me)
    mouth_z = px(0, 312)[1]    # muzzle centre (mouth line ~ row 325)
    brow_z = px(0, 228)[1]
    for v in me.vertices:
        co = v.co
        # muzzle: push the lower front of the face forward
        dz = co.z - mouth_z
        if co.y < -0.02 and abs(co.x) < 0.085 and abs(dz) < 0.065 and co.z > 1.06:
            w = (1 - abs(dz) / 0.065) * (1 - abs(co.x) / 0.085)
            co.y -= 0.08 * w
        # brow ridge
        dzb = co.z - brow_z
        if co.y < -0.03 and abs(co.x) < 0.09 and abs(dzb) < 0.025:
            co.y -= 0.02 * (1 - abs(dzb) / 0.025) * (1 - abs(co.x) / 0.09)
        # flat soles
        if co.z < 0.0:
            co.z = 0.0

    bm = bmesh.new()
    bm.from_mesh(me)
    # keep +X side and mirror it so the mesh is perfectly symmetric
    bmesh.ops.symmetrize(bm, input=bm.verts[:] + bm.edges[:] + bm.faces[:],
                         direction='X', dist=0.002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()

    # ears: low-poly discs joined into the same mesh
    ears = []
    for sign in (1, -1):
        # flattened disc facing mostly forward, outer rim swept back
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=1,
                                             location=(sign * EAR_X, 0.02, EAR_Z))
        e = bpy.context.active_object
        e.scale = (EAR_HALF_W * 1.08, 0.011, EAR_HALF_H)
        e.rotation_euler = (0, math.radians(-12 * sign), math.radians(22 * sign))
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        ears.append(e)
    ears.append(build_tail())
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for e in ears:
        e.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.join()
    bpy.ops.object.shade_flat()


# ---- texture atlas: front | back, background bled out ------------------------
def load_rgba(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    a = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return a  # rows bottom-up (Blender order)


def bleed(rgba):
    rgb = rgba[:, :, :3]
    lum = rgb.mean(axis=2)
    # chimp = dark fur or reddish skin; the beige backdrop (even in shadow) has R ~= G
    mask = (lum < 0.40) | ((rgb[:, :, 0] - rgb[:, :, 1]) > 0.07)
    # drop specks so the backdrop doesn't keep stray pixels
    nb = sum(np.roll(np.roll(mask, dy, 0), dx, 1).astype(np.int8)
             for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    mask &= nb >= 5
    # erode 3 px so the light anti-aliased rim isn't smeared outward
    for _ in range(3):
        mask = mask & np.roll(mask, 1, 0) & np.roll(mask, -1, 0) \
            & np.roll(mask, 1, 1) & np.roll(mask, -1, 1)
    out = rgb.copy()
    out[~mask] = 0
    m = mask.astype(np.float32)
    for _ in range(80):
        acc = np.zeros_like(out)
        cnt = np.zeros_like(m)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(np.roll(out * m[..., None], dy, 0), dx, 1)
            cnt += np.roll(np.roll(m, dy, 0), dx, 1)
        grow = (m == 0) & (cnt > 0)
        out[grow] = acc[grow] / cnt[grow][:, None]
        m[grow] = 1
    rest = m == 0
    out[rest] = out[m == 1].mean(axis=0)
    res = np.ones_like(rgba)
    res[:, :, :3] = out
    return res


def build_atlas():
    front = bleed(load_rgba(os.path.join(REFS, "chimp_front.png")))
    back = bleed(load_rgba(os.path.join(REFS, "chimp_back.png")))
    fh, fw = front.shape[:2]
    bh, bw = back.shape[:2]
    H, W = max(fh, bh), fw + bw
    atlas = np.ones((H, W, 4), dtype=np.float32)
    atlas[H - fh:, :fw] = front           # rows are bottom-up, so align tops
    atlas[H - bh:, fw:] = back
    img = bpy.data.images.new("chimp_atlas", W, H, alpha=False)
    img.pixels.foreach_set(atlas.ravel())
    img.scale(2048, 1024)
    path = os.path.join(TEX_DIR, "chimp_atlas.png")
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    return img, (fw, fh, bw, bh, W, H)


def front_px(co):
    return F_CX + co.x * F_SCALE, F_FEET - co.z * F_SCALE


def back_px(co):
    ax = abs(co.x)
    if ax > ARM_ROOT_X and co.z > 0.85:   # arms: per-side linear mapping
        root, tip = B_ARM_POS_X if co.x > 0 else B_ARM_NEG_X
        t = (ax - ARM_ROOT_X) / (ARM_TIP_X - ARM_ROOT_X)
        x = root + (tip - root) * t
    else:
        head_t = min(max((co.z - 1.05) / 0.10, 0.0), 1.0)
        x = B_CX - co.x * B_SX + B_HEAD_SHIFT * head_t
    return x, B_FEET - co.z * B_SZ


def uv_project(obj, dims):
    fw, fh, bw, bh, W, H = dims
    me = obj.data
    # drop the ears' primitive UVs so there is exactly one, active, UV map
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap")
    me.uv_layers.active = uv
    tg = obj.vertex_groups.get("Tail")
    tail = {v.index for v in me.vertices
            if tg and any(g.group == tg.index for g in v.groups)}
    # tail: wrap a thin vertical strip of back fur around it, root to tip
    cs = tail_centres()
    strip_u = (fw + B_CX) / W
    du = TAIL_UV_HALF_PX / W
    for poly in me.polygons:
        if poly.vertices[0] not in tail:
            continue
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            i = min(range(len(cs)), key=lambda j: (cs[j] - co).length)
            d = co - cs[i]
            u = strip_u + du * (d.x / d.length if d.length > 1e-6 else 0.0)
            z = TAIL_UV_Z[1] - (TAIL_UV_Z[1] - TAIL_UV_Z[0]) * i / (TAIL_RINGS - 1)
            v = 1.0 - (B_FEET - z * B_SZ) / H
            uv.data[li].uv = (u, v)
    for poly in me.polygons:
        if poly.vertices[0] in tail:
            continue
        n = poly.normal
        use_front = n.y <= 0.0
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if use_front:
                x, y = front_px(co)
                ox, top = 0.0, 0.0   # atlas tops are aligned
            else:
                x, y = back_px(co)
                ox, top = fw, 0.0
            # pixel (from top) -> uv (from bottom) in the atlas
            u = (ox + x) / W
            v = 1.0 - (top + y) / H
            uv.data[li].uv = (u, v)


def make_material(obj, img):
    mat = bpy.data.materials.new("ChimpMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-400, 200)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    obj.data.materials.append(mat)


def render_previews(obj):
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.film_transparent = False
    world = bpy.data.worlds.new("W") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.76, 0.70, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 2.0
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0, 0, 0.68))
    shots = {"front": (0, -4, 0), "back": (0, 4, 0), "three_quarter": (-2.6, -3.0, 0.9),
             "side": (4, 0, 0), "back_quarter": (2.6, 3.0, 0.9)}
    for name, (x, y, z) in shots.items():
        cam.location = target + Vector((x, y, z))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(RENDER_DIR, f"chimp_{name}.png")
        bpy.ops.render.render(write_still=True)
    # keep helpers out of the saved file / export
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obj = build_skin_mesh()
    shape_details(obj)
    img, dims = build_atlas()
    uv_project(obj, dims)
    make_material(obj, img)
    # origin at the floor, transforms applied
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    print("CHIMP tris:", sum(len(p.vertices) - 2 for p in obj.data.polygons),
          "verts:", len(obj.data.vertices))
    img.pack()   # keep the .blend self-contained
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "chimp.blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "chimp.glb"),
                              export_format='GLB', use_selection=False,
                              export_apply=True)
    render_previews(obj)


main()
