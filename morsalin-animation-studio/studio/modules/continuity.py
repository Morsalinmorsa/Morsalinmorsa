"""Continuity and animation checks on the planned motion (before anything is rendered).

For every scene it looks at the hero and friend tracks and:
* floating   - a character's root above the ground when the action has no jump -> snapped back to the ground;
* clipping   - the two characters closer than their bodies allow -> pushed apart along the path;
* sliding    - the body moving while the legs do not swing (feet skating) -> reported;
* popping    - a jump in position between two frames (animation discontinuity) -> smoothed;
and across scenes:
* appearance - the same character must use the same model recipe in every scene -> reported.
Fixes are made in place on the animation dict; every check returns a record for the QA report.
"""
import json
import numpy as np

JUMP_ACTIONS = ("jump", "celebrate", "help", "drop")
MIN_GAP = 0.55          # metres between the two body centres (blocky bodies are about 0.31 m wide)


def _arr(track, key):
    return np.asarray(track[key], dtype=float)


def check_scene(scene, an, fps, solo=False):
    """Check and repair one scene's animation. Returns a list of issue dicts."""
    issues = []
    sid = scene.get("id")
    act = scene.get("action")
    H, F = an["hero"], an["friend"]
    for tag, T in (("hero", H), ("friend", F)):
        if solo and tag == "friend":
            continue
        z = _arr(T, "z")
        if act not in JUMP_ACTIONS and len(z) and z.max() > 0.03:
            n_bad = int((z > 0.03).sum())
            T["z"] = np.minimum(z, 0.0).round(4).tolist()
            issues.append({"scene": sid, "check": "floating", "who": tag, "frames": n_bad, "fixed": True})
        x = _arr(T, "x")
        if len(x) > 2:
            step = np.abs(np.diff(x))
            limit = 6.0 / fps                     # faster than a sprint (6 m/s) = a pop
            pops = np.nonzero(step > limit)[0]
            if len(pops):
                for i in pops:                     # replace the jump by a short blend
                    a, b = max(0, i - 2), min(len(x) - 1, i + 3)
                    x[a:b + 1] = np.linspace(x[a], x[b], b - a + 1)
                T["x"] = x.round(4).tolist()
                issues.append({"scene": sid, "check": "popping", "who": tag, "frames": int(len(pops)), "fixed": True})
            v = np.abs(np.gradient(x)) * fps
            swing = np.abs(_arr(T, "hip_L_rx")) if "hip_L_rx" in T else np.full(len(x), 99.0)
            slide = (v > 0.25) & (swing < 2.0)
            if slide.sum() > 0.5 * fps:          # sustained skating, not the first steps of a walk
                issues.append({"scene": sid, "check": "sliding", "who": tag, "frames": int(slide.sum()), "fixed": False})
    if not solo:
        hx, fx = _arr(H, "x"), _arr(F, "x")
        hy, fy = _arr(H, "y"), _arr(F, "y")
        d = np.hypot(hx - fx, hy - fy)
        close = d < MIN_GAP
        if close.any() and act not in ("together",):
            # the friend sidesteps (away from the camera) and back, eased over about 0.4 s so nothing pops
            need = np.where(close, np.sqrt(np.maximum(0.0, MIN_GAP ** 2 - (hx - fx) ** 2)) - (fy - hy) + 0.03, 0.0)
            need = np.maximum(need, 0.0)
            k = max(1, int(0.2 * fps))
            kern = np.hanning(2 * k + 1)
            kern /= kern.sum()
            pad = np.pad(need, k, mode="edge")
            dil = np.lib.stride_tricks.sliding_window_view(np.pad(pad, k, mode="edge"), 2 * k + 1).max(axis=1)  # widen
            soft = np.convolve(dil, kern, mode="same")[k:-k]                                                     # then ease
            soft = np.maximum(soft, need)
            F["y"] = (fy + soft).round(4).tolist()
            issues.append({"scene": sid, "check": "clipping", "who": "both", "frames": int(close.sum()), "fixed": True})
    return issues


def check_appearance(specs):
    """specs: list of (scene id, {"hero": recipe, "friend": recipe}, swapped). The same character must look the
    same in every scene."""
    seen = {}
    issues = []
    for sid, chars, swapped in specs:
        for slot, rc in chars.items():
            who = {"hero": "friend", "friend": "hero"}[slot] if swapped else slot
            key = json.dumps(rc, sort_keys=True)
            if who in seen and seen[who][1] != key:
                issues.append({"scene": sid, "check": "appearance", "who": who, "frames": 0, "fixed": False,
                               "detail": f"differs from scene {seen[who][0]}"})
            seen.setdefault(who, (sid, key))
    return issues


def summary(issues):
    fixed = sum(1 for i in issues if i["fixed"])
    open_ = [i for i in issues if not i["fixed"]]
    return {"checked": True, "issues": len(issues), "fixed": fixed, "unresolved": open_}
