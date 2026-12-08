"""Build the low-poly bush variants, save bushes.blend and export one .glb per
bush into the Godot project (low-poly-quest-game/assets/objects/bushes/).

Same style and helpers as the trees (../trees/make_trees.py): lumpy,
flat-shaded icospheres, flat colours, seeded random so re-runs match.

Run headless (from anywhere):
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_bushes.py
Optional `-- --render` also renders renders/all_bushes.png.

The bushes:
  * BushRound     - dense round leafy bush, a few stems showing at the base
  * BushFlowering - round bush dotted with pink flowers
  * BushTall      - upright oval bush (privet / boxwood), dark green
  * BushShrub     - wild, spiky, olive shrub with pointy sprays
  * BushHedge     - a 5 m long trimmed hedge block, for lining a sidewalk

Origin = centre of the bush's footprint on the ground; the bottom sinks
~0.3 m below it so it sits nicely on the curved road / grass.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/bushes"
sys.path.insert(0, os.path.join(HERE, "..", "trees"))
import make_trees as T                     # noqa: E402  (Builder, mat, leaf, tilt)
from make_trees import Builder, mat, leaf  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
GAME_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "low-poly-quest-game",
                                         "assets", "objects", "bushes"))
RENDER_DIR = os.path.join(HERE, "renders")
SEEDS = {"Round": 4, "Flowering": 9, "Tall": 2, "Shrub": 6, "Hedge": 1}
SINK = 0.3


def in_ellipsoid(rng, rad, lo=0.0, hi=1.0):
    while True:
        q = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        if lo <= q.length <= hi:
            return Vector((q.x * rad.x, q.y * rad.y, q.z * rad.z))


def leafy_mass(B, rng, centre, rad, n, blob_r, flat=0.85):
    """A rounded mass of leaf blobs filling an ellipsoid."""
    for i in range(n):
        p = centre + in_ellipsoid(rng, rad, 0.35 if i % 3 else 0.0, 0.9)
        r = blob_r * rng.uniform(0.8, 1.2)
        B.blob(p, (r, r * rng.uniform(0.85, 1.1), r * flat), leaf(rng))


def stems(B, rng, n, spread, height):
    for _ in range(n):
        phi = rng.uniform(0, math.tau)
        top = Vector((math.cos(phi) * spread * rng.uniform(0.3, 1), math.sin(phi) * spread * rng.uniform(0.3, 1),
                      height * rng.uniform(0.7, 1)))
        B.cone((0, 0, -SINK), top, 0.07, 0.03, 0, 4)


def make_round():
    rng = random.Random(SEEDS["Round"])
    B = Builder(rng)
    stems(B, rng, 5, 0.7, 0.8)
    leafy_mass(B, rng, Vector((0, 0, 1.0)), Vector((1.3, 1.3, 0.8)), 28, 0.6)
    return B.build("BushRound", [mat("bush_stem", (0.16, 0.12, 0.09)),
                                 mat("bush_leaf_a", (0.13, 0.30, 0.09)),
                                 mat("bush_leaf_b", (0.18, 0.37, 0.11)),
                                 mat("bush_leaf_c", (0.10, 0.24, 0.07))])


def make_flowering():
    rng = random.Random(SEEDS["Flowering"])
    B = Builder(rng)
    stems(B, rng, 4, 0.6, 0.7)
    leafy_mass(B, rng, Vector((0, 0, 0.95)), Vector((1.25, 1.15, 0.75)), 16, 0.7)
    # dot flowers over the outside: ray-cast toward the middle and sit on the hit
    tree = BVHTree.FromPolygons([tuple(v) for v in B.verts], B.faces)
    centre = Vector((0, 0, 0.95))
    placed = 0
    for _ in range(400):
        if placed >= 34:
            break
        d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.15, 1))).normalized()
        start = centre + d * 4
        hit, _n, _i, _dist = tree.ray_cast(start, -d)
        if hit is None:
            continue
        r = rng.uniform(0.13, 0.19)
        B.blob(hit + d * 0.05, (r, r, r * 0.8), rng.choice((4, 4, 5)), 0, 0.15)
        B.blob(hit + d * 0.12, (r * 0.4, r * 0.4, r * 0.4), 6, 0, 0.1)   # yellow centre
        placed += 1
    return B.build("BushFlowering", [mat("bush_stem", (0.16, 0.12, 0.09)),
                                     mat("flower_leaf_a", (0.12, 0.28, 0.09)),
                                     mat("flower_leaf_b", (0.16, 0.34, 0.11)),
                                     mat("flower_leaf_c", (0.09, 0.22, 0.07)),
                                     mat("flower_pink", (0.90, 0.35, 0.55)),
                                     mat("flower_light", (0.98, 0.62, 0.75)),
                                     mat("flower_middle", (0.98, 0.82, 0.20))])


def make_tall():
    rng = random.Random(SEEDS["Tall"])
    B = Builder(rng)
    stems(B, rng, 3, 0.35, 0.8)
    leafy_mass(B, rng, Vector((0, 0, 1.75)), Vector((0.85, 0.85, 1.45)), 22, 0.62, 0.95)
    return B.build("BushTall", [mat("bush_stem", (0.16, 0.12, 0.09)),
                                mat("tall_leaf_a", (0.07, 0.19, 0.08)),
                                mat("tall_leaf_b", (0.10, 0.25, 0.10)),
                                mat("tall_leaf_c", (0.06, 0.15, 0.06))])


def make_shrub():
    """Spiky sprays fanning up and out from the base (juniper / wild shrub)."""
    rng = random.Random(SEEDS["Shrub"])
    B = Builder(rng)
    for i in range(44):
        phi = rng.uniform(0, math.tau)
        elev = math.radians(rng.uniform(35, 85))
        d = Vector((math.cos(phi) * math.cos(elev), math.sin(phi) * math.cos(elev), math.sin(elev)))
        L = rng.uniform(1.1, 2.0) * (1.15 - 0.35 * math.sin(elev))
        base = Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), -0.1))
        c = base + d * L * 0.55
        w = rng.uniform(0.17, 0.25)
        B.blob(c, (L * 0.55, w, w * 0.8), leaf(rng), 0, 0.12, d)
    # a few rounder clumps in the middle so it isn't see-through
    leafy_mass(B, rng, Vector((0, 0, 0.45)), Vector((0.6, 0.6, 0.35)), 5, 0.55)
    return B.build("BushShrub", [mat("bush_stem", (0.16, 0.12, 0.09)),
                                 mat("shrub_leaf_a", (0.17, 0.25, 0.09)),
                                 mat("shrub_leaf_b", (0.22, 0.31, 0.11)),
                                 mat("shrub_leaf_c", (0.13, 0.20, 0.07))])


def make_hedge():
    """Trimmed hedge: a lumpy box along X, 5 m long."""
    rng = random.Random(SEEDS["Hedge"])
    B = Builder(rng)
    L, W, H = 5.0, 1.4, 1.8
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    for v in bm.verts:
        co = Vector((v.co.x * L, v.co.y * W, (v.co.z + 0.5) * (H + SINK) - SINK))
        if co.z > -SINK + 0.05:
            co += Vector((rng.uniform(-0.06, 0.06), rng.uniform(-0.08, 0.08), rng.uniform(-0.06, 0.06)))
        v.co = co
    B._take(bm, 1)
    # leafy lumps poking out of the top and sides so it isn't a plain box
    for _ in range(60):
        x = rng.uniform(-L / 2 + 0.3, L / 2 - 0.3)
        side = rng.random()
        if side < 0.5:
            p = Vector((x, rng.uniform(-W / 2, W / 2) * 0.8, H - 0.05))
        else:
            p = Vector((x, (W / 2 - 0.05) * (1 if side < 0.75 else -1), rng.uniform(0.4, H - 0.3)))
        r = rng.uniform(0.3, 0.45)
        B.blob(p, (r * 1.3, r, r * 0.75), leaf(rng), 1, 0.15)
    return B.build("BushHedge", [mat("bush_stem", (0.16, 0.12, 0.09)),
                                 mat("hedge_leaf_a", (0.11, 0.27, 0.09)),
                                 mat("hedge_leaf_b", (0.15, 0.33, 0.11)),
                                 mat("hedge_leaf_c", (0.09, 0.21, 0.07))])


BUSHES = [("Round", make_round), ("Flowering", make_flowering), ("Tall", make_tall),
          ("Shrub", make_shrub), ("Hedge", make_hedge)]


def render_all(obs):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 32
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 2400, 900
    scene.view_settings.view_transform = 'Standard'
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.70, 0.90, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    xs = [-10.5, -6.0, -2.0, 2.2, 8.6]
    for ob, x in zip(obs, xs):
        ob.location = (x, 0, 0)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=40)
    me = bpy.data.meshes.new("_ground")
    bm.to_mesh(me)
    g = bpy.data.objects.new("_Ground", me)
    g.data.materials.append(mat("_ground", (0.35, 0.45, 0.22)))
    scene.collection.objects.link(g)
    bm = bmesh.new()   # 3.3 m stand-in for the chimp
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.6, radius2=0.45, depth=3.3,
                          matrix=Matrix.Translation((5.0, 2.5, 1.65)))
    me = bpy.data.meshes.new("_chimp")
    bm.to_mesh(me)
    c = bpy.data.objects.new("_ChimpSize", me)
    c.data.materials.append(mat("_chimp", (0.35, 0.22, 0.13)))
    scene.collection.objects.link(c)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 35
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (-0.8, -22, 3.2)
    cam.rotation_euler = (math.radians(85), 0, 0)
    scene.camera = cam
    sun_d = bpy.data.lights.new("Sun", 'SUN')
    sun_d.energy = 3.0
    sun = bpy.data.objects.new("Sun", sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), math.radians(15), math.radians(-30))
    os.makedirs(RENDER_DIR, exist_ok=True)
    scene.render.filepath = os.path.join(RENDER_DIR, "all_bushes.png")
    bpy.ops.render.render(write_still=True)


def main():
    T.clear_scene()
    os.makedirs(GAME_DIR, exist_ok=True)
    obs = []
    for name, fn in BUSHES:
        ob = fn()
        obs.append(ob)
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        print("bush %-10s tris %5d  size %s" % (name, tris, tuple(round(d, 1) for d in ob.dimensions)))
        T.export_glb(ob, os.path.join(GAME_DIR, "bush_%s.glb" % name.lower()))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "bushes.blend"))
    if RENDER:
        render_all(obs)
    print("bushes done:", len(obs))


if __name__ == "__main__":
    main()
