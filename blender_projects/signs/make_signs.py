"""Build the 12 low-poly shop signs that go above the house doors, save
signs.blend and export one .glb per sign into the Godot project
(low-poly-quest-game/assets/objects/signs/).

Run headless (from anywhere):
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_signs.py
Optional `-- --render` also renders renders/all_signs.png.

Conventions (Blender, Z up, metres, WORLD scale: the chimp is ~3.3 m tall in
the street and the doors are ~6.5 m wide x 8 m tall, first floor windows start
at ~11.7 m):
  * Each sign is an empty "Sign_<Name>" with its parts parented under it.
  * Its ORIGIN is the middle of the top edge of the door, on the wall face.
    The back of the sign is flat on the wall (y = 0) and the face points -Y,
    which is +Z (toward the street) in Godot. So in Godot: put the sign's
    origin on the top-middle of the door and turn it to face the street.
  * Board is 2.4 m tall and starts 0.2 m above the origin, so it fits under
    the lowest first-floor windows (11.66 m) on every house type.
  * Flat colour materials only (no textures), so the .glb files are tiny.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/signs"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
GAME_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "low-poly-quest-game",
                                         "assets", "objects", "signs"))
RENDER_DIR = os.path.join(HERE, "renders")
FONT_SANS = os.path.join(HERE, "fonts", "DejaVuSans-Bold.ttf")
FONT_SERIF = os.path.join(HERE, "fonts", "DejaVuSerif-Bold.ttf")

# ---- shared dimensions -------------------------------------------------------
GAP = 0.2            # space between the door top and the bottom of the sign
H = 2.4              # board height
PLATE_D = 0.22       # depth of the back plate (trim colour)
PANEL_D = 0.06       # inset face panel in front of the plate
BORDER = 0.16        # trim visible around the face panel
LETTER_D = 0.09      # letter extrusion
Z0 = GAP + H / 2     # board centre height above the origin
FACE_Y = -(PLATE_D + PANEL_D)      # front of the face panel

# ---- sign list ---------------------------------------------------------------
# name, line1, line2, width, shape, font, plate, panel, letters, icon
#   shape: rect | round | pill | pediment | sawtooth
SIGNS = [
    ("GroceryStore",  "GROCERY",    "STORE", 8.6, "round",    "sans",
     (0.95, 0.90, 0.78), (0.16, 0.45, 0.22), (0.98, 0.95, 0.85), "apple"),
    ("ThriftStore",   "THRIFT",     "STORE", 8.0, "round",    "sans",
     (0.98, 0.80, 0.25), (0.42, 0.22, 0.52), (0.99, 0.85, 0.30), "hanger"),
    ("Factory",       "FACTORY",    "",      8.6, "sawtooth", "sans",
     (0.22, 0.23, 0.25), (0.36, 0.38, 0.40), (0.98, 0.55, 0.12), "gear"),
    ("Warehouse",     "WAREHOUSE",  "",      9.0, "rect",     "sans",
     (0.30, 0.20, 0.12), (0.55, 0.38, 0.22), (0.97, 0.94, 0.86), "crate"),
    ("Bar",           "BAR",        "",      6.4, "pill",     "sans",
     (0.10, 0.10, 0.12), (0.06, 0.08, 0.18), "neon", "cocktail"),
    ("Restaurant",    "RESTAURANT", "",      9.0, "round",    "serif",
     (0.95, 0.90, 0.78), (0.62, 0.10, 0.10), (0.99, 0.96, 0.88), "cutlery"),
    ("HardwareStore", "HARDWARE",   "STORE", 8.8, "rect",     "sans",
     (0.12, 0.12, 0.13), (0.95, 0.48, 0.10), (0.10, 0.10, 0.11), "hammer"),
    ("Office",        "OFFICE",     "",      8.0, "rect",     "sans",
     (0.70, 0.73, 0.76), (0.14, 0.22, 0.38), (0.92, 0.94, 0.97), "briefcase"),
    ("Bank",          "BANK",       "",      8.0, "pediment", "serif",
     (0.88, 0.86, 0.80), (0.95, 0.94, 0.90), (0.80, 0.62, 0.18), "coin"),
    ("BikeShop",      "BIKE",       "SHOP",  8.0, "round",    "sans",
     (0.97, 0.97, 0.95), (0.10, 0.52, 0.55), (0.98, 0.98, 0.96), "bike"),
    ("Lab",           "LAB",        "",      6.4, "rect",     "sans",
     (0.20, 0.45, 0.75), (0.95, 0.97, 0.98), (0.12, 0.35, 0.65), "flask"),
    ("Hotel",         "HOTEL",      "",      8.4, "stars",    "serif",
     (0.85, 0.68, 0.25), (0.36, 0.06, 0.12), (0.98, 0.93, 0.78), "bed"),
]

# ---- materials ---------------------------------------------------------------
_mats = {}


def mat(color, rough=0.65, metal=0.0, emit=None, name=None):
    key = (tuple(round(c, 3) for c in color), rough, metal, emit)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(name or "sign_%02d" % len(_mats))
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = (*color, 1)
        p.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*color, 1)
    _mats[key] = m
    return m


# ---- mesh helpers ------------------------------------------------------------
def mesh_obj(name, bm, material, parent=None):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = False
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


def tf(bm, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    m = (Matrix.Translation(loc) @ Matrix.Rotation(rot[2], 4, 'Z') @
         Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X') @
         Matrix.Diagonal((*scale, 1)))
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    return bm


def cube(size, loc=(0, 0, 0), rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    return tf(bm, loc, rot, size)


def cyl(r1, r2, depth, segs=8, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Cylinder/cone along local Z."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r1, radius2=r2, depth=depth)
    return tf(bm, loc, rot)


def disc_y(r, depth, segs, loc):
    """Cylinder whose axis points along Y (faces the street)."""
    return cyl(r, r, depth, segs, loc, (math.pi / 2, 0, 0))


def ico(r, loc=(0, 0, 0), scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    return tf(bm, loc, (0, 0, 0), scale)


def torus_y(R, r, loc, segs=12, rsegs=5, arc=(0, 2 * math.pi)):
    """Ring in the XZ plane (faces -Y). arc limits it to part of a circle."""
    bm = bmesh.new()
    closed = abs(arc[1] - arc[0] - 2 * math.pi) < 1e-6
    n = segs if closed else segs + 1
    rings = []
    for i in range(n):
        a = arc[0] + (arc[1] - arc[0]) * i / segs
        c = Vector((math.cos(a) * R, 0, math.sin(a) * R))
        out = Vector((math.cos(a), 0, math.sin(a)))
        ring = []
        for j in range(rsegs):
            b = 2 * math.pi * j / rsegs
            ring.append(bm.verts.new(c + out * (math.cos(b) * r) + Vector((0, math.sin(b) * r, 0))))
        rings.append(ring)
    for i in range(n if closed else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for j in range(rsegs):
            bm.faces.new((r0[j], r0[(j + 1) % rsegs], r1[(j + 1) % rsegs], r1[j]))
    if not closed:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return tf(bm, loc)


def prism_y(points_xz, y0, y1):
    """Extrude a 2D outline (x, z, counter-clockwise seen from -Y) from y0 to y1."""
    bm = bmesh.new()
    front = [bm.verts.new((x, y0, z)) for x, z in points_xz]
    back = [bm.verts.new((x, y1, z)) for x, z in points_xz]
    n = len(points_xz)
    bm.faces.new(front)
    bm.faces.new(back[::-1])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[j], front[i], back[i], back[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def rounded_rect(w, h, r, cz, segs=3):
    r = min(r, w / 2, h / 2)
    pts = []
    corners = [(w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
               (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)]
    for cx, cy, a0 in corners:
        if r <= 1e-4:
            pts.append((cx, cy + cz))
            continue
        for k in range(segs + 1):
            a = math.radians(a0 + 90 * k / segs)
            pts.append((cx + r * math.cos(a), cz + cy + r * math.sin(a)))
    return pts


def merge(bms):
    out = bmesh.new()
    for bm in bms:
        me = bpy.data.meshes.new("_tmp")
        bm.to_mesh(me)
        out.from_mesh(me)
        bpy.data.meshes.remove(me)
        bm.free()
    return out


# ---- text --------------------------------------------------------------------
_fonts = {}


def font(kind):
    path = FONT_SERIF if kind == "serif" else FONT_SANS
    if path not in _fonts:
        _fonts[path] = bpy.data.fonts.load(path) if os.path.exists(path) else \
            bpy.data.fonts.load("<builtin>")
    return _fonts[path]


def text_bm(text, kind, size, depth, spacing=1.05):
    cu = bpy.data.curves.new("_txt", 'FONT')
    cu.body = text
    cu.font = font(kind)
    cu.size = size
    cu.extrude = depth / 2
    cu.space_character = spacing
    cu.resolution_u = 3           # low-poly curves
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    ob = bpy.data.objects.new("_txt", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    # text lies in XY facing +Z: stand it up so it faces -Y
    tf(bm, rot=(math.pi / 2, 0, 0))
    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    c = Vector(((min(xs) + max(xs)) / 2, 0, (min(zs) + max(zs)) / 2))
    bmesh.ops.translate(bm, vec=-c, verts=bm.verts)
    return bm, max(xs) - min(xs), max(zs) - min(zs)


def fitted_text(line1, line2, kind, box_w, box_h, cx, cz, y_back):
    """Letters fitted into a box on the face. Returns one bmesh."""
    parts = []
    if line2:
        a, aw, ah = text_bm(line1, kind, 1.0, LETTER_D)
        b, bw, bh = text_bm(line2, kind, 0.62, LETTER_D * 0.8, spacing=1.6)
        gap = 0.18
        s = min(box_w / max(aw, bw), box_h / (ah + gap + bh))
        tot = (ah + gap + bh) * s
        top = cz + tot / 2
        tf(a, (cx, 0, top - ah * s / 2), scale=(s, 1, s))
        tf(b, (cx, 0, top - ah * s - gap * s - bh * s / 2), scale=(s, 1, s))
        parts = [a, b]
    else:
        a, aw, ah = text_bm(line1, kind, 1.0, LETTER_D)
        s = min(box_w / aw, box_h / ah)
        tf(a, (cx, 0, cz), scale=(s, 1, s))
        parts = [a]
    bm = merge(parts)
    ys = [v.co.y for v in bm.verts]
    bmesh.ops.translate(bm, vec=(0, y_back - max(ys), 0), verts=bm.verts)
    return bm


# ---- icons -------------------------------------------------------------------
# Each returns [(bmesh, material)], built around (0, 0, 0) about 1.6 m across,
# sitting on the face (y = 0, front = -y). Moved into place afterwards.
def icon_apple():
    red, green, brown = mat((0.80, 0.08, 0.06), 0.4), mat((0.30, 0.70, 0.20)), mat((0.35, 0.20, 0.10))
    body = merge([ico(0.62, (-0.24, -0.22, -0.08), (1, 0.55, 1)),
                  ico(0.62, (0.24, -0.22, -0.08), (1, 0.55, 1))])
    stem = cyl(0.06, 0.05, 0.45, 6, (0.04, -0.35, 0.62), (0, 0.25, 0))
    leaf = ico(0.3, (0.34, -0.38, 0.72), (1.0, 0.25, 0.45))
    tf(leaf, rot=(0, 0, 0))
    return [(body, red), (stem, brown), (leaf, green)]


def icon_hanger():
    metal = mat((0.85, 0.86, 0.88), 0.3, 0.8)
    t = 0.06
    w, top, bot = 0.8, 0.25, -0.45
    pts = [(-w, bot), (w, bot), (0, top)]
    bars = []
    for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]):
        L = math.hypot(x1 - x0, z1 - z0)
        ang = math.atan2(z1 - z0, x1 - x0)
        bars.append(cyl(t, t, L, 6, ((x0 + x1) / 2, -0.1, (z0 + z1) / 2),
                        (0, math.pi / 2 - ang, 0)))
    bars.append(cyl(t, t, 0.25, 6, (0, -0.1, top + 0.12)))
    bars.append(torus_y(0.2, t, (0.2, -0.1, top + 0.25), 10, 5, (0, math.pi * 1.15)))
    return [(merge(bars), metal)]


def icon_gear():
    steel = mat((0.62, 0.64, 0.66), 0.35, 0.8)
    dark = mat((0.16, 0.16, 0.17))
    parts = [disc_y(0.55, 0.16, 12, (0, -0.08, 0))]
    for i in range(8):
        a = 2 * math.pi * i / 8
        parts.append(cube((0.26, 0.16, 0.3), (math.cos(a) * 0.65, -0.08, math.sin(a) * 0.65),
                          (0, -a + math.pi / 2, 0)))
    hub = disc_y(0.2, 0.2, 8, (0, -0.12, 0))
    return [(merge(parts), steel), (hub, dark)]


def icon_crate():
    wood = mat((0.72, 0.52, 0.28))
    dark = mat((0.42, 0.28, 0.14))
    box = cube((1.3, 0.14, 1.3), (0, -0.07, 0))
    trims = [cube((1.42, 0.1, 0.18), (0, -0.18, 0.6)), cube((1.42, 0.1, 0.18), (0, -0.18, -0.6)),
             cube((0.18, 0.1, 1.42), (0.6, -0.18, 0)), cube((0.18, 0.1, 1.42), (-0.6, -0.18, 0)),
             cube((0.18, 0.08, 1.6), (0, -0.17, 0), (0, math.pi / 4, 0))]
    return [(box, wood), (merge(trims), dark)]


def icon_cocktail():
    glass = mat((0.55, 0.95, 1.0), 0.2, emit=2.0)
    olive = mat((0.45, 0.85, 0.15), 0.4, emit=1.5)
    # wide-topped pyramid squashed flat: a triangle seen from the street
    bowl = cyl(0.0, 0.75, 0.7, 4, rot=(0, 0, math.pi / 4))
    tf(bowl, (0, -0.1, 0.3), scale=(1, 0.15, 1))
    stem = cyl(0.05, 0.05, 0.6, 6, (0, -0.1, -0.35))
    base = cyl(0.32, 0.32, 0.06, 8, (0, -0.1, -0.67))
    tf(base, scale=(1, 0.3, 1))
    o = ico(0.12, (0.18, -0.22, 0.45))
    return [(merge([bowl, stem]), glass), (base, glass), (o, olive)]


def icon_cutlery():
    silver = mat((0.88, 0.88, 0.90), 0.25, 0.9)
    fork = [cube((0.12, 0.08, 1.0), (-0.45, -0.1, -0.25)),
            cube((0.42, 0.08, 0.12), (-0.45, -0.1, 0.3))]
    for dx in (-0.18, -0.06, 0.06, 0.18):
        fork.append(cube((0.06, 0.08, 0.42), (-0.45 + dx, -0.1, 0.55)))
    knife = [cube((0.12, 0.08, 0.75), (0.45, -0.1, -0.38)),
             prism_y([(0.38, 0.0), (0.58, 0.0), (0.58, 0.78), (0.45, 0.85), (0.38, 0.75)], -0.06, -0.14)]
    plate = disc_y(0.42, 0.05, 12, (0, -0.03, 0.05))
    return [(merge(fork + knife), silver), (plate, mat((0.97, 0.96, 0.92)))]


def icon_hammer():
    wood = mat((0.72, 0.50, 0.26))
    steel = mat((0.40, 0.42, 0.45), 0.4, 0.8)
    handle = cube((0.16, 0.12, 1.45), (0, -0.1, -0.15))
    head = cube((0.8, 0.2, 0.3), (0.1, -0.12, 0.6))
    claw = prism_y([(-0.3, 0.45), (-0.3, 0.75), (-0.62, 0.55)], -0.04, -0.2)
    face = cube((0.12, 0.22, 0.38), (0.5, -0.12, 0.6))
    out = [(handle, wood), (merge([head, claw, face]), steel)]
    for bm, _ in out:
        tf(bm, (-0.15, 0, 0), rot=(0, math.radians(30), 0), scale=(0.9, 1, 0.9))
    return out


def icon_briefcase():
    leather = mat((0.40, 0.24, 0.12), 0.55)
    brass = mat((0.85, 0.68, 0.25), 0.3, 0.9)
    case = cube((1.4, 0.2, 0.95), (0, -0.1, -0.15))
    flap = cube((1.44, 0.06, 0.1), (0, -0.22, 0.12))
    handle = torus_y(0.26, 0.05, (0, -0.1, 0.33), 10, 5, (0, math.pi))
    clasps = merge([cube((0.12, 0.06, 0.14), (x, -0.25, 0.12)) for x in (-0.4, 0.4)])
    return [(merge([case, flap]), leather), (handle, leather), (clasps, brass)]


def icon_coin():
    gold = mat((0.85, 0.66, 0.18), 0.3, 0.9)
    coin = disc_y(0.72, 0.16, 12, (0, -0.08, 0))
    rim = torus_y(0.66, 0.05, (0, -0.17, 0), 12, 4)
    sym, w, h = text_bm("$", "serif", 1.0, 0.08)
    s = 0.9 / h
    tf(sym, (0, -0.2, 0), scale=(s, 1, s))
    return [(merge([coin, rim, sym]), gold)]


def icon_bike():
    black = mat((0.08, 0.08, 0.09))
    frame = mat((0.95, 0.35, 0.12), 0.45)
    wr, y = 0.36, -0.12
    wheels = merge([torus_y(wr, 0.06, (-0.5, y, -0.25), 12, 4),
                    torus_y(wr, 0.06, (0.5, y, -0.25), 12, 4)])
    bars = []

    def bar(p0, p1, r=0.045):
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        bars.append(cyl(r, r, L, 5, ((p0[0] + p1[0]) / 2, y, (p0[1] + p1[1]) / 2),
                        (0, math.pi / 2 - ang, 0)))
    rear, front, crank, seat, head = (-0.5, -0.25), (0.5, -0.25), (-0.02, -0.25), (-0.15, 0.22), (0.35, 0.22)
    for a, b in [(rear, crank), (rear, seat), (crank, seat), (seat, head), (crank, head), (head, front)]:
        bar(a, b)
    bar((0.35, 0.22), (0.38, 0.4))
    bars.append(cube((0.25, 0.1, 0.07), (-0.17, y, 0.27)))   # saddle
    bars.append(cube((0.07, 0.1, 0.2), (0.42, y, 0.42), (0, 0.6, 0)))
    return [(wheels, black), (merge(bars), frame)]


def icon_flask():
    glass = mat((0.70, 0.82, 0.90), 0.15)
    liquid = mat((0.25, 0.85, 0.35), 0.3, emit=1.2)
    neck = cyl(0.14, 0.14, 0.45, 8, (0, -0.12, 0.42))
    lip = cyl(0.2, 0.2, 0.08, 8, (0, -0.12, 0.66))
    body = cyl(0.62, 0.16, 0.9, 8, (0, -0.12, -0.25))
    tf(body, scale=(1, 0.35, 1))
    for b in (neck, lip):
        tf(b, scale=(1, 0.6, 1))
    juice = cyl(0.56, 0.32, 0.45, 8, (0, -0.2, -0.47))
    tf(juice, scale=(1, 0.38, 1))
    bubbles = merge([ico(0.08, (0.1, -0.3, 0.1)), ico(0.06, (-0.08, -0.3, 0.3))])
    return [(merge([neck, lip, body]), glass), (juice, liquid), (bubbles, liquid)]


def icon_bed():
    wood = mat((0.45, 0.27, 0.14))
    sheet = mat((0.97, 0.96, 0.93), 0.8)
    blanket = mat((0.85, 0.68, 0.25), 0.5)
    head = cube((0.16, 0.16, 1.0), (-0.72, -0.08, 0.05))     # headboard
    foot = cube((0.14, 0.16, 0.6), (0.74, -0.08, -0.15))      # footboard
    legs = [cube((0.14, 0.16, 0.25), (x, -0.08, -0.55)) for x in (-0.72, 0.74)]
    frame = cube((1.5, 0.16, 0.14), (0.0, -0.08, -0.38))
    mattress = cube((1.36, 0.2, 0.26), (0.0, -0.12, -0.18))
    pillow = ico(0.24, (-0.45, -0.22, 0.02), (1.0, 0.35, 0.55))
    cover = cube((0.9, 0.24, 0.3), (0.25, -0.16, -0.12))
    return [(merge([head, foot, frame] + legs), wood), (merge([mattress, pillow]), sheet), (cover, blanket)]


ICONS = {"bed": icon_bed, "apple": icon_apple, "hanger": icon_hanger, "gear": icon_gear, "crate": icon_crate,
         "cocktail": icon_cocktail, "cutlery": icon_cutlery, "hammer": icon_hammer,
         "briefcase": icon_briefcase, "coin": icon_coin, "bike": icon_bike, "flask": icon_flask}


# ---- board shapes --------------------------------------------------------------
def outline(shape, w, h, inset=0.0):
    w, h = w - 2 * inset, h - 2 * inset
    if shape == "rect":
        return rounded_rect(w, h, 0.06, Z0)
    if shape in ("round", "stars"):
        return rounded_rect(w, h, 0.45 - inset * 0.5, Z0, 3)
    if shape == "pill":
        return rounded_rect(w, h, h / 2, Z0, 5)
    return rounded_rect(w, h, 0.04, Z0)


def build_sign(spec, x_offset):
    (name, line1, line2, W, shape, fkind, c_plate, c_panel, c_letters, icon) = spec
    root = bpy.data.objects.new("Sign_" + name, None)
    root.empty_display_type = 'ARROWS'
    root.empty_display_size = 1.0
    bpy.context.scene.collection.objects.link(root)

    m_plate = mat(c_plate, 0.6)
    m_panel = mat(c_panel, 0.7)
    if c_letters == "neon":
        m_letters = mat((1.0, 0.25, 0.65), 0.3, emit=4.0, name="sign_neon_pink")
    else:
        m_letters = mat(c_letters, 0.5)

    # back plate (trim) and inset face panel
    plate = prism_y(outline(shape, W, H), 0.0, -PLATE_D)
    panel = prism_y(outline(shape, W, H, BORDER), -PLATE_D + 0.001, FACE_Y)
    extra_plate, extra_panel = [], []
    if shape == "pediment":         # bank: triangle roof + little columns
        tri = [(-W / 2 - 0.25, Z0 + H / 2), (W / 2 + 0.25, Z0 + H / 2), (0, Z0 + H / 2 + 1.1)]
        extra_plate.append(prism_y(tri, 0.0, -PLATE_D - 0.04))
        extra_plate.append(cube((W + 0.5, PLATE_D + 0.1, 0.16), (0, -(PLATE_D + 0.1) / 2, Z0 + H / 2)))
        extra_plate.append(cube((W + 0.3, PLATE_D + 0.1, 0.16), (0, -(PLATE_D + 0.1) / 2, Z0 - H / 2 + 0.02)))
        for sx in (-1, 1):
            extra_plate.append(cyl(0.16, 0.16, H - 0.2, 8, (sx * (W / 2 - 0.05), -0.2, Z0)))
        tri_in = [(-W / 2 + 0.55, Z0 + H / 2 + 0.16), (W / 2 - 0.55, Z0 + H / 2 + 0.16),
                  (0, Z0 + H / 2 + 0.82)]
        extra_panel.append(prism_y(tri_in, -PLATE_D - 0.039, -PLATE_D - 0.08))
    if shape == "sawtooth":         # factory: saw-tooth roofline on top
        n, tw, th = 5, (W - 0.6) / 5, 0.55
        x0 = -W / 2 + 0.3
        for i in range(n):
            a = x0 + i * tw
            tooth = [(a, Z0 + H / 2 - 0.01), (a + tw, Z0 + H / 2 - 0.01), (a + tw, Z0 + H / 2 + th)]
            extra_plate.append(prism_y(tooth, 0.0, -PLATE_D))
        # chimney
        extra_plate.append(cube((0.4, PLATE_D, 1.0), (W / 2 - 0.55, -PLATE_D / 2, Z0 + H / 2 + 0.5)))
        extra_panel.append(cube((0.48, 0.05, 0.12), (W / 2 - 0.55, -PLATE_D - 0.02, Z0 + H / 2 + 0.85)))
    if shape == "stars":            # hotel: three gold stars on top
        for i, sx in enumerate((-1.0, 0.0, 1.0)):
            r_out = 0.42 if sx == 0.0 else 0.34
            cz = Z0 + H / 2 + r_out * 0.85 + (0.08 if sx == 0.0 else 0.0)
            pts = []
            for k in range(10):
                a = math.pi / 2 + k * math.pi / 5
                r = r_out if k % 2 == 0 else r_out * 0.45
                pts.append((sx * 1.05 + math.cos(a) * r, cz + math.sin(a) * r))
            extra_plate.append(prism_y(pts, 0.0, -PLATE_D - 0.04))
    if shape == "pill":             # bar: thin neon tube around the edge
        ring = rounded_rect(W - 0.34, H - 0.34, (H - 0.34) / 2, Z0, 5)
        tube = []
        for (xa, za), (xb, zb) in zip(ring, ring[1:] + ring[:1]):
            L = math.hypot(xb - xa, zb - za)
            if L < 1e-4:
                continue
            ang = math.atan2(zb - za, xb - xa)
            tube.append(cyl(0.045, 0.045, L + 0.03, 5, ((xa + xb) / 2, FACE_Y - 0.05, (za + zb) / 2),
                            (0, math.pi / 2 - ang, 0)))
        mesh_obj(name + "_Neon", merge(tube), mat((0.30, 0.85, 1.0), 0.3, emit=4.0,
                                                  name="sign_neon_blue"), root)
    mesh_obj(name + "_Plate", merge([plate] + extra_plate), m_plate, root)
    mesh_obj(name + "_Panel", merge([panel] + extra_panel), m_panel, root)

    steel = mat((0.25, 0.26, 0.28), 0.45, 0.7, name="sign_bolts")
    brk = []
    # bolts in the corners of the trim
    bolts = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            if shape in ("pill",):
                continue
            bolts.append(disc_y(0.05, 0.03, 6, (sx * (W / 2 - BORDER / 2), -PLATE_D - 0.015,
                                                 Z0 + sz * (H / 2 - BORDER / 2))))
    mesh_obj(name + "_Bolts", merge(brk + bolts), steel, root)

    # icon on the left, letters fill the rest of the face
    face_w = W - 2 * BORDER
    face_h = H - 2 * BORDER
    icon_w = 1.7
    pad = 0.28
    icx = -face_w / 2 + pad + icon_w / 2
    for i, (bm, m) in enumerate(ICONS[icon]()):
        bmesh.ops.translate(bm, vec=(icx, FACE_Y, Z0), verts=bm.verts)
        mesh_obj("%s_Icon%d" % (name, i), bm, m, root)
    text_left = icx + icon_w / 2 + 0.2
    text_right = face_w / 2 - pad
    box_w = text_right - text_left
    box_h = face_h - 2 * 0.3
    letters = fitted_text(line1, line2, fkind, box_w, box_h,
                          (text_left + text_right) / 2, Z0, FACE_Y + 0.005)
    mesh_obj(name + "_Letters", letters, m_letters, root)

    root.location.x = x_offset
    return root


# ---- scene, export, render ---------------------------------------------------
def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.lights,
                 bpy.data.cameras):
        for item in list(coll):
            coll.remove(item)


def export_glb(root, path):
    keep = root.location.copy()
    root.location = (0, 0, 0)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    root.select_set(True)
    for ch in root.children_recursive:
        ch.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True,
                              export_yup=True, export_apply=True, export_materials='EXPORT')
    root.location = keep
    bpy.context.view_layer.update()


def render_all(roots):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 2400, 1150
    scene.view_settings.view_transform = 'Standard'
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.65, 0.78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55
    # lay the signs out on a wall, 4 per row
    wall_w = 4 * 10.5 + 1
    for i, r in enumerate(roots):
        row, col = divmod(i, 4)
        r.location = (-wall_w / 2 + 5.75 + col * 10.5, 0, -row * 5.0)
    wall = cube((wall_w, 0.2, 18), (0, 0.1, -3.5))
    mesh_obj("_Wall", wall, mat((0.42, 0.44, 0.48), 0.9, name="_wall"))
    for i, r in enumerate(roots):   # door tops so the scale is clear
        door = cube((6.5, 0.1, 0.6), (r.location.x, -0.05, r.location.z - 0.3))
        mesh_obj("_Door%d" % i, door, mat((0.30, 0.18, 0.10), name="_door"))
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = wall_w
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0, -40, -3.4)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = cam
    sun_d = bpy.data.lights.new("Sun", 'SUN')
    sun_d.energy = 2.4
    sun = bpy.data.objects.new("Sun", sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(60), math.radians(-20), math.radians(-25))
    os.makedirs(RENDER_DIR, exist_ok=True)
    scene.render.filepath = os.path.join(RENDER_DIR, "all_signs.png")
    bpy.ops.render.render(write_still=True)


def main():
    clear_scene()
    os.makedirs(GAME_DIR, exist_ok=True)
    roots = []
    for i, spec in enumerate(SIGNS):
        roots.append(build_sign(spec, i * 11.0))
    for spec, root in zip(SIGNS, roots):
        export_glb(root, os.path.join(GAME_DIR, "sign_%s.glb" % spec[0].lower()))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "signs.blend"))
    if RENDER:
        render_all(roots)
    print("signs done:", len(roots))


main()
