"""Colorist: measures every scene in Lab, grades exposure/contrast/saturation/warmth and matches the scenes."""
import cv2
import numpy as np
from ..integrations import cv_metrics
from .base import Agent, Score, band, weighted

WARMTH = {"morning": 0.15, "noon": 0.0, "evening": 0.35, "night": -0.25}
MOOD = {"sad": -0.15, "celebrate": 0.1, "together": 0.1}


def lab_to_rgb_offset(lab_mean, d_ab):
    """RGB offset that moves a colour's Lab a/b by d_ab (applied as an additive shift, cheap per frame)."""
    base = np.array([[lab_mean]], np.float32).clip(0, 255).astype(np.uint8)
    moved = base.astype(np.float32)
    moved[0, 0, 1:] += d_ab
    moved = moved.clip(0, 255).astype(np.uint8)
    rgb0 = cv2.cvtColor(base, cv2.COLOR_LAB2RGB).astype(np.float32)[0, 0]
    rgb1 = cv2.cvtColor(moved, cv2.COLOR_LAB2RGB).astype(np.float32)[0, 0]
    return (rgb1 - rgb0).tolist()


def apply_grade(img, g):
    """img: float32 RGB 0-255. g: {gain, contrast, saturation, warmth, offset}."""
    img = img * g["gain"]
    img = (img - 128.0) * g["contrast"] + 128.0
    gray = img.mean(2, keepdims=True)
    img = gray + (img - gray) * g["saturation"]
    w = g["warmth"]
    if w:
        img = img * np.array([1 + 0.06 * w, 1.0, 1 - 0.08 * w], np.float32)
    off = g.get("offset")
    if off:
        img = img + np.array(off, np.float32)
    return np.clip(img, 0, 255)


class Colorist(Agent):
    id = "colorist"
    title = "Colorist"

    def run(self, ctx):
        plan = ctx.data["plan"]
        p = ctx.project
        stats = {}
        for s in plan["scenes"]:
            st = cv_metrics.frame_folder_stats(s["out_dir"], samples=5, max_side=480)
            if st:
                stats[s["id"]] = st
        if not stats:
            raise RuntimeError("No rendered frames to grade")
        ref_ab = np.median([st["lab_mean"][1:] for st in stats.values()], 0)
        target_l = 138.0
        tsat = float(self.param("target_saturation", 120))
        ms = float(self.param("match_strength", 0.6))
        mg = float(self.param("max_gain", 1.35))
        base_warm = WARMTH.get(p.asset("environment").get("time", "morning"), 0.1)
        grades = {}
        for s in plan["scenes"]:
            st = stats.get(s["id"])
            if not st:
                grades[s["id"]] = {"gain": 1.0, "contrast": 1.0, "saturation": 1.0, "warmth": 0.0, "offset": [0, 0, 0]}
                continue
            gain = float(np.clip((target_l / max(1.0, st["luma"])) ** 0.6, 1 / mg, mg))
            if st["clip_white"] > 1.5:
                gain = min(gain, 1.0)
            sat = float(np.clip((tsat / max(1.0, st["saturation"])) ** 0.7, 0.85, 1.45))
            d_ab = (ref_ab - np.array(st["lab_mean"][1:])) * ms
            grades[s["id"]] = {"gain": round(gain, 4), "contrast": float(self.param("contrast", 1.05)), "saturation": round(sat, 4),
                               "warmth": round(base_warm + MOOD.get(s["action"], 0.0), 3),
                               "offset": [round(x, 2) for x in lab_to_rgb_offset(st["lab_mean"], d_ab)]}
        ctx.data["grades"] = grades
        ctx.data["grade_stats"] = {k: {kk: v[kk] for kk in ("luma", "saturation", "lab_mean", "files")} for k, v in stats.items()}
        ctx.save_json(f"grade_{ctx.quality}.json", {str(k): v for k, v in grades.items()})
        self.remember(p, grades={str(k): v for k, v in grades.items()})
        return grades

    def evaluate(self, ctx):
        grades, gs = ctx.data.get("grades", {}), ctx.data.get("grade_stats", {})
        before, after = [], []
        for sid, st in gs.items():
            for f in st["files"][:2]:
                bgr = cv_metrics.load(f, 360)
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
                g = apply_grade(rgb, grades[sid])
                out = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_RGB2BGR)
                before.append((sid, cv_metrics.image_stats(bgr)))
                after.append((sid, cv_metrics.image_stats(out), cv_metrics.colorfulness(out)))
        if not after:
            return Score(self.id, 0, {}, ["FAIL nothing was graded"], [])

        def spread(items):
            labs = {}
            for it in items:
                labs.setdefault(it[0], []).append(it[1]["lab_mean"])
            means = [np.mean(v, 0) for v in labs.values()]
            ref = np.median(means, 0)
            return max(cv_metrics.delta_e(m, ref) for m in means)
        m = {"luma_in": round(float(np.mean([b[1]["luma"] for b in before])), 1),
             "luma_out": round(float(np.mean([a[1]["luma"] for a in after])), 1),
             "saturation_in": round(float(np.mean([b[1]["saturation"] for b in before])), 1),
             "saturation_out": round(float(np.mean([a[1]["saturation"] for a in after])), 1),
             "colorfulness_out": round(float(np.mean([a[2] for a in after])), 1),
             "clip_white_out": round(float(np.mean([a[1]["clip_white"] for a in after])), 2),
             "scene_delta_e_in": round(spread(before), 2), "scene_delta_e": round(spread(after), 2)}
        issues = []
        if m["scene_delta_e"] > 8:
            issues.append(f"Scenes still differ in colour (Delta E {m['scene_delta_e']})")
        if m["clip_white_out"] > 2:
            issues.append(f"Grade clips {m['clip_white_out']}% of pixels")
        s = weighted([(band(m["luma_out"], 110, 165, 50, 220), 3), (band(m["saturation_out"], 95, 165, 40, 230), 2),
                      (band(m["scene_delta_e"], 0, 6, 0, 20), 3), (band(m["clip_white_out"], 0, 1.5, 0, 8), 2),
                      (band(m["colorfulness_out"], 40, 110, 10, 160), 1)])
        return Score(self.id, s, m, issues, [])
