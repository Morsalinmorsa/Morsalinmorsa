"""Video Editor: transitions and pacing, overlays (titles, labels, subtitles, end card), grading/finishing compositor,
encoding (NVENC or x264), final export with backups and optional 4K."""
import json, math, time
from pathlib import Path
import numpy as np
from PIL import Image
from .. import ASSETS
from ..assets import slug
from ..modules import qa_export, subtitles
from ..tools import find_ffmpeg, popen, run
from .base import Agent, Score, band, weighted
from .colorist import apply_grade
from .vfx_artist import Finisher
from .resources import encoder_args, encoder_works
from . import safe_io

TRANSITION = {"walk": "fade", "run": "whip", "drop": "zoom", "notice": "cut", "talk": "cut", "help": "whip", "jump": "zoom",
              "celebrate": "flash", "together": "fade", "idle": "fade"}


class StudioCompositor(qa_export.Compositor):
    """The studio compositor plus: per-scene colour grade, VFX finishing (bloom, light leak, grain, vignette) and Remotion overlays."""

    def __init__(self, plan, W, H, fps, language, title, channel, logo, subs, grades, finish, overlays, cache=12):
        super().__init__(plan, W, H, fps, language, title, "", [], subs, channel=channel, logo=logo)
        self.grades = {int(k): v for k, v in (grades or {}).items()}
        f = finish or {}
        self.fin = Finisher(W, H, f.get("bloom", 0.0), f.get("grain", 3.2), f.get("light_leak", 0.0), f.get("vignette", 0.32))
        self.overlays = overlays or []
        self.gcache = {}
        self.max_cache = cache

    def frame_of(self, sc, local):
        i = max(1, min(sc["frames"], int(round(local * self.fps)) + 1))
        key = (sc["id"], i)
        if key not in self.gcache:
            if len(self.gcache) > self.max_cache:
                self.gcache.clear()
            img = super().frame_of(sc, local)
            g = self.grades.get(sc["id"])
            self.gcache[key] = apply_grade(img, g) if g else img
        return self.gcache[key]

    def overlay_at(self, pil, t):
        for o in self.overlays:
            k = int((t - o["t0"]) * o["fps"])
            if 0 <= k < len(o["frames"]):
                im = Image.open(o["frames"][k]).convert("RGBA")
                if im.size != (self.W, self.H):
                    im = im.resize((self.W, self.H), Image.LANCZOS)
                sc = o.get("scale", 1.0)
                if sc != 1.0:
                    small = im.resize((int(self.W * sc), int(self.H * sc)), Image.LANCZOS)
                    im = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
                    im.alpha_composite(small, ((self.W - small.width) // 2, int(self.H * 0.06)))
                pil.alpha_composite(im)

    def frame(self, k):
        t = k / self.fps
        img = self.fin.apply(self.base(t), k, t)
        if t < 0.35:
            img *= t / 0.35
        if t > self.total - 0.5:
            img *= max(0.0, (self.total - t) / 0.5)
        pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
        self.overlays_builtin(pil, t)
        self.overlay_at(pil, t)
        if self.subs and t < self.total - 2.9:
            self.sr.draw(pil, t, self.subs)
        return np.asarray(pil.convert("RGB"))

    def overlays_builtin(self, pil, t):
        qa_export.Compositor.overlays(self, pil, t)      # built-in title (when no Remotion title) + end card


def encode(comp, wav, out_mp4, ffmpeg, encoder, quality, progress=None, cancel=None):
    W, H, fps = comp.W, comp.H, comp.fps
    n = int(round(comp.total * fps))
    cmd = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", str(wav), "-map", "0:v", "-map", "1:a", *encoder_args(encoder, quality), "-pix_fmt", "yuv420p", "-g", str(fps * 2),
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-t", f"{comp.total:.3f}", str(out_mp4)]
    p = popen(cmd, stdin=-1, stderr=-1)
    try:
        for k in range(n):
            if cancel is not None and cancel.is_set():
                p.kill()
                raise RuntimeError("Export cancelled")
            p.stdin.write(comp.frame(k).tobytes())
            if progress and k % 5 == 0:
                progress(k, n)
        p.stdin.close()
        err = p.stderr.read().decode("utf-8", "replace")
        p.wait()
    except BrokenPipeError:
        raise RuntimeError("FFmpeg failed: " + p.stderr.read().decode("utf-8", "replace")[-800:])
    if p.returncode != 0:
        raise RuntimeError("FFmpeg failed: " + err[-800:])
    return out_mp4


class VideoEditor(Agent):
    id = "video_editor"
    title = "Video Editor"

    def edit(self, ctx):
        """Edit decision list: transitions by story beat + transition list for the sound designer."""
        plan = ctx.data["plan"]
        trans = []
        for i, s in enumerate(plan["scenes"]):
            tr = TRANSITION.get(s["action"], "fade") if i else "cut"
            if i and tr == plan["scenes"][i - 1]["transition"] and tr != "cut":
                tr = "cut" if tr in ("fade", "zoom") else "fade"     # don't repeat the same fancy transition back to back
            s["transition"] = tr
            if i and tr in ("whip", "zoom", "flash"):
                trans.append(s["start"])
        plan["transitions"] = trans
        ctx.save_plan(plan)
        edl = [{"scene": s["id"], "start": s["start"], "dur": round(s["dur"], 3), "transition": s["transition"], "camera": s["camera"]}
               for s in plan["scenes"]]
        ctx.save_json(f"edit_decision_list_{ctx.quality}.json", edl)
        ctx.data["edl"] = edl
        return edl

    def compositor(self, ctx):
        plan, p = ctx.data["plan"], ctx.project
        logo = ASSETS / "branding" / "logo.png"
        title = p["title"] if ctx.data.get("builtin_title", True) else ""
        return StudioCompositor(plan, plan["W"], plan["H"], plan["fps"], p["language"], title, p.get("channel", ""),
                                logo if logo.exists() else None, plan["subtitles"] if p["subtitles"] else None,
                                ctx.data.get("grades"), ctx.data.get("finish"), ctx.data.get("overlays"), ctx.hp.compositor_cache)

    def master(self, ctx):
        """Encode the master MP4 (into cache; the export stage puts it in place with a backup)."""
        p, plan = ctx.project, ctx.data["plan"]
        ff = find_ffmpeg()
        if not ff:
            raise RuntimeError("FFmpeg not found")
        out = p.cache / "master" / f"{slug(p['title'])}_{plan['W']}x{plan['H']}_{ctx.quality}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        enc = ctx.hp.video_encoder
        comp = self.compositor(ctx)
        prog = lambda k, n: ctx.progress("export", k / n, f"Encoding {k}/{n}")
        self.attempt("encode master", lambda: encode(comp, ctx.data["wav"], out, ff, enc, ctx.quality, prog, ctx.cancel),
                     [("encode with libx264 on the CPU", lambda e: encode(comp, ctx.data["wav"], out, ff, "libx264", ctx.quality, prog, ctx.cancel))],
                     project=p)
        ctx.data["master"] = str(out)
        return out

    def export(self, ctx):
        """Put the master in place (old file backed up), write subtitles and optionally a 4K version."""
        p, plan = ctx.project, ctx.data["plan"]
        name = f"{slug(p['title'])}_{plan['W']}x{plan['H']}" + ("" if ctx.quality in ("final", "4k") else f"_{ctx.quality}")
        final = p.output / f"{name}.mp4"
        b = safe_io.place_file(ctx.data["master"], final, root=p.folder)
        if b:
            self.log(f"Backed up the previous {final.name} to {b}")
        srt = final.with_suffix(".srt")
        tmp = p.cache / "master" / "subs.srt"
        subtitles.write_srt(plan["subtitles"], tmp)
        safe_io.place_file(tmp, srt, root=p.folder, move=True)
        outs = {"mp4": str(final), "srt": str(srt)}
        if ctx.quality == "final" and (p.get("upscale_4k") or self.param("upscale_4k", False)):
            outs["mp4_4k"] = str(self.upscale_4k(ctx, final))
        ctx.data["exports"] = outs
        return outs

    def upscale_4k(self, ctx, src):
        p = ctx.project
        ff = find_ffmpeg()
        out = src.with_name(src.stem.replace("1080x1920", "2160x3840") + ("" if "1080x1920" in src.stem else "_4k") + ".mp4")
        tmp = p.cache / "master" / "upscale_4k.mp4"
        enc = ctx.hp.video_encoder if encoder_works(ff, ctx.hp.video_encoder) else "libx264"
        cmd = [ff, "-y", "-v", "error", "-i", str(src), "-vf", "scale=2160:3840:flags=lanczos", *encoder_args(enc, "4k"),
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp)]
        r = run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("4K upscale failed: " + r.stderr[-500:])
        safe_io.place_file(tmp, out, root=p.folder, move=True)
        return out

    def evaluate(self, ctx):
        plan = ctx.data["plan"]
        durs = [s["dur"] for s in plan["scenes"]]
        trs = [s["transition"] for s in plan["scenes"][1:]]
        variety = len(set(trs)) / max(1, len(trs))
        m = {"shots": len(durs), "avg_shot": round(float(np.mean(durs)), 2), "longest_shot": round(max(durs), 2),
             "transition_types": sorted(set(trs)), "transition_variety": round(variety, 2)}
        parts = [(band(m["avg_shot"], 2.0, 6.0, 0.8, 12), 2), (band(m["longest_shot"], 0, 8.5, 0, 16), 1), (min(100, 40 + variety * 100), 1)]
        issues = []
        scan = ctx.data.get("qa_scan")
        if scan:
            m["frozen_runs"] = scan["frozen_runs"]
            m["black_seconds"] = len(scan["black_seconds"])
            parts += [(100 - 40 * scan["frozen_runs"], 2), (100 - 25 * len(scan["black_seconds"]), 2)]
            if scan["frozen_runs"]:
                issues.append(f"{scan['frozen_runs']} frozen stretch(es) longer than 1.5 s")
            if scan["black_seconds"]:
                issues.append(f"Black frames at {scan['black_seconds'][:5]} s")
        qa = ctx.data.get("qa_report")
        if qa:
            enc_ok = all(c["ok"] for c in qa["checks"] if c["name"].startswith(("Video codec", "Pixel format", "Resolution", "Duration")))
            m["encode_ok"] = enc_ok
            parts.append((100 if enc_ok else 0, 3))
            if not enc_ok:
                issues.append("FAIL the encode does not match the delivery spec")
        return Score(self.id, weighted(parts), m, issues, [])
