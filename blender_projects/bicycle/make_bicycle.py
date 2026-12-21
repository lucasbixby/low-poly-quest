"""Build a low-poly kid's bicycle (blue frame, white fork, black basket, chain
guard with blue brush strokes, training wheels) after refs/kids_bike.png, sized
for the chimp rider. Saves bicycle.blend and exports bicycle.glb.

Run headless:
  /Applications/Blender.app/Contents/MacOS/Blender -b --python make_bicycle.py
Optional `-- --render` also renders preview shots into renders/.

Same conventions as vespa/make_vespa.py (see ../vehicle_kit.py): faces -Y,
origin on the floor under the rider's seat, chimp units, 2.5x in Godot like
the chimp. The rider's left is +X; the chain guard is on the right (-X).

Objects (separate so Godot can animate them):
  Bicycle_Body           frame, saddle, fenders, chain guard
    Bicycle_WheelRear    origin on the rear axle, spin about local X
    Bicycle_TrainerL/R   training wheels, origin on their axles, spin about X
    Bicycle_Crank        crank arms, origin on the bottom bracket, turn about X
                         (crank angle 0 = left pedal straight forward; turning
                         +X moves the front pedal down, the same way as the
                         wheels when riding forward)
      Bicycle_PedalL/R   origin on the pedal spindle; counter-rotate them to
                         keep the pedals flat
    Bicycle_Steering     fork, bars, grips, bell, basket, front fender; origin
                         on the steering axis, steer about local Z (Godot:
                         local Y), which leans back STEER_TILT degrees
      Bicycle_WheelFront origin on the front axle, spin about local X

animate_chimp.py's ride_pedal_loop uses SEAT_TOP, BB, CRANK and GRIP: keep
them in step if they change here.
"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/bicycle"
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
WHEEL_R = 0.19                 # a 14" kid's wheel next to the 1.26 m chimp
FRONT_AXLE = Vector((0, -0.50, WHEEL_R))
REAR_AXLE = Vector((0, 0.27, WHEEL_R))
BB = Vector((0, -0.06, 0.18))  # bottom bracket (crank axle)
CRANK = 0.075                  # crank arm length
PEDAL_X = 0.115                # pedal spindle distance from the centre line
SEAT_TOP = 0.46                # rider's hips sit around y = 0.06
SEAT_Y = 0.08
GRIP = Vector((0.20, -0.36, 0.74))     # centre of the left grip (mirror for right)
STEER_TILT = 18.0              # head tube angle from vertical
TRAINER_R = 0.07
TRAINER = Vector((0.20, 0.32, TRAINER_R + 0.012))   # left trainer axle (mirror)
TUBE = 0.021                   # frame tube radius

# sRGB colours sampled from the reference photo
COLOURS = {
    "blue": (0.12, 0.40, 0.86), "blue_dark": (0.08, 0.27, 0.62),
    "white": (0.93, 0.94, 0.96), "black": (0.07, 0.07, 0.08),
    "rubber": (0.05, 0.05, 0.055), "seat": (0.16, 0.16, 0.17),
    "chrome": (0.70, 0.71, 0.74), "grey": (0.40, 0.41, 0.43),
    "amber": (0.95, 0.55, 0.10), "basket_in": (0.03, 0.03, 0.04),
}


def paint_guard(size):
    """White chain guard with blue brush strokes and dark specks."""
    rng = np.random.default_rng(7)
    px = np.empty((size, size, 3), dtype=np.float32)
    px[:] = COLOURS["white"]
    yy, xx = np.mgrid[0:size, 0:size] / size
    for _ in range(9):
        cx, cy = rng.uniform(0.1, 0.9, 2)
        ang = rng.uniform(-0.8, 0.8)
        length, width = rng.uniform(0.15, 0.35), rng.uniform(0.03, 0.07)
        dx, dy = xx - cx, yy - cy
        a = dx * math.cos(ang) + dy * math.sin(ang)
        b = -dx * math.sin(ang) + dy * math.cos(ang)
        taper = np.clip(1 - (2 * a / length) ** 2, 0, 1) ** 0.3
        mask = (np.abs(a) < length / 2) & (np.abs(b) < width * taper)
        px[mask] = COLOURS["blue"] if rng.random() < 0.6 else (0.45, 0.70, 0.98)
    for _ in range(40):
        cx, cy = rng.uniform(0, 1, 2)
        px[(np.abs(xx - cx) < 0.012) & (np.abs(yy - cy) < 0.02)] = (0.10, 0.14, 0.30)
    return px


def paint_basket(size):
    """Black plastic basket wall with rows of round holes."""
    px = np.empty((size, size, 3), dtype=np.float32)
    px[:] = COLOURS["black"]
    yy, xx = np.mgrid[0:size, 0:size] / size
    for row in range(4):
        for col in range(6):
            cx = (col + 0.5 + 0.5 * (row % 2)) / 6.3
            cy = 0.16 + row * 0.22
            hole = ((xx - cx) / 0.055) ** 2 + ((yy - cy) / 0.075) ** 2 < 1
            px[hole] = (0.30, 0.30, 0.32)
    # a little blue sticker, like the photo's
    px[(np.abs(xx - 0.8) < 0.07) & (np.abs(yy - 0.3) < 0.1)] = (0.30, 0.62, 0.98)
    return px


def paint_bell(size):
    yy, xx = np.mgrid[0:size, 0:size] / size
    px = np.empty((size, size, 3), dtype=np.float32)
    shade = 0.55 + 0.35 * (1 - yy)
    px[..., 0] = px[..., 1] = shade
    px[..., 2] = shade + 0.03
    return px


ATLAS = vk.Atlas("bicycle_atlas", COLOURS,
                 {"guard": paint_guard, "basket": paint_basket, "bell": paint_bell})
METAL = ("chrome", "bell")


def part(name, v, f, rules):
    return vk.make_part(ATLAS, name, v, f, rules)


def tube(p0, p1, r=TUBE, key="blue", n=6):
    v, f = vk.tube(Vector(p0), Vector(p1), r, n)
    return part("tube", v, f, [(ANY, key, X, Z)])


def bent(points, r=TUBE, key="blue", n=6):
    v, f = vk.path_tube(points, r, n)
    return part("tube", v, f, [(ANY, key, X, Z)])


def steer_axis():
    a = math.radians(STEER_TILT)
    return Vector((0, math.sin(a), math.cos(a)))


def on_axis(s):
    """Point on the steering axis, s metres up from the front axle."""
    return FRONT_AXLE + steer_axis() * s


HEAD_LO, HEAD_HI = 0.29, 0.43        # head tube along the steering axis


# ---- frame and body parts -------------------------------------------------------
def frame():
    parts = []
    hl, hh = on_axis(HEAD_LO), on_axis(HEAD_HI)
    parts.append(tube(hl, hh, 0.028, "blue", 8))                       # head tube
    seat_top = Vector((0, SEAT_Y - 0.01, SEAT_TOP - 0.09))
    seat_cluster = BB.lerp(seat_top, 0.78)
    parts.append(tube(BB, seat_top, TUBE, "blue"))                     # seat tube
    # top tube: drops from the head tube, then runs low back to the seat tube
    a = on_axis(HEAD_HI - 0.03)
    parts.append(bent([a, a + Vector((0, 0.10, -0.06)), Vector((0, -0.17, 0.375)),
                       seat_cluster], TUBE))
    parts.append(bent([on_axis(HEAD_LO + 0.02), Vector((0, -0.25, 0.30)), BB], TUBE))
    for s in (1, -1):                                                 # stays
        ax = REAR_AXLE + Vector((s * 0.045, 0, 0))
        parts.append(tube(BB + Vector((s * 0.03, 0, 0)), ax, 0.013, "blue"))
        parts.append(tube(seat_cluster + Vector((s * 0.015, 0, 0)), ax, 0.013, "blue"))
    # bottom bracket shell
    v, f = vk.disc(BB, X, 0.03, 0.08, 8)
    parts.append(part("bb", v, f, [(ANY, "blue_dark", X, Z)]))
    # seat post and the clamp
    parts.append(tube(seat_top, seat_top + Vector((0, 0.012, 0.06)), 0.015, "chrome"))
    parts.append(tube(seat_top - Vector((0, 0.004, 0.012)), seat_top + Vector((0, 0.004, 0.012)),
                      0.026, "black"))
    return parts


def saddle():
    # (y, z centre, half width, half height): nose at the front, wide at the back
    t = SEAT_TOP - 0.025
    secs = [(SEAT_Y - 0.11, t, 0.035, 0.022), (SEAT_Y - 0.07, t + 0.002, 0.05, 0.025),
            (SEAT_Y + 0.0, t, 0.085, 0.026), (SEAT_Y + 0.05, t, 0.095, 0.026),
            (SEAT_Y + 0.075, t - 0.002, 0.08, 0.022)]
    rings = [vk.ring(Vector((0, y, z)), X, Z, hw, hh, 10, 2.6) for y, z, hw, hh in secs]
    v, f = vk.loft(rings)
    return part("saddle", v, f, [(UP, "seat", X, Y), (ANY, "black", X, Z)])


def fender(axle, a0, a1, width=0.07, gap=0.035, tail=0.0, steps=7):
    """An arched mudguard over a wheel from angle a0 to a1 (degrees, 0 = top,
    + toward the back), with an optional flat flap sticking out at the end."""
    rings = []
    for i in range(steps):
        a = math.radians(a0 + (a1 - a0) * i / (steps - 1))
        out = Vector((0, math.sin(a), math.cos(a)))
        rings.append(vk.ring(axle + out * (WHEEL_R + gap), X, out, width / 2, 0.008, 6, 3.0))
    if tail:
        a = math.radians(a1)
        out = Vector((0, math.sin(a), math.cos(a)))
        along = Vector((0, math.cos(a), -math.sin(a)))
        end = axle + out * (WHEEL_R + gap) + along * tail
        rings.append(vk.ring(end, X, out, width / 2 * 1.2, 0.008, 6, 3.0))
    v, f = vk.loft(rings)
    return part("fender", v, f, [(ANY, "black", X, Z)])


def chain_guard():
    """Flat rounded guard over the chain on the right, from the chainring back
    toward the rear axle; the big round end covers the chainring."""
    x0, x1 = -0.055, -0.075
    pts = []
    n = 20
    for i in range(n):          # stadium outline: big circle at BB, small at the rear
        a = 2 * math.pi * i / n
        if math.cos(a) < 0:     # front half round the chainring
            c, r = BB, 0.085
        else:
            c, r = REAR_AXLE.lerp(BB, 0.15), 0.05
        pts.append(Vector((0, c.y - math.cos(a) * r, c.z + math.sin(a) * r)))
    outer = [p + Vector((x1, 0, 0)) for p in pts]
    inner = [p + Vector((x0, 0, 0)) for p in pts]
    v, f = vk.loft([inner, outer])
    return part("guard", v, f, [(RIGHT, "guard", Y, Z), (ANY, "white", X, Z)])


def kickstand_and_trainer_brackets():
    parts = []
    for s in (1, -1):
        ax = REAR_AXLE + Vector((s * 0.06, 0, 0))
        t = Vector((s * TRAINER.x, TRAINER.y, TRAINER.z))
        knee = Vector((s * 0.12, REAR_AXLE.y + 0.03, REAR_AXLE.z - 0.04))
        v, f = vk.path_tube([ax, knee, t + Vector((-s * 0.02, 0, 0.0))], 0.011, 5)
        parts.append(part("bracket", v, f, [(ANY, "black", X, Z)]))
        # axle nut
        v, f = vk.disc(REAR_AXLE + Vector((s * 0.07, 0, 0)), X, 0.014, 0.02, 6)
        parts.append(part("nut", v, f, [(ANY, "chrome", X, Z)]))
    return parts


# ---- crank ---------------------------------------------------------------------
def crank_parts():
    """Arms at angle 0: left pedal straight forward (-Y), right one back."""
    parts = []
    v, f = vk.disc(BB + Vector((-0.06, 0, 0)), X, 0.07, 0.008, 14)   # chainring
    parts.append(part("ring", v, f, [(ANY, "grey", X, Z)]))
    for s, d in ((1, -1), (-1, 1)):
        a = BB + Vector((s * 0.05, 0, 0))
        b = BB + Vector((s * (PEDAL_X - 0.025), d * CRANK, 0))
        v, f = vk.box((min(a.x, b.x) - 0.006, min(a.y, b.y) - 0.012, -0.01 + BB.z),
                      (max(a.x, b.x) + 0.006, max(a.y, b.y) + 0.012, 0.01 + BB.z))
        parts.append(part("arm", v, f, [(ANY, "black", X, Z)]))
    return parts


def pedal(s, d):
    c = BB + Vector((s * PEDAL_X, d * CRANK, 0))
    v, f = vk.box((c.x - 0.04, c.y - 0.022, c.z - 0.01), (c.x + 0.04, c.y + 0.022, c.z + 0.01))
    p = part("pedal", v, f, [(UP, "black", X, Y), (DOWN, "black", X, Y),
                             (BACK, "amber", X, Z), (ANY, "black", X, Z)])
    v, f = vk.tube(c - Vector((s * 0.025, 0, 0)), c, 0.006, 5)
    return vk.join([p, part("spindle", v, f, [(ANY, "chrome", X, Z)])],
                   "Bicycle_Pedal" + ("L" if s > 0 else "R")), c


# ---- steering ------------------------------------------------------------------
def steering_parts():
    parts = []
    ax = FRONT_AXLE
    crown = on_axis(HEAD_LO - 0.02)
    # white fork legs from the crown to the axle, a slight forward rake
    for s in (1, -1):
        top = crown + Vector((s * 0.045, 0, 0))
        parts.append(tube(top, ax + Vector((s * 0.045, -0.01, 0)), 0.016, "white", 6))
        v, f = vk.disc(ax + Vector((s * 0.06, 0, 0)), X, 0.013, 0.018, 6)
        parts.append(part("nut", v, f, [(ANY, "chrome", X, Z)]))
    v, f = vk.box((-0.06, crown.y - 0.025, crown.z - 0.015), (0.06, crown.y + 0.025, crown.z + 0.02))
    parts.append(part("crown", v, f, [(ANY, "white", X, Z)]))
    # stem up out of the head tube, then the riser bar sweeping back to the grips
    stem_top = on_axis(HEAD_HI + 0.08)
    parts.append(tube(on_axis(HEAD_HI - 0.01), stem_top, 0.016, "black", 6))
    for s in (1, -1):
        g = Vector((s * GRIP.x, GRIP.y, GRIP.z))
        parts.append(bent([stem_top, stem_top + Vector((s * 0.06, 0.0, 0.02)),
                           Vector((s * 0.13, g.y - 0.02, g.z - 0.03)), g - Vector((s * 0.06, 0, 0))],
                          0.012, "black", 6))
        v, f = vk.tube(g - Vector((s * 0.065, 0, 0)), g + Vector((s * 0.035, 0, 0)), 0.02, 8)
        parts.append(part("grip", v, f, [(ANY, "rubber", X, Z)]))
        v, f = vk.disc(g + Vector((s * 0.04, 0, 0)), X, 0.027, 0.012, 8)        # bar-end knob
        parts.append(part("knob", v, f, [(ANY, "rubber", X, Z)]))
        # brake lever (the photo has one on the right)
        if s < 0:
            parts.append(tube(g + Vector((s * -0.05, -0.02, 0.0)),
                              g + Vector((s * 0.01, -0.06, -0.02)), 0.006, "grey", 4))
    v, f = vk.tube(stem_top - Vector((0.07, 0, 0)), stem_top + Vector((0.07, 0, 0)), 0.014, 6)
    parts.append(part("clamp", v, f, [(ANY, "black", X, Z)]))
    # bell on the left of the bar, a dome on a short post
    b = Vector((0.10, GRIP.y - 0.01, GRIP.z + 0.015))
    v, f, _ = vk.lathe(b, Z, [(0.0, 0.028), (0.012, 0.027), (0.025, 0.016), (0.03, 0.0)], 10)
    parts.append(part("bell", v, f, [(ANY, "bell", X, Z)]))
    # basket hung in front of the bars
    parts.append(basket(stem_top))
    # front mudguard: a short arc ahead of and over the wheel
    parts.append(fender(ax, -60, 10, 0.065, 0.03))
    return parts


def basket(stem_top):
    c = Vector((0, stem_top.y - 0.15, stem_top.z - 0.10))     # centre of the bottom
    def rect(z, hw, hd):
        return [c + Vector((-hw, -hd, z)), c + Vector((hw, -hd, z)),
                c + Vector((hw, hd, z)), c + Vector((-hw, hd, z))]
    bot, top = rect(0.0, 0.11, 0.075), rect(0.15, 0.13, 0.09)
    v, f = vk.loft([bot, top], cap_start=True, cap_end=False)
    # an open top: a thick wall (outer and inner skin joined by the rim), a
    # closed shell, so recalc_face_normals points the inner skin into the basket
    inner_bot = rect(0.012, 0.10, 0.065)
    inner_top = rect(0.15, 0.12, 0.08)
    vi, fi = vk.loft([inner_top, inner_bot], cap_start=False, cap_end=True)
    off = len(v)
    v = v + vi
    f = f + [tuple(i + off for i in face) for face in fi]
    # rim between the outer and the inner top edge
    for i in range(4):
        j = (i + 1) % 4
        f.append((4 + i, 4 + j, off + j, off + i))
    me = part("basket", v, f, [(UP, "black", X, Y), (DOWN, "basket_in", X, Y),
                               (FRONT, "basket", X, Z), (SIDE, "basket", Y, Z),
                               (ANY, "basket", X, Z)])
    # mounting straps up to the bars
    s1 = tube(c + Vector((0.06, 0.09, 0.15)), stem_top + Vector((0.05, 0, -0.01)), 0.008, "black", 4)
    s2 = tube(c + Vector((-0.06, 0.09, 0.15)), stem_top + Vector((-0.05, 0, -0.01)), 0.008, "black", 4)
    return vk.join([me, s1, s2], "basket")


# ---- wheels --------------------------------------------------------------------
def bike_wheel(name, center):
    r = WHEEL_R
    # tyre profile (x, radius) from the inner rim edge on one side round to the other
    prof = [(-0.014, r - 0.05), (-0.018, r - 0.04), (-0.03, r - 0.028), (-0.032, r - 0.012),
            (-0.018, r), (0.018, r), (0.032, r - 0.012), (0.03, r - 0.028),
            (0.018, r - 0.04), (0.014, r - 0.05), (-0.014, r - 0.05)]
    keys = ["chrome", "rubber", "rubber", "rubber", "rubber", "rubber", "rubber",
            "rubber", "chrome", "chrome", "chrome"]
    return vk.wheel(ATLAS, name, center, prof, keys, spokes=16, spoke_r=0.0035,
                    hub_r=0.022, hub_w=0.06, rim_r=r - 0.05, spoke_key="chrome", n=18)


def trainer(s):
    c = Vector((s * TRAINER.x, TRAINER.y, TRAINER.z))
    r = TRAINER_R
    prof = [(-0.015, 0.0), (-0.015, r - 0.012), (-0.01, r), (0.01, r), (0.015, r - 0.012),
            (0.015, 0.0)]
    v, f, seg = vk.lathe(c, X, prof, 12)
    keys = ["black", "rubber", "rubber", "rubber", "black"]
    return part("Bicycle_Trainer" + ("L" if s > 0 else "R"), v, f,
                [keys[k] if k >= 0 else "black" for k in seg]), c


# ---- assembly ------------------------------------------------------------------
def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img = ATLAS.build(TEX_DIR)
    mats = vk.make_materials(img, "Bicycle")

    body = vk.join(frame() + [saddle(), fender(REAR_AXLE, -25, 80, 0.075, 0.035, tail=0.09),
                              chain_guard()] + kickstand_and_trainer_brackets(), "Bicycle_Body")
    steer = vk.join(steering_parts(), "Bicycle_Steering")
    wf = bike_wheel("Bicycle_WheelFront", FRONT_AXLE)
    wr = bike_wheel("Bicycle_WheelRear", REAR_AXLE)
    crank = vk.join(crank_parts(), "Bicycle_Crank")
    pl, pl_c = pedal(1, -1)
    pr, pr_c = pedal(-1, 1)
    tl, tl_c = trainer(1)
    tr, tr_c = trainer(-1)
    objs = (body, steer, wf, wr, crank, pl, pr, tl, tr)
    for o in objs:
        vk.assign_materials(o, mats, ATLAS, METAL)

    tilt = Matrix.Rotation(math.radians(-STEER_TILT), 4, 'X')    # local Z = steer axis
    pivot = on_axis((GRIP.z - FRONT_AXLE.z) / steer_axis().z)
    vk.set_origin(steer, Matrix.Translation(pivot) @ tilt)
    vk.set_origin(wf, Matrix.Translation(FRONT_AXLE) @ tilt)
    vk.set_origin(wr, Matrix.Translation(REAR_AXLE))
    vk.set_origin(crank, Matrix.Translation(BB))
    vk.set_origin(pl, Matrix.Translation(pl_c))
    vk.set_origin(pr, Matrix.Translation(pr_c))
    vk.set_origin(tl, Matrix.Translation(tl_c))
    vk.set_origin(tr, Matrix.Translation(tr_c))
    for child, parent in ((wr, body), (steer, body), (wf, steer), (crank, body),
                          (pl, crank), (pr, crank), (tl, body), (tr, body)):
        vk.parent_keep(child, parent)

    print("BICYCLE tris:", vk.tri_count(objs))
    vk.export(HERE, "bicycle", objs)
    if RENDER:
        vk.render_previews(RENDER_DIR, "bicycle", (0, -0.12, 0.42), vk.PREVIEW_SHOTS, 1.35)


main()
