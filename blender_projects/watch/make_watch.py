"""Build the low-poly digital sports watch used as the in-game clock HUD, and
save watch.blend next to this script.

Run headless (from anywhere):
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_watch.py
Optional `-- --render` also renders preview images into renders/.
Optional `-- --export` also exports watch.glb next to this script.

Conventions (Blender, Z up, 1 unit ~ 2.5 cm, case is ~2.2 units across):
  * Everything is parented under the empty "WatchHUD". Its origin is the
    middle of the watch face. The face points -Y (which is +Z in Godot, toward
    a default Godot camera) and 12 o'clock points +Z (up in Godot).
  * The parts are modelled lying flat (face up, 12 o'clock +Y) and the root
    empty is turned 90 degrees about X.
  * The LCD is a real seven-segment display: every lit segment is its own
    object so Godot can switch it on or off to show the in-game time.
      Hour10_a..g, Hour1_a..g, Min10_a..g, Min1_a..g  (big HH:MM row)
      Day10_a..g, Day1_a..g                           (small day counter)
      Colon, IconSun, IconMoon
    Segment letters follow the usual layout: a top, b top-right,
    c bottom-right, d bottom, e bottom-left, f top-left, g middle.
    "LCD_Ghost" holds the faint unlit segments, like a real LCD.
  * Flat colour materials only (no textures), no text or logos.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/watch"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
EXPORT = "--export" in argv
RENDER_DIR = os.path.join(HERE, "renders")

# What the preview LCD shows (Godot drives this at runtime).
PREVIEW_TIME = "1025"
PREVIEW_DAY = "03"
PREVIEW_SUN = True

# ---- dimensions ---------------------------------------------------------------
N = 48                 # outline resolution of the case (low-poly look)
CASE_R = 1.0           # radius of the round part of the case
LUG_HALF = (0.74, 1.10)  # half size of the lug block that holds the strap
LUG_CORNER = 0.22
FACE_R = 0.71          # opening in the bezel
DIAL_Z = 0.40          # height of the dial surface
BEZEL_TOP = 0.66       # crest of the bezel
LCD_Z = DIAL_Z + 0.006
SEG_Z = LCD_Z + 0.004

# ---- scene reset --------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection

# ---- materials ----------------------------------------------------------------
MATS = {}


def mat(name, color, rough=0.6, metal=0.0, emit=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*color, 1.0)
    MATS[name] = m
    return m


mat("watch_red", (0.42, 0.012, 0.02), rough=0.8)        # matte resin case + strap
mat("watch_red_dark", (0.16, 0.006, 0.01), rough=0.85)     # dimples, recesses
mat("watch_button", (0.30, 0.01, 0.015), rough=0.55)      # pushers
mat("face_red", (0.70, 0.03, 0.03), rough=0.3, metal=0.75)  # glossy metallic dial
mat("face_black", (0.025, 0.02, 0.02), rough=0.5)         # rings and frames
mat("dial_gold", (0.85, 0.68, 0.38), rough=0.35, metal=0.6)
mat("lcd", (0.035, 0.04, 0.045), rough=0.25, coat=0.6)
mat("lcd_ghost", (0.075, 0.08, 0.085), rough=0.4)
mat("lcd_digit", (0.95, 0.78, 0.45), rough=0.4, emit=0.6)

# ---- helpers ------------------------------------------------------------------
ROOT = bpy.data.objects.new("WatchHUD", None)
ROOT.empty_display_size = 1.5
col.objects.link(ROOT)


def obj_from_bm(name, bm, material, parent=ROOT):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(MATS[material])
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    return ob


def ray_outline(inside, n, center=(0.0, 0.0), rmax=3.0, start=0.0):
    """Boundary of a star-shaped region (seen from center), n points CCW."""
    pts = []
    cx, cy = center
    for i in range(n):
        a = start + 2 * math.pi * i / n
        d = (math.cos(a), math.sin(a))
        lo, hi = 0.0, rmax
        for _ in range(40):
            mid = (lo + hi) / 2
            if inside(cx + d[0] * mid, cy + d[1] * mid):
                lo = mid
            else:
                hi = mid
        pts.append((cx + d[0] * lo, cy + d[1] * lo))
    return pts


def in_round_rect(x, y, hx, hy, r):
    qx, qy = abs(x) - (hx - r), abs(y) - (hy - r)
    if qx <= 0 or qy <= 0:
        return abs(x) <= hx and abs(y) <= hy
    return qx * qx + qy * qy <= r * r


def case_inside(x, y):
    return x * x + y * y <= CASE_R ** 2 or in_round_rect(x, y, *LUG_HALF, LUG_CORNER)


def loft(name, rings, material, cap_start=True, cap_end=True, parent=ROOT):
    """rings: list of rings, each a list of (x, y, z) with the same count."""
    bm = bmesh.new()
    vrings = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for r0, r1 in zip(vrings, vrings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap_start:
        bm.faces.new(list(reversed(vrings[0])))
    if cap_end:
        bm.faces.new(vrings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(name, bm, material, parent)


def prism(name, poly, z0, z1, material, parent=ROOT):
    """Extrude a 2D polygon (CCW list of (x, y)) from z0 up to z1."""
    return loft(name, [[(x, y, z0) for x, y in poly], [(x, y, z1) for x, y in poly]],
                material, parent=parent)


def circle(cx, cy, r, n, start=0.0):
    return [(cx + r * math.cos(start + 2 * math.pi * i / n),
             cy + r * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]


def ring_mesh(name, cx, cy, r_in, r_out, z0, z1, n, material, parent=ROOT):
    """Flat-topped tube (annulus) from z0 to z1."""
    bm = bmesh.new()
    def rv(r, z):
        return [bm.verts.new((cx + r * math.cos(2 * math.pi * i / n),
                              cy + r * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
    ob, ot, it, ib = rv(r_out, z0), rv(r_out, z1), rv(r_in, z1), rv(r_in, z0)
    for a, b in ((ob, ot), (ot, it), (it, ib), (ib, ob)):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(name, bm, material, parent)


def box(name, size, loc, material, rot=(0, 0, 0), bevel=0.0, parent=ROOT):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1,
                        affect='EDGES', profile=0.5)
    m = Matrix.Translation(loc) @ (Matrix.Rotation(rot[2], 4, 'Z') @
                                   Matrix.Rotation(rot[1], 4, 'Y') @
                                   Matrix.Rotation(rot[0], 4, 'X'))
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    return obj_from_bm(name, bm, material, parent)


def cyl(name, r, depth, n, matrix, material, parent=ROOT):
    """Cylinder along local Z from 0 to depth, then transformed by matrix."""
    bm = bmesh.new()
    bot = [bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), 0)) for i in range(n)]
    top = [bm.verts.new((v.co.x, v.co.y, depth)) for v in bot]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(name, bm, material, parent)


# ---- case + bezel -------------------------------------------------------------
outline = ray_outline(case_inside, N, rmax=2.0, start=math.pi / N)
face = [(FACE_R * math.cos(math.atan2(y, x)), FACE_R * math.sin(math.atan2(y, x))) for x, y in outline]
crest = [(0.88 * math.cos(math.atan2(y, x)), 0.88 * math.sin(math.atan2(y, x))) for x, y in outline]


def scaled(pts, s, z):
    return [(x * s, y * s, z) for x, y in pts]


def mix(a, b, t, z):
    return [(ax + (bx - ax) * t, ay + (by - ay) * t, z) for (ax, ay), (bx, by) in zip(a, b)]


loft("Case", [
    scaled(outline, 0.90, 0.00),
    scaled(outline, 0.98, 0.07),
    scaled(outline, 1.00, 0.18),
    scaled(outline, 1.00, 0.42),
    scaled(outline, 0.96, 0.52),
    mix(outline, crest, 0.55, 0.58),
    [(x, y, BEZEL_TOP) for x, y in crest],
    mix(crest, face, 0.6, BEZEL_TOP - 0.02),
    [(x, y, BEZEL_TOP - 0.10) for x, y in face],
    [(x, y, DIAL_Z - 0.02) for x, y in face],
], "watch_red")

# ---- dial ---------------------------------------------------------------------
prism("Dial", circle(0, 0, FACE_R + 0.01, 40), DIAL_Z - 0.03, DIAL_Z, "face_red")
ring_mesh("DialRing", 0, 0, FACE_R - 0.07, FACE_R + 0.005, DIAL_Z, DIAL_Z + 0.004, 40, "face_black")

# Three round sub-displays across the top of the dial.
for i, (cx, cy) in enumerate(((-0.31, 0.25), (0.0, 0.33), (0.31, 0.25))):
    ring_mesh(f"SubDialRim{i}", cx, cy, 0.125, 0.155, DIAL_Z, DIAL_Z + 0.035, 16, "face_red")
    prism(f"SubDial{i}", circle(cx, cy, 0.126, 16), DIAL_Z - 0.01, DIAL_Z + 0.006, "dial_gold")
    prism(f"SubDialHub{i}", circle(cx, cy, 0.04, 10), DIAL_Z + 0.006, DIAL_Z + 0.012, "face_black")
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        box(f"SubDialSpoke{i}_{k}", (0.085, 0.03, 0.006),
            (cx + 0.08 * math.cos(a), cy + 0.08 * math.sin(a), DIAL_Z + 0.009),
            "face_black", rot=(0, 0, a))

# ---- LCD window (flat top, round bottom following the dial) ------------------
def lcd_inside(pad):
    def f(x, y):
        return (abs(x) <= 0.50 + pad and -0.70 <= y <= 0.07 + pad
                and x * x + y * y <= (0.62 + pad) ** 2)
    return f


LCD_CENTER = (0.0, -0.26)
prism("LCDFrame", ray_outline(lcd_inside(0.035), 44, LCD_CENTER), DIAL_Z - 0.01, DIAL_Z + 0.003, "face_black")
prism("LCD", ray_outline(lcd_inside(0.0), 44, LCD_CENTER), DIAL_Z - 0.01, LCD_Z, "lcd")

# ---- seven-segment digits -----------------------------------------------------
SEGS = "abcdefg"
SHEAR = 0.12  # italic slant like a real LCD


def seg_poly(p0, p1, t):
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0).normalized()
    n = Vector((-d.y, d.x))
    h = t / 2
    pts = [p0, p0 + d * h + n * h, p1 - d * h + n * h, p1, p1 - d * h - n * h, p0 + d * h - n * h]
    return [(p.x + SHEAR * p.y, p.y) for p in pts]


def digit_segments(cx, cy, w, hgt, t):
    hw, hh = w / 2, hgt / 2
    g = t * 0.35
    TL, TR = (cx - hw, cy + hh), (cx + hw, cy + hh)
    ML, MR = (cx - hw, cy), (cx + hw, cy)
    BL, BR = (cx - hw, cy - hh), (cx + hw, cy - hh)

    def s(a, b):
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        return seg_poly(a + d * g, b - d * g, t)
    return {"a": s(TL, TR), "b": s(TR, MR), "c": s(MR, BR), "d": s(BL, BR),
            "e": s(ML, BL), "f": s(TL, ML), "g": s(ML, MR)}


DIGIT_SEGS = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
              "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg"}

ghost = bmesh.new()


def add_to_ghost(poly):
    vs = [ghost.verts.new((x, y, LCD_Z + 0.001)) for x, y in poly]
    ghost.faces.new(vs)


def make_digit(prefix, cx, cy, w, hgt, t, shown):
    segs = digit_segments(cx, cy, w, hgt, t)
    for k in SEGS:
        add_to_ghost(segs[k])
        ob = prism(f"{prefix}_{k}", segs[k], LCD_Z, SEG_Z, "lcd_digit")
        ob.hide_render = ob.hide_viewport = k not in DIGIT_SEGS[shown]


# Big HH:MM row.
BIG_Y, BIG_H, BIG_W, BIG_T = -0.31, 0.25, 0.125, 0.034
for name, x, ch in (("Hour10", -0.335, PREVIEW_TIME[0]), ("Hour1", -0.155, PREVIEW_TIME[1]),
                    ("Min10", 0.145, PREVIEW_TIME[2]), ("Min1", 0.325, PREVIEW_TIME[3])):
    make_digit(name, x, BIG_Y, BIG_W, BIG_H, BIG_T, ch)

# Colon: two small squares in one object (blinks in Godot).
bm = bmesh.new()
for dy in (0.055, -0.055):
    sq = [(x + SHEAR * (BIG_Y + dy), y) for x, y in
          [(-0.018, BIG_Y + dy - 0.018), (0.018, BIG_Y + dy - 0.018),
           (0.018, BIG_Y + dy + 0.018), (-0.018, BIG_Y + dy + 0.018)]]
    add_to_ghost(sq)
    lo = [bm.verts.new((x, y, LCD_Z)) for x, y in sq]
    hi = [bm.verts.new((x, y, SEG_Z)) for x, y in sq]
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
obj_from_bm("Colon", bm, "lcd_digit")

# Small top row: sun / moon icons on the left, 2-digit day counter on the right.
TOP_Y = -0.04
for name, x, ch in (("Day10", 0.24, PREVIEW_DAY[0]), ("Day1", 0.33, PREVIEW_DAY[1])):
    make_digit(name, x, TOP_Y, 0.062, 0.11, 0.02, ch)

sun = circle(-0.33, TOP_Y, 0.03, 8)
add_to_ghost(sun)
bm = bmesh.new()
parts = [sun]
for k in range(8):
    a = 2 * math.pi * k / 8
    c = Vector((-0.33 + 0.052 * math.cos(a), TOP_Y + 0.052 * math.sin(a)))
    d = Vector((math.cos(a), math.sin(a))) * 0.011
    n = Vector((-d.y, d.x)) * 0.55
    ray = [tuple(c - d - n), tuple(c + d - n), tuple(c + d + n), tuple(c - d + n)]
    add_to_ghost(ray)
    parts.append(ray)
for poly in parts:
    lo = [bm.verts.new((x, y, LCD_Z)) for x, y in poly]
    hi = [bm.verts.new((x, y, SEG_Z)) for x, y in poly]
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
sun_ob = obj_from_bm("IconSun", bm, "lcd_digit")

mc, mr = (-0.19, TOP_Y), 0.05
outer = [(mc[0] + mr * math.cos(math.radians(a)), mc[1] + mr * math.sin(math.radians(a)))
         for a in range(50, 311, 26)]
inner = [(mc[0] + 0.022 + 0.04 * math.cos(math.radians(a)), mc[1] + 0.04 * math.sin(math.radians(a)))
         for a in range(300, 59, -24)]
moon_poly = outer + inner
add_to_ghost(moon_poly)
moon_ob = prism("IconMoon", moon_poly, LCD_Z, SEG_Z, "lcd_digit")
sun_ob.hide_render = sun_ob.hide_viewport = not PREVIEW_SUN
moon_ob.hide_render = moon_ob.hide_viewport = PREVIEW_SUN

obj_from_bm("LCD_Ghost", ghost, "lcd_ghost")

# ---- side buttons -------------------------------------------------------------
def outline_r(a):
    lo, hi = 0.0, 2.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if case_inside(mid * math.cos(a), mid * math.sin(a)):
            lo = mid
        else:
            hi = mid
    return lo


for i, deg in enumerate((38, 142, 218, 322)):
    a = math.radians(deg)
    r = outline_r(a)
    d = Vector((math.cos(a), math.sin(a), 0))
    box(f"ButtonGuard{i}", (0.26, 0.34, 0.32), tuple(d * (r + 0.0) + Vector((0, 0, 0.28))),
        "watch_red", rot=(0, 0, a), bevel=0.05)
    m = (Matrix.Translation(d * (r + 0.10) + Vector((0, 0, 0.28))) @
         Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'Y'))
    cyl(f"Button{i}", 0.08, 0.12, 10, m, "watch_button")

# ---- strap stubs --------------------------------------------------------------
STRAP_HALF_W = 0.66
STRAP_T = 0.24
STRAP_Y0, STRAP_Y1 = 0.90, 2.45


def strap_top(y):
    t = max(0.0, y - 1.05)
    return 0.44 - 0.22 * t * t


def strap_slope(y):
    return -0.44 * max(0.0, y - 1.05)


for side, sgn in (("Top", 1), ("Bottom", -1)):
    bm = bmesh.new()
    rings = []
    steps = 14
    for k in range(steps + 1):
        y = STRAP_Y0 + (STRAP_Y1 - STRAP_Y0) * k / steps
        zt = strap_top(y)
        zb = zt - STRAP_T
        w, c = STRAP_HALF_W, 0.06
        sec = [(-w + c, zb), (w - c, zb), (w, zb + c), (w, zt - c), (w - c, zt),
               (-w + c, zt), (-w, zt - c), (-w, zb + c)]
        rings.append([bm.verts.new((x, sgn * y, z)) for x, z in sec])
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(8):
            j = (i + 1) % 8
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj_from_bm(f"Strap{side}", bm, "watch_red")

    # Raised cross ridges with two dimples each, like the reference band.
    for k, y in enumerate((1.42, 2.02)):
        tilt = math.atan(strap_slope(y))
        z = strap_top(y) + 0.02
        box(f"StrapRidge{side}{k}", (1.30, 0.30, 0.14), (0, sgn * y, z + 0.02), "watch_red",
            rot=(-sgn * tilt, 0, 0), bevel=0.035)
        for x in (-0.40, 0.40):
            up = Vector((0, -sgn * math.sin(tilt), math.cos(tilt)))
            base = Vector((x, sgn * y, z + 0.02)) + up * 0.05
            m = (Matrix.Translation(base) @ Matrix.Rotation(-sgn * tilt, 4, 'X') @
                 Matrix.Diagonal((1.6, 1.0, 1.0, 1.0)))
            cyl(f"StrapDimple{side}{k}_{'L' if x < 0 else 'R'}", 0.055, 0.025, 8, m, "watch_red_dark")

    # Lug block that joins the strap to the case.
    box(f"Lug{side}", (1.40, 0.36, 0.34), (0, sgn * 1.02, 0.26), "watch_red", bevel=0.05)

# Stand the watch up: face toward -Y, 12 o'clock up.
ROOT.rotation_euler = (math.radians(90), 0, 0)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "watch.blend"))
print("saved", os.path.join(HERE, "watch.blend"))

if EXPORT:
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "watch.glb"), export_format='GLB',
                              use_visible=False, export_apply=True)

# ---- preview renders ----------------------------------------------------------
if RENDER:
    os.makedirs(RENDER_DIR, exist_ok=True)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.film_transparent = True
    scene.view_settings.view_transform = 'Standard'
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.82, 0.86, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    scene.world = world

    def light(name, kind, loc, energy, size=3.0):
        ld = bpy.data.lights.new(name, kind)
        ld.energy = energy
        if kind == 'AREA':
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        col.objects.link(lo)
        c = lo.constraints.new('TRACK_TO')
        c.target = ROOT
        return lo

    light("Key", 'AREA', (-4, -6, 5), 700)
    light("Fill", 'AREA', (6, -5, 1), 300)
    light("Rim", 'AREA', (2, 5, 4), 400)

    cam_d = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_d)
    col.objects.link(cam)
    scene.camera = cam
    tgt = bpy.data.objects.new("Target", None)
    col.objects.link(tgt)
    tc = cam.constraints.new('TRACK_TO')
    tc.target = tgt

    def shot(fname, loc, target, lens, res):
        cam.location = loc
        tgt.location = target
        cam_d.lens = lens
        scene.render.resolution_x, scene.render.resolution_y = res
        scene.render.filepath = os.path.join(RENDER_DIR, fname)
        bpy.ops.render.render(write_still=True)

    if "--hud-only" not in argv:
      shot("front.png", (0, -12, 0), (0, 0, 0), 60, (1000, 1300))
      shot("three_quarter.png", (-7, -8.5, 4.5), (0, 0, 0.1), 60, (1300, 1300))
      shot("side.png", (12, -1.5, 0.5), (0, 0, 0), 60, (900, 1300))
      shot("closeup_face.png", (0, -5.5, 0), (0, 0, -0.1), 85, (1300, 1300))

    # HUD pose: tilted like the reference, filling the bottom-right corner.
    # Roll clockwise (as seen by the camera) and turn the right side away a bit.
    ROOT.matrix_world = (Matrix.Rotation(math.radians(20), 4, 'Y') @
                         Matrix.Rotation(math.radians(-12), 4, 'Z') @
                         Matrix.Rotation(math.radians(90 - 10), 4, 'X'))
    shot("hud_pose.png", (-2.45, -11, 1.05), (-2.45, 0, 1.05), 50, (1920, 1080))
    ROOT.matrix_world = Matrix.Rotation(math.radians(90), 4, 'X')
