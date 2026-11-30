"""Build the low-poly grass strips that fill the gap between each sidewalk's
outer edge and the house rows. Run inside Blender (Scripting tab > Run, or
exec(open(path).read()) in the Python console).

Everything is generated in Godot's CylinderTrack space (X = across the street,
Y up, cylinder axis along X) and converted to Blender's Z-up, so exporting the
"Grass" collection as glTF lands it exactly where it belongs when instanced
under CylinderTrack with an identity transform.
"""
import bpy, math, random, os
from mathutils import Matrix

REPO = "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/low-poly-quest-game"

# ---- tweakables ----------------------------------------------------------
INNER_X = 25.4      # outer edge of each sidewalk (Godot units)
OUTER_X = 44.0      # past the back of the houses
RADIUS = 40.7       # just under the sidewalk top (40.9), above house bases
SEGMENTS = 96       # around the cylinder
ROWS = 6            # across the strip
JITTER = 0.12       # bumpiness of inner verts
SEED = 7
LIGHT = (0.36, 0.62, 0.20, 1)
DARK = (0.25, 0.48, 0.14, 1)
SHOW_REFERENCE = True
TUFTS_PER_SIDE = 3500   # particle count on each strip
TUFT_SIZE = 1.0          # overall tuft scale
TUFT_SIZE_RANDOM = 0.5
TUFT_COLOR = (0.30, 0.56, 0.16, 1)
# ---------------------------------------------------------------------------

G2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

def gd(*v):
    """Godot tscn Transform3D(...) values -> Matrix (basis written as rows)."""
    return Matrix(((v[0], v[1], v[2], v[9]), (v[3], v[4], v[5], v[10]),
                   (v[6], v[7], v[8], v[11]), (0, 0, 0, 1)))

def collection(name):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    for ob in list(col.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    return col

def material(name, color):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 1.0
    m.diffuse_color = color
    m.use_backface_culling = False  # exported as doubleSided so thin blades show from both sides
    return m

def import_ref(col, fname, xform):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(REPO, "assets/world", fname))
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        for c in o.users_collection:
            c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None:
            o.matrix_world = G2B @ xform @ G2B.inverted() @ o.matrix_world
        o.hide_select = True

def strip(side, mats):
    rnd = random.Random(SEED + (side > 0))
    verts, faces, fmat = [], [], []
    xs = [INNER_X + (OUTER_X - INNER_X) * i / ROWS for i in range(ROWS + 1)]
    for i in range(SEGMENTS):
        a = 2 * math.pi * i / SEGMENTS
        for j, x in enumerate(xs):
            r = RADIUS + (0 if j == 0 else rnd.uniform(-JITTER, JITTER))
            jitter_a = 0 if j == 0 else rnd.uniform(-0.25, 0.25) * 2 * math.pi / SEGMENTS
            g = (side * x, r * math.cos(a + jitter_a), r * math.sin(a + jitter_a))
            verts.append((g[0], -g[2], g[1]))  # Godot -> Blender
    n = len(xs)
    for i in range(SEGMENTS):
        i2 = (i + 1) % SEGMENTS
        for j in range(ROWS):
            a, b, c, d = i * n + j, i * n + j + 1, i2 * n + j + 1, i2 * n + j
            tri = [(a, b, c), (a, c, d)] if (i + j) % 2 else [(a, b, d), (b, c, d)]
            for t in tri:
                faces.append(t if side > 0 else t[::-1])
                fmat.append(0 if rnd.random() < 0.6 else 1)
    me = bpy.data.meshes.new(f"grass_strip_{'right' if side > 0 else 'left'}")
    me.from_pydata(verts, [], faces)
    for m in mats:
        me.materials.append(m)
    for p, mi in zip(me.polygons, fmat):
        p.material_index = mi
        p.use_smooth = False
    me.validate()
    me.update()
    # point every face away from the cylinder axis so particles grow outward
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me)
    for f in bm.faces:
        c = f.calc_center_median()
        if f.normal.y * c.y + f.normal.z * c.z < 0:
            f.normal_flip()
    bm.to_mesh(me); bm.free()
    return me

# -------------------------------------------------------------------------
def make_tuft(col, mat):
    """A small cluster of jagged, flat-shaded blades (built along +Z, then turned to +X)."""
    rnd = random.Random(SEED * 31)
    verts, faces = [], []
    blades = 9
    for b in range(blades):
        ang = 2 * math.pi * b / blades + rnd.uniform(-0.4, 0.4)
        dist = rnd.uniform(0.02, 0.12)
        cx, cy = dist * math.cos(ang), dist * math.sin(ang)
        h = rnd.uniform(0.35, 0.8)                 # tallest tip
        w = rnd.uniform(0.022, 0.032)              # half-width: thin, straight-sided strip
        lean = rnd.uniform(0.08, 0.25)
        face_ang = ang + math.pi / 2 + rnd.uniform(-0.5, 0.5)
        fx, fy = math.cos(face_ang), math.sin(face_ang)
        lx, ly = math.cos(ang), math.sin(ang)

        def pt(u, v):
            t = v / h
            return (cx + fx * u + lx * lean * t, cy + fy * u + ly * lean * t, v)

        teeth = rnd.choice((2, 3, 3))
        shoulder = h * rnd.uniform(0.72, 0.82)     # where the straight sides end
        # top edge, left to right: shoulder, tip, notch, tip, ..., shoulder
        top = [(-w, shoulder)]
        for k in range(teeth):
            u_tip = -w + (2 * w) * (k + 0.5) / teeth + rnd.uniform(-0.15, 0.15) * w
            top.append((u_tip, h * rnd.uniform(0.9, 1.0)))
            if k < teeth - 1:
                u_notch = -w + (2 * w) * (k + 1) / teeth
                top.append((u_notch, shoulder + (h - shoulder) * rnd.uniform(0.15, 0.35)))
        top.append((w, shoulder))
        i = len(verts)
        verts += [pt(-w, 0), pt(w, 0)] + [pt(u, v) for u, v in top]
        left, right = i + 2, i + 1 + len(top)
        faces += [(i, i + 1, right), (i, right, left)]          # rectangular body
        t0 = i + 2                                               # index of top[0]
        for k in range(1, len(top) - 1, 2):                      # one triangle per point
            faces.append((t0 + k - 1, t0 + k + 1, t0 + k))
        # fill the strip between the shoulders and the notches
        faces.append(tuple([left] + [t0 + k for k in range(2, len(top) - 1, 2)] + [right]))
    # hair instances point their local +X along the surface normal
    verts = [(z, y, -x) for x, y, z in verts]
    me = bpy.data.meshes.new("grass_tuft")
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    me.update()
    ob = bpy.data.objects.new("GrassTuft", me)
    col.objects.link(ob)
    ob.hide_render = True
    ob.location = (0, 0, -200)  # keep the source out of the way
    return ob

def add_tufts(ob, tuft, side):
    mod = ob.modifiers.new("Tufts", 'PARTICLE_SYSTEM')
    ps = mod.particle_system
    ps.seed = SEED + (side > 0)
    st = ps.settings
    st.name = f"tufts_{'R' if side > 0 else 'L'}"
    st.type = 'HAIR'
    st.count = TUFTS_PER_SIDE
    st.hair_length = 1.0
    st.emit_from = 'FACE'
    st.use_emit_random = True
    st.distribution = 'RAND'
    st.render_type = 'OBJECT'
    st.instance_object = tuft
    st.use_rotation_instance = True
    st.particle_size = TUFT_SIZE
    st.size_random = TUFT_SIZE_RANDOM
    st.use_advanced_hair = True
    st.use_rotations = True
    st.rotation_mode = 'NOR'
    st.phase_factor_random = 2.0
    st.rotation_factor_random = 0.08
    st.display_percentage = 100

if SHOW_REFERENCE and bpy.data.collections.get("Reference") is None:
    ref = collection("Reference")
    rot = gd(-4.371139e-08, -1, 0, 1, -4.371139e-08, 0, 0, 0, 1, 0, 0, 0)
    road = gd(-2.447838e-07, 5.6000004, -1.7770515e-07, -8.4703295e-22, -2.4478373e-07, -4.06542,
              -5.6000004, -2.447838e-07, 7.7677385e-15, 0, 0, 0)
    import_ref(ref, "videogame_cylinder_road.glb", rot @ road)
    import_ref(ref, "left_side_houses.glb",
               gd(-2.491549e-07, 0, -5.7, 0, 5.7, 0, 5.7, 0, -2.491549e-07, 11, 0, 0))
    import_ref(ref, "right_side_houses.glb",
               gd(-2.491549e-07, 0, -5.7, 0, 5.7, 0, 5.7, 0, -2.491549e-07, -11, 0, 0))

grass = collection("Grass")
src = collection("GrassSource")
mats = [material("grass_light", LIGHT), material("grass_dark", DARK)]
tuft = make_tuft(src, material("grass_tuft", TUFT_COLOR))
for side in (-1, 1):
    ob = bpy.data.objects.new(f"GrassStrip_{'R' if side > 0 else 'L'}", strip(side, mats))
    grass.objects.link(ob)
    add_tufts(ob, tuft, side)

for o in bpy.context.selected_objects:
    o.select_set(False)
print("Grass built")


# -------------------------------------------------------------------------
def export_grass(path=os.path.join(REPO, "assets/world/grass_strips.gltf"), cull_under_houses=True):
    """Bake the tuft particles into real geometry and export one glTF (Separate).

    glTF can't store particle systems, so every tuft instance is copied into a
    single mesh with the strips. Tufts that have a house straight above them
    (ray cast outward from the cylinder) are skipped, since they're never seen.
    Run make_grass.py first, then call export_grass() in the Python console.
    """
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()

    bvh = None
    ref = bpy.data.collections.get("Reference")
    if cull_under_houses and ref:
        hv, hf = [], []
        for o in ref.all_objects:
            if o.type != 'MESH' or "house" not in o.name.lower():
                continue
            mw = o.matrix_world
            base = len(hv)
            hv += [mw @ v.co for v in o.data.vertices]
            hf += [[base + i for i in p.vertices] for p in o.data.polygons]
        if hf:
            bvh = BVHTree.FromPolygons(hv, hf)

    strips = list(bpy.data.collections["Grass"].objects)
    verts, faces, fmats = [], [], []
    names = [m.name for m in strips[0].data.materials] + ["grass_tuft"]
    for ob in strips:
        base = len(verts)
        verts += [ob.matrix_world @ v.co for v in ob.data.vertices]
        for p in ob.data.polygons:
            faces.append([base + i for i in p.vertices]); fmats.append(p.material_index)

    tuft = bpy.data.objects["GrassTuft"]
    tv = [v.co.copy() for v in tuft.data.vertices]
    tf = [list(p.vertices) for p in tuft.data.polygons]
    kept = skipped = 0
    for inst in dg.object_instances:
        if not inst.is_instance or inst.parent is None or inst.parent.original not in strips:
            continue
        m = inst.matrix_world.copy()
        root = m.translation
        out = m.to_3x3().col[0].normalized()        # tuft "up" (+X) = surface normal
        if bvh is not None:
            hit = bvh.ray_cast(root + out * 0.05, out, 40.0)
            if hit[0] is not None:
                skipped += 1
                continue
        base = len(verts)
        verts += [m @ v for v in tv]
        for f in tf:
            faces.append([base + i for i in f]); fmats.append(2)
        kept += 1

    me = bpy.data.meshes.get("grass_strips") or bpy.data.meshes.new("grass_strips")
    me.clear_geometry()
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.materials.clear()
    for n in names:
        me.materials.append(bpy.data.materials[n])
    for p, mi in zip(me.polygons, fmats):
        p.material_index = mi
        p.use_smooth = False
    me.update()

    col = collection("GrassExport")
    ob = bpy.data.objects.new("GrassStrips", me)
    col.objects.link(ob)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLTF_SEPARATE', use_selection=True,
                              export_yup=True, export_apply=True, export_materials='EXPORT')
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    col.hide_viewport = True
    print(f"Exported {path}: {kept} tufts kept, {skipped} under houses skipped, {tris} triangles")
