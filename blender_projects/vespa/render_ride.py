"""Check render of the chimp's ride_sit_loop on the Vespa. Saves nothing but
renders/ride_<view>_<k>.png.

  cd blender_projects/monkey
  /Applications/Blender.app/Contents/MacOS/Blender -b chimp.blend --python ../vespa/render_ride.py
"""
import bpy, math, os
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
with bpy.data.libraries.load(os.path.join(HERE, "vespa.blend")) as (src, dst):
    dst.objects = [n for n in src.objects if n.startswith("Vespa_")]
for o in dst.objects:
    bpy.context.scene.collection.objects.link(o)

rig = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
rig.animation_data.action = bpy.data.actions["ride_sit_loop"]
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
cam.data.ortho_scale = 1.7
scene.collection.objects.link(cam)
scene.camera = cam
target = Vector((0, -0.15, 0.62))
views = {"side": (-4, 0, 0.1), "3q": (-2.6, -3.0, 1.0), "front": (0, -4, 0.3),
         "back": (0, 4, 0.6), "top": (0, 0.01, 4)}
for view, off in views.items():
    cam.location = target + Vector(off)
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    for k, f in enumerate((0, 20, 40) if view in ("side", "3q") else (0,)):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(HERE, "renders", "ride_%s_%d.png" % (view, k))
        bpy.ops.render.render(write_still=True)
