"""Module 12 - Quality assurance and export manager.

Export: joins the rendered scene frames with fast cinematic transitions (whip pan, zoom-through, flash, cut,
quick fade), post effects (freeze-frame tint + speed lines, slow-motion grade, white flash), film vignette and
grain, title card, animated subtitles and the credits card, then encodes H.264 + AAC with FFmpeg
(1080x1920, 30 fps, yuv420p, +faststart, loudness -14 LUFS) for YouTube Shorts, TikTok and Facebook Reels.

QA: checks every frame exists and is not blank, the audio does not clip, subtitles fit the safe area, and
probes the final MP4 (codec, size, fps, duration, audio, loudness, platform length limits).
"""
import json, math, re
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .. import ASSETS
from ..tools import popen, run
from .subtitles import SubtitleRenderer

PLATFORMS = {"YouTube Shorts": 180, "TikTok": 600, "Facebook Reels": 90}


def _font(name, size):
    return ImageFont.truetype(str(ASSETS / "fonts" / name), size)


def ss(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class Compositor:
    def __init__(self, plan, W, H, fps, language="en", title="", credit="", credits_extra=(), subtitles=None, channel="", logo=None):
        self.plan, self.W, self.H, self.fps = plan, W, H, fps
        self.scenes = plan["scenes"]
        self.total = plan["total"]
        self.subs = subtitles or []
        self.sr = SubtitleRenderer(W, H, language)
        self.title, self.credit, self.extra = title, credit, list(credits_extra)
        self.channel = channel
        self.logo = None
        if logo:
            lg = Image.open(logo).convert("RGBA")
            sz = int(W * 0.3)
            self.logo = lg.resize((sz, sz), Image.LANCZOS)
        self.lang = language
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.vig = (1 - 0.32 * (((xx - W / 2) / (W * 0.72)) ** 2 + ((yy - H / 2) / (H * 0.72)) ** 2)).clip(0.45, 1)[..., None]
        rng = np.random.default_rng(1)
        self.grain = [rng.normal(0, 3.2, (H // 2, W // 2, 1)).astype(np.float32) for _ in range(4)]
        cx, cy = W / 2, H * 0.45
        ang = np.arctan2(yy - cy, xx - cx)
        rad = np.hypot(xx - cx, yy - cy) / (H * 0.5)
        lines = (np.sin(ang * 46) > 0.93).astype(np.float32) * np.clip(rad - 0.35, 0, 1)
        self.speed_lines = lines[..., None]
        self.cache = {}

    def frame_of(self, sc, local):
        i = int(round(local * self.fps)) + 1
        i = max(1, min(sc["frames"], i))
        key = (sc["id"], i)
        if key not in self.cache:
            if len(self.cache) > 12:
                self.cache.clear()
            p = Path(sc["out_dir"]) / f"f_{i:04d}.png"
            im = Image.open(p).convert("RGB")
            if im.size != (self.W, self.H):
                im = im.resize((self.W, self.H), Image.LANCZOS)
            self.cache[key] = np.asarray(im, np.float32)
        return self.cache[key]

    def zoom(self, img, z, dx=0.0):
        if abs(z - 1) < 1e-3 and abs(dx) < 0.5:
            return img
        im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
        w2, h2 = self.W / z, self.H / z
        x0 = (self.W - w2) / 2 + dx
        y0 = (self.H - h2) / 2
        return np.asarray(im.transform((self.W, self.H), Image.EXTENT, (x0, y0, x0 + w2, y0 + h2), Image.BILINEAR), np.float32)

    def hblur(self, img, amount):
        if amount < 2:
            return img
        im = Image.fromarray(img.clip(0, 255).astype(np.uint8))
        small = im.resize((max(8, int(self.W / amount)), self.H), Image.BILINEAR).resize((self.W, self.H), Image.BILINEAR)
        return np.asarray(small, np.float32)

    def base(self, t):
        idx = max(i for i, s in enumerate(self.scenes) if s["start"] <= t + 1e-6)
        sc = self.scenes[idx]
        img = self.frame_of(sc, t - sc["start"])
        if idx > 0:
            prev = self.scenes[idx - 1]
            tr = sc.get("transition", "cut")
            TR = prev.get("tail", 0.0)
            u = (t - sc["start"]) / max(1e-6, TR) if TR > 0 else 1.0
            if u < 1 and tr != "cut":
                p_img = self.frame_of(prev, t - prev["start"])
                a = ss(u)
                if tr == "whip":
                    off = self.W * 0.45
                    p2 = self.hblur(self.zoom(p_img, 1.0, -off * a), 2 + 40 * math.sin(math.pi * min(1, u * 1.4)))
                    n2 = self.hblur(self.zoom(img, 1.0, off * (1 - a)), 2 + 40 * math.sin(math.pi * min(1, u * 1.4)))
                    img = p2 * (1 - a) + n2 * a
                elif tr == "zoom":
                    img = self.zoom(p_img, 1 + 0.45 * a) * (1 - a) + self.zoom(img, 1.25 - 0.25 * a) * a
                elif tr == "flash":
                    wv = math.sin(math.pi * u)
                    img = (p_img * (1 - a) + img * a) * (1 - 0.9 * wv) + 255 * 0.9 * wv
                else:  # fade
                    img = p_img * (1 - a) + img * a
        for fx in sc.get("post", []):
            lt = t - sc["start"]
            if fx["kind"] == "flash" and 0 <= lt - fx["t"] < 0.3:
                w = 1 - (lt - fx["t"]) / 0.3
                img = img * (1 - 0.85 * w) + 255 * 0.85 * w
            elif fx["kind"] == "freeze" and fx["t0"] <= lt < fx["t1"]:
                k = min(1, (lt - fx["t0"]) / 0.12) * min(1, (fx["t1"] - lt) / 0.12)
                gray = img.mean(2, keepdims=True)
                tinted = (gray * 0.55 + img * 0.45) * np.array([0.92, 0.98, 1.12], np.float32)
                tinted = tinted + self.speed_lines * 150
                img = img * (1 - k) + tinted * k
                img = self.zoom(img, 1 + 0.05 * ((lt - fx["t0"]) / max(0.1, fx["t1"] - fx["t0"])))
            elif fx["kind"] == "slowmo" and fx["t0"] <= lt < fx["t1"]:
                k = min(1, (lt - fx["t0"]) / 0.15) * min(1, (fx["t1"] - lt) / 0.15)
                img = img * (1 + 0.06 * k * np.array([1.0, 0.95, 0.85], np.float32))
        return img

    def overlays(self, pil, t):
        W, H = self.W, self.H
        # title card
        if self.title and t < 3.2:
            a = ss(t / 0.35) * (1 - ss((t - 2.7) / 0.5))
            if a > 0:
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                d = ImageDraw.Draw(lay)
                fnt = _font("HindSiliguri-Bold.ttf" if self.lang == "bn" else "Outfit-Bold.ttf", int(W * 0.1))
                pop = 1 + 0.25 * math.exp(-t * 7) * math.cos(t * 20)
                words = self.title.split()
                rows, cur = [], ""
                for w in words:
                    if cur and d.textlength(cur + " " + w, font=fnt) > W * 0.86:
                        rows.append(cur)
                        cur = w
                    else:
                        cur = (cur + " " + w).strip()
                rows.append(cur)
                for i, r in enumerate(rows):
                    y = H * 0.2 + i * W * 0.12
                    tl = Image.new("RGBA", (W, int(W * 0.16)), (0, 0, 0, 0))
                    td = ImageDraw.Draw(tl)
                    td.text((W / 2, tl.height / 2), r, font=fnt, fill=(255, 214, 0, 255), stroke_width=int(W * 0.011), stroke_fill=(0, 0, 0, 255), anchor="mm")
                    tl = tl.resize((int(tl.width * pop), int(tl.height * pop)), Image.BICUBIC)
                    lay.alpha_composite(tl, (int(W / 2 - tl.width / 2), int(y - tl.height / 2)))
                lay.putalpha(lay.getchannel("A").point(lambda v: int(v * a)))
                pil.alpha_composite(lay)
        # end card: logo, "The End", channel name and a subscribe line (no editor credit unless one is set)
        c0 = self.total - 2.8
        if t >= c0:
            a = ss((t - c0) / 0.5)
            pop = 0.85 + 0.15 * ss((t - c0) / 0.35)
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            top = H * 0.1
            lines = [x for x in (self.channel, self.credit) if x] + self.extra
            box_h = W * (0.36 if self.logo else 0.06) + W * 0.14 + len(lines) * W * 0.085 + (W * 0.08 if self.channel else 0)
            d.rounded_rectangle((W * 0.1, top, W * 0.9, top + box_h), int(W * 0.05), fill=(10, 10, 20, int(150 * a)))
            y = top + W * 0.04
            if self.logo:
                lg = self.logo.resize((int(self.logo.width * pop), int(self.logo.height * pop)), Image.LANCZOS)
                lg.putalpha(lg.getchannel("A").point(lambda v: int(v * a)))
                lay.alpha_composite(lg, (int(W / 2 - lg.width / 2), int(y + (self.logo.height - lg.height) / 2)))
                y += self.logo.height + W * 0.02
            fb = _font("Outfit-Bold.ttf", int(W * 0.075))
            d.text((W / 2, y + W * 0.05), "The End", font=fb, fill=(255, 214, 0, int(255 * a)), stroke_width=int(W * 0.008),
                   stroke_fill=(0, 0, 0, int(255 * a)), anchor="mm")
            y += W * 0.13
            for line in lines:
                d.text((W / 2, y + W * 0.035), line, font=_font("Outfit-Bold.ttf", int(W * 0.058)), fill=(255, 255, 255, int(255 * a)),
                       stroke_width=int(W * 0.006), stroke_fill=(0, 0, 0, int(255 * a)), anchor="mm")
                y += W * 0.085
            if self.channel:
                sub = "নতুন গল্পের জন্য সাবস্ক্রাইব করুন!" if self.lang == "bn" else "Subscribe for a new story!"
                fnt = _font("HindSiliguri-Bold.ttf" if self.lang == "bn" else "Outfit-Bold.ttf", int(W * 0.042))
                tw = d.textlength(sub, font=fnt)
                d.rounded_rectangle((W / 2 - tw / 2 - W * 0.03, y, W / 2 + tw / 2 + W * 0.03, y + W * 0.07), int(W * 0.035), fill=(230, 30, 40, int(240 * a)))
                d.text((W / 2, y + W * 0.035), sub, font=fnt, fill=(255, 255, 255, int(255 * a)), anchor="mm")
            pil.alpha_composite(lay)

    def frame(self, k):
        t = k / self.fps
        img = self.base(t) * self.vig
        g = self.grain[k % 4]
        img = img + np.repeat(np.repeat(g, 2, 0), 2, 1)[: self.H, : self.W]
        if t < 0.35:
            img *= t / 0.35
        if t > self.total - 0.5:
            img *= max(0.0, (self.total - t) / 0.5)
        pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
        self.overlays(pil, t)
        if self.subs and t < self.total - 2.9:
            self.sr.draw(pil, t, self.subs)
        return np.asarray(pil.convert("RGB"))


def export(comp, audio_wav, out_mp4, ffmpeg, progress=None, cancel=None):
    W, H, fps = comp.W, comp.H, comp.fps
    n = int(round(comp.total * fps))
    cmd = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", str(audio_wav), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p", "-maxrate", "16M", "-bufsize", "32M", "-g", str(fps * 2),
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
        err = p.stderr.read().decode("utf-8", "replace")
        raise RuntimeError("FFmpeg failed: " + err[-800:])
    if p.returncode != 0:
        raise RuntimeError("FFmpeg failed: " + err[-800:])
    return out_mp4


# ------------------------------------------------------------------------------------ QA
def probe(ffmpeg, path):
    p = run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = p.stderr
    info = {}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", s)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video: (\w+).*?, (\w+)\(?.*?, (\d+)x(\d+)", s)
    if m:
        info["vcodec"], info["pix_fmt"], info["w"], info["h"] = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
    m = re.search(r"([\d.]+) fps", s)
    if m:
        info["fps"] = float(m.group(1))
    m = re.search(r"Audio: (\w+).*?(\d+) Hz", s)
    if m:
        info["acodec"], info["arate"] = m.group(1), int(m.group(2))
    return info


def loudness(ffmpeg, path):
    p = run([ffmpeg, "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True,
            encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1]) if m else None


def check_frames(plan):
    res = []
    for sc in plan["scenes"]:
        d = Path(sc["out_dir"])
        have = len(list(d.glob("f_*.png")))
        ok = have >= sc["frames"]
        blank = []
        for i in range(1, sc["frames"] + 1, 15):
            p = d / f"f_{i:04d}.png"
            if p.exists():
                a = np.asarray(Image.open(p).convert("L").resize((64, 114)), np.float32)
                if a.std() < 4 or a.mean() < 8:
                    blank.append(i)
        res.append({"name": f"Scene {sc['id']} frames", "ok": ok and not blank,
                    "detail": f"{have}/{sc['frames']} frames" + (f", blank frames: {blank}" if blank else "")})
    return res


def run_qa(plan, mp4, ffmpeg, W, H, fps, audio_stats=None, subs=None, language="en"):
    checks = check_frames(plan)
    if audio_stats:
        checks.append({"name": "Audio mix not clipping", "ok": audio_stats["peak"] <= 1.0, "detail": f"peak {audio_stats['peak']:.2f}"})
    if subs:
        sr = SubtitleRenderer(W, H, language)
        widest = max((max(r[1] for r in sr.layout(e["words"], -1)[0]) for e in subs), default=0)
        checks.append({"name": "Subtitles inside safe area", "ok": widest <= W * 0.86, "detail": f"widest row {widest:.0f}px of {W}px"})
    info = probe(ffmpeg, mp4) if Path(mp4).exists() else {}
    checks.append({"name": "Video codec H.264", "ok": info.get("vcodec") == "h264", "detail": str(info.get("vcodec"))})
    checks.append({"name": "Pixel format yuv420p", "ok": info.get("pix_fmt") == "yuv420p", "detail": str(info.get("pix_fmt"))})
    checks.append({"name": f"Resolution {W}x{H}", "ok": (info.get("w"), info.get("h")) == (W, H), "detail": f"{info.get('w')}x{info.get('h')}"})
    checks.append({"name": f"{fps} fps", "ok": abs(info.get("fps", 0) - fps) < 0.01, "detail": str(info.get("fps"))})
    checks.append({"name": "Duration", "ok": abs(info.get("duration", 0) - plan["total"]) < 0.25, "detail": f"{info.get('duration', 0):.2f}s (planned {plan['total']:.2f}s)"})
    checks.append({"name": "Audio AAC 48 kHz", "ok": info.get("acodec") == "aac" and info.get("arate") == 48000, "detail": f"{info.get('acodec')} {info.get('arate')}"})
    lufs = loudness(ffmpeg, mp4) if Path(mp4).exists() else None
    checks.append({"name": "Loudness about -14 LUFS", "ok": lufs is not None and -16.5 <= lufs <= -12.0, "detail": f"{lufs} LUFS"})
    for name, mx in PLATFORMS.items():
        checks.append({"name": f"{name} length (max {mx}s)", "ok": info.get("duration", 999) <= mx, "detail": f"{info.get('duration', 0):.1f}s"})
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "probe": info}


def production_checks(plan):
    """Checks from the planning and render stages: continuity (floating, clipping, sliding, popping, appearance),
    rendered frames (black / blank / corrupt, after automatic re-render) and scene transitions."""
    out = []
    c = plan.get("continuity")
    if c:
        un = c.get("unresolved", [])
        out.append({"name": "Character continuity (floating, clipping, popping, appearance)", "ok": not un,
                    "detail": f"{c['issues']} found, {c['fixed']} fixed" + (f"; open: " + ", ".join(f"scene {i['scene']} {i['check']} ({i['who']})" for i in un[:6]) if un else "")})
    fq = plan.get("frame_qa")
    if fq:
        bad = {k: v for k, v in fq["scenes"].items() if v["unresolved"]}
        rep = sum(v["repaired"] for v in fq["scenes"].values())
        out.append({"name": "Rendered frames (black, blank, corrupt)", "ok": fq["ok"],
                    "detail": f"{rep} frame(s) re-rendered" + (f"; still bad in scenes {', '.join(map(str, bad))}" if bad else "")})
    n = len(plan.get("scenes", []))
    with_tr = sum(1 for s in plan.get("scenes", [])[1:] if s.get("transition"))
    out.append({"name": "Scene transitions", "ok": n <= 1 or with_tr == n - 1, "detail": f"{with_tr} of {max(0, n - 1)} cuts have a transition"})
    return out


def report_text(rep):
    rows = [("PASS" if c["ok"] else "FAIL") + f"  {c['name']}: {c['detail']}" for c in rep["checks"]]
    return ("All checks passed.\n" if rep["ok"] else "Some checks failed.\n") + "\n".join(rows)
