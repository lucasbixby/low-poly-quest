"""Build the low-poly street light variants, save street_lights.blend and export
one .glb per light into the Godot project
(low-poly-quest-game/assets/objects/street_lights/).

Same style as the trees and bushes (../trees/make_trees.py): flat colours,
flat shaded, no textures, so the .glb files are tiny.

Run headless (from anywhere):
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_street_lights.py
Optional `-- --render` also renders renders/street_lights_day.png and
street_lights_night.png (all_street_lights.png is the two side by side).

The lights:
  * LampLantern - old-town lantern on a fluted cast-iron post (dark green),
                  about 6 m tall. Four-sided glass lantern with a pointed cap.
  * LampCobra   - modern grey "cobra head" light, 9 m pole with an arm that
                  reaches 2.6 m out over the road.
  * LampTwin    - black post with a cross bar and two round globe lamps,
                  about 5.6 m tall.
  * LampPost    - short park/sidewalk bollard-style post with a glowing
                  cylinder top, about 3.4 m tall.

Conventions (Blender, Z up, metres, WORLD scale: the chimp is ~3.3 m tall,
doors ~8 m):
  * Each light is ONE mesh object "Lamp<Name>" with its ORIGIN at the bottom
    of the post on the ground. The post goes 0.3 m below the origin.
  * Arms (Cobra) reach along Blender -Y, which is Godot +Z after export.
  * The glowing glass uses a material called "lamp_glass" (and the Twin's
    globes too). The Godot StreetLight script finds that material by name and
    turns its glow on at night, so keep that name if you edit the models.
  * BULBS (printed at the end) lists where the light comes out of each lamp,
    in Godot coordinates (x, y, z) from the origin. The drag-in scenes in
    scenes/props/street_lights/ put their light nodes there.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/street_lights"
sys.path.insert(0, os.path.join(HERE, "..", "trees"))
import make_trees as T                     # noqa: E402  (Builder, mat, clear_scene, export_glb)
from make_trees import Builder, mat        # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
GAME_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "low-poly-quest-game",
                                         "assets", "objects", "street_lights"))
RENDER_DIR = os.path.join(HERE, "renders")
SINK = 0.3
BULBS = {}   # name -> list of (x, y, z) in Godot coordinates

GLASS_COLOR = (1.0, 0.82, 0.45)


def glass_mat():
    m = mat("lamp_glass", GLASS_COLOR, 0.3)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    # A little glow baked in so it reads as glass in Blender. Godot turns the
    # real glow up and down at night (StreetLight script).
    bsdf.inputs["Emission Color"].default_value = (*GLASS_COLOR, 1)
    bsdf.inputs["Emission Strength"].default_value = 0.0
    return m


class LampBuilder(Builder):
    """Builder with straight (un-spun) cones, boxes and smooth-ish balls."""

    def cone(self, p0, p1, r0, r1, mi=0, sides=8, spin=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        L = d.length
        if L < 1e-4:
            return
        rot = d.normalized().to_track_quat('Z', 'Y').to_matrix().to_4x4()
        M = Matrix.Translation(p0 + d / 2) @ rot @ Matrix.Rotation(spin, 4, 'Z')
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides,
                              radius1=r0, radius2=max(r1, 0.005), depth=L, matrix=M)
        self._take(bm, mi)

    def box(self, c, size, mi=0, rot=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        R = rot if rot is not None else Matrix.Identity(3)
        sx, sy, sz = size
        for v in bm.verts:
            v.co = R @ Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz)) + Vector(c)
        self._take(bm, mi)

    def ball(self, c, r, mi=0, subdiv=2):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=r)
        for v in bm.verts:
            v.co += Vector(c)
        self._take(bm, mi)


def godot(p):
    """Blender (x, y, z) -> Godot (x, y, z) with export_yup."""
    return (round(p[0], 3), round(p[2], 3), round(-p[1], 3))


SQ = math.pi / 4  # turn a 4-sided cone so its faces line up with X/Y


def make_lantern():
    B = LampBuilder(random.Random(1))
    # 0 iron, 1 glass, 2 gold trim
    B.cone((0, 0, -SINK), (0, 0, 0.35), 0.42, 0.40, 0, 8)        # foot
    B.cone((0, 0, 0.35), (0, 0, 0.55), 0.40, 0.26, 0, 8)
    B.cone((0, 0, 0.55), (0, 0, 1.35), 0.24, 0.18, 0, 8)        # base column
    B.cone((0, 0, 1.35), (0, 0, 1.5), 0.24, 0.24, 2, 8)         # collar
    B.cone((0, 0, 1.5), (0, 0, 4.55), 0.13, 0.09, 0, 8)         # post
    B.cone((0, 0, 4.55), (0, 0, 4.7), 0.18, 0.18, 2, 8)         # collar
    B.cone((0, 0, 4.7), (0, 0, 4.95), 0.11, 0.26, 0, 8)         # cradle
    # four little scroll arms holding the lantern
    for k in range(4):
        a = k * math.pi / 2 + SQ
        o = Vector((math.cos(a), math.sin(a), 0))
        B.cone(Vector((0, 0, 4.6)) + o * 0.08, Vector((0, 0, 5.0)) + o * 0.32, 0.03, 0.03, 0, 4)
    B.cone((0, 0, 4.95), (0, 0, 5.05), 0.30, 0.30, 0, 4, SQ)    # lantern floor
    B.cone((0, 0, 5.05), (0, 0, 5.75), 0.24, 0.38, 1, 4, SQ)    # glass
    # corner bars
    for k in range(4):
        a = k * math.pi / 2 + SQ
        o = Vector((math.cos(a), math.sin(a), 0))
        B.cone(Vector((0, 0, 5.05)) + o * 0.24 * 1.03, Vector((0, 0, 5.75)) + o * 0.38 * 1.03,
               0.022, 0.022, 0, 4)
    B.cone((0, 0, 5.75), (0, 0, 5.85), 0.44, 0.44, 0, 4, SQ)    # roof rim
    B.cone((0, 0, 5.85), (0, 0, 6.15), 0.44, 0.06, 0, 4, SQ)    # roof
    B.cone((0, 0, 6.15), (0, 0, 6.3), 0.05, 0.02, 2, 6)         # finial
    B.ball((0, 0, 6.33), 0.06, 2, 1)
    BULBS["lantern"] = [godot((0, 0, 5.4))]
    return B.build("LampLantern", [mat("lamp_iron_green", (0.05, 0.11, 0.08), 0.6),
                                   glass_mat(),
                                   mat("lamp_gold", (0.72, 0.55, 0.18), 0.4)])


def make_cobra():
    B = LampBuilder(random.Random(2))
    # 0 pole grey, 1 glass, 2 dark grey head
    B.box((0, 0, 0.05 - SINK / 2), (0.7, 0.7, SINK + 0.1), 0)     # concrete-ish footing plate
    B.cone((0, 0, 0.1), (0, 0, 0.6), 0.22, 0.2, 0, 8)
    B.cone((0, 0, 0.6), (0, 0, 8.4), 0.17, 0.10, 0, 8)            # tapered pole
    # arm: a curve from the pole top going out along -Y
    pts = []
    for i in range(7):
        t = i / 6
        a = t * math.pi / 2
        # quarter circle of radius 1.0 then straight
        pts.append(Vector((0, -(1 - math.cos(a)) * 1.0, 8.4 + math.sin(a) * 1.0 * 0.6)))
    pts.append(Vector((0, -2.4, 9.05)))
    for p0, p1 in zip(pts, pts[1:]):
        B.cone(p0, p1, 0.08, 0.075, 0, 6)
    for p in pts[1:-1]:
        B.ball(p, 0.08, 0, 1)
    # head: a long low box with a slanted nose, glass underneath
    head = Vector((0, -2.75, 9.0))
    tiltm = Matrix.Rotation(math.radians(-6), 3, 'X')
    B.box(head, (0.5, 1.1, 0.26), 2, tiltm)
    B.box(head + Vector((0, -0.05, 0.16)), (0.38, 0.9, 0.08), 2, tiltm)
    B.box(head + Vector((0, 0.0, -0.15)), (0.4, 0.9, 0.06), 1, tiltm)   # glass lens
    BULBS["cobra"] = [godot(head + Vector((0, 0, -0.2)))]
    return B.build("LampCobra", [mat("lamp_pole_grey", (0.48, 0.5, 0.52), 0.5),
                                 glass_mat(),
                                 mat("lamp_head_grey", (0.2, 0.22, 0.24), 0.5)])


def make_twin():
    B = LampBuilder(random.Random(3))
    # 0 black iron, 1 glass globes, 2 brass
    B.cone((0, 0, -SINK), (0, 0, 0.3), 0.36, 0.34, 0, 8)
    B.cone((0, 0, 0.3), (0, 0, 0.5), 0.34, 0.2, 0, 8)
    B.cone((0, 0, 0.5), (0, 0, 4.4), 0.12, 0.08, 0, 8)
    B.cone((0, 0, 1.6), (0, 0, 1.72), 0.16, 0.16, 2, 8)
    B.cone((0, 0, 4.4), (0, 0, 4.55), 0.15, 0.15, 2, 8)
    # cross bar with little drops at the ends
    B.cone((-1.0, 0, 4.7), (1.0, 0, 4.7), 0.05, 0.05, 0, 6)
    B.cone((0, 0, 4.55), (0, 0, 4.95), 0.07, 0.05, 0, 6)
    B.ball((0, 0, 5.0), 0.09, 2, 1)
    # curly braces under the bar
    for s in (-1, 1):
        B.cone((0, 0, 4.25), (s * 0.55, 0, 4.66), 0.035, 0.035, 0, 4)
    bulbs = []
    for s in (-1, 1):
        x = s * 0.95
        B.cone((x, 0, 4.68), (x, 0, 4.92), 0.11, 0.13, 0, 8)       # cup
        B.ball((x, 0, 5.22), 0.3, 1, 2)                            # globe
        B.cone((x, 0, 5.5), (x, 0, 5.6), 0.08, 0.04, 2, 6)
        bulbs.append(godot((x, 0, 5.2)))
    BULBS["twin"] = bulbs
    return B.build("LampTwin", [mat("lamp_iron_black", (0.04, 0.04, 0.045), 0.55),
                                glass_mat(),
                                mat("lamp_brass", (0.65, 0.5, 0.22), 0.4)])


def make_post():
    B = LampBuilder(random.Random(4))
    # 0 dark grey metal, 1 glass
    B.cone((0, 0, -SINK), (0, 0, 0.25), 0.26, 0.24, 0, 8)
    B.cone((0, 0, 0.25), (0, 0, 2.7), 0.11, 0.1, 0, 8)
    B.cone((0, 0, 2.7), (0, 0, 2.8), 0.2, 0.2, 0, 8)
    B.cone((0, 0, 2.8), (0, 0, 3.25), 0.17, 0.17, 1, 8)          # glowing drum
    B.cone((0, 0, 3.25), (0, 0, 3.35), 0.24, 0.24, 0, 8)
    B.cone((0, 0, 3.35), (0, 0, 3.45), 0.24, 0.12, 0, 8)
    BULBS["post"] = [godot((0, 0, 3.02))]
    return B.build("LampPost", [mat("lamp_metal_dark", (0.16, 0.17, 0.18), 0.5),
                                glass_mat()])


LAMPS = [("Lantern", make_lantern), ("Cobra", make_cobra), ("Twin", make_twin),
         ("Post", make_post)]


def render_all(obs):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 1400, 900
    scene.view_settings.view_transform = 'Standard'
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    xs = [-4.5, -0.5, 3.5, 6.8]
    for ob, x in zip(obs, xs):
        ob.location = (x, 0, 0)
    obs[1].rotation_euler.z = math.radians(-90)   # show the Cobra's arm side-on
    bpy.context.view_layer.update()
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=40)
    me = bpy.data.meshes.new("_ground")
    bm.to_mesh(me)
    g = bpy.data.objects.new("_Ground", me)
    g.data.materials.append(mat("_ground", (0.3, 0.3, 0.32)))
    scene.collection.objects.link(g)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.6, radius2=0.45, depth=3.3,
                          matrix=Matrix.Translation((-7.5, -1, 1.65)))
    me = bpy.data.meshes.new("_chimp")
    bm.to_mesh(me)
    c = bpy.data.objects.new("_ChimpSize", me)
    c.data.materials.append(mat("_chimp", (0.35, 0.22, 0.13)))
    scene.collection.objects.link(c)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 32
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0, -21, 5.2)
    cam.rotation_euler = (math.radians(87), 0, 0)
    scene.camera = cam
    sun_d = bpy.data.lights.new("Sun", 'SUN')
    sun = bpy.data.objects.new("Sun", sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), math.radians(15), math.radians(-30))
    os.makedirs(RENDER_DIR, exist_ok=True)
    glass = bpy.data.materials["lamp_glass"].node_tree.nodes["Principled BSDF"]
    keys = {"Lantern": "lantern", "Cobra": "cobra", "Twin": "twin", "Post": "post"}
    pts = []
    for (name, _), ob in zip(LAMPS, obs):
        for gx, gy, gz in BULBS[keys[name]]:
            pts.append(ob.matrix_world @ Vector((gx, -gz, gy)))
    for mode in ("day", "night"):
        night = mode == "night"
        bg.inputs["Color"].default_value = (0.03, 0.04, 0.09, 1) if night else (0.55, 0.7, 0.9, 1)
        bg.inputs["Strength"].default_value = 0.5 if night else 0.6
        sun_d.energy = 0.05 if night else 3.0
        glass.inputs["Emission Strength"].default_value = 8.0 if night else 0.0
        for o in [o for o in scene.objects if o.name.startswith("_Bulb")]:
            bpy.data.objects.remove(o)
        if night:
            for i, p in enumerate(pts):
                ld = bpy.data.lights.new("_Bulb%d" % i, 'POINT')
                ld.energy = 900
                ld.color = (1.0, 0.8, 0.5)
                ld.shadow_soft_size = 0.2
                lo = bpy.data.objects.new("_Bulb%d" % i, ld)
                lo.location = p
                scene.collection.objects.link(lo)
        scene.render.filepath = os.path.join(RENDER_DIR, "street_lights_%s.png" % mode)
        bpy.ops.render.render(write_still=True)


def main():
    T.clear_scene()
    os.makedirs(GAME_DIR, exist_ok=True)
    obs = []
    for name, fn in LAMPS:
        ob = fn()
        obs.append(ob)
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        print("lamp %-8s tris %5d  size %s" % (name, tris, tuple(round(d, 2) for d in ob.dimensions)))
        T.export_glb(ob, os.path.join(GAME_DIR, "lamp_%s.glb" % name.lower()))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "street_lights.blend"))
    print("BULBS (Godot coords):", BULBS)
    if RENDER:
        render_all(obs)
    print("street lights done:", len(obs))


if __name__ == "__main__":
    main()
