"""Motion Designer: title card, name labels and lesson card rendered with Remotion (transparent PNG frames)."""
from pathlib import Path
import numpy as np
from PIL import Image
from ..integrations import remotion
from ..modules.story import NOUN_BN
from ..tools import stable_hash
from .base import Agent, Score, band, weighted

LEAD = 0.3
LESSON = {"en": "Lesson", "bn": "শিক্ষা"}


class MotionDesigner(Agent):
    id = "motion_designer"
    title = "Motion Designer"

    def graphic(self, ctx, comp, text, sub, seconds, seed):
        plan, p = ctx.data["plan"], ctx.project
        props = {"text": text, "sub": sub, "lang": p["language"], "accent": "#FFD600", "width": plan["W"], "height": plan["H"],
                 "fps": plan["fps"], "seconds": round(seconds, 2), "seed": seed}
        folder = p.cache / "graphics" / f"{comp}_{stable_hash(props)}"
        frames = sorted(str(f) for f in folder.glob("element-*.png"))
        if len(frames) < int(seconds * plan["fps"]) - 1:
            frames = remotion.render(comp, props, folder)
        return frames

    def run(self, ctx):
        plan, p = ctx.data["plan"], ctx.project
        overlays = []
        if not remotion.available():
            self.log("Remotion is not installed (Node.js + npm install): using the built-in title instead.")
            ctx.data.update(overlays=[], builtin_title=True)
            return []
        scale = float(self.param("title_scale", 1.0))
        title = p["title"]

        def make_all():
            out = []
            tsec = float(self.param("title_seconds", 3.0))
            out.append({"kind": "title", "t0": 0.0, "fps": plan["fps"], "scale": scale,
                        "frames": self.graphic(ctx, "TitleCard", title, "", tsec, p["seed"])})
            if self.param("lower_thirds", True):
                seen = set()
                for s, sc in zip(plan["scenes"], p["scenes"]):
                    role = sc.get("role")
                    if role in ("hero", "friend") and role not in seen and s["start"] > tsec:
                        seen.add(role)
                        c = p.asset(role)
                        noun = c.get("noun", "")
                        sub = NOUN_BN.get(noun, "") if p["language"] == "bn" else noun
                        out.append({"kind": "label", "t0": s["start"] + LEAD, "fps": plan["fps"], "scale": 1.0,
                                    "frames": self.graphic(ctx, "LowerThird", c["name"], sub, 2.5, p["seed"] + len(seen))})
            last, sc_last = plan["scenes"][-1], p["scenes"][-1]
            room = plan["total"] - 3.0 - (last["start"] + 0.2)
            if self.param("lesson_card", True) and sc_last["action"] == "together" and room >= 1.6:
                out.append({"kind": "lesson", "t0": last["start"] + 0.2, "fps": plan["fps"], "scale": 1.0,
                            "frames": self.graphic(ctx, "LessonCard", sc_last["text"], LESSON.get(p["language"], ""), min(3.0, room), p["seed"])})
            return out

        def builtin(_):
            ctx.data["builtin_title"] = True
            return []
        overlays = self.attempt("render motion graphics", make_all, [("built-in Pillow title", builtin)], project=p)
        ctx.data["overlays"] = overlays
        ctx.data.setdefault("builtin_title", not overlays)
        self.remember(p, graphics=[{"kind": o["kind"], "t0": o["t0"], "frames": len(o["frames"])} for o in overlays])
        return overlays

    def evaluate(self, ctx):
        ovs = ctx.data.get("overlays", [])
        if not ovs:
            ok = ctx.data.get("builtin_title", False)
            return Score(self.id, 60 if ok else 0, {"engine": "pillow" if ok else "none"},
                         [] if ok else ["FAIL no titles"], ["Install Node.js and run npm install in studio/integrations/remotion for animated titles."])
        outside, in_subs, heights = [], [], []
        for o in ovs:
            f = o["frames"][min(len(o["frames"]) - 1, int(len(o["frames"]) * 0.6))]
            a = np.asarray(Image.open(f).convert("RGBA"))[..., 3] > 40
            if o.get("scale", 1.0) != 1.0:
                H, W = a.shape
                im = Image.fromarray((a * 255).astype(np.uint8)).resize((int(W * o["scale"]), int(H * o["scale"])))
                c = Image.new("L", (W, H), 0)
                c.paste(im, ((W - im.width) // 2, int(H * 0.06)))
                a = np.asarray(c) > 40
            if not a.any():
                outside.append(1.0)
                continue
            H, W = a.shape
            mg = 0.06
            inside = np.zeros_like(a)
            inside[int(H * mg): int(H * (1 - mg)), int(W * mg): int(W * (1 - mg))] = True
            outside.append(float((a & ~inside).sum() / a.sum()))
            in_subs.append(float(a[int(H * 0.68):].sum() / a.sum()))
            ys = np.where(a.any(1))[0]
            heights.append((ys[-1] - ys[0]) / H)
        m = {"graphics": len(ovs), "kinds": [o["kind"] for o in ovs], "text_outside_safe": round(max(outside), 3),
             "subtitle_zone_overlap": round(max(in_subs) if in_subs else 0, 3), "min_block_height": round(min(heights) if heights else 0, 3)}
        issues = []
        if m["text_outside_safe"] > 0.02:
            issues.append(f"{m['text_outside_safe']:.0%} of a graphic is outside the safe area")
        if m["subtitle_zone_overlap"] > 0.05:
            issues.append("A graphic covers the subtitle zone")
        s = weighted([(band(m["text_outside_safe"], 0, 0.01, 0, 0.2), 3), (band(m["subtitle_zone_overlap"], 0, 0.02, 0, 0.3), 2),
                      (100 if "title" in m["kinds"] else 50, 2), (band(m["min_block_height"], 0.02, 1, 0, 1), 1)])
        return Score(self.id, s, m, issues, [])
