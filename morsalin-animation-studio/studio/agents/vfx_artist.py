"""VFX Artist: 3D particles and time effects before the render, plus an OpenCV finishing pass (bloom, grain, light leak)."""
import math
import cv2
import numpy as np
from ..modules import vfx
from .base import Agent, Score, band, weighted

STRONG = {"freeze", "slowmo", "zoom_punch", "shake"}


class Finisher:
    """Per-frame finishing used by the compositor. Works on float32 RGB 0-255 arrays."""

    def __init__(self, W, H, bloom=0.12, grain=3.2, light_leak=0.06, vignette=0.32, seed=1):
        self.W, self.H = W, H
        self.bloom, self.grain_sigma, self.leak, self.vig_amt = bloom, grain, light_leak, vignette
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.vig = (1 - vignette * (((xx - W / 2) / (W * 0.72)) ** 2 + ((yy - H / 2) / (H * 0.72)) ** 2)).clip(0.45, 1)[..., None]
        rng = np.random.default_rng(seed)
        self.grain = [rng.normal(0, 1.0, (H // 2, W // 2, 1)).astype(np.float32) for _ in range(4)]
        self.xx, self.yy = xx / W, yy / H

    def leak_layer(self, t):
        """A warm, slowly drifting light leak from the top corner (like light hitting film)."""
        cx = 0.85 + 0.12 * math.sin(t * 0.35)
        cy = -0.05 + 0.08 * math.cos(t * 0.27)
        r = np.sqrt((self.xx - cx) ** 2 + ((self.yy - cy) * 0.6) ** 2)
        a = np.clip(1 - r / 0.55, 0, 1) ** 2 * (0.75 + 0.25 * math.sin(t * 1.3))
        return a[..., None] * np.array([255, 170, 90], np.float32)

    def apply(self, img, k, t):
        if self.bloom > 0:
            small = cv2.resize(img, (self.W // 4, self.H // 4), interpolation=cv2.INTER_AREA)
            bright = np.clip(small - 200, 0, 255)
            glow = cv2.GaussianBlur(bright, (0, 0), sigmaX=max(1.0, self.W / 160))
            img = img + cv2.resize(glow, (self.W, self.H), interpolation=cv2.INTER_LINEAR) * (self.bloom * 4)
        if self.leak > 0:
            img = img + self.leak_layer(t) * self.leak
        img = img * self.vig
        if self.grain_sigma > 0:
            g = self.grain[k % 4]
            img = img + np.repeat(np.repeat(g, 2, 0), 2, 1)[: self.H, : self.W] * self.grain_sigma
        return img


class VFXArtist(Agent):
    id = "vfx_artist"
    title = "VFX Artist"

    def run(self, ctx):
        p = ctx.project
        fps = int(p["fps"])
        env = p.asset("environment")
        scenes, specs, anims, taus, effects = (ctx.data[k] for k in ("scene_dicts", "specs", "anim", "taus", "effects"))
        dens = float(self.param("particle_density", 1.0))
        posts = []
        for i, sc in enumerate(scenes):
            cam = ctx.data["cams"][i]
            parts = self.attempt(f"particles scene {sc['id']}",
                                 lambda: vfx.particles(sc, env, anims[i], taus[i], cam["loc"], seed=p["seed"] + 31 * i, fps=fps),
                                 [("no particles in this scene", lambda e: {})], project=p)
            if dens != 1.0 and isinstance(parts, dict):
                for k, v in parts.items():
                    if isinstance(v, list):
                        parts[k] = v[: max(0, int(len(v) * dens))]
            specs[i]["particles"] = parts
            posts.append(vfx.post_effects(effects[i], sc["_A"], taus[i], fps))
        ctx.data["post"] = posts
        ctx.data["finish"] = {k: float(self.param(k)) for k in ("bloom", "grain", "light_leak", "vignette")}
        self.remember(p, finish=ctx.data["finish"], fx=[s.get("fx", []) for s in scenes])
        return posts

    def evaluate(self, ctx):
        scenes = ctx.data.get("scene_dicts", [])
        strong = [len(STRONG & set(s.get("fx", []))) for s in scenes]
        over = sum(x > 2 for x in strong)
        m = {"scenes_with_fx": sum(bool(s.get("fx")) for s in scenes), "overloaded_scenes": over, **ctx.data.get("finish", {})}
        parts = [(100 - 30 * over, 2), (min(100, 50 + 50 * m["scenes_with_fx"] / max(1, len(scenes))), 1)]
        issues = []
        scan = ctx.data.get("qa_scan")
        if scan:      # measured on the finished master
            m["flicker"] = scan["flicker"]
            m["clip_white"] = ctx.data.get("qa_picture", {}).get("clip_white", 0.0)
            parts += [(band(m["flicker"], 0, 2.0, 0, 6), 2), (band(m["clip_white"], 0, 1.5, 0, 6), 2)]
            if m["flicker"] > 3:
                issues.append(f"Flicker {m['flicker']}")
            if m["clip_white"] > 2:
                issues.append(f"{m['clip_white']:.1f}% of pixels clip to white")
        if over:
            issues.append(f"{over} scene(s) have more than two strong effects")
        return Score(self.id, weighted(parts), m, issues, [])
