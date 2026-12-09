"""Module 6 - Cinematic camera controller.

Per-frame camera position, look-at rotation, lens (dynamic zoom), focus distance (depth of field) and shake.
Shot types: establish (crane down), track_side, track_front (leading), low_wide (punch-in), closeup (speaker,
push-in), two_shot (slow arc), low_hero, orbit (also used for bullet-time freeze), crane_out (ending).
All shots are framed for a vertical 9:16 picture with the subtitles' lower third kept clear.
"""
import math
import numpy as np
from .animation import smooth, ramp, pulse

SHAKE_EVENTS = {"land": 0.05, "trip": 0.07, "thud": 0.05, "jump": 0.015, "catch": 0.03}


def look_rotation(loc, tgt):
    d = tgt - loc
    yaw = np.degrees(np.arctan2(-d[:, 0], d[:, 1]))
    pitch = 90 + np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
    yaw = np.degrees(np.unwrap(np.radians(yaw)))
    return pitch, yaw


def plan_camera(scene, anim, n, fps, hero_h=1.0, friend_h=1.0, lines=(), seed=1, zoom_punch=False):
    t = np.arange(n) / fps
    T = n / fps
    H, F = anim["hero"], anim["friend"]
    hx, hy, hz = np.array(H["x"]), np.array(H["y"]), np.array(H["z"])
    fx, fy = np.array(F["x"]), np.array(F["y"])
    hxs = smooth(hx, fps, 0.35)
    mid = smooth((hx + fx) / 2, fps, 0.5)
    cam = scene["camera"]
    # framing for two characters: keep both in the narrow 9:16 frame (follow the hero more, back off when far apart)
    spread = smooth(np.abs(hx - fx), fps, 0.4)
    fit = spread <= 2.4
    fmid = smooth(np.where(fit, (hx + fx) / 2, 0.9 * hx + 0.1 * fx), fps, 0.45)
    fdist = smooth(np.clip(1.5 * np.minimum(spread, 2.4) + 1.2, 3.0, 4.8), fps, 0.5)
    u = np.clip(t / T, 0, 1)
    head = 0.95 * hero_h
    loc = np.zeros((n, 3))
    tgt = np.zeros((n, 3))
    lens = np.full(n, 30.0)
    fstop = 2.8
    if cam == "establish":
        k = ramp(t, 0, 0.75 * T)
        loc[:, 0] = hxs - 2.6 + 3.6 * k
        loc[:, 1] = -11.0 + 7.4 * k
        loc[:, 2] = 7.5 - 6.4 * k
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = hxs + 0.3 + 0.7 * (1 - k), hy + 1.5 * (1 - k), 0.65 * hero_h + 1.2 * (1 - k)
        lens[:] = 24 + 8 * k
    elif cam == "track_side":
        loc[:, 0], loc[:, 1], loc[:, 2] = hxs + 0.9 + 0.3 * u, -3.2 + 0.4 * u, 0.95
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = hxs + 0.35, hy, 0.68 * hero_h
        lens[:] = 30 + 4 * u
    elif cam == "track_front":
        loc[:, 0], loc[:, 1], loc[:, 2] = hxs + 3.4 - 1.0 * u, -2.5, 0.65
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = hxs + 0.2, hy, 0.7 * hero_h
        lens[:] = 26 + 6 * u
    elif cam == "low_wide":
        loc[:, 0], loc[:, 1], loc[:, 2] = mid - 0.5 + 0.4 * u, -3.0, 0.55
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = mid + 0.2, 0.0, 0.6
        lens[:] = 26
    elif cam == "closeup":
        role = next((ln["role"] for ln in lines if ln.get("role")), "hero")
        S = H if role == "hero" else F
        sh = hero_h if role == "hero" else friend_h
        sx, sy = smooth(np.array(S["x"]), fps, 0.4), np.array(S["y"])
        other_dir = np.sign(np.mean(np.array((F if role == "hero" else H)["x"]) - sx)) or 1.0
        dist = (2.2 - 0.6 * ss_arr(u)) * max(1.0, sh)
        ang = np.radians(-90 + other_dir * 28)   # 3/4 front, from the side of the other character (over-shoulder)
        loc[:, 0] = sx + np.cos(ang) * dist
        loc[:, 1] = sy + np.sin(ang) * dist
        loc[:, 2] = 0.92 * sh
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = sx, sy, 0.82 * sh
        lens[:] = 38 + 6 * u
        fstop = 2.0
    elif cam in ("medium", "ots", "dolly_in"):
        role = next((ln["role"] for ln in lines if ln.get("role")), scene.get("role") or "hero")
        S, O = (H, F) if role != "friend" else (F, H)
        sh = hero_h if role != "friend" else friend_h
        sx, sy = smooth(np.array(S["x"]), fps, 0.4), np.array(S["y"])
        ox = smooth(np.array(O["x"]), fps, 0.4)
        side = np.sign(np.mean(ox - sx)) or 1.0          # where the other character stands
        if cam == "ots":
            # behind the listener's shoulder, looking at the speaker; the shoulder frames one side of the picture
            oy = np.array(O["y"])
            loc[:, 0] = ox + side * (1.55 - 0.15 * u)
            loc[:, 1] = oy - 0.62
            loc[:, 2] = 1.08 * sh
            tgt[:, 0] = sx + side * 0.3                    # rule of thirds: speaker on one third, shoulder on the other
            tgt[:, 1], tgt[:, 2] = sy, 0.78 * sh
            lens[:] = 34 + 3 * u
            fstop = 2.0
        else:
            k = ss_arr(u) if cam == "dolly_in" else 0.25 * u
            dist = (2.9 - 1.3 * k) * max(1.0, sh)
            ang = np.radians(-90 + side * 22)
            loc[:, 0] = sx + np.cos(ang) * dist
            loc[:, 1] = sy + np.sin(ang) * dist
            loc[:, 2] = (0.78 + 0.12 * k) * sh
            tgt[:, 0] = sx + side * 0.14 * dist / 3.0       # lead room toward the other character (thirds)
            tgt[:, 1], tgt[:, 2] = sy, (0.62 + 0.18 * k) * sh
            lens[:] = 34 + 8 * k
            fstop = 2.4
    elif cam == "two_shot":
        a = np.radians(-100 + 18 * u)
        loc[:, 0], loc[:, 1], loc[:, 2] = fmid + np.cos(a) * fdist, np.sin(a) * fdist, 1.0 + 0.4 * smooth(hz, fps, 0.3)
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = fmid, 0.0, 0.55 + 0.6 * smooth(hz, fps, 0.3)
        lens[:] = 28
    elif cam == "low_hero":
        loc[:, 0], loc[:, 1], loc[:, 2] = hxs - 1.5 + 0.5 * u, -2.7 + 0.3 * u, 0.28
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = hxs + 0.2, hy, 0.95 * hero_h + 0.35 * np.clip(hz, 0, 1)
        lens[:] = 22 + 4 * u
    elif cam == "orbit":
        a = np.radians(-125 + 55 * ss_arr(u))
        loc[:, 0], loc[:, 1], loc[:, 2] = fmid + np.cos(a) * np.maximum(3.3, fdist), np.sin(a) * np.maximum(3.3, fdist), 1.25 - 0.25 * u
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = fmid, 0.0, 0.65
        lens[:] = 30
    else:  # crane_out
        k = ss_arr(u)
        loc[:, 0], loc[:, 1], loc[:, 2] = mid - 0.4 - 1.4 * k, -3.4 - 4.6 * k, 1.0 + 3.6 * k
        tgt[:, 0], tgt[:, 1], tgt[:, 2] = mid + 0.3, 0.6 * k, 0.65 + 0.5 * k
        lens[:] = 30 - 4 * k
    # dynamic zoom punch (impacts / big moments)
    for e in anim.get("events", []):
        if e["kind"] in ("trip",) or (zoom_punch and e["kind"] in ("land", "catch")):
            lens *= 1 + 0.28 * pulse(t, e["t"], 0.08, 0.12, 0.7)
    if zoom_punch and not any(e["kind"] in ("trip", "land", "catch") for e in anim.get("events", [])):
        lens *= 1 + 0.22 * pulse(t, 0.25 * T, 0.1, 0.2, 0.8)
    # handheld shake + impact shakes
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 100, 6)
    amp = np.full(n, 0.010)
    rot_amp = np.full(n, 0.22)
    if cam in ("track_front",) or scene["action"] == "run":
        amp += 0.012
        rot_amp += 0.35
    for e in anim.get("events", []):
        a = SHAKE_EVENTS.get(e["kind"])
        if a:
            env = np.where(t >= e["t"], np.exp(-np.clip(t - e["t"], 0, None) * 7), 0)
            amp += a * env
            rot_amp += a * 25 * env
    sh = lambda i, f: np.sin(t * f + ph[i]) * 0.6 + np.sin(t * f * 2.3 + ph[i] * 1.7) * 0.4
    loc[:, 0] += amp * sh(0, 7.3)
    loc[:, 2] += amp * sh(1, 9.1)
    loc[:, 1] += 0.5 * amp * sh(2, 6.1)
    pitch, yaw = look_rotation(loc, tgt)
    pitch += rot_amp * sh(3, 8.3)
    yaw += rot_amp * sh(4, 7.7)
    roll = rot_amp * 0.8 * sh(5, 5.9)
    focus = np.linalg.norm(tgt - loc, axis=1)
    return {"loc": np.round(loc, 4).tolist(), "rot": np.round(np.stack([pitch, roll, yaw], 1), 3).tolist(),
            "lens": np.round(lens, 3).tolist(), "focus": np.round(focus, 3).tolist(), "fstop": fstop}


def ss_arr(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)
