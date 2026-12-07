"""Give the rigged chimp a seamless resting idle loop ("idle_loop"), then save
chimp.blend and export chimp.glb with the animation for Godot.

Run after rig_chimp.py:
  /Applications/Blender.app/Contents/MacOS/Blender -b chimp.blend --python animate_chimp.py
Optional: `-- --out DIR` writes the .blend/.glb/renders somewhere else.

Posture: a resting chimp stands hunched, hips and knees bent, torso leaning
forward, long arms hanging with slightly bent elbows and curled hands, head
raised to look ahead, tail drooping. On top of that, over a 4 s loop: two slow
breaths, a weight shift side to side, a look left and right, small arm sway
and a wave travelling down the tail. Every motion is a whole number of cycles
over the loop, so the last frame meets the first. Godot loops the clip
automatically because its name ends in "_loop".
"""
import bpy, math, os, sys
from mathutils import Vector, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/monkey"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[argv.index("--out") + 1] if "--out" in argv else HERE
os.makedirs(os.path.join(OUT, "renders"), exist_ok=True)

FPS = 30
LOOP = 120            # frames: 4 s
STEP = 2              # key every 2 frames (linear), dense enough to be smooth
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
TAU = 2 * math.pi

# ---- resting posture (degrees). Rotations are about world axes, each relative
# to its parent: +X tips a bone's top forward / its bottom backward.
LEAN_HIPS, LEAN_SPINE, LEAN_CHEST = 26, 10, 8
KNEE = 26              # thighs forward / shins back by this much
ARM_DOWN = 78          # T-pose arm swung down toward the body
ARM_FWD = 10           # arms hang a little in front of the body
ELBOW = 14
WRIST = 10
FINGER_CURL = 35
TAIL_DROOP = (-30, -22, -14, -6, 8, 18)  # per tail bone, about X (+ lifts)


def wave(t, cycles=1, phase=0.0):
    return math.sin(TAU * (cycles * t + phase))


def pose_at(t):
    """Rotations [(axis, deg), ...] per bone and root offset at loop time t in [0, 1)."""
    breath = wave(t, 2)                    # two breaths per loop
    shift = wave(t, 1)                     # weight shift left/right
    look = wave(t, 1, 0.15)                # look around
    p = {}
    p["hips"] = [(X, LEAN_HIPS + 1.0 * breath), (Y, 2.0 * shift)]
    p["spine"] = [(X, LEAN_SPINE - 0.8 * breath), (Y, -1.2 * shift)]
    p["chest"] = [(X, LEAN_CHEST - 1.5 * breath), (Z, 3 * look)]
    lean = LEAN_HIPS + LEAN_SPINE + LEAN_CHEST
    p["neck"] = [(X, -lean * 0.45 + 1.0 * breath), (Z, 6 * look)]
    p["head"] = [(X, -lean * 0.45), (Z, 12 * look), (Y, 3 * wave(t, 1, 0.4))]
    for side, s in (("L", 1), ("R", -1)):
        sway = 2.5 * wave(t, 1, 0.25 if s > 0 else 0.75) + 1.0 * breath
        p["clavicle." + side] = [(Y, s * (6 + 1.0 * breath))]
        p["upper_arm." + side] = [(Y, s * ARM_DOWN), (X, -lean + ARM_FWD * -1 + sway)]
        p["forearm." + side] = [(X, -ELBOW - 1.5 * breath)]
        p["hand." + side] = [(X, -WRIST)]
        p["fingers." + side] = [(X, -FINGER_CURL)]
        # weight shift: the loaded leg bends a little more
        k = KNEE + 2.5 * s * shift
        p["thigh." + side] = [(X, -k - LEAN_HIPS - 1.0 * breath)]
        p["shin." + side] = [(X, 2 * k)]
        p["foot." + side] = [(X, -k)]
    for i, d in enumerate(TAIL_DROOP):
        p["tail_%02d" % (i + 1)] = [(X, d + 2 * wave(t, 1, 0.1 * i)),
                                    (Z, (4 + 2 * i) * wave(t, 1, -0.09 * i))]
    return p


def local_quat(bone, steps):
    """World-axis rotations (applied in order) expressed in the bone's rest frame."""
    q = Quaternion()
    for axis, deg in steps:
        q = Quaternion(axis, math.radians(deg)) @ q
    r = bone.matrix_local.to_quaternion()
    return r.inverted() @ q @ r


def apply_pose(rig, t):
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    for name, steps in pose_at(t).items():
        if name in rig.pose.bones:
            pb = rig.pose.bones[name]
            pb.rotation_quaternion = local_quat(pb.bone, steps)
    bpy.context.view_layer.update()
    # plant the feet: move the root so the soles sit where they were at rest
    pb = rig.pose.bones
    rest = sum(((pb["toes." + s].bone.head_local) for s in "LR"), Vector()) / 2
    posed = sum(((pb["toes." + s].head) for s in "LR"), Vector()) / 2
    root = pb["root"]
    off = rest - posed
    off.x = 0
    root.location = root.bone.matrix_local.to_3x3().inverted() @ off
    bpy.context.view_layer.update()


def build_action(rig):
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = 0, LOOP - 1
    rig.animation_data_create()
    old = bpy.data.actions.get("idle_loop")
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new("idle_loop")
    act.use_fake_user = True
    rig.animation_data.action = act
    for f in range(0, LOOP + 1, STEP):
        apply_pose(rig, (f % LOOP) / LOOP)
        for pb in rig.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
            if pb.name == "root":
                pb.keyframe_insert("location", frame=f, group=pb.name)
    # linear keys; frame LOOP equals frame 0, so the clip runs 0..LOOP and wraps
    fcurves = getattr(act, "fcurves", None)
    if fcurves is None:   # Blender 4.4+ layered actions
        fcurves = [fc for layer in act.layers for strip in layer.strips
                   for bag in strip.channelbags for fc in bag.fcurves]
    for fc in fcurves:
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'
    scene.frame_end = LOOP
    return act


def render_frames(rig):
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = 700
    if not scene.world:
        scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.78, 0.76, 0.70, 1)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 1.8
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0, 0.05, 0.6))
    shots = [("idle_3q", (-2.6, -3.0, 0.6), 0), ("idle_side", (-4, 0, 0.2), 0),
             ("idle_side_f30", (-4, 0, 0.2), 30), ("idle_3q_f60", (-2.6, -3.0, 0.6), 60)]
    for name, off, frame in shots:
        scene.frame_set(frame)
        cam.location = target + Vector(off)
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(OUT, "renders", name + ".png")
        bpy.ops.render.render(write_still=True)
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    act = build_action(rig)
    render_frames(rig)
    bpy.context.scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "chimp.blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "chimp.glb"),
                              export_format='GLB', use_selection=False,
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS',
                              export_force_sampling=True,
                              export_frame_range=False,
                              export_def_bones=False, export_apply=False)
    print("ANIM: idle_loop", LOOP, "frames at", FPS, "fps")


main()
