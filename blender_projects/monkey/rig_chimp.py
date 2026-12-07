"""Add a game-ready armature to the chimp built by make_monkey.py, skin the mesh
to it, check deformation with a test pose, then save chimp.blend and export
chimp.glb (with the skeleton) for Godot.

Run after make_monkey.py (it reads the chimp.blend that script writes):
  /Applications/Blender.app/Contents/MacOS/Blender -b chimp.blend --python rig_chimp.py
Optional: pass `-- --out DIR` to write the .blend/.glb/renders somewhere else.

Skeleton (Blender, Z up, character faces -Y, T-pose, origin at the feet):
  root > hips > spine > chest > neck > head
               chest > clavicle.L/R > upper_arm > forearm > hand
          hips > thigh.L/R > shin > foot > toes
          hips > tail_01 .. tail_NN   (only if the mesh has a tail)
`root` sits on the floor and carries no weights, for root motion in Godot.
.L/.R names map straight onto Godot's SkeletonProfileHumanoid in the importer.
"""
import bpy, bmesh, math, os, sys
from collections import deque
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/monkey"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[argv.index("--out") + 1] if "--out" in argv else HERE
os.makedirs(os.path.join(OUT, "renders"), exist_ok=True)

F_CX, F_FEET, F_SCALE = 615.0, 1062.0, 673.0     # same calibration as make_monkey.py


def px(x, y, depth=0.0):
    """Front reference pixel -> world point (x right, y depth, z up)."""
    return Vector(((x - F_CX) / F_SCALE, depth, (F_FEET - y) / F_SCALE))


# ---- joint positions, taken from make_monkey.py's skin skeleton -------------
J = {
    "floor":    Vector((0, 0, 0)),
    "pelvis":   px(615, 712),             # z 0.52
    "belly":    px(615, 615, -0.01),
    "chest":    px(615, 480),
    "neck":     px(615, 340, 0.00),       # base of the neck, just above the shoulders
    "head":     px(615, 300, -0.005),     # skull base / jaw hinge
    "crown":    px(615, 180, -0.01),      # top of the head
    "clav":     Vector((0.035, 0.0, 1.035)),
    "shoulder": px(742, 362),
    "elbow":    px(930, 368),
    "wrist":    px(1085, 374),
    "knuckle":  px(1150, 377),
    "finger":   px(1210, 379),
    "hip":      px(683, 745, 0.0),
    "knee":     px(686, 878, -0.005),
    "ankle":    px(686, 1010, 0.02),
    "ball":     Vector((0, -0.07, 0.03)),
    "toe":      Vector((0, -0.135, 0.02)),
}

# name, head, tail, parent, deform   (left side only; mirrored to .R)
BONES = [
    ("root",  J["floor"], Vector((0, 0.25, 0)), None, False),
    ("hips",  J["pelvis"], J["belly"], "root", True),
    ("spine", J["belly"], J["chest"], "hips", True),
    ("chest", J["chest"], J["neck"], "spine", True),
    ("neck",  J["neck"], J["head"], "chest", True),
    ("head",  J["head"], J["crown"], "neck", True),
    ("clavicle.L",  J["clav"], J["shoulder"], "chest", True),
    ("upper_arm.L", J["shoulder"], J["elbow"], "clavicle.L", True),
    ("forearm.L",   J["elbow"], J["wrist"], "upper_arm.L", True),
    ("hand.L",      J["wrist"], J["knuckle"], "forearm.L", True),
    ("fingers.L",   J["knuckle"], J["finger"], "hand.L", True),
    ("thigh.L", J["hip"], J["knee"], "hips", True),
    ("shin.L",  J["knee"], J["ankle"], "thigh.L", True),
]
# connected = child's head sits on parent's tail
CONNECTED = {"spine", "chest", "neck", "head", "upper_arm.L", "forearm.L",
             "hand.L", "fingers.L", "shin.L", "foot.L", "toes.L"}


def mesh_obj():
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name.startswith("Chimp"):
            return o
    raise RuntimeError("No Chimp mesh in the file: run make_monkey.py first")


def clear_old_rig(obj):
    old_bones = set()
    for o in list(bpy.data.objects):
        if o.type == 'ARMATURE':
            old_bones |= {b.name for b in o.data.bones}
            bpy.data.objects.remove(o)
    for m in list(obj.modifiers):
        if m.type == 'ARMATURE':
            obj.modifiers.remove(m)
    # drop old bone weights but keep modelling groups such as "Tail"
    for g in list(obj.vertex_groups):
        if g.name in old_bones:
            obj.vertex_groups.remove(g)
    obj.parent = None


# ---- tail: find it as the part of the mesh that sticks out behind the hips --
def find_tail(obj):
    """Return the tail's centreline (list of points from root to tip) or None.

    Prefers TAIL_POINTS from make_monkey.py when present; otherwise traces the
    mesh: vertices behind the buttocks are flooded outward along edges from the
    point where they meet the body, and the centroid of each distance band is a
    point of the centreline.
    """
    try:
        import importlib.util, ast
        src = open(os.path.join(HERE, "make_monkey.py")).read()
        for node in ast.parse(src).body:
            if isinstance(node, ast.Assign) and any(
                    getattr(t, "id", "") == "TAIL_POINTS" for t in node.targets):
                pts = [Vector(p) for p in ast.literal_eval(node.value)]
                if len(pts) >= 2:
                    print("RIG: tail from make_monkey.TAIL_POINTS", len(pts))
                    return pts
    except Exception as e:      # constant not literal, etc.: fall back to tracing
        print("RIG: TAIL_POINTS not usable:", e)

    me = obj.data
    body_back = 0.11        # deepest point of the untailed body (+Y = behind)
    tail = {v.index for v in me.vertices if v.co.y > body_back and v.co.z < 1.0}
    if len(tail) < 12:
        return None
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    # grow the set along edges to everything connected to it that is behind
    # the hip line, so the base of the tail is included
    grow = deque(tail)
    while grow:
        i = grow.popleft()
        for e in bm.verts[i].link_edges:
            j = e.other_vert(bm.verts[i]).index
            if j not in tail and bm.verts[j].co.y > 0.06 and bm.verts[j].co.z < 0.75:
                tail.add(j)
                grow.append(j)
    # seed = the tail verts with the smallest y (where it leaves the body)
    ymin = min(bm.verts[i].co.y for i in tail)
    seeds = [i for i in tail if bm.verts[i].co.y < ymin + 0.02]
    dist = {i: 0.0 for i in seeds}
    q = deque(seeds)
    while q:   # BFS by edge length (good enough on an even low-poly mesh)
        i = q.popleft()
        for e in bm.verts[i].link_edges:
            j = e.other_vert(bm.verts[i]).index
            if j in tail:
                d = dist[i] + e.calc_length()
                if d < dist.get(j, 1e9) - 1e-6:
                    dist[j] = d
                    q.append(j)
    bm.free()
    far = max(dist.values())
    n = 12
    pts = []
    for k in range(n + 1):
        lo, hi = far * (k - 0.5) / n, far * (k + 0.5) / n
        band = [me.vertices[i].co for i, d in dist.items() if lo <= d <= hi]
        if band:
            pts.append(sum(band, Vector()) / len(band))
    tip = max(dist, key=dist.get)
    pts[-1] = me.vertices[tip].co.copy()
    print("RIG: tail traced from mesh,", len(tail), "verts, length %.2f m" % far)
    return pts if len(pts) >= 3 else None


def resample(pts, count):
    """Evenly spaced points along a polyline."""
    seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg)
    out = []
    for k in range(count + 1):
        s = total * k / count
        for i, l in enumerate(seg):
            if s <= l or i == len(seg) - 1:
                t = min(s / l, 1.0) if l > 0 else 0
                out.append(pts[i].lerp(pts[i + 1], t))
                break
            s -= l
    return out


# ---- build ----------------------------------------------------------------
def build_armature(obj, tail_pts):
    # feet: from the mesh, so the toe bone ends at the real toe tip
    me = obj.data
    foot = [v.co for v in me.vertices if v.co.x > 0.03 and v.co.z < 0.12]
    toe_y = min(c.y for c in foot)
    fx = J["ankle"].x
    ball = Vector((fx, J["ball"].y, J["ball"].z))
    toe = Vector((fx, toe_y + 0.01, J["toe"].z))

    arm = bpy.data.armatures.new("ChimpRig")
    arm.display_type = 'OCTAHEDRAL'
    rig = bpy.data.objects.new("ChimpRig", arm)
    bpy.context.collection.objects.link(rig)
    rig.show_in_front = True
    bpy.context.view_layer.objects.active = rig
    for o in bpy.context.selected_objects:
        o.select_set(False)
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones

    bones = list(BONES) + [
        ("foot.L", J["ankle"], ball, "shin.L", True),
        ("toes.L", ball, toe, "foot.L", True),
    ]
    for name, h, t, parent, deform in bones:
        b = eb.new(name)
        b.head, b.tail = h.copy(), t.copy()
        b.use_deform = deform
        if parent:
            b.parent = eb[parent]
            b.use_connect = name in CONNECTED
    # rolls: limbs along X keep Z up; vertical bones and the feet face forward
    for b in eb:
        b.select = True
    for b in eb:
        b.select = b.select_head = b.select_tail = False
    arm_chain = ("clavicle.L", "upper_arm.L", "forearm.L", "hand.L", "fingers.L")
    for b in eb:
        b.select = b.select_head = b.select_tail = b.name in arm_chain
    bpy.ops.armature.calculate_roll(type='GLOBAL_POS_Z')
    for b in eb:
        b.select = b.select_head = b.select_tail = b.name not in arm_chain
    bpy.ops.armature.calculate_roll(type='GLOBAL_NEG_Y')
    for b in eb:
        b.select = b.select_head = b.select_tail = b.name.endswith(".L")
    bpy.ops.armature.symmetrize(direction='POSITIVE_X')

    tail_names = []
    if tail_pts:
        n = 6 if (tail_pts[-1] - tail_pts[0]).length > 0.25 else 4
        chain = resample(tail_pts, n)
        parent = eb["hips"]
        for i in range(n):
            name = "tail_%02d" % (i + 1)
            b = eb.new(name)
            b.head, b.tail = chain[i], chain[i + 1]
            b.parent = parent
            b.use_connect = i > 0
            b.roll = 0
            parent = b
            tail_names.append(name)
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig, tail_names


def nearest_on_segment(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (a + ab * t - p).length


def skin(obj, rig, tail_names):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    me = obj.data
    deform = [b for b in rig.data.bones if b.use_deform]
    groups = {g.index: g.name for g in obj.vertex_groups}
    vg = obj.vertex_groups

    bone_names = {b.name for b in rig.data.bones}

    def set_only(v, names_weights):
        for g in list(v.groups):
            if groups[g.group] in bone_names:
                vg[groups[g.group]].remove([v.index])
        for name, w in names_weights:
            vg[name].add([v.index], w, 'REPLACE')

    for name in [b.name for b in deform]:
        if name not in vg:
            vg.new(name=name)
    groups = {g.index: g.name for g in obj.vertex_groups}

    fixed = 0
    for v in me.vertices:
        co = v.co
        # skull, face and ears move only with the head
        if co.z > J["head"].z + 0.04:
            set_only(v, [("head", 1.0)])
            continue
        total = sum(g.weight for g in v.groups if groups[g.group] in bone_names)
        if total < 1e-4:
            # bone heat missed this vertex (e.g. a separate piece): nearest bone
            best = min(deform, key=lambda b: nearest_on_segment(
                co, b.head_local, b.tail_local))
            set_only(v, [(best.name, 1.0)])
            fixed += 1
    # tail: weight by position along the chain, ignoring bone heat (the tail is
    # a separate island sunk into the pelvis, so heat bleeds into the legs).
    # The "Tail" vertex group from make_monkey.py marks its vertices.
    if tail_names:
        segs = [(rig.data.bones[n].head_local, rig.data.bones[n].tail_local)
                for n in tail_names]
        tg = vg.get("Tail")
        if tg:
            tail_verts = [v for v in me.vertices
                          if any(g.group == tg.index for g in v.groups)]
        else:
            tail_verts = [v for v in me.vertices if v.co.y > 0.11 and v.co.z < 0.75]
        for v in tail_verts:
            i = min(range(len(segs)), key=lambda k: nearest_on_segment(v.co, *segs[k]))
            a, b = segs[i]
            ab = b - a
            t = max(0.0, min(1.0, (v.co - a).dot(ab) / ab.length_squared))
            if t < 0.5:
                prev = tail_names[i - 1] if i > 0 else "hips"
                w = 0.5 - t
                set_only(v, [(tail_names[i], 1 - w), (prev, w)])
            elif i < len(segs) - 1:
                w = t - 0.5
                set_only(v, [(tail_names[i], 1 - w), (tail_names[i + 1], w)])
            else:
                set_only(v, [(tail_names[i], 1.0)])
        print("RIG: tail weighted,", len(tail_verts), "verts")
    # normalise and cap at 4 influences (what glTF/Godot use)
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
    bpy.ops.object.vertex_group_clean(group_select_mode='BONE_DEFORM', limit=0.01)
    bpy.ops.object.vertex_group_limit_total(group_select_mode='BONE_DEFORM', limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='BONE_DEFORM', lock_active=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    print("RIG: %d vertices fell back to nearest bone" % fixed)


# ---- test pose: render it so deformation can be checked by eye ------------
def pose_test(rig, tail_names):
    pb = rig.pose.bones
    rot = {
        "upper_arm.L": (0, 0, 0, 60), "upper_arm.R": (0, 0, 0, -60),
        "forearm.L": (0, 0, 0, 40), "forearm.R": (0, 0, 0, -20),
        "thigh.L": (-50, 0, 0, 0), "shin.L": (70, 0, 0, 0),
        "thigh.R": (25, 0, 0, 0),
        "spine": (15, 0, 0, 0), "chest": (0, 0, 20, 0),
        "head": (-15, 0, 25, 0),
    }
    for name, (x, y, z, w) in rot.items():
        b = pb[name]
        b.rotation_mode = 'XYZ'
        if w:   # swing the arm down/up in world space around the forward axis
            b.rotation_mode = 'QUATERNION'
            mw = (rig.matrix_world @ b.bone.matrix_local).to_3x3()
            axis = mw.inverted() @ Vector((0, 1, 0))
            from mathutils import Quaternion
            b.rotation_quaternion = Quaternion(axis, math.radians(w))
        else:
            b.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))
    for i, n in enumerate(tail_names):
        pb[n].rotation_mode = 'XYZ'
        pb[n].rotation_euler = (math.radians(-18), 0, math.radians(6))


def clear_pose(rig):
    for b in rig.pose.bones:
        b.rotation_mode = 'QUATERNION'
        b.rotation_quaternion = (1, 0, 0, 0)
        b.rotation_euler = (0, 0, 0)
        b.location = (0, 0, 0)
        b.scale = (1, 1, 1)


def render(name_shots):
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = 800
    if not scene.world:
        scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.78, 0.76, 0.70, 1)
    bg.inputs[1].default_value = 0.9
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
    for name, off in name_shots:
        cam.location = target + Vector(off)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(OUT, "renders", f"{name}.png")
        bpy.ops.render.render(write_still=True)
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    obj = mesh_obj()
    bpy.context.view_layer.objects.active = obj
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    clear_old_rig(obj)
    tail_pts = find_tail(obj)
    rig, tail_names = build_armature(obj, tail_pts)
    skin(obj, rig, tail_names)
    print("RIG bones:", [b.name for b in rig.data.bones])

    pose_test(rig, tail_names)
    bpy.context.view_layer.update()
    render([("rig_pose_front", (0, -4, 0)), ("rig_pose_back", (1.5, 3.5, 0.8)),
            ("rig_pose_side", (-4, -0.6, 0.3))])
    clear_pose(rig)
    bpy.context.view_layer.update()

    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "chimp.blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "chimp.glb"),
                              export_format='GLB', use_selection=False,
                              export_skins=True, export_animations=False,
                              export_def_bones=False, export_apply=False)


main()
