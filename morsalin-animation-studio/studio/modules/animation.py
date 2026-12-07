"""Module 5 - Character animation controller.

Plans the whole story (where the hero and friend are in every scene), then makes per-frame curves for every
independently animated body part: root position / facing, body squash-stretch, lean and bob, head, arms, legs,
eyes (blinks, pupils), brows, mouth (expression + lip-sync), cheeks, ears and tail, plus the props (items + basket).

Actions: walk, run, drop, notice, talk, help, jump, celebrate, together, idle.
Animation is planned in "animation time"; slow motion and freeze-frames (module 8) remap it to real time.
"""
import math
import numpy as np

CHANNELS = ["x", "y", "z", "yaw", "body_sx", "body_sz", "body_rx", "body_ry", "body_z", "head_rx", "head_ry", "head_rz",
            "sh_L_rx", "sh_L_ry", "sh_R_rx", "sh_R_ry", "hip_L_rx", "hip_R_rx", "eye_sz", "pupil_x", "pupil_z",
            "brow_z", "brow_rot", "mouth_open", "mouth_wide", "smile", "blush", "ear_rot", "tail_rx", "tail_rz"]
EXPR = {  # smile, brow_z, brow_rot(inner up), mouth_open, eye_wide, blush, head_rx, ear_rot
    "neutral": (0.25, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0),
    "happy": (1.0, 0.012, -2.0, 0.12, 1.0, 1.0, -3.0, 0.0),
    "sad": (-0.8, -0.005, 20.0, 0.0, 0.95, 0.0, 9.0, 22.0),
    "surprised": (0.0, 0.04, 6.0, 0.55, 1.15, 0.0, -6.0, -8.0),
    "determined": (0.55, -0.004, -14.0, 0.0, 1.0, 0.3, 0.0, -4.0),
    "angry": (-0.55, -0.012, -26.0, 0.18, 0.92, 0.45, 3.0, -10.0),
    "worried": (-0.35, 0.01, 16.0, 0.05, 1.05, 0.0, 4.0, 10.0),
}
CHEAT = 28.0            # characters turn this much toward the camera (classic cartoon staging)
X_MEET = 6.0            # where the friend waits / the problem happens
ITEM_HOME = [(-1.05, -0.55), (-0.45, 0.45), (0.6, -0.7), (1.25, 0.35), (2.5, -0.3)]
N_ITEMS = 5
ITEM_R = 0.085


def ss(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def ramp(t, t0, t1):
    return ss((t - t0) / max(1e-6, t1 - t0))


def pulse(t, t0, t_in, hold, t_out):
    return ramp(t, t0, t0 + t_in) * (1 - ramp(t, t0 + t_in + hold, t0 + t_in + hold + t_out))


def smooth(a, fps, tau=0.12):
    """Two-pass exponential smoothing (no lag)."""
    k = 1 - math.exp(-1 / (fps * tau))
    out = np.array(a, float)
    for rng in (range(1, len(out)), range(len(out) - 2, -1, -1)):
        prev = None
        for i in rng:
            j = i - 1 if rng.step == 1 else i + 1
            out[i] = out[j] + k * (out[i] - out[j])
    return out


def keys_interp(t, keys):
    """Smooth piecewise motion through (time, value) keys (ease in/out between keys)."""
    keys = sorted(keys)
    out = np.full_like(t, keys[0][1], dtype=float)
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        m = (t >= t0)
        out[m] = v0 + (v1 - v0) * ss((t[m] - t0) / max(1e-6, t1 - t0))
    return out


# ------------------------------------------------------------------------------------ time remapping
def time_warp(D, fps, effects):
    """Real duration D (s) + time effects -> (anim duration A, tau(real frame) array).

    effects: list of {"kind": "slowmo", "a0": frac, "a1": frac, "speed": s} or {"kind": "freeze", "a0": frac, "hold": seconds}
    Fractions refer to the animation duration A, which is solved so that the real duration is exactly D."""
    n = int(round(D * fps))
    slow = [e for e in effects if e["kind"] == "slowmo"]
    frz = [e for e in effects if e["kind"] == "freeze"]
    hold = sum(e["hold"] for e in frz)
    w_gain = sum((e["a1"] - e["a0"]) * (1 / e["speed"] - 1) for e in slow)
    A = max(0.5, (D - hold) / (1 + w_gain))
    # build real -> anim mapping by walking anim time
    marks = []  # (anim time, real seconds spent per anim second, or a hold)
    for e in slow:
        marks.append((e["a0"] * A, e["a1"] * A, 1 / e["speed"]))
    tau = np.zeros(n)
    # piecewise integration: real time per anim time
    grid = np.linspace(0, A, 4000)
    rate = np.ones_like(grid)
    for a0, a1, r in marks:
        rate[(grid >= a0) & (grid < a1)] = r
    real = np.concatenate([[0], np.cumsum(rate[:-1] * np.diff(grid))])
    for e in frz:  # insert holds
        real = real + np.where(grid >= e["a0"] * A, e["hold"], 0.0)
    tr = np.arange(n) / fps
    tau = np.interp(tr, real, grid)
    return A, tau


def anim_to_real(t_anim, tau, fps):
    idx = np.searchsorted(tau, t_anim)
    return float(min(len(tau) - 1, idx)) / fps


# ------------------------------------------------------------------------------------ building blocks
def blank(n):
    c = {k: np.zeros(n) for k in CHANNELS}
    for k in ("body_sx", "body_sz", "eye_sz"):
        c[k][:] = 1.0
    return c


def apply_expression(c, t, keys, fps):
    """keys: list of (time, expression name). Blends 0.25 s between expressions."""
    keys = sorted(keys)
    vals = np.zeros((len(t), 8))
    for i, (tk, name) in enumerate(keys):
        v = np.array(EXPR.get(name, EXPR["neutral"]))
        w = (t >= tk).astype(float) if i else np.ones_like(t)
        if i:
            w = ramp(t, tk, tk + 0.25)
        vals = vals * (1 - w[:, None]) + v[None, :] * w[:, None]
    c["smile"] += vals[:, 0]
    c["brow_z"] += vals[:, 1]
    c["brow_rot"] += vals[:, 2]
    c["mouth_open"] += vals[:, 3]
    c["eye_sz"] *= vals[:, 4]
    c["blush"] += vals[:, 5]
    c["head_rx"] += vals[:, 6]
    c["ear_rot"] += vals[:, 7]


def add_blinks(c, t, rng):
    tb = rng.uniform(0.4, 1.8)
    while tb < t[-1]:
        b = pulse(t, tb, 0.06, 0.04, 0.08)
        c["eye_sz"] *= (1 - 0.9 * b)
        tb += rng.uniform(2.0, 4.2)


def add_idle(c, t, rng, amount=1.0):
    ph = rng.uniform(0, 6)
    br = np.sin(2 * np.pi * t / 2.9 + ph)
    c["body_sz"] *= 1 + 0.014 * br * amount
    c["body_sx"] *= 1 - 0.008 * br * amount
    c["head_ry"] += 2.5 * np.sin(2 * np.pi * t / 4.1 + ph) * amount
    c["sh_L_rx"] += 3 * np.sin(2 * np.pi * t / 2.9 + ph + 1)
    c["sh_R_rx"] += 3 * np.sin(2 * np.pi * t / 2.9 + ph + 2)
    c["tail_rz"] += 14 * np.sin(2 * np.pi * t / 1.7 + ph)
    c["tail_rx"] += 5 * np.sin(2 * np.pi * t / 2.3 + ph)
    c["ear_rot"] += 6 * np.maximum(0, np.sin(2 * np.pi * t / 3.7 + ph)) ** 8


def locomotion(c, t, fps, scale, events, who):
    """Walk / run cycle derived from how fast x,y change: legs, arms, bob, lean, footsteps."""
    vx = np.gradient(c["x"]) * fps
    vy = np.gradient(c["y"]) * fps
    v = np.hypot(vx, vy)
    v = smooth(v, fps, 0.08)
    run = np.clip((v / scale - 1.4) / 1.0, 0, 1)
    move = np.clip(v / (0.25 * scale), 0, 1)
    stride = scale * (0.85 + 0.55 * run)
    phase = np.cumsum(v / stride / fps) * 2 * np.pi
    s = np.sin(phase)
    A = (30 + 22 * run) * move
    B = (26 + 40 * run) * move
    c["hip_L_rx"] += -A * s
    c["hip_R_rx"] += A * s
    c["sh_L_rx"] += B * s
    c["sh_R_rx"] += -B * s
    c["sh_L_ry"] += 8 * run
    c["sh_R_ry"] += -8 * run
    c["body_z"] += (1 - np.cos(2 * phase)) * 0.5 * (0.035 + 0.05 * run) * scale * move
    c["body_ry"] += 4 * s * move
    c["body_rx"] += (4 + 11 * run) * move
    c["head_rx"] += -(2 + 5 * run) * move
    c["tail_rz"] += 18 * s * move
    # footsteps (for dust puffs and step sounds)
    k = np.floor(phase / np.pi)
    for i in np.nonzero(np.diff(k) > 0)[0]:
        if move[i] > 0.5:
            events.append({"t": float(t[i]), "kind": "step", "who": who, "x": float(c["x"][i]), "y": float(c["y"][i]), "run": float(run[i])})
    return v


def face(c, t, fps, target_x=None, dir_sign=None, toward_cam=None):
    """Yaw: face +x / -x (cheated toward camera) or straight to camera."""
    if dir_sign is None:
        dir_sign = np.sign(target_x - c["x"])
        dir_sign[dir_sign == 0] = 1
    yaw = dir_sign * (90 - CHEAT)
    if toward_cam is not None:
        yaw = yaw * (1 - toward_cam)
    c["yaw"] = smooth(yaw, fps, 0.12)


def jump(c, t, t0, scale, events, who, height=0.75, arms_up=True):
    """Anticipation squash, airborne arc, landing squash. Returns landing time."""
    ant, air = 0.16, 0.62
    sq = pulse(t, t0, 0.08, 0.04, 0.06)
    c["body_sz"] *= 1 - 0.18 * sq
    c["body_sx"] *= 1 + 0.12 * sq
    u = np.clip((t - t0 - ant) / air, 0, 1)
    up = 4 * u * (1 - u) * ((t > t0 + ant) & (t < t0 + ant + air))
    c["z"] += up * height * scale
    st = pulse(t, t0 + ant, 0.08, air - 0.24, 0.12)
    c["body_sz"] *= 1 + 0.12 * st
    c["body_sx"] *= 1 - 0.06 * st
    c["hip_L_rx"] += -25 * st
    c["hip_R_rx"] += -18 * st
    if arms_up:
        c["sh_L_rx"] += -150 * st
        c["sh_R_rx"] += -150 * st
        c["sh_L_ry"] += 20 * st
        c["sh_R_ry"] += -20 * st
    tl = t0 + ant + air
    land = pulse(t, tl, 0.04, 0.02, 0.16)
    c["body_sz"] *= 1 - 0.2 * land
    c["body_sx"] *= 1 + 0.14 * land
    events.append({"t": t0 + ant, "kind": "jump", "who": who, "x": float(np.interp(t0 + ant, t, c["x"])), "y": float(np.interp(t0, t, c["y"]))})
    events.append({"t": tl, "kind": "land", "who": who, "x": float(np.interp(tl, t, c["x"])), "y": float(np.interp(tl, t, c["y"]))})
    return tl


def hand_pos(c, i, side, scale):
    """Approximate world position of a hand (for carrying / catching)."""
    yaw = math.radians(c["yaw"][i])
    sx = (-1 if side == "L" else 1) * 0.26 * scale
    fwd = 0.32 * scale
    x = c["x"][i] + math.cos(yaw) * sx + math.sin(yaw) * fwd
    y = c["y"][i] + math.sin(yaw) * sx - math.cos(yaw) * fwd
    return x, y, c["z"][i] + 0.5 * scale


# ------------------------------------------------------------------------------------ story planning
def displacement(action, A, v_in):
    return {"walk": 1.0 * A, "run": 2.7 * A, "together": 0.85 * A}.get(action, 0.0) if action != "drop" else v_in * 0.28 * A


def plan_story(scenes, durations, hero_scale, friend_scale):
    """Decide where every scene starts. scenes[i]['_A'] (anim duration) must already be set."""
    anchor = next((i for i, s in enumerate(scenes) if s["action"] in ("drop", "notice", "talk", "help")), None)
    speeds = {"walk": 1.0, "run": 2.7}
    xs = [0.0] * len(scenes)
    v_prev = [0.0] * len(scenes)
    for i in range(1, len(scenes)):
        v_prev[i] = speeds.get(scenes[i - 1]["action"], 0.0)
    if anchor is None:
        x = -6.0
        for i, s in enumerate(scenes):
            xs[i] = x
            x += displacement(s["action"], s["_A"], v_prev[i])
        return xs, v_prev
    target = X_MEET - 2.2 - (v_prev[anchor] * 0.28 * scenes[anchor]["_A"] if scenes[anchor]["action"] == "drop" else 0.0)
    x = target
    for i in range(anchor - 1, -1, -1):
        x -= displacement(scenes[i]["action"], scenes[i]["_A"], v_prev[i])
        xs[i] = x
    if xs and anchor == 0:
        xs[0] = target
    xs[anchor] = target
    x = target
    for i in range(anchor, len(scenes)):
        xs[i] = x
        a = scenes[i]["action"]
        if a == "help":
            x = X_MEET - 1.15
        else:
            x += displacement(a, scenes[i]["_A"], v_prev[i])
    return xs, v_prev


# ------------------------------------------------------------------------------------ one scene
def plan_scene(scene, A, tau, fps, hero_x0, v_in, state, hero_spec, friend_spec, lines, seed):
    """Make all curves for one scene.

    A: animation duration, tau: anim time per real frame, lines: [{role, s, e, mouth:[...], wide:[...]}] (real time),
    state: {"items": "basket"|"ground"|"inbasket", "friend_x": float, "first_drop_done": bool}
    Returns (data dict for Blender, new state)."""
    rng = np.random.default_rng(seed)
    n_a = int(math.ceil(A * fps)) + 2
    t = np.arange(n_a) / fps
    hs, fs = hero_spec.get("height", 1.0), friend_spec.get("height", 1.0)
    H, F = blank(n_a), blank(n_a)
    ev = []
    act = scene["action"]
    fx0 = state.get("friend_x", X_MEET)
    items_state = state.get("items", "basket")
    H["x"][:] = hero_x0
    F["x"][:] = fx0
    F["y"][:] = 0.05
    hero_keys = [(0.0, scene.get("expr_hero", "happy"))]
    friend_keys = [(0.0, scene.get("expr_friend", "neutral"))]
    friend_carry = items_state in ("basket", "inbasket")
    hero_face = None
    # item tracks (x, y, z, roll, vis) and basket (x, y, z, rx, rz)
    it = [{"x": np.zeros(n_a), "y": np.zeros(n_a), "z": np.zeros(n_a), "roll": np.zeros(n_a), "vis": np.ones(n_a)} for _ in range(N_ITEMS)]
    bk = {"x": np.zeros(n_a), "y": np.zeros(n_a), "z": np.zeros(n_a), "rx": np.zeros(n_a), "rz": np.zeros(n_a)}
    basket_ground = (fx0 - 0.62, -0.05)

    def items_on_ground():
        for k, (dx, dy) in enumerate(ITEM_HOME):
            it[k]["x"][:] = X_MEET + dx
            it[k]["y"][:] = dy
            it[k]["z"][:] = ITEM_R
        bk["x"][:], bk["y"][:], bk["z"][:], bk["rx"][:] = basket_ground[0], basket_ground[1], 0.12, 72

    if act == "walk":
        H["x"] = hero_x0 + 1.0 * hs * t / hs
        hero_face = 1
    elif act == "run":
        H["x"] = hero_x0 + 2.7 * t
        hero_face = 1
        ev.append({"t": 0.0, "kind": "whoosh"})
    elif act == "together":
        x0 = (fx0 - 0.75 - 1.5) if state.get("met") else hero_x0
        H["x"] = x0 + 0.85 * t
        F["x"] = H["x"] + 1.15
        F["y"][:] = 0.25
        hero_face = 1
        hero_keys = [(0, "happy")]
        friend_keys = [(0, "happy")]
        H["sh_R_rx"] += -150 * pulse(t, 0.6, 0.3, 0.8, 0.3)       # wave
        H["sh_R_ry"] += -30 * pulse(t, 0.6, 0.3, 0.8, 0.3) * (1 + 0.3 * np.sin(t * 14))
    elif act == "drop":
        T_stop = 0.55 * A
        u = np.clip(t / T_stop, 0, 1)
        H["x"] = hero_x0 + v_in * T_stop * (u - 0.5 * u * u)
        hero_face = 1
        H["body_rx"] += -14 * pulse(t, T_stop - 0.25, 0.12, 0.15, 0.3)   # skid lean back
        td = 0.22 * A
        F["x"] = fx0 - 0.4 * ramp(t, 0, td) - 0.35 * ramp(t, td, td + 0.4)
        trip = pulse(t, td, 0.12, 0.2, 0.45)
        F["body_rx"] += 38 * trip
        F["body_z"] += -0.06 * fs * trip
        F["sh_L_ry"] += 70 * trip * (1 + 0.3 * np.sin(t * 30))
        F["sh_R_ry"] += -70 * trip * (1 + 0.3 * np.sin(t * 30 + 1))
        F["hip_L_rx"] += -30 * trip
        friend_keys = [(0, "neutral"), (td, "surprised"), (td + 1.0, "sad")]
        hero_keys = [(0, "happy"), (td + 0.1, "surprised")]
        ev.append({"t": td, "kind": "trip", "who": "friend", "x": float(fx0 - 0.4), "y": 0.0})
        friend_carry = False
        # basket flies out of the hands, items scatter and roll
        bx0, by0, bz0 = fx0 - 0.75, -0.2, 0.55 * fs
        gx, gy = fx0 - 1.0, -0.05
        uu = np.clip((t - td) / 0.45, 0, 1)
        bk["x"] = np.where(t < td, bx0, bx0 + (gx - bx0) * uu)
        bk["y"] = np.where(t < td, by0, by0 + (gy - by0) * uu)
        bk["z"] = np.where(t < td, bz0, 0.12 + (bz0 - 0.12) * (1 - uu) + 0.5 * 4 * uu * (1 - uu))
        bk["rx"] = 72 * ramp(t, td, td + 0.45)
        bk["rz"] = 30 * ramp(t, td, td + 0.45)
        basket_ground = (gx, gy)
        for k, (dx, dy) in enumerate(ITEM_HOME):
            tx, ty = X_MEET + dx, dy
            lx, ly = bx0 + (tx - bx0) * 0.6, by0 + (ty - by0) * 0.6
            t0, tf = td + 0.05 + 0.04 * k, 0.42 + 0.06 * k
            u1 = np.clip((t - t0) / tf, 0, 1)
            x = bx0 + (lx - bx0) * u1
            y = by0 + (ly - by0) * u1
            z = bz0 + 0.1 * k * 0 + (ITEM_R - bz0) * u1 + (0.6 + 0.08 * k) * 4 * u1 * (1 - u1)
            u2 = 1 - np.exp(-np.clip(t - t0 - tf, 0, None) / 0.35)
            roll_part = t > t0 + tf
            x = np.where(roll_part, lx + (tx - lx) * u2, x)
            y = np.where(roll_part, ly + (ty - ly) * u2, y)
            bounce = 0.12 * np.abs(np.sin(np.clip(t - t0 - tf, 0, None) * 9)) * np.exp(-np.clip(t - t0 - tf, 0, None) * 5)
            z = np.where(roll_part, ITEM_R + bounce, z)
            it[k]["x"], it[k]["y"], it[k]["z"] = x, y, np.where(t < t0, bz0 + 0.05, z)
            it[k]["roll"] = (x - bx0) / ITEM_R * 57.3
            ev.append({"t": t0 + tf, "kind": "bounce", "x": float(lx), "y": float(ly)})
        ev.append({"t": td + 0.45, "kind": "thud", "x": float(gx), "y": float(gy)})
        items_state = "ground"
    elif act == "help":
        items_on_ground()
        nk = N_ITEMS - 1
        keys_x, keys_y = [(0.0, hero_x0)], [(0.0, 0.0)]
        t_pick = []
        for k in range(nk):
            tk = 0.1 * A + k * (0.44 * A / nk)
            ix, iy = it[k]["x"][0], it[k]["y"][0]
            keys_x.append((max(0.05, tk - 0.18), ix - 0.38 * hs))
            keys_y.append((max(0.05, tk - 0.18), iy + 0.05))
            t_pick.append(tk)
        # last item: rolls away, pops off a stone, hero runs + jumps to catch it
        last = it[N_ITEMS - 1]
        lx0, ly0 = last["x"][0], last["y"][0]
        tj = 0.66 * A
        roll_x = lx0 + 0.8 * ramp(t, 0.0, tj)
        last["x"] = roll_x
        last["roll"] = (roll_x - lx0) / ITEM_R * 57.3
        pop = np.clip((t - tj) / 0.75, 0, 1)
        last["z"] = ITEM_R + 1.05 * hs * 4 * pop * (1 - pop) * ((t > tj) & (t < tj + 0.75))
        catch_x = lx0 + 0.8 + 0.2
        keys_x += [(t_pick[-1] + 0.35, keys_x[-1][1]), (tj - 0.02, catch_x - 0.75), (tj + 0.55, catch_x)]
        keys_y += [(t_pick[-1] + 0.35, keys_y[-1][1]), (tj - 0.02, ly0), (tj + 0.55, ly0)]
        H["x"] = keys_interp(t, keys_x)
        H["y"] = keys_interp(t, keys_y)
        hero_face = None
        t_land = jump(H, t, tj - 0.05, hs, ev, "hero", height=0.85, arms_up=True)
        t_catch = tj - 0.05 + 0.16 + 0.31
        ev.append({"t": t_catch, "kind": "catch", "x": float(catch_x), "y": float(ly0)})
        # basket set upright by the friend, items tossed in
        bk["x"][:], bk["y"][:], bk["z"][:] = basket_ground[0], basket_ground[1], 0.12
        bk["rx"] = 72 * (1 - ramp(t, 0.0, 0.35))
        bk["rz"][:] = 30
        F["body_rx"] += 30 * pulse(t, 0.0, 0.2, 0.15, 0.35)
        F["x"][:] = fx0 - 0.75
        friend_keys = [(0, "sad"), (t_pick[1] if len(t_pick) > 1 else 0.5, "happy")]
        hero_keys = [(0, "determined"), (tj, "surprised"), (t_land + 0.1, "happy")]
        bxs, bys = basket_ground

        def toss(trk, t_from, x0, y0, z0, dur=0.5, slot=0):
            u = np.clip((t - t_from) / dur, 0, 1)
            m = t >= t_from
            tx, ty, tz = bxs + 0.05 * (slot % 2) - 0.02, bys + 0.04 * (slot % 3 - 1), 0.2 + 0.06 * (slot // 2)
            trk["x"] = np.where(m, x0 + (tx - x0) * u, trk["x"])
            trk["y"] = np.where(m, y0 + (ty - y0) * u, trk["y"])
            trk["z"] = np.where(m, z0 + (tz - z0) * u + 0.7 * 4 * u * (1 - u), trk["z"])
            trk["roll"] = np.where(m, trk["roll"] + 400 * u, trk["roll"])
            ev.append({"t": t_from + dur, "kind": "plop", "x": float(tx), "y": float(ty)})
        for k, tk in enumerate(t_pick):
            bend = pulse(t, tk - 0.2, 0.15, 0.08, 0.2)
            H["body_rx"] += 32 * bend
            H["sh_L_rx"] += -75 * bend
            H["sh_R_rx"] += -75 * bend
            H["head_rx"] += 14 * bend
            ev.append({"t": tk, "kind": "pickup", "x": float(it[k]["x"][0]), "y": float(it[k]["y"][0])})
            toss(it[k], tk + 0.05, it[k]["x"][0], it[k]["y"][0], 0.3 * hs, 0.5, k)
        # the caught item follows the hand, then is tossed into the basket
        face(H, t, fps, dir_sign=np.where(t < tj + 0.7, np.sign(np.gradient(H["x"]) + 1e-4), -1.0))
        hold = (t >= t_catch)
        for i in np.nonzero(hold)[0]:
            hx, hy, hz = hand_pos(H, i, "R", hs)
            last["x"][i], last["y"][i], last["z"][i] = hx, hy, hz + 0.05
        t_t = min(A - 0.6, t_land + 0.35)
        hx, hy, hz = hand_pos(H, min(n_a - 1, int(t_t * fps)), "R", hs)
        toss(last, t_t, hx, hy, hz, 0.55, N_ITEMS - 1)
        H["sh_R_rx"] += -110 * pulse(t, t_t - 0.25, 0.15, 0.05, 0.3)
        items_state = "inbasket"
    elif act == "jump" or act == "celebrate":
        hero_face = 0
        tj = 0.18 * A
        while tj < A - 0.9:
            jump(H, t, tj, hs, ev, "hero", height=0.55)
            tj += 1.25
        hero_keys = [(0, "happy")]
        friend_keys = [(0, "happy")]
        F["sh_L_rx"] += -60 * pulse(t, 0.3, 0.3, A, 0.2)
        F["sh_R_rx"] += -60 * pulse(t, 0.3, 0.3, A, 0.2)
        F["sh_L_ry"] += 25 * (0.5 + 0.5 * np.sin(t * 9)) * pulse(t, 0.3, 0.3, A, 0.2)   # clapping
        F["sh_R_ry"] += -25 * (0.5 + 0.5 * np.sin(t * 9)) * pulse(t, 0.3, 0.3, A, 0.2)
        if act == "celebrate":
            ev.append({"t": 0.2, "kind": "sparkle"})
    elif act == "notice":
        hero_keys = [(0, "surprised"), (0.45 * A, "determined")]
        friend_keys = [(0, "sad")]
        H["head_rz"] += 12 * ramp(t, 0.1, 0.5)
        H["body_rx"] += -8 * pulse(t, 0.0, 0.15, 0.3, 0.4)
        hero_face = 1
    else:  # talk / idle
        hero_face = 1
    # default positions for scenes after the problem (friend + hero facing each other)
    if act in ("notice", "talk", "idle", "jump", "celebrate"):
        F["x"][:] = fx0 - (0.75 if items_state in ("ground", "inbasket") else 0.0)
        H["x"][:] = F["x"] - 1.5 if state.get("met") else hero_x0
    if items_state == "ground" and act != "drop":
        items_on_ground()
    if items_state in ("basket", "inbasket") and act != "help":
        friend_carry = True
    # locomotion + facing
    locomotion(H, t, fps, hs, ev, "hero")
    locomotion(F, t, fps, fs, ev, "friend")
    if hero_face is not None and act != "help":
        if hero_face == 0:
            face(H, t, fps, dir_sign=np.ones(n_a), toward_cam=np.full(n_a, 0.55))
        else:
            face(H, t, fps, target_x=F["x"] if act in ("notice", "talk", "idle") else H["x"] + 5)
    face(F, t, fps, target_x=H["x"] if act not in ("together",) else F["x"] + 5)
    if act in ("jump", "celebrate"):
        face(F, t, fps, dir_sign=-np.ones(n_a), toward_cam=np.full(n_a, 0.5))
    # carrying the basket
    if friend_carry:
        F["sh_L_rx"] += -55
        F["sh_R_rx"] += -55
        for i in range(n_a):
            hx, hy, hz = hand_pos(F, i, "L", fs)
            hx2, hy2, hz2 = hand_pos(F, i, "R", fs)
            bk["x"][i], bk["y"][i], bk["z"][i] = (hx + hx2) / 2, (hy + hy2) / 2, hz - 0.12 * fs + F["body_z"][i]
            bk["rz"][i] = F["yaw"][i]
        bk["rx"][:] = 0
        for k in range(N_ITEMS):
            it[k]["x"] = bk["x"] + 0.06 * (k % 2) - 0.03
            it[k]["y"] = bk["y"] + 0.05 * (k % 3 - 1)
            it[k]["z"] = bk["z"] + 0.09 + 0.05 * (k // 2)
            it[k]["roll"][:] = 30 * k
    # talking: gestures + listener reactions (lip-sync is added later in real time)
    for ln in lines:
        if not ln.get("role"):
            continue
        S, O = (H, F) if ln["role"] == "hero" else (F, H)
        s0, e0 = ln["s"], ln["e"]
        g = pulse(t, s0 + 0.1, 0.3, max(0.1, (e0 - s0) * 0.5), 0.4)
        S["sh_R_rx"] += -85 * g
        S["sh_R_ry"] += -25 * g
        S["head_ry"] += 6 * np.sin(t * 3.1) * pulse(t, s0, 0.2, e0 - s0, 0.2)
        O["head_rx"] += 8 * pulse(t, e0 - 0.3, 0.15, 0.1, 0.25)       # nod
        S["body_sz"] *= 1 + 0.02 * pulse(t, s0, 0.2, e0 - s0, 0.3)
    # expressions, blinks, idle life
    apply_expression(H, t, hero_keys, fps)
    apply_expression(F, t, friend_keys, fps)
    add_blinks(H, t, rng)
    add_blinks(F, t, rng)
    add_idle(H, t, rng)
    add_idle(F, t, rng, 0.8)
    # pupils look at each other
    for S, O in ((H, F), (F, H)):
        d = O["x"] - S["x"]
        look = np.clip(np.sin(np.radians(np.degrees(np.arctan2(d, 1.5)) - S["yaw"])) * 0.6, -1, 1)
        S["pupil_x"] += 0.02 * look

    # ---- resample from animation time to real frames
    def warp(arr):
        return np.interp(tau, t, arr)
    out = {"hero": {k: warp(v) for k, v in H.items()}, "friend": {k: warp(v) for k, v in F.items()},
           "items": [{k: warp(v) for k, v in tr.items()} for tr in it], "basket": {k: warp(v) for k, v in bk.items()}}
    # lip-sync in real time
    for ln in lines:
        if not ln.get("role") or not ln.get("mouth"):
            continue
        ch = out[ln["role"]]
        i0 = int(round(ln["s"] * fps))
        m, w = np.array(ln["mouth"]), np.array(ln.get("wide", [0.5] * len(ln["mouth"])))
        i1 = min(len(tau), i0 + len(m))
        if i1 > i0:
            ch["mouth_open"][i0:i1] = np.maximum(ch["mouth_open"][i0:i1], m[:i1 - i0])
            ch["mouth_wide"][i0:i1] = w[:i1 - i0] - 0.5
            ch["head_rx"][i0:i1] += 5 * m[:i1 - i0]
    real_events = []
    for e in ev:
        e2 = dict(e)
        e2["t"] = anim_to_real(e["t"], tau, fps)
        real_events.append(e2)
    for who in ("hero", "friend"):
        for k in out[who]:
            out[who][k] = np.round(out[who][k], 4).tolist()
    out["items"] = [{k: np.round(v, 4).tolist() for k, v in tr.items()} for tr in out["items"]]
    out["basket"] = {k: np.round(v, 4).tolist() for k, v in out["basket"].items()}
    out["events"] = sorted(real_events, key=lambda e: e["t"])
    new_state = {"items": items_state, "friend_x": fx0, "hero_x": float(out["hero"]["x"][-1]),
                 "met": bool(state.get("met") or act in ("drop", "notice", "talk", "help"))}
    return out, new_state
