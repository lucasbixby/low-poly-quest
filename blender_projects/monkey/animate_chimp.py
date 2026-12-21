"""Animate the rigged chimp, then save chimp.blend and export chimp.glb with all
clips for Godot.

Run after rig_chimp.py:
  /Applications/Blender.app/Contents/MacOS/Blender -b chimp.blend --python animate_chimp.py
Options after `--`: `--out DIR` writes the .blend/.glb/renders elsewhere,
`--render` also renders check frames of every clip into renders/anim_*.png.

Clips (30 fps, in place: the body does not travel, move the node in Godot):
  idle_loop            4 s   hunched rest: curved back, bent elbows, curled
                             hands, breathing, weight shift, looking around
  adjust_loop          4 s   fidget that starts and ends on the idle pose:
                             shifts weight, scratches the side of its head,
                             glances about and settles
  walk_forward_loop    ~1 s  hunched two-legged walk with swinging arms
  walk_backward_loop   ~1 s  the same steps played in reverse
  sprint_loop          0.6 s four-legged gallop on the knuckles
  jump_<dir>           46 fr dip, liftoff at frame 7, airborne, touchdown at
                             frame 31, absorb, back to idle by frame 46
                             <dir>: standing, forward, backward, left, right
  ride_sit_loop        2 s   seated on the Vespa (blender_projects/vespa): hands
                             on the grips, feet on the floorboard, gentle
                             road bounce and looking around. Put the chimp at
                             the scooter's origin with the same scale.
  ride_pedal_loop      40 fr pedalling the kid's bicycle (blender_projects/
                             bicycle): one crank turn per loop, frame 0 = left
                             pedal forward. Godot seeks it to the crank angle.
  ride_chopper_loop    2 s   laid back on the chopper (blender_projects/chopper):
                             arms up on the ape hangers, feet on the pegs, slow
                             head nod to the V-twin's lub-dub beat.
The *_loop clips loop (last frame repeats the first; Godot loops them by
name). The jump clips play once.

How poses are made: every clip is a function of time that returns
  fk:   rotations per bone, as world-axis steps relative to the parent (the
        axes are those of the T-pose: +X tips a bone's top forward)
  hips: offset of the hips in metres
  ik:   targets for the ankles / wrists, solved with a two-bone IK here in
        Python (knee/elbow bend toward a pole), with an optional fixed world
        orientation for the foot or hand
and is baked to plain rotation keys, so Godot needs no constraints.
"""
import bpy, math, os, sys
from mathutils import Vector, Quaternion, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in dir() else \
    "/Users/lucasbixby/Documents/GoDot Games/low-poly-quest/blender_projects/monkey"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[argv.index("--out") + 1] if "--out" in argv else HERE
RENDER = "--render" in argv
os.makedirs(os.path.join(OUT, "renders"), exist_ok=True)

FPS = 30
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
TAU = 2 * math.pi
SIDES = (("L", 1), ("R", -1))


def wave(t, cycles=1, phase=0.0):
    return math.sin(TAU * (cycles * t + phase))


def smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---- rig data ---------------------------------------------------------------
RIG = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
BONES = RIG.data.bones
REST = {b.name: b.matrix_local.copy() for b in BONES}
PARENT = {b.name: (b.parent.name if b.parent else None) for b in BONES}
ORDER = []


def _walk(b):
    ORDER.append(b.name)
    for c in b.children:
        _walk(c)


for b in BONES:
    if b.parent is None:
        _walk(b)
REL = {n: (REST[PARENT[n]].inverted() @ REST[n]) if PARENT[n] else REST[n].copy()
       for n in REST}
CHAINS = {"leg.L": ("thigh.L", "shin.L", "foot.L"), "leg.R": ("thigh.R", "shin.R", "foot.R"),
          "arm.L": ("upper_arm.L", "forearm.L", "hand.L"),
          "arm.R": ("upper_arm.R", "forearm.R", "hand.R")}
CHAIN_OF = {c[0]: k for k, c in CHAINS.items()}
ANKLE = {s: REST["foot." + s].translation.copy() for s, _ in SIDES}
TAIL = sorted(n for n in REST if n.startswith("tail_"))


def rest_rot(name):
    return REST[name].to_3x3()


def local_quat(name, steps):
    """World-axis rotations (in order) expressed in the bone's rest frame."""
    q = Quaternion()
    for axis, deg in steps:
        q = Quaternion(axis, math.radians(deg)) @ q
    r = REST[name].to_quaternion()
    return r.inverted() @ q @ r


def aim(base, head, direction):
    """base's rotation turned (minimal twist) so its Y axis points along direction."""
    y0 = base.col[1].xyz.normalized()
    r = y0.rotation_difference(direction.normalized()).to_matrix()
    m = (r @ base.to_3x3()).to_4x4()
    m.translation = head
    return m


def solve(spec):
    """Pose matrices (armature space) for every bone from a pose spec."""
    fk, ik = spec.get("fk", {}), spec.get("ik", {})
    P = {}
    for name in ORDER:
        if name in P:
            continue
        par = PARENT[name]
        base = (P[par] @ REL[name]) if par else REL[name].copy()
        chain = CHAIN_OF.get(name)
        if chain and chain in ik:
            a, b, c = CHAINS[chain]
            target, pole, end_rot = ik[chain]
            H = base.translation.copy()
            l1, l2 = BONES[a].length, BONES[b].length
            d = target - H
            dist = min(max(d.length, abs(l1 - l2) + 1e-3), (l1 + l2) * 0.9995)
            u = d.normalized()
            ca = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
            sa = math.sqrt(max(0.0, 1 - ca * ca))
            v = pole - u * pole.dot(u)
            v = v.normalized() if v.length > 1e-6 else Vector((0, -1, 0))
            K = H + (u * ca + v * sa) * l1
            E = H + u * dist
            P[a] = aim(base, H, K - H)
            P[b] = aim(P[a] @ REL[b], K, E - K)
            if end_rot is None:
                cb = P[b] @ REL[c]
                q = local_quat(c, fk.get(c, []))
                P[c] = cb @ q.to_matrix().to_4x4()
            else:
                P[c] = end_rot.to_4x4()
                P[c].translation = E
            continue
        q = local_quat(name, fk.get(name, []))
        m = base @ q.to_matrix().to_4x4()
        if name == "hips" and "hips" in spec:
            m = Matrix.Translation(spec["hips"]) @ m
        P[name] = m
    return P


def to_basis(P):
    out = {}
    for name in ORDER:
        par = PARENT[name]
        rel = REL[name] if par else REST[name]
        m = rel.inverted() @ (P[par].inverted() @ P[name] if par else P[name])
        loc, rot, _ = m.decompose()
        out[name] = (loc, rot)
    return out


def blend(b0, b1, w):
    return {n: (b0[n][0].lerp(b1[n][0], w), b0[n][1].slerp(b1[n][1], w)) for n in b0}


def foot_rot(s, pitch=0.0, yaw=0.0):
    return (Matrix.Rotation(math.radians(yaw), 3, 'Z')
            @ Matrix.Rotation(math.radians(pitch), 3, 'X') @ rest_rot("foot." + s))


def knuckle_rot(side, s, pitch=0.0):
    """Hand pointing straight down, palm facing in and back (knuckle-walking)."""
    return (Matrix.Rotation(math.radians(pitch), 3, 'X')
            @ Matrix.Rotation(math.radians(-s * 35), 3, 'Z')
            @ Matrix.Rotation(math.radians(s * 90), 3, 'Y') @ rest_rot("hand." + side))


# ---- shared pieces ----------------------------------------------------------
def hunched_arms(fk, s, lean, swing=0.0, elbow=30.0, breath=0.0):
    """Long arms hanging from rounded shoulders with soft elbows and curled hands."""
    side = "LR"[s < 0]
    fk["clavicle." + side] = [(Z, -s * 10), (Y, s * (5 + breath))]
    fk["upper_arm." + side] = [(Y, s * 74), (Z, -s * 8), (X, -lean * 0.95 + swing)]
    fk["forearm." + side] = [(Z, -s * (elbow + breath * 1.5)), (X, 8)]
    fk["hand." + side] = [(Y, s * 14), (Z, -s * 6)]
    fk["fingers." + side] = [(Y, s * 50)]


def tail_fk(fk, t, droop, sway=6.0, cycles=1, lift=0.0):
    for i, n in enumerate(TAIL):
        fk[n] = [(X, droop[i] + lift + 2.5 * wave(t, cycles, 0.1 * i)),
                 (Z, (sway + 2 * i) * wave(t, cycles, -0.09 * i))]


IDLE_TAIL = (-30, -22, -14, -6, 8, 18)


# ---- clips ------------------------------------------------------------------
def idle(t):
    breath = wave(t, 2)
    shift = wave(t, 1)
    look = wave(t, 1, 0.15)
    fk = {}
    # a rounded back: the bend is spread over hips, spine and chest
    lh, ls, lc = 14, 15, 15
    fk["hips"] = [(X, lh + 1.0 * breath), (Y, 2.0 * shift)]
    fk["spine"] = [(X, ls - 0.8 * breath), (Y, -1.2 * shift), (Z, 1.5 * look)]
    fk["chest"] = [(X, lc - 1.6 * breath), (Z, 2.5 * look)]
    lean = lh + ls + lc
    fk["neck"] = [(X, -lean * 0.5 + 1.0 * breath), (Z, 6 * look)]
    fk["head"] = [(X, -lean * 0.4), (Z, 12 * look), (Y, 3 * wave(t, 1, 0.4))]
    for side, s in SIDES:
        sway = 2.5 * wave(t, 1, 0.25 if s > 0 else 0.75) + 1.0 * breath
        hunched_arms(fk, s, lean, swing=sway, breath=breath)
    tail_fk(fk, t, IDLE_TAIL)
    ik = {}
    for side, s in SIDES:
        a = ANKLE[side]
        ik["leg." + side] = (Vector((a.x + s * 0.01, a.y, a.z)),
                             Vector((s * 0.35, -1, 0)), foot_rot(side, yaw=-s * 8))
    hips = Vector((0.012 * shift, 0.03, -0.075 + 0.004 * breath))
    return {"fk": fk, "ik": ik, "hips": hips}


EAR_R = Vector((-0.13, 0.0, 1.17))      # side of the head, chimp's right


def adjust(t):
    spec = idle(t)
    # envelopes: weight shift over the clip, scratch in the middle, settle at the end
    w_scratch = smooth((t - 0.12) / 0.18) * (1 - smooth((t - 0.62) / 0.18))
    w_shift = math.sin(math.pi * t) ** 2
    settle = math.sin(math.pi * smooth((t - 0.75) / 0.25)) if t > 0.75 else 0.0
    fk = spec["fk"]
    fk["hips"] = fk["hips"] + [(Y, -4 * w_shift)]
    fk["spine"] = fk["spine"] + [(Y, 3 * w_shift)]
    fk["chest"] = fk["chest"] + [(Z, -6 * w_scratch), (X, 4 * settle)]
    fk["neck"] = fk["neck"] + [(Y, -6 * w_scratch)]
    fk["head"] = fk["head"] + [(Y, -10 * w_scratch), (Z, 14 * w_scratch)]
    spec["hips"] = spec["hips"] + Vector((-0.02 * w_shift, 0, -0.012 * settle))
    for side, s in SIDES:   # the free leg relaxes, the loaded one takes the weight
        target, pole, rot = spec["ik"]["leg." + side]
        spec["ik"]["leg." + side] = (target, pole, rot)
    spec["scratch"] = w_scratch
    spec["scratch_t"] = t
    return spec


def adjust_basis(t):
    spec = adjust(t)
    P = solve(spec)
    b_fk = to_basis(P)
    w = spec["scratch"]
    if w <= 1e-4:
        return b_fk
    # right hand up to the side of the head, scratching
    chest = P["chest"] @ REST["chest"].inverted()
    jitter = Vector((0.0, 0.012 * wave(t, 18), 0.015 * wave(t, 18, 0.25)))
    target = chest @ (EAR_R + Vector((-0.04, 0.03, -0.04)) + jitter)
    spec["ik"]["arm.R"] = (target, Vector((-1, 0.4, -0.6)), None)
    spec["fk"]["hand.R"] = [(Y, -25), (Z, 15)]
    spec["fk"]["fingers.R"] = [(Y, -60 - 15 * wave(t, 18))]
    b_ik = to_basis(solve(spec))
    return blend(b_fk, b_ik, w)


WALK_STRIDE, WALK_LIFT, WALK_DUTY = 0.30, 0.07, 0.6


def walk(t):
    fk = {}
    lh, ls, lc = 18, 14, 12
    lean = lh + ls + lc
    roll = math.cos(TAU * (t - 0.3))          # + when the left leg carries the weight
    bob = math.cos(TAU * 2 * (t - 0.3))       # high at mid-stance
    fk["hips"] = [(X, lh), (Y, 3 * roll), (Z, -6 * math.cos(TAU * t))]
    fk["spine"] = [(X, ls + 1.5 * bob), (Y, -2 * roll), (Z, 4 * math.cos(TAU * t))]
    fk["chest"] = [(X, lc), (Z, 5 * math.cos(TAU * t))]
    fk["neck"] = [(X, -lean * 0.5 - 1.5 * bob), (Z, -3 * math.cos(TAU * t))]
    fk["head"] = [(X, -lean * 0.4), (Z, -2 * math.cos(TAU * t))]
    for side, s in SIDES:
        # arms swing against the legs: left arm is back when the left foot is forward
        hunched_arms(fk, s, lean, swing=s * 16 * math.cos(TAU * t), elbow=34)
    tail_fk(fk, t, IDLE_TAIL, sway=8, lift=6)
    ik = {}
    for side, s in SIDES:
        ph = (t + (0.0 if s > 0 else 0.5)) % 1.0
        a = ANKLE[side]
        if ph < WALK_DUTY:                    # planted, sliding back under the body
            u = ph / WALK_DUTY
            y, z, pitch = -WALK_STRIDE / 2 + WALK_STRIDE * u, a.z, 0.0
            pitch = -12 * smooth((u - 0.75) / 0.25)    # heel lifts before toe-off
        else:                                 # swinging forward
            u = (ph - WALK_DUTY) / (1 - WALK_DUTY)
            y = WALK_STRIDE / 2 - WALK_STRIDE * smooth(u)
            z = a.z + WALK_LIFT * math.sin(math.pi * u)
            pitch = -12 * (1 - smooth(u * 2)) + 10 * math.sin(math.pi * u)
        ik["leg." + side] = (Vector((a.x + s * 0.012, a.y + y, z)),
                             Vector((s * 0.3, -1, 0)), foot_rot(side, pitch, yaw=-s * 6))
    hips = Vector((0.012 * roll, 0.03, -0.085 + 0.012 * bob))
    return {"fk": fk, "ik": ik, "hips": hips}


def walk_backward(t):
    return walk(1.0 - t)


# rotary gallop: hind left, hind right, then fore right, fore left
GALLOP_PHASE = {"leg.L": 0.0, "leg.R": 0.10, "arm.R": 0.45, "arm.L": 0.55}
GALLOP_DUTY, GALLOP_STRIDE = 0.38, 0.42
GALLOP_LEAN = (34, 22, 14)


def gallop_body(t):
    flex = math.sin(TAU * (t - 0.1))       # + = back rounded (hind legs reaching)
    fk = {}
    lh, ls, lc = GALLOP_LEAN
    lean = lh + ls + lc
    fk["hips"] = [(X, lh + 6 * flex)]
    fk["spine"] = [(X, ls + 8 * flex)]
    fk["chest"] = [(X, lc + 4 * flex)]
    fk["neck"] = [(X, -lean * 0.55 - 10 * flex)]
    fk["head"] = [(X, -lean * 0.35 - 6 * flex)]
    for side, s in SIDES:
        fk["clavicle." + side] = [(Z, -s * 6)]
        fk["upper_arm." + side] = [(Y, s * 80), (X, -lean)]
        fk["fingers." + side] = [(Y, s * 95)]
    tail_fk(fk, t, (-10, -6, -2, 2, 6, 8), sway=4, cycles=1, lift=4 * flex)
    hips = Vector((0, 0.06, -0.11 + 0.025 * math.sin(TAU * (t + 0.15))))
    return {"fk": fk, "ik": {}, "hips": hips}


def _shoulders():
    P = solve(gallop_body(0.0))
    return {s: P["upper_arm." + s].translation.copy() for s, _ in SIDES}


def gallop(t):
    spec = gallop_body(t)
    sh = SHOULDERS
    for chain, ph0 in GALLOP_PHASE.items():
        side = chain[-1]
        s = 1 if side == "L" else -1
        ph = (t - ph0) % 1.0
        fore = chain.startswith("arm")
        stride = GALLOP_STRIDE * (1.1 if fore else 1.0)
        if ph < GALLOP_DUTY:
            u = ph / GALLOP_DUTY
            y, lift = -stride / 2 + stride * u, 0.0
        else:
            u = (ph - GALLOP_DUTY) / (1 - GALLOP_DUTY)
            y = stride / 2 - stride * smooth(u)
            lift = (0.10 if fore else 0.13) * math.sin(math.pi * u)
        if fore:
            base = sh[side]
            tgt = Vector((s * 0.17, base.y - 0.02 + y, 0.105 + lift))
            spec["ik"][chain] = (tgt, Vector((s * 0.3, 1, 0)),
                                 knuckle_rot(side, s, pitch=-25 * lift / 0.10))
        else:
            a = ANKLE[side]
            tgt = Vector((a.x + s * 0.02, a.y + 0.17 + y, a.z + lift))
            pitch = -15 * math.sin(math.pi * u) if ph >= GALLOP_DUTY else \
                -10 * smooth((u - 0.7) / 0.3)
            spec["ik"][chain] = (tgt, Vector((s * 0.25, -1, 0)), foot_rot(side, pitch))
    return spec


SHOULDERS = _shoulders()

# name, frames (last frame == first for loops), pose function, loop?
CLIPS = [
    ("idle_loop", 120, lambda t: to_basis(solve(idle(t))), True),
    ("adjust_loop", 120, adjust_basis, True),
    ("walk_forward_loop", 32, lambda t: to_basis(solve(walk(t))), True),
    ("walk_backward_loop", 32, lambda t: to_basis(solve(walk_backward(t))), True),
    ("sprint_loop", 18, lambda t: to_basis(solve(gallop(t))), True),
]


# ---- jumps: one clip per direction, takeoff -> air -> landing -----------------
# In place (the game's physics carries the body): a quick dip, push off onto
# the toes (liftoff, frame 7), tuck in the air leaning into the jump, unfold
# the legs (touchdown, frame 31), absorb and stand back up (frame 46).
# <dir> is the way the chimp travels while still facing -Y (Godot +Z):
# standing, forward, backward, left (the chimp's own left, +X) or right.
JUMP_DIRS = {"standing": (0, 0), "forward": (1, 0), "backward": (-1, 0),
             "left": (0, 1), "right": (0, -1)}


def _add(fk, name, steps):
    fk[name] = fk.get(name, []) + steps


def _feet(spec, dz=0.0, dy=0.0, dx=0.0, pitch=0.0, spread=0.0):
    for side, s in SIDES:
        tgt, pole, _ = spec["ik"]["leg." + side]
        spec["ik"]["leg." + side] = (tgt + Vector((dx + s * spread, dy, dz)), pole,
                                     foot_rot(side, pitch, yaw=-s * 8))


def _arms(fk, swing=0.0, out=0.0, elbow=None, side_bias=0.0):
    """swing: + back / - forward (deg); out: raise sideways (deg)."""
    for side, s in SIDES:
        steps = fk["upper_arm." + side]
        bias = side_bias * s          # + raises the arm on the chimp's left
        fk["upper_arm." + side] = [steps[0], (Y, -s * (out + bias))] + steps[1:] \
            + [(X, swing)]
        if elbow is not None:
            fk["forearm." + side] = [(Z, -s * elbow), (X, 8)]


def jump_key(kind, fx, sx):
    spec = idle(0.0)
    fk = spec["fk"]
    hips = spec["hips"]
    if kind == "push":            # quick dip, arms swing back
        spec["hips"] = hips + Vector((-0.03 * sx, 0.01 * fx, -0.07))
        _add(fk, "hips", [(X, 8 + 8 * fx), (Y, -4 * sx)])
        _arms(fk, swing=28 + 10 * fx, elbow=20)
        _feet(spec, pitch=-6)
    elif kind == "launch":        # legs straight, up on the toes, arms flung up
        spec["hips"] = hips + Vector((0.01 * sx, -0.02 * fx, 0.06))
        _add(fk, "hips", [(X, -8 + 10 * fx), (Y, 12 * sx)])
        _add(fk, "chest", [(X, -6)])
        _arms(fk, swing=-75 - 15 * fx, out=10, elbow=18, side_bias=12 * sx)
        _feet(spec, dz=0.05, dy=0.04 * fx, dx=-0.03 * sx, pitch=-38)
        for n in TAIL:
            _add(fk, n, [(X, 6)])
    elif kind == "air":           # tucked, leaning into the jump, arms out for balance
        spec["hips"] = hips + Vector((0, 0, -0.02))
        _add(fk, "hips", [(X, 4 + 14 * fx), (Y, 16 * sx)])
        _add(fk, "spine", [(X, 4 * fx), (Y, 6 * sx)])
        _add(fk, "head", [(X, -8 * fx), (Y, -14 * sx)])
        _arms(fk, swing=-35 - 20 * fx + 10 * abs(sx), out=35 + 15 * abs(sx),
              elbow=40, side_bias=30 * sx)
        _feet(spec, dz=0.22, dy=0.06 + 0.10 * fx, dx=-0.10 * sx, pitch=18, spread=0.02)
        for i, n in enumerate(TAIL):
            _add(fk, n, [(X, 10 + 3 * i - 10 * fx), (Z, -8 * sx)])
    elif kind == "fall":          # coming down: legs unfold toward the ground
        spec["hips"] = hips + Vector((0, 0, -0.01))
        _add(fk, "hips", [(X, 2 + 8 * fx), (Y, 6 * sx)])
        _add(fk, "head", [(X, -4 * fx), (Y, -6 * sx)])
        _arms(fk, swing=-40 - 10 * fx, out=45 + 10 * abs(sx), elbow=30, side_bias=15 * sx)
        _feet(spec, dz=0.10, dy=-0.03 * fx, dx=0.02 * sx, pitch=8, spread=0.03)
        for i, n in enumerate(TAIL):
            _add(fk, n, [(X, 12 + 2 * i), (Z, -4 * sx)])
    elif kind == "touch":         # feet reach the ground ahead of the body
        spec["hips"] = hips + Vector((0.01 * sx, -0.01 * fx, -0.03))
        _add(fk, "hips", [(X, 2 + 6 * fx), (Y, -4 * sx)])
        _arms(fk, swing=-30 - 10 * fx, out=30, elbow=30)
        _feet(spec, dy=-0.05 * fx, dx=0.04 * sx, pitch=0, spread=0.02)
        for n in TAIL:
            _add(fk, n, [(X, 8)])
    elif kind == "absorb":        # deep knee bend, hands come forward and down
        spec["hips"] = hips + Vector((0.02 * sx, 0.02 - 0.02 * fx, -0.15))
        _add(fk, "hips", [(X, 14 + 6 * fx), (Y, -6 * sx)])
        _add(fk, "chest", [(X, 6)])
        _add(fk, "neck", [(X, -8)])
        _arms(fk, swing=-18, out=8, elbow=34)
        _feet(spec, dy=-0.05 * fx, dx=0.04 * sx, spread=0.02)
        for n in TAIL:
            _add(fk, n, [(X, -6)])
    return to_basis(solve(spec))


def keyed(keys, fx, sx):
    """keys: [(t, kind)], 'idle' = idle stance. Smooth blend between neighbours."""
    cache = {}

    def basis_of(kind):
        if kind not in cache:
            cache[kind] = to_basis(solve(idle(0.0))) if kind == "idle" \
                else jump_key(kind, fx, sx)
        return cache[kind]

    def fn(t):
        for (t0, k0), (t1, k1) in zip(keys, keys[1:]):
            if t <= t1:
                return blend(basis_of(k0), basis_of(k1), smooth((t - t0) / (t1 - t0)))
        return basis_of(keys[-1][1])
    return fn


# one clip per direction: takeoff, air, landing. Same timing for all five so
# the game can line them up with the physics jump.
JUMP_FRAMES = 46
JUMP_LIFTOFF, JUMP_TOUCHDOWN = 7, 31          # feet leave / meet the ground
JUMP_KEYS = [(0, "idle"), (3, "push"), (JUMP_LIFTOFF, "launch"), (15, "air"),
             (24, "fall"), (JUMP_TOUCHDOWN, "touch"), (36, "absorb"), (JUMP_FRAMES, "idle")]
for _d, (_fx, _sx) in JUMP_DIRS.items():
    CLIPS.append(("jump_" + _d, JUMP_FRAMES,
                  keyed([(f / JUMP_FRAMES, k) for f, k in JUMP_KEYS], _fx, _sx), False))

# ---- riding the Vespa ---------------------------------------------------------
# Mount points of blender_projects/vespa/make_vespa.py (same units and origin):
# SEAT_TOP, FLOOR_TOP and GRIP there. Keep them in step if the scooter changes.
RIDE_SEAT_TOP, RIDE_FLOOR_TOP = 0.485, 0.19
RIDE_GRIP = Vector((0.215, -0.48, 0.78))       # left grip; mirror x for the right
RIDE_PELVIS = Vector((0.0, 0.04, RIDE_SEAT_TOP + 0.115))   # butt resting on the seat
RIDE_TAIL = (-8, -2, 6, 12, 16, 18)            # along the pillion seat, tip curled up


def ride(t):
    breath = wave(t, 1)
    bump = wave(t, 3) * 0.6 + wave(t, 5, 0.3) * 0.4     # small road bumps
    look = wave(t, 1, 0.2)
    fk = {}
    lh, ls, lc = 4, 12, 10                     # upright pelvis, leaning in to the bars
    fk["hips"] = [(X, lh + 0.8 * bump), (Y, 1.2 * look)]
    fk["spine"] = [(X, ls - 0.6 * breath), (Z, 2 * look)]
    fk["chest"] = [(X, lc - 1.0 * breath + 0.8 * bump), (Z, 3 * look)]
    lean = lh + ls + lc
    fk["neck"] = [(X, -lean * 0.55), (Z, 8 * look)]
    fk["head"] = [(X, -lean * 0.45 - 1.5 * bump), (Z, 14 * look), (Y, 3 * wave(t, 1, 0.45))]
    tail_fk(fk, t, RIDE_TAIL, sway=3, lift=1.5 * bump)
    ik = {}
    for side, s in SIDES:
        # wrist sits behind and above the grip so the knuckles wrap around it
        g = Vector((s * RIDE_GRIP.x, RIDE_GRIP.y, RIDE_GRIP.z))
        hand = (Matrix.Rotation(math.radians(18), 3, 'X')
                @ Matrix.Rotation(math.radians(-s * 90), 3, 'Z') @ rest_rot("hand." + side))
        ik["arm." + side] = (g + Vector((-s * 0.01, 0.055, 0.025)),
                             Vector((s * 0.9, 0.5, -0.4)), hand)
        fk["fingers." + side] = [(Y, s * 85)]
        a = ANKLE[side]
        ik["leg." + side] = (Vector((s * 0.12, -0.19, RIDE_FLOOR_TOP + a.z)),
                             Vector((s * 0.35, -1, 0.5)), foot_rot(side, yaw=-s * 14))
    hips = RIDE_PELVIS - REST["hips"].translation + Vector((0, 0, 0.004 * bump))
    return {"fk": fk, "ik": ik, "hips": hips}


CLIPS.append(("ride_sit_loop", 60, lambda t: to_basis(solve(ride(t))), True))


def grip_hand(side, s, grip, wrist=(0.055, 0.025), tilt=18):
    """IK target for a wrist holding a grip, knuckles wrapped round it."""
    g = Vector((s * grip.x, grip.y, grip.z))
    hand = (Matrix.Rotation(math.radians(tilt), 3, 'X')
            @ Matrix.Rotation(math.radians(-s * 90), 3, 'Z') @ rest_rot("hand." + side))
    return (g + Vector((-s * 0.01, wrist[0], wrist[1])), Vector((s * 0.9, 0.5, -0.4)), hand)


# ball of the foot -> ankle, with the foot level (from the rest pose)
BALL_TO_ANKLE = Vector((0.0, 0.09, 0.047))


def foot_on(side, s, ball, pitch=0.0, yaw=0.0, pole=Vector((0, -1, 0.3))):
    """IK target that puts the ball of the foot on a point (a pedal or a peg)."""
    off = Matrix.Rotation(math.radians(pitch), 3, 'X') @ BALL_TO_ANKLE
    return (ball + off, Vector((s * pole.x + s * 0.15, pole.y, pole.z)),
            foot_rot(side, pitch, yaw=yaw))


# ---- pedalling the kid's bicycle ------------------------------------------------
# Mount points of blender_projects/bicycle/make_bicycle.py (same units/origin):
# SEAT_TOP, BB, CRANK, PEDAL_X and GRIP there. Keep them in step.
BIKE_SEAT_TOP = 0.46
BIKE_BB = Vector((0, -0.06, 0.18))
BIKE_CRANK, BIKE_PEDAL_X = 0.075, 0.115
BIKE_GRIP = Vector((0.20, -0.36, 0.74))
BIKE_PELVIS = Vector((0.0, 0.06, BIKE_SEAT_TOP + 0.105))
BIKE_TAIL = (-14, -8, 0, 8, 14, 18)


def bike_pedal(theta, s):
    """Pedal top for crank angle theta (0 = left pedal straight forward,
    turning so the front pedal goes down, as Bicycle_Crank turns about +X)."""
    a = theta if s > 0 else theta + math.pi
    return BIKE_BB + Vector((s * BIKE_PEDAL_X, -BIKE_CRANK * math.cos(a),
                             -BIKE_CRANK * math.sin(a) + 0.012))


def ride_pedal(t):
    """One crank turn per loop. Godot seeks this clip to Bicycle_Crank's angle,
    so the feet stay on the pedals at any speed."""
    th = TAU * t
    push = math.sin(th)                       # + while the left foot pushes down
    look = wave(t, 1, 0.3)
    fk = {}
    lh, ls, lc = 6, 9, 8                      # leaning in to the low bars
    fk["hips"] = [(X, lh), (Y, 2.5 * push)]   # hips rock with each push
    fk["spine"] = [(X, ls + 1.0 * math.cos(2 * th)), (Y, -1.5 * push)]
    fk["chest"] = [(X, lc), (Y, -1.5 * push), (Z, 3 * push)]   # shoulders work the bars
    lean = lh + ls + lc
    fk["neck"] = [(X, -lean * 0.55), (Z, 5 * look)]
    fk["head"] = [(X, -lean * 0.45 + 1.0 * math.cos(2 * th)), (Z, 8 * look), (Y, -1.5 * push)]
    tail_fk(fk, t, BIKE_TAIL, sway=5, cycles=1)
    ik = {}
    for side, s in SIDES:
        ik["arm." + side] = grip_hand(side, s, BIKE_GRIP)
        fk["fingers." + side] = [(Y, s * 85)]
        a = th if s > 0 else th + math.pi
        # ankling: toes down at the bottom of the stroke, heel down at the top
        ik["leg." + side] = foot_on(side, s, bike_pedal(th, s), pitch=6 + 10 * math.sin(a),
                                    yaw=-s * 4, pole=Vector((0.0, -1, 0.35)))
    hips = BIKE_PELVIS - REST["hips"].translation + Vector((0, 0, 0.004 * math.cos(2 * th)))
    return {"fk": fk, "ik": ik, "hips": hips}


CLIPS.append(("ride_pedal_loop", 40, lambda t: to_basis(solve(ride_pedal(t))), True))


# ---- cruising on the chopper ---------------------------------------------------
# Mount points of blender_projects/chopper/make_chopper.py: SEAT_TOP, PEG and
# GRIP there. Keep them in step.
CHOP_SEAT_TOP = 0.46
CHOP_PEG = Vector((0.20, -0.25, 0.24))
CHOP_GRIP = Vector((0.27, -0.40, 0.97))
CHOP_PELVIS = Vector((0.0, 0.07, CHOP_SEAT_TOP + 0.11))
CHOP_TAIL = (-4, 0, 4, 6, 8, 10)              # streaming out behind


def ride_chopper(t):
    """Laid back: upright spine, arms up on the ape hangers, feet forward on
    the pegs, a slow cool head nod and look around, shoulders loose with the
    lopey V-twin beat (lub-dub, twice a second)."""
    beat = max(0.0, math.sin(TAU * 2 * t)) ** 3 + 0.6 * max(0.0, math.sin(TAU * 2 * t - 1.1)) ** 3
    look = wave(t, 1, 0.1)
    nod = wave(t, 2, 0.15)
    fk = {}
    lh, ls, lc = -2, 2, 0                     # sitting tall, a touch laid back
    fk["hips"] = [(X, lh + 0.8 * beat), (Y, 1.0 * look)]
    fk["spine"] = [(X, ls - 0.6 * beat), (Z, 3 * look)]
    fk["chest"] = [(X, lc + 0.8 * beat), (Z, 4 * look), (Y, 1.2 * nod)]
    lean = lh + ls + lc
    fk["neck"] = [(X, -lean * 0.5 + 2.5 * nod), (Z, 10 * look)]
    fk["head"] = [(X, -lean * 0.4 + 3.0 * nod - 1.5 * beat), (Z, 20 * look), (Y, 4 * wave(t, 1, 0.4))]
    tail_fk(fk, t, CHOP_TAIL, sway=4, cycles=2, lift=1.5 * beat)
    ik = {}
    for side, s in SIDES:
        ik["arm." + side] = grip_hand(side, s, CHOP_GRIP, wrist=(0.05, 0.03), tilt=30)
        fk["fingers." + side] = [(Y, s * 85)]
        peg = Vector((s * CHOP_PEG.x, CHOP_PEG.y, CHOP_PEG.z + 0.02))
        ik["leg." + side] = foot_on(side, s, peg, pitch=-12, yaw=-s * 10,
                                    pole=Vector((0.2, -1, 0.6)))
    hips = CHOP_PELVIS - REST["hips"].translation + Vector((0, 0, 0.005 * beat))
    return {"fk": fk, "ik": ik, "hips": hips}


CLIPS.append(("ride_chopper_loop", 60, lambda t: to_basis(solve(ride_chopper(t))), True))


# ---- bake -------------------------------------------------------------------
def fcurves_of(act):
    fc = getattr(act, "fcurves", None)
    if fc is not None:
        return list(fc)
    return [f for layer in act.layers for strip in layer.strips
            for bag in strip.channelbags for f in bag.fcurves]


def bake(name, frames, fn):
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    RIG.animation_data_create()
    RIG.animation_data.action = act
    prev = {}
    for f in range(frames + 1):
        basis = fn(f / frames)     # loops: t=1 is the same pose as t=0
        for pb in RIG.pose.bones:
            loc, rot = basis[pb.name]
            rot = rot.copy()
            if pb.name in prev:
                rot.make_compatible(prev[pb.name])
            prev[pb.name] = rot
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = rot
            pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
            if pb.name in ("hips", "root"):
                pb.location = loc
                pb.keyframe_insert("location", frame=f, group=pb.name)
    for fc in fcurves_of(act):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'
    act.frame_range = (0, frames)
    # park it on a muted NLA track so the exporter and Blender both keep it
    tr = RIG.animation_data.nla_tracks.new()
    tr.name = name
    tr.strips.new(name, 0, act)
    tr.mute = True
    RIG.animation_data.action = None
    return act


def render_checks():
    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = scene.render.resolution_y = 360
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
    cam.data.ortho_scale = 1.6
    scene.collection.objects.link(cam)
    scene.camera = cam
    target = Vector((0, 0.05, 0.55))
    views = {"side": (-4, 0, 0.15), "3q": (-2.6, -3.0, 0.6)}
    for name, frames, _, _ in CLIPS:
        RIG.animation_data.action = bpy.data.actions[name]
        for view, off in views.items():
            cam.location = target + Vector(off)
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            picks = [3, JUMP_LIFTOFF, 15, 24, JUMP_TOUCHDOWN, 36] if name.startswith("jump") \
                else [round(frames * k / 4) for k in range(4)]
            for k, f in enumerate(picks):
                scene.frame_set(f)
                scene.render.filepath = os.path.join(OUT, "renders", "anim_%s_%s_%d.png" % (name, view, k))
                bpy.ops.render.render(write_still=True)
    RIG.animation_data.action = None
    for o in (sun, cam):
        bpy.data.objects.remove(o)


def main():
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    RIG.animation_data_create()
    for tr in list(RIG.animation_data.nla_tracks):
        RIG.animation_data.nla_tracks.remove(tr)
    scene = bpy.context.scene
    scene.render.fps = FPS
    for name, frames, fn, loop in CLIPS:
        bake(name, frames, fn)
        print("ANIM:", name, frames, "frames")
    if RENDER:
        render_checks()
    # leave the rig in the idle at frame 0
    RIG.animation_data.action = bpy.data.actions["idle_loop"]
    scene.frame_start, scene.frame_end = 0, 120
    scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "chimp.blend"),
                                relative_remap=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "chimp.glb"),
                              export_format='GLB', use_selection=False,
                              export_skins=True, export_animations=True,
                              export_animation_mode='ACTIONS',
                              export_force_sampling=True,
                              export_def_bones=False, export_apply=False)


main()
