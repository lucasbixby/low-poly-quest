"""Build a low-poly black bobber/chopper motorbike (V-twin, white-wall tyres,
spoked wheels, ape-hanger bars, solo seat) after refs/chopper.jpg, sized for
the chimp rider. Saves chopper.blend and exports chopper.glb. The brand name
on the photo's tank is left off; the tank gets a plain white pinstripe.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_chopper.py
Optional `-- --render` also renders preview shots into renders/.

Same conventions as vespa/make_vespa.py (see ../vehicle_kit.py): faces -Y,
origin on the floor under the rider's seat, chimp units, 2.5x in Godot like
the chimp. The rider's left is +X; the exhaust and air cleaner are on the
right (-X).

Objects (separate so Godot can animate them):
  Chopper_Body           frame, tank, engine, exhaust, seat, rear fender
    Chopper_WheelRear    origin on the rear axle, spin about local X
    Chopper_Steering     forks, headlight, ape hangers, front fender; origin on
                         the steering axis, steer about local Z (Godot: local
                         Y), which leans back STEER_TILT degrees (the rake)
      Chopper_WheelFront origin on the front axle, spin about local X

animate_chimp.py's ride_chopper_loop uses SEAT_TOP, PEG and GRIP: keep them in
step if they change here.
"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/chopper"
sys.path.insert(0, os.path.dirname(HERE))
import vehicle_kit as vk
from vehicle_kit import X, Y, Z, UP, DOWN, LEFT, RIGHT, SIDE, FRONT, BACK, ANY

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RENDER = "--render" in argv
TEX_DIR = os.path.join(HERE, "textures")
RENDER_DIR = os.path.join(HERE, "renders")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)

# ---- key dimensions (metres, chimp units) --------------------------------------
WHEEL_R = 0.23
FRONT_AXLE = Vector((0, -0.90, WHEEL_R))
REAR_AXLE = Vector((0, 0.42, WHEEL_R))
SEAT_TOP = 0.46               # solo seat; the rider's hips sit around y = 0.06
SEAT_Y = 0.08
PEG = Vector((0.20, -0.25, 0.24))      # left foot peg (mirror for the right)
GRIP = Vector((0.27, -0.40, 0.97))     # centre of the left ape-hanger grip
STEER_TILT = 30.0             # rake
TUBE = 0.022
ENGINE = Vector((0, -0.24, 0.30))      # centre of the V-twin's crankcase top

COLOURS = {
    "black": (0.035, 0.035, 0.04), "gloss": (0.06, 0.065, 0.075),
    "rubber": (0.03, 0.03, 0.032), "whitewall": (0.92, 0.91, 0.88),
    "chrome": (0.74, 0.75, 0.78), "steel": (0.42, 0.43, 0.46),
    "fins": (0.16, 0.16, 0.18), "seat": (0.10, 0.09, 0.09),
    "red": (0.75, 0.06, 0.05), "amber": (0.95, 0.55, 0.10),
    "lens": (0.95, 0.93, 0.80), "disc": (0.55, 0.56, 0.58),
}


def paint_tank(size):
    """Black tank side with a thin white pinstripe."""
    px = np.empty((size, size, 3), dtype=np.float32)
    px[:] = COLOURS["gloss"]
    yy, xx = np.mgrid[0:size, 0:size] / size
    stripe = np.abs(yy - (0.62 - 0.12 * (xx - 0.5) ** 2 * 4)) < 0.018
    px[stripe & (xx > 0.12) & (xx < 0.9)] = COLOURS["whitewall"]
    return px


def paint_fins(size):
    """Engine cylinder fins: dark bands with bright edges."""
    px = np.empty((size, size, 3), dtype=np.float32)
    yy = np.mgrid[0:size, 0:size][0] / size
    band = (yy * 9) % 1.0
    v = np.where(band < 0.25, 0.55, 0.13)
    px[..., 0] = px[..., 1] = v
    px[..., 2] = v + 0.02
    return px


ATLAS = vk.Atlas("chopper_atlas", COLOURS, {"tank": paint_tank, "fins_band": paint_fins})
METAL = ("chrome", "steel", "disc")


def part(name, v, f, rules):
    return vk.make_part(ATLAS, name, v, f, rules)


def tube(p0, p1, r=TUBE, key="black", n=6):
    v, f = vk.tube(Vector(p0), Vector(p1), r, n)
    return part("tube", v, f, [(ANY, key, X, Z)])


def bent(points, r=TUBE, key="black", n=6):
    v, f = vk.path_tube(points, r, n)
    return part("tube", v, f, [(ANY, key, X, Z)])


def steer_axis():
    a = math.radians(STEER_TILT)
    return Vector((0, math.sin(a), math.cos(a)))


def on_axis(s):
    return FRONT_AXLE + steer_axis() * s


HEAD_LO, HEAD_HI = 0.50, 0.64        # neck (head tube) along the steering axis


# ---- frame ---------------------------------------------------------------------
def frame():
    parts = []
    hl, hh = on_axis(HEAD_LO), on_axis(HEAD_HI)
    parts.append(tube(hl, hh, 0.032, "black", 8))
    seat_node = Vector((0, 0.16, 0.40))
    # backbone under the tank, down to the seat
    parts.append(bent([hh - steer_axis() * 0.02, Vector((0, -0.30, 0.60)), seat_node], 0.024))
    # cradle: from the neck down in front of the engine, along the bottom, up behind
    for s in (1, -1):
        x = s * 0.06
        pts = [hl + Vector((x * 0.4, 0, 0)), Vector((x, -0.46, 0.22)), Vector((x, -0.36, 0.09)),
               Vector((x, 0.10, 0.09)), Vector((x, 0.20, 0.20)), seat_node + Vector((x, 0, 0))]
        parts.append(bent(pts, 0.018))
        # swingarm to the rear axle and the shock up to the seat rail
        ax = REAR_AXLE + Vector((s * 0.075, 0, 0))
        parts.append(tube(Vector((s * 0.075, 0.14, 0.17)), ax, 0.018))
        parts.append(tube(ax + Vector((0, -0.03, 0.02)), Vector((s * 0.075, 0.26, 0.40)), 0.022, "steel"))
        v, f = vk.disc(REAR_AXLE + Vector((s * 0.085, 0, 0)), X, 0.02, 0.02, 6)
        parts.append(part("nut", v, f, [(ANY, "chrome", X, Z)]))
        # rear fender struts
        parts.append(tube(Vector((s * 0.075, 0.26, 0.40)), REAR_AXLE + Vector((s * 0.07, 0.15, 0.20)), 0.012))
    return parts


def tank():
    # teardrop: (y, z centre, half width, half height)
    secs = [(-0.56, 0.64, 0.03, 0.03), (-0.52, 0.655, 0.085, 0.065), (-0.42, 0.665, 0.115, 0.085),
            (-0.28, 0.65, 0.115, 0.08), (-0.16, 0.615, 0.09, 0.06), (-0.09, 0.59, 0.05, 0.035)]
    rings = [vk.ring(Vector((0, y, z)), X, Z, hw, hh, 12, 2.4) for y, z, hw, hh in secs]
    v, f = vk.loft(rings)
    cap = vk.disc(Vector((0.03, -0.42, 0.75)), Z, 0.02, 0.012, 8)
    return [part("tank", v, f, [(LEFT, "tank", -Y, Z), (RIGHT, "tank", Y, Z), (ANY, "gloss", X, Z)]),
            part("cap", cap[0], cap[1], [(ANY, "chrome", X, Z)])]


def seat():
    t = SEAT_TOP - 0.03
    secs = [(SEAT_Y - 0.17, t - 0.04, 0.03, 0.015), (SEAT_Y - 0.12, t - 0.01, 0.07, 0.025),
            (SEAT_Y - 0.02, t, 0.12, 0.03), (SEAT_Y + 0.06, t + 0.005, 0.13, 0.03),
            (SEAT_Y + 0.10, t + 0.01, 0.11, 0.025)]
    rings = [vk.ring(Vector((0, y, z)), X, Z, hw, hh, 10, 2.6) for y, z, hw, hh in secs]
    v, f = vk.loft(rings)
    parts = [part("seat", v, f, [(ANY, "seat", X, Y)])]
    for s in (1, -1):        # sprung seat: two coil springs under the back
        parts.append(tube(Vector((s * 0.07, SEAT_Y + 0.07, 0.36)),
                          Vector((s * 0.07, SEAT_Y + 0.07, t - 0.02)), 0.018, "chrome", 6))
    return parts


def engine():
    parts = []
    e = ENGINE
    # crankcase and gearbox
    v, f = vk.box((-0.09, e.y - 0.12, 0.11), (0.09, e.y + 0.10, e.z))
    parts.append(part("case", v, f, [(ANY, "fins", X, Z)]))
    v, f = vk.box((-0.07, e.y + 0.10, 0.12), (0.07, 0.12, 0.27))
    parts.append(part("gearbox", v, f, [(ANY, "black", X, Z)]))
    # primary cover on the left: a rounded chrome-edged lump
    v, f = vk.disc(Vector((0.11, e.y + 0.08, 0.19)), X, 0.085, 0.04, 12)
    parts.append(part("primary", v, f, [(ANY, "black", X, Z)]))
    v, f = vk.disc(Vector((0.135, e.y + 0.02, 0.2)), X, 0.05, 0.015, 10)
    parts.append(part("derby", v, f, [(ANY, "chrome", X, Z)]))
    # timing cover on the right
    v, f = vk.disc(Vector((-0.10, e.y - 0.05, 0.22)), X, 0.05, 0.03, 10)
    parts.append(part("timing", v, f, [(ANY, "chrome", X, Z)]))
    # two finned cylinders in a 45 degree V
    for ang in (-22.5, 22.5):
        a = math.radians(ang)
        d = Vector((0, math.sin(a), math.cos(a)))     # - forward, + back
        base = e + Vector((0, math.sin(a) * 0.05, 0))
        prof = [(0.0, 0.0), (0.0, 0.05)]
        for k in range(5):        # fins
            h = 0.02 + k * 0.035
            prof += [(h, 0.05), (h, 0.07), (h + 0.015, 0.07), (h + 0.015, 0.05)]
        top = prof[-1][0]
        prof += [(top + 0.01, 0.065), (top + 0.05, 0.065), (top + 0.07, 0.04), (top + 0.07, 0.0)]
        v, f, seg = vk.lathe(base, d, prof, 10)
        keys = []
        for sg in seg:
            if sg < 0:
                keys.append("chrome")
            elif sg >= len(prof) - 5:
                keys.append("chrome")         # rocker box on top
            else:
                keys.append("fins")
        # bright fin edges
        for i, sg in enumerate(seg):
            if 2 <= sg < len(prof) - 5 and (sg - 2) % 4 == 1:
                keys[i] = "steel"
        parts.append(part("cylinder", v, f, keys))
    # round air cleaner on the right
    v, f, seg = vk.lathe(Vector((-0.10, e.y, e.z + 0.10)), -X,
                         [(0.0, 0.0), (0.0, 0.085), (0.02, 0.09), (0.045, 0.08), (0.05, 0.0)], 14)
    parts.append(part("air", v, f, ["chrome"] * len(f)))
    # oil tank / battery box under the seat
    v, f = vk.box((-0.08, 0.02, 0.24), (0.08, 0.20, 0.38))
    parts.append(part("oil", v, f, [(ANY, "black", X, Z)]))
    return parts


def exhaust():
    """Two black pipes down the right side, the photo's slash-cut ends."""
    parts = []
    e = ENGINE
    for k, (ang, z) in enumerate(((-22.5, 0.16), (22.5, 0.215))):
        a = math.radians(ang)
        port = e + Vector((-0.06, math.sin(a) * 0.17 - 0.04 * (1 if ang < 0 else -1), 0.13))
        pts = [port, port + Vector((-0.07, -0.03 if ang < 0 else 0.03, -0.06)),
               Vector((-0.16, e.y - 0.02 + 0.06 * k, z + 0.02)), Vector((-0.17, 0.25, z)),
               Vector((-0.17, 0.62 - 0.05 * k, z + 0.02))]
        parts.append(bent(pts, 0.026, "black", 8))
    # heat shield on the front pipe, slightly brighter
    parts.append(tube(Vector((-0.17, -0.05, 0.18)), Vector((-0.17, 0.20, 0.17)), 0.032, "fins", 8))
    return parts


def rear_fender():
    """Bobbed: a short arc over the top of the rear wheel, the taillight on it."""
    rings = []
    for i in range(7):
        a = math.radians(-35 + 125 * i / 6)
        out = Vector((0, math.sin(a), math.cos(a)))
        rings.append(vk.ring(REAR_AXLE + out * (WHEEL_R + 0.03), X, out, 0.065, 0.01, 8, 3.0))
    v, f = vk.loft(rings)
    parts = [part("rfender", v, f, [(ANY, "black", X, Z)])]
    a = math.radians(70)
    p = REAR_AXLE + Vector((0, math.sin(a), math.cos(a))) * (WHEEL_R + 0.045)
    v, f = vk.box(p - Vector((0.025, 0.012, 0.015)), p + Vector((0.025, 0.012, 0.015)))
    parts.append(part("tail", v, f, [(BACK, "red", X, Z), (ANY, "black", X, Z)]))
    return parts


def pegs():
    parts = []
    for s in (1, -1):
        p = Vector((s * PEG.x, PEG.y, PEG.z))
        parts.append(tube(Vector((s * 0.06, PEG.y, PEG.z - 0.02)), p - Vector((s * 0.04, 0, 0)),
                          0.013, "black", 5))
        parts.append(tube(p - Vector((s * 0.045, 0, 0)), p + Vector((s * 0.04, 0, 0)), 0.02, "rubber", 6))
    return parts


# ---- steering ------------------------------------------------------------------
def steering_parts():
    parts = []
    ax = FRONT_AXLE
    up = steer_axis()
    lower, upper = on_axis(HEAD_LO - 0.04), on_axis(HEAD_HI + 0.03)
    for s in (1, -1):
        off = Vector((s * 0.075, 0, 0))
        # black fork tubes with chrome-free sliders and gaiters, like the photo
        parts.append(tube(ax + off, ax + off + up * 0.24, 0.026, "black", 8))
        parts.append(tube(ax + off + up * 0.24, ax + off + up * 0.32, 0.03, "rubber", 8))
        parts.append(tube(ax + off + up * 0.32, upper + off, 0.02, "steel", 8))
        v, f = vk.disc(ax + Vector((s * 0.09, 0, 0)), X, 0.018, 0.02, 6)
        parts.append(part("nut", v, f, [(ANY, "chrome", X, Z)]))
    for c in (lower, upper):                      # triple trees
        v, f = vk.box((-0.11, c.y - 0.035, c.z - 0.015), (0.11, c.y + 0.035, c.z + 0.015))
        parts.append(part("tree", v, f, [(ANY, "black", X, Z)]))
    # brake disc on the left of the wheel
    v, f = vk.disc(ax + Vector((0.05, 0, 0)), X, 0.12, 0.008, 14)
    parts.append(part("disc", v, f, [(ANY, "disc", X, Z)]))
    # round headlight in front of the lower tree
    hl = lower + Vector((0, -0.10, 0.05))
    v, f, seg = vk.lathe(hl, -Y, [(-0.05, 0.0), (-0.05, 0.03), (-0.02, 0.07), (0.035, 0.075),
                                  (0.04, 0.065), (0.04, 0.0)], 12)
    keys = ["black", "black", "black", "chrome", "lens"]
    parts.append(part("headlight", v, f, [keys[k] if k >= 0 else "black" for k in seg]))
    parts.append(tube(lower + Vector((0, -0.03, 0.0)), hl + Vector((0, 0.04, 0)), 0.015, "black", 5))
    # ape hangers: risers off the top tree, up and back to the grips
    for s in (1, -1):
        g = Vector((s * GRIP.x, GRIP.y, GRIP.z))
        base = upper + Vector((s * 0.045, 0, 0.01))
        parts.append(bent([base, base + Vector((s * 0.02, 0.01, 0.06)),
                           Vector((s * 0.15, g.y - 0.07, g.z + 0.02)),
                           Vector((s * 0.19, g.y - 0.01, g.z)), g - Vector((s * 0.06, 0, 0))],
                          0.014, "black", 6))
        parts.append(tube(g - Vector((s * 0.065, 0, 0)), g + Vector((s * 0.05, 0, 0)), 0.021, "rubber", 8))
        parts.append(tube(g + Vector((s * -0.06, -0.02, 0.0)), g + Vector((s * 0.03, -0.06, -0.015)),
                          0.006, "steel", 4))
        # small round mirror on the left, like the photo
        if s > 0:
            m = g + Vector((-0.06, 0.0, 0.12))
            parts.append(tube(g - Vector((0.06, 0, 0)), m, 0.006, "black", 4))
            v, f = vk.disc(m, Y, 0.03, 0.012, 10)
            parts.append(part("mirror", v, f, [(BACK, "chrome", X, Z), (ANY, "black", X, Z)]))
    # short front fender
    rings = []
    for i in range(5):
        a = math.radians(-55 + 70 * i / 4)
        out = Vector((0, math.sin(a), math.cos(a)))
        rings.append(vk.ring(ax + out * (WHEEL_R + 0.03), X, out, 0.055, 0.009, 8, 3.0))
    v, f = vk.loft(rings)
    parts.append(part("ffender", v, f, [(ANY, "black", X, Z)]))
    return parts


# ---- wheels --------------------------------------------------------------------
def chopper_wheel(name, center, width):
    r, w = WHEEL_R, width / 2
    rim = r - 0.075
    prof = [(-w * 0.55, rim), (-w * 0.9, rim + 0.012), (-w, rim + 0.03), (-w, rim + 0.055),
            (-w * 0.8, r - 0.008), (-w * 0.35, r), (w * 0.35, r), (w * 0.8, r - 0.008),
            (w, rim + 0.055), (w, rim + 0.03), (w * 0.9, rim + 0.012), (w * 0.55, rim),
            (-w * 0.55, rim)]
    keys = ["rubber", "whitewall", "whitewall", "rubber", "rubber", "rubber", "rubber",
            "rubber", "whitewall", "whitewall", "rubber", "chrome"]
    return vk.wheel(ATLAS, name, center, prof, keys, spokes=24, spoke_r=0.0035,
                    hub_r=0.035, hub_w=0.09, rim_r=rim, spoke_key="chrome", n=20)


# ---- assembly ------------------------------------------------------------------
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img = ATLAS.build(TEX_DIR)
    mats = vk.make_materials(img, "Chopper")

    body = vk.join(frame() + tank() + seat() + engine() + exhaust() + rear_fender() + pegs(),
                   "Chopper_Body")
    steer = vk.join(steering_parts(), "Chopper_Steering")
    wf = chopper_wheel("Chopper_WheelFront", FRONT_AXLE, 0.085)
    wr = chopper_wheel("Chopper_WheelRear", REAR_AXLE, 0.12)
    objs = (body, steer, wf, wr)
    for o in objs:
        vk.assign_materials(o, mats, ATLAS, METAL)

    tilt = Matrix.Rotation(math.radians(-STEER_TILT), 4, 'X')
    pivot = on_axis((GRIP.z - FRONT_AXLE.z) / steer_axis().z)
    vk.set_origin(steer, Matrix.Translation(pivot) @ tilt)
    vk.set_origin(wf, Matrix.Translation(FRONT_AXLE) @ tilt)
    vk.set_origin(wr, Matrix.Translation(REAR_AXLE))
    for child, parent in ((wr, body), (steer, body), (wf, steer)):
        vk.parent_keep(child, parent)

    print("CHOPPER tris:", vk.tri_count(objs))
    vk.export(HERE, "chopper", objs)
    if RENDER:
        vk.render_previews(RENDER_DIR, "chopper", (0, -0.25, 0.48), vk.PREVIEW_SHOTS, 2.0)


main()
