"""Module 8 - Visual effects generator.

* Time effects: slow motion and freeze-frame (bullet time: the world stops, the camera keeps moving).
* 3D particles (driven by animation time, so they slow down / freeze too): falling leaves, glowing dust motes in
  the sunlight, dust puffs at footsteps / jumps / impacts, sparkles for happy moments.
* Post effects for the compositor: white flash, freeze tint with speed lines, slow-motion grade.
Depth of field and motion blur are switched on in the Blender render (module 11).
"""
import math
import numpy as np


def time_effects(scene):
    fx, a = scene.get("fx", []), scene["action"]
    out = []
    if a == "talk":
        return out
    if "freeze" in fx:
        out.append({"kind": "freeze", "a0": 0.12 if a != "drop" else 0.3, "hold": 0.9})
    if "slowmo" in fx:
        if a == "help":
            out.append({"kind": "slowmo", "a0": 0.63, "a1": 0.8, "speed": 0.35})
        elif a in ("jump", "celebrate"):
            out.append({"kind": "slowmo", "a0": 0.15, "a1": 0.42, "speed": 0.4})
        else:
            out.append({"kind": "slowmo", "a0": 0.3, "a1": 0.6, "speed": 0.45})
    return out


def post_effects(effects, A, tau, fps):
    """Real-time windows for the compositor."""
    res = []
    for e in effects:
        i0 = int(np.searchsorted(tau, e["a0"] * A))
        if e["kind"] == "freeze":
            n_hold = int(e["hold"] * fps)
            res.append({"kind": "flash", "t": i0 / fps})
            res.append({"kind": "freeze", "t0": i0 / fps, "t1": (i0 + n_hold) / fps})
        else:
            i1 = int(np.searchsorted(tau, e["a1"] * A))
            res.append({"kind": "slowmo", "t0": i0 / fps, "t1": i1 / fps})
    return res


def particles(scene, env, anim, tau, cam_loc, seed=3, fps=30):
    """Per-frame particle transforms. Returns dict for the Blender builder."""
    rng = np.random.default_rng(seed)
    n = len(tau)
    fx = scene.get("fx", [])
    cl = np.array(cam_loc)
    cx = float(np.mean(cl[:, 0]))
    res = {"leaves": [], "motes": [], "puffs": [], "sparkles": [], "rain": [], "snow": []}
    weather = env.get("weather", "clear")
    # rain streaks / snow flakes falling in a box around the camera (wrap around, so the density stays constant)
    if weather == "rain":
        for i in range(280):
            x0, y0, z0 = rng.uniform(cx - 4.5, cx + 4.5), rng.uniform(-2.0, 3.0), rng.uniform(0, 4.0)
            sp = rng.uniform(7.0, 9.0)
            res["rain"].append({"x": np.full(n, x0), "y": np.full(n, y0), "z": 4.0 - ((4.0 - z0 + sp * tau) % 4.0)})
    elif weather == "snow":
        for i in range(240):
            x0, y0, z0 = rng.uniform(cx - 4.5, cx + 4.5), rng.uniform(-2.0, 3.0), rng.uniform(0, 4.0)
            sp, ph = rng.uniform(0.35, 0.7), rng.uniform(0, 6.3)
            res["snow"].append({"x": x0 + 0.25 * np.sin(tau * 0.9 + ph), "y": y0 + 0.15 * np.cos(tau * 0.7 + ph),
                                "z": 4.0 - ((4.0 - z0 + sp * tau) % 4.0)})
    # falling leaves (wrap around in a box in front of the camera)
    n_leaves = int(env.get("leaves", 30)) if "leaves" in fx or env.get("leaves", 0) > 0 else 0
    for i in range(n_leaves):
        x0, y0 = rng.uniform(cx - 5, cx + 5), rng.uniform(-3.0, 3.5)
        z0, fall = rng.uniform(0, 4.5), rng.uniform(0.35, 0.7)
        ph, sw = rng.uniform(0, 6.3), rng.uniform(0.3, 0.7)
        z = 4.5 - ((4.5 - z0 + fall * tau) % 4.5)
        x = x0 + 0.45 * tau + sw * np.sin(tau * 1.7 + ph)
        y = y0 + 0.3 * np.sin(tau * 1.1 + ph * 2)
        rx = np.degrees(tau * rng.uniform(1.5, 3.5) + ph)
        rz = np.degrees(tau * rng.uniform(0.8, 2.0))
        res["leaves"].append({"x": x, "y": y, "z": z, "rx": rx, "ry": 35 * np.sin(tau * 2.3 + ph), "rz": rz, "c": int(rng.integers(0, 4))})
    # dust motes floating in the light
    for i in range(int(env.get("dust", 40)) if "dust" in fx or env.get("dust", 0) else 0):
        x0, y0, z0 = rng.uniform(cx - 4, cx + 4), rng.uniform(-2.5, 2.5), rng.uniform(0.3, 3.0)
        ph = rng.uniform(0, 6.3)
        res["motes"].append({"x": x0 + 0.25 * np.sin(tau * 0.4 + ph), "y": y0 + 0.2 * np.cos(tau * 0.3 + ph),
                             "z": z0 + 0.15 * np.sin(tau * 0.5 + ph * 1.3), "s": 0.6 + 0.4 * np.sin(tau * 2 + ph)})
    # dust puffs at feet / impacts
    for e in anim.get("events", []):
        big = e["kind"] in ("land", "trip", "thud")
        if e["kind"] == "step" and not (e.get("run", 0) > 0.3 or "dust" in fx):
            continue
        if e["kind"] not in ("step", "land", "trip", "thud", "jump"):
            continue
        i0 = int(e["t"] * fps)
        k = int(7 if big else 4)
        for b in range(k):
            ang = rng.uniform(0, 2 * math.pi)
            sp = rng.uniform(0.4, 1.0) * (1.6 if big else 0.8)
            res["puffs"].append({"i0": i0, "x": e.get("x", 0) + 0.1 * math.cos(ang), "y": e.get("y", 0) + 0.1 * math.sin(ang),
                                 "dx": sp * math.cos(ang), "dy": sp * math.sin(ang) * 0.6, "s": (0.12 if big else 0.07) * rng.uniform(0.8, 1.3),
                                 "life": int((0.75 if big else 0.5) * fps)})
    if len(res["puffs"]) > 140:
        res["puffs"] = res["puffs"][:140]
    # sparkles
    if "sparkle" in fx:
        H, F = anim["hero"], anim["friend"]
        for i in range(26):
            who = H if i % 2 else F
            ph = rng.uniform(0, 6.3)
            j = rng.uniform(-0.8, 0.8, 3)
            res["sparkles"].append({"x": np.array(who["x"]) + j[0], "y": np.array(who["y"]) + j[1] * 0.5 - 0.3,
                                    "z": 0.6 + 0.9 * abs(j[2]) + 0.15 * np.sin(tau * 2 + ph),
                                    "s": np.maximum(0, np.sin(tau * 3.5 + ph)) ** 3})
    for key in ("leaves", "motes", "sparkles", "rain", "snow"):
        for p in res[key]:
            for k, v in list(p.items()):
                if isinstance(v, np.ndarray):
                    p[k] = np.round(v, 3).tolist()
    return res
