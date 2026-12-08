"""Build the 4 low-poly tree variants, save trees.blend and export one .glb
per tree into the Godot project (low-poly-quest-game/assets/objects/trees/).

Run headless (from anywhere):
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_trees.py
Optional `-- --render` also renders renders/all_trees.png.

The trees (one per reference photo):
  * TreeAsh     - leafy broadleaf with an irregular, slightly lop-sided crown
  * TreeNorfolk - Norfolk Island pine: straight trunk, flat tiers of
                  branches with "bottle brush" foliage that turns up at the tips
  * TreeFir     - tall forest pine/fir: long bare reddish trunk, narrow
                  dark crown in the top half
  * TreeOak     - big spreading oak: thick short trunk, heavy limbs, wide
                  bright yellow-green dome

Conventions (Blender, Z up, metres, WORLD scale: the chimp is ~3.3 m tall in
the street, doors are ~8 m tall, house roofs ~20-25 m):
  * Each tree is ONE mesh object "Tree<Name>" with its ORIGIN at the base of
    the trunk on the ground. The trunk goes 0.6 m below the origin so it still
    looks planted on a slope or the curved road.
  * Flat colours only (bark + 3 leaf shades), flat shaded, no textures, so
    the .glb files are tiny. Everything is random but seeded, so a re-run
    gives exactly the same trees. Change SEEDS to get a different-looking one.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/trees"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
GAME_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "low-poly-quest-game",
                                         "assets", "objects", "trees"))
RENDER_DIR = os.path.join(HERE, "renders")
SEEDS = {"Ash": 11, "Norfolk": 7, "Fir": 5, "Oak": 3}
SINK = 0.6           # trunk goes this far below the origin
UP = Vector((0, 0, 1))

# ---- materials ---------------------------------------------------------------
_mats = {}


def mat(name, color, rough=0.9):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*color, 1)
    _mats[name] = m
    return m


# ---- mesh builder ------------------------------------------------------------
class Builder:
    """Collects low-poly pieces (cones + jittered icospheres) into one mesh."""

    def __init__(self, rng):
        self.rng = rng
        self.verts, self.faces, self.fmat = [], [], []

    def _take(self, bm, mi):
        off = len(self.verts)
        bm.verts.index_update()
        self.verts += [v.co.copy() for v in bm.verts]
        for f in bm.faces:
            self.faces.append([off + v.index for v in f.verts])
            self.fmat.append(mi)
        bm.free()

    def cone(self, p0, p1, r0, r1, mi=0, sides=6):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        L = d.length
        if L < 1e-4:
            return
        rot = d.normalized().to_track_quat('Z', 'Y').to_matrix().to_4x4()
        spin = Matrix.Rotation(self.rng.uniform(0, math.tau), 4, 'Z')
        M = Matrix.Translation(p0 + d / 2) @ rot @ spin
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides,
                              radius1=r0, radius2=max(r1, 0.01), depth=L, matrix=M)
        self._take(bm, mi)

    def blob(self, c, size, mi, subdiv=1, jitter=0.16, along=None):
        """Lumpy low-poly ball. size = (x, y, z) radii; if `along` is given the
        local X axis points along that direction (for elongated pads)."""
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
        if along is not None:
            rot = Vector(along).normalized().to_track_quat('X', 'Z').to_matrix()
        else:
            rot = Matrix.Rotation(self.rng.uniform(0, math.tau), 3, 'Z')
        sx, sy, sz = size
        for v in bm.verts:
            k = 1 + self.rng.uniform(-jitter, jitter)
            co = Vector((v.co.x * sx * k, v.co.y * sy * k, v.co.z * sz * k))
            v.co = rot @ co + Vector(c)
        self._take(bm, mi)

    def build(self, name, mats):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in self.verts], [], self.faces)
        for m in mats:
            me.materials.append(m)
        for poly, mi in zip(me.polygons, self.fmat):
            poly.material_index = mi
            poly.use_smooth = False
        me.validate()
        me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def basis(d):
    d = d.normalized()
    u = d.cross(UP if abs(d.z) < 0.95 else Vector((1, 0, 0))).normalized()
    return u, d.cross(u).normalized()


def tilt(d, angle, phi):
    """Rotate direction d away from itself by `angle`, around azimuth phi."""
    u, v = basis(d)
    return (d * math.cos(angle) + (u * math.cos(phi) + v * math.sin(phi)) * math.sin(angle)).normalized()


def leaf(rng, n=3):
    return rng.randrange(1, n + 1)


# ---- broadleaf (ash + oak) ---------------------------------------------------
def grow(B, rng, start, d, length, radius, depth, P):
    """Recursive limb. Clumps of leaves at the tips and along the last forks."""
    # gentle bend: two segments
    mid_d = tilt(d, rng.uniform(0, P["wiggle"]), rng.uniform(0, math.tau))
    mid = start + mid_d * length * 0.5
    end_d = (d + Vector((0, 0, P["up"])) + Vector((d.x, d.y, 0)) * P["out"]).normalized()
    end_d = tilt(end_d, rng.uniform(0, P["wiggle"]), rng.uniform(0, math.tau))
    end = mid + end_d * length * 0.5
    end.z = max(end.z, P["min_z"])
    r_end = radius * P["taper"]
    sides = 6 if radius > 0.35 else 5 if radius > 0.12 else 4
    B.cone(start, mid, radius, (radius + r_end) / 2, 0, sides)
    B.cone(mid, end, (radius + r_end) / 2, r_end, 0, sides)
    if depth <= P["leaf_depth"]:
        cr = P["clump"] * rng.uniform(0.8, 1.2) * (1.0 if depth == 0 else 0.85)
        B.blob(end, (cr, cr * rng.uniform(0.85, 1.1), cr * P["flat"]), leaf(rng))
        for _ in range(P["satellites"] if depth == 0 else 1):
            off = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.4, 0.6)))
            sr = cr * rng.uniform(0.55, 0.8)
            B.blob(end + off * cr * 0.8, (sr, sr, sr * P["flat"]), leaf(rng))
    if depth == 0:
        return
    n = rng.choice(P["children"])
    phi0 = rng.uniform(0, math.tau)
    for i in range(n):
        a = math.radians(rng.uniform(*P["spread"]))
        nd = tilt(end_d, a, phi0 + i * math.tau / n + rng.uniform(-0.4, 0.4))
        grow(B, rng, end, nd, length * rng.uniform(*P["decay"]), r_end, depth - 1, P)


def make_ash():
    rng = random.Random(SEEDS["Ash"])
    B = Builder(rng)
    # slightly leaning, slightly curved trunk (like the photo)
    p = [Vector((0, 0, -SINK)), Vector((0.05, 0, 2.2)), Vector((0.25, 0.05, 4.6)),
         Vector((0.35, 0.0, 7.0))]
    r = [0.62, 0.52, 0.46, 0.38]
    B.cone(Vector((0, 0, -SINK)), Vector((0, 0, 0.6)), 0.85, 0.55, 0, 7)   # root flare
    for i in range(3):
        B.cone(p[i], p[i + 1], r[i], r[i + 1], 0, 7)
    P = dict(wiggle=0.25, up=0.45, out=0.05, taper=0.66, leaf_depth=2, clump=1.75,
             satellites=2, flat=0.85, children=(2, 2, 3), spread=(18, 36),
             decay=(0.7, 0.84), min_z=3.0)
    grow(B, rng, p[3], Vector((0.05, 0, 1)), 3.8, 0.38, 4, P)          # leader
    # side limbs off the trunk, the big one low on the left like the photo
    limbs = [(3.6, (-1.0, 0.15, 0.5), 3.6, 0.30, 3),
             (4.6, (0.9, -0.3, 0.8), 3.0, 0.26, 3),
             (5.6, (-0.2, 1.0, 0.9), 3.0, 0.24, 3),
             (6.2, (0.3, -1.0, 0.9), 3.0, 0.22, 2)]
    for z, d, L, rad, dep in limbs:
        start = Vector((0.06 * z, 0, z))
        grow(B, rng, start, Vector(d).normalized(), L, rad, dep, P)
    # fill the middle of the crown so it reads as one tall oval mass
    centre, rad = Vector((0.2, 0, 11.0)), Vector((4.6, 4.6, 5.8))
    for _ in range(14):
        while True:
            q = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
            if 0.3 < q.length < 0.85:
                break
        cr = rng.uniform(1.7, 2.3)
        B.blob(centre + Vector((q.x * rad.x, q.y * rad.y, q.z * rad.z)), (cr, cr, cr * 0.85),
               leaf(rng))
    return B.build("TreeAsh", [mat("ash_bark", (0.15, 0.13, 0.11)),
                               mat("ash_leaf_a", (0.09, 0.20, 0.07)),
                               mat("ash_leaf_b", (0.12, 0.26, 0.09)),
                               mat("ash_leaf_c", (0.07, 0.16, 0.06))])


def make_oak():
    rng = random.Random(SEEDS["Oak"])
    B = Builder(rng)
    B.cone(Vector((0, 0, -SINK)), Vector((0, 0, 1.3)), 1.9, 1.05, 0, 8)   # root flare
    B.cone(Vector((0, 0, 0.8)), Vector((0.1, 0, 4.4)), 1.1, 0.85, 0, 8)
    P = dict(wiggle=0.3, up=0.18, out=0.12, taper=0.62, leaf_depth=1, clump=2.2,
             satellites=2, flat=0.72, children=(2, 2, 3), spread=(20, 40),
             decay=(0.66, 0.8), min_z=5.0)
    n = 6
    phi0 = rng.uniform(0, math.tau)
    for i in range(n):
        phi = phi0 + i * math.tau / n + rng.uniform(-0.3, 0.3)
        elev = math.radians(rng.uniform(28, 48))
        d = Vector((math.cos(phi) * math.cos(elev), math.sin(phi) * math.cos(elev), math.sin(elev)))
        start = Vector((0.1, 0, rng.uniform(3.6, 4.4)))
        grow(B, rng, start, d, rng.uniform(4.3, 5.0), 0.62, 3, P)
    # a central upright limb so the dome has a top
    grow(B, rng, Vector((0.1, 0, 4.2)), Vector((0, 0.1, 1)).normalized(), 4.0, 0.5, 3, P)
    return B.build("TreeOak", [mat("oak_bark", (0.14, 0.11, 0.09)),
                               mat("oak_leaf_a", (0.34, 0.53, 0.11)),
                               mat("oak_leaf_b", (0.44, 0.62, 0.15)),
                               mat("oak_leaf_c", (0.26, 0.43, 0.09))])


# ---- Norfolk Island pine -----------------------------------------------------
def make_norfolk():
    rng = random.Random(SEEDS["Norfolk"])
    B = Builder(rng)
    H = 24.0
    pts = [(-SINK, 0.48), (6, 0.40), (13, 0.28), (19, 0.17), (H, 0.05)]
    for (z0, r0), (z1, r1) in zip(pts, pts[1:]):
        B.cone((0, 0, z0), (0, 0, z1), r0, r1, 0, 6)
    z, tier = 4.0, 0
    while z < H - 1.4:
        t = (z - 4.0) / (H - 1.4 - 4.0)
        L = 6.2 * (1 - t) ** 0.95 + 0.9
        tr = 0.05 + 0.25 * (1 - z / H)
        nb = 5
        a0 = tier * math.radians(37)
        for i in range(nb):
            phi = a0 + i * math.tau / nb + rng.uniform(-0.15, 0.15)
            h = Vector((math.cos(phi), math.sin(phi), 0))
            p0 = Vector((0, 0, z))
            p1 = p0 + h * L * 0.62 + Vector((0, 0, -0.06 * L))      # out, sag a bit
            p2 = p1 + (h + Vector((0, 0, 0.45))).normalized() * L * 0.42   # tip turns up
            br = max(0.05, tr * 0.45)
            B.cone(p0, p1, br, br * 0.7, 0, 4)
            B.cone(p1, p2, br * 0.7, br * 0.35, 0, 4)
            pw = 0.45 + 0.08 * L
            mi = leaf(rng)
            # bottle-brush pads hugging the branch
            if L > 2.0:
                c1 = p0 + (p1 - p0) * 0.62
                B.blob(c1, ((p1 - p0).length * 0.42, pw, pw * 0.62), mi, 0, 0.12, p1 - p0)
            c2 = p1 + (p2 - p1) * 0.5
            B.blob(c2, ((p2 - p1).length * 0.62, pw * 0.9, pw * 0.6), mi, 0, 0.12, p2 - p1)
            B.blob(p2, (pw * 0.55, pw * 0.55, pw * 0.75), leaf(rng), 0, 0.12)
        z += 1.5 - 0.35 * t
        tier += 1
    # pointed top tuft
    B.blob((0, 0, H - 0.6), (0.55, 0.55, 1.4), 1, 0, 0.1)
    B.blob((0, 0, H - 1.6), (0.9, 0.9, 0.7), 2, 0, 0.1)
    return B.build("TreeNorfolk", [mat("norfolk_bark", (0.22, 0.16, 0.12)),
                                   mat("norfolk_leaf_a", (0.20, 0.33, 0.11)),
                                   mat("norfolk_leaf_b", (0.26, 0.39, 0.13)),
                                   mat("norfolk_leaf_c", (0.16, 0.27, 0.09))])


# ---- tall forest fir/pine ----------------------------------------------------
def make_fir():
    rng = random.Random(SEEDS["Fir"])
    B = Builder(rng)
    H = 30.0
    pts = [(-SINK, 0.72), (6, 0.58), (14, 0.44), (22, 0.28), (H, 0.06)]
    for (z0, r0), (z1, r1) in zip(pts, pts[1:]):
        B.cone((0, 0, z0), (0, 0, z1), r0, r1, 0, 6)
    # a few bare dead stubs on the lower trunk
    for _ in range(7):
        z = rng.uniform(5, 12)
        phi = rng.uniform(0, math.tau)
        d = Vector((math.cos(phi), math.sin(phi), rng.uniform(-0.25, 0.1))).normalized()
        p0 = Vector((0, 0, z))
        B.cone(p0, p0 + d * rng.uniform(0.8, 2.2), 0.07, 0.02, 0, 4)
    z0, z1 = 12.0, H - 1.2
    z = z0
    while z < z1:
        t = (z - z0) / (z1 - z0)
        R = (4.0 * (1 - t) ** 0.9 + 0.5) * (0.8 + 0.3 * math.sin(t * math.pi))
        R *= rng.uniform(0.85, 1.15)
        n = max(3, int(4 + 4 * (1 - t)))
        phi0 = rng.uniform(0, math.tau)
        for i in range(n):
            phi = phi0 + i * math.tau / n + rng.uniform(-0.35, 0.35)
            dist = R * rng.uniform(0.4, 0.85)
            s = max(0.6, R * rng.uniform(0.32, 0.45))
            c = Vector((math.cos(phi) * dist, math.sin(phi) * dist, z - 0.15 * dist))
            # short branch to the clump so it doesn't float
            B.cone((0, 0, z + 0.2), c, 0.09, 0.04, 0, 4)
            B.blob(c, (s * 1.2, s * rng.uniform(0.8, 1.0), s * 0.7), leaf(rng), 1, 0.2,
                   Vector((c.x, c.y, -0.3 * dist)))
        # inner clump so the trunk doesn't show through the crown
        B.blob((0, 0, z), (R * 0.4 + 0.5, R * 0.4 + 0.5, 0.8), leaf(rng), 1, 0.15)
        z += rng.uniform(0.8, 1.05) - 0.25 * t
    B.blob((0, 0, H - 0.9), (0.55, 0.55, 1.5), 1, 1, 0.12)
    B.blob((0, 0, H - 2.2), (1.0, 1.0, 1.0), 2, 1, 0.15)
    return B.build("TreeFir", [mat("fir_bark", (0.28, 0.14, 0.08)),
                               mat("fir_leaf_a", (0.09, 0.21, 0.13)),
                               mat("fir_leaf_b", (0.12, 0.27, 0.15)),
                               mat("fir_leaf_c", (0.07, 0.17, 0.10))])


# ---- scene, export, render ---------------------------------------------------
TREES = [("Ash", make_ash), ("Norfolk", make_norfolk), ("Fir", make_fir), ("Oak", make_oak)]


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras):
        for item in list(coll):
            coll.remove(item)


def export_glb(ob, path):
    keep = ob.location.copy()
    ob.location = (0, 0, 0)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True,
                              export_yup=True, export_apply=True, export_materials='EXPORT')
    ob.location = keep
    bpy.context.view_layer.update()


def render_all(obs):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 32
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 2400, 1100
    scene.view_settings.view_transform = 'Standard'
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.70, 0.90, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    xs = [-27, -9, 7, 25]
    for ob, x in zip(obs, xs):
        ob.location = (x, 0, 0)
    # ground + a 3.3 m stand-in for the chimp, so the size is clear
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=80)
    me = bpy.data.meshes.new("_ground")
    bm.to_mesh(me)
    g = bpy.data.objects.new("_Ground", me)
    g.data.materials.append(mat("_ground", (0.35, 0.45, 0.22)))
    scene.collection.objects.link(g)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.6, radius2=0.45, depth=3.3,
                          matrix=Matrix.Translation((-16.5, -6, 1.65)))
    me = bpy.data.meshes.new("_chimp")
    bm.to_mesh(me)
    c = bpy.data.objects.new("_ChimpSize", me)
    c.data.materials.append(mat("_chimp", (0.35, 0.22, 0.13)))
    scene.collection.objects.link(c)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 35
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0, -78, 15)
    cam.rotation_euler = (math.radians(88), 0, 0)
    scene.camera = cam
    sun_d = bpy.data.lights.new("Sun", 'SUN')
    sun_d.energy = 3.0
    sun = bpy.data.objects.new("Sun", sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), math.radians(15), math.radians(-30))
    os.makedirs(RENDER_DIR, exist_ok=True)
    scene.render.filepath = os.path.join(RENDER_DIR, "all_trees.png")
    bpy.ops.render.render(write_still=True)


def main():
    clear_scene()
    os.makedirs(GAME_DIR, exist_ok=True)
    obs = []
    for name, fn in TREES:
        ob = fn()
        obs.append(ob)
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        print("tree %-8s tris %6d  size %s" % (name, tris, tuple(round(d, 1) for d in ob.dimensions)))
        export_glb(ob, os.path.join(GAME_DIR, "tree_%s.glb" % name.lower()))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "trees.blend"))
    if RENDER:
        render_all(obs)
    print("trees done:", len(obs))


if __name__ == "__main__":
    main()
