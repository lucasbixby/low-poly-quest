"""Check renders of the chimp riding the bicycle or the chopper. Saves nothing
but <vehicle>/renders/ride_<view>_<k>.png.

  cd blender_projects/monkey
  /Applications/Blender.app/Contents/MacOS/Blender -b chimp.blend --python ../render_vehicle_ride.py -- bicycle
  (or -- chopper)

The bicycle's crank (and the pedals, kept level) turn with the clip, the same
way the game does it (crank angle = clip time / clip length * 360 degrees).
"""
import bpy, math, os, sys
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
KIND = argv[0] if argv else "bicycle"
PREFIX, ACTION = {"bicycle": ("Bicycle_", "ride_pedal_loop"),
                  "chopper": ("Chopper_", "ride_chopper_loop")}[KIND]
OUT = os.path.join(HERE, KIND, "renders")
os.makedirs(OUT, exist_ok=True)

with bpy.data.libraries.load(os.path.join(HERE, KIND, KIND + ".blend")) as (src, dst):
    dst.objects = [n for n in src.objects if n.startswith(PREFIX)]
for o in dst.objects:
    bpy.context.scene.collection.objects.link(o)
objs = {o.name: o for o in dst.objects}

rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
act = bpy.data.actions[ACTION]
rig.animation_data.action = act
frames = int(act.frame_range[1])
scene = bpy.context.scene
try:
    scene.render.engine = 'BLENDER_EEVEE'
except TypeError:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = scene.render.resolution_y = 520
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
cam.data.ortho_scale = 1.7 if KIND == "bicycle" else 2.1
scene.collection.objects.link(cam)
scene.camera = cam
target = Vector((0, -0.15, 0.6)) if KIND == "bicycle" else Vector((0, -0.25, 0.62))
views = {"side": (-4, 0, 0.1), "3q": (-2.6, -3.0, 1.0), "front": (0, -4, 0.3),
         "back": (0, 4, 0.6)}
for view, off in views.items():
    cam.location = target + Vector(off)
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    ks = range(4) if view in ("side", "3q") else range(1)
    for k in ks:
        f = round(frames * k / 4)
        scene.frame_set(f)
        if KIND == "bicycle":
            th = 2 * math.pi * f / frames
            objs["Bicycle_Crank"].rotation_euler.x = th
            for p in ("Bicycle_PedalL", "Bicycle_PedalR"):
                objs[p].rotation_euler.x = -th
        scene.render.filepath = os.path.join(OUT, "ride_%s_%d.png" % (view, k))
        bpy.ops.render.render(write_still=True)
