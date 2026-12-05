"""Module 9 - Automatic subtitle generator.

Builds word-timed subtitle phrases (2-5 words, broken at punctuation) from the narration word timings,
draws them as animated white captions with the spoken word in yellow and a thick black outline
(pop-in, active-word bounce), kept inside the safe area of Shorts / TikTok / Reels, and writes an .srt file.
"""
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .. import ASSETS

WHITE, YELLOW, BLACK = (255, 255, 255), (255, 214, 0), (0, 0, 0)


def font(language, size):
    name = "HindSiliguri-Bold.ttf" if language == "bn" else "Outfit-Bold.ttf"
    return ImageFont.truetype(str(ASSETS / "fonts" / name), size)


def phrases(words, max_words=4):
    """Group timed words into short caption phrases."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,!?;:।]$", w["w"]):
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) == 1 and len(out[-1]) < max_words + 1:
            out[-1] += cur
        else:
            out.append(cur)
    return out


def build_events(lines):
    """lines: [{"start": global seconds, "words": [{w,s,e} relative]}] -> caption events (global times)."""
    ev = []
    for ln in lines:
        for ph in phrases(ln["words"]):
            ws = [{"w": w["w"], "s": ln["start"] + w["s"], "e": ln["start"] + w["e"]} for w in ph]
            ev.append({"s": ws[0]["s"], "e": ws[-1]["e"], "words": ws})
    for a, b in zip(ev, ev[1:]):       # hold each phrase until the next one (no flicker), max 0.6 s extra
        a["e"] = min(b["s"], a["e"] + 0.6)
    if ev:
        ev[-1]["e"] += 0.6
    return ev


def write_srt(events, path):
    def ts(x):
        h, m = int(x // 3600), int(x % 3600 // 60)
        return f"{h:02d}:{m:02d}:{x % 60:06.3f}".replace(".", ",")
    rows = []
    for i, e in enumerate(events, 1):
        rows.append(f"{i}\n{ts(e['s'])} --> {ts(e['e'])}\n{' '.join(w['w'] for w in e['words'])}\n")
    Path(path).write_text("\n".join(rows), encoding="utf-8")
    return path


class SubtitleRenderer:
    def __init__(self, width, height, language="en"):
        self.W, self.H, self.lang = width, height, language
        self.size = int(width * 0.083)
        self.f = font(language, self.size)
        self.fbig = font(language, int(self.size * 1.12))
        self.stroke = max(3, int(width * 0.0085))
        self.maxw = width * 0.84
        self.y = height * 0.705             # above the platform buttons / description area

    def layout(self, words, active):
        """Rows of (word, font, width) wrapped to the safe width."""
        sp = self.f.getlength(" ")
        rows, cur, cw = [], [], 0
        for i, w in enumerate(words):
            fnt = self.fbig if i == active else self.f
            ww = fnt.getlength(w["w"])
            if cur and cw + sp + ww > self.maxw:
                rows.append((cur, cw))
                cur, cw = [], 0
            cur.append((i, w["w"], fnt, ww))
            cw += (sp if len(cur) > 1 else 0) + ww
        if cur:
            rows.append((cur, cw))
        return rows, sp

    def draw(self, img, t, events):
        ev = next((e for e in events if e["s"] - 0.04 <= t < e["e"]), None)
        if not ev:
            return img
        active = max([i for i, w in enumerate(ev["words"]) if w["s"] - 0.03 <= t] or [0])
        age = t - ev["s"]
        pop = 1.0 + 0.22 * max(0.0, 1 - age / 0.12) if age < 0.12 else 1.0
        rows, sp = self.layout(ev["words"], active)
        lh = int(self.size * 1.28)
        pad = self.size
        lay = Image.new("RGBA", (int(self.W), int(lh * len(rows) + pad * 2)), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        for r, (items, rw) in enumerate(rows):
            x = (self.W - rw) / 2
            for i, w, fnt, ww in items:
                col = YELLOW if i == active else WHITE
                yy = pad + r * lh + lh / 2 - (4 if i == active else 0)
                d.text((x, yy), w, font=fnt, fill=col + (255,), stroke_width=self.stroke + (1 if i == active else 0),
                       stroke_fill=BLACK + (255,), anchor="lm")
                x += ww + sp
        if pop != 1.0:
            lay = lay.resize((int(lay.width * pop), int(lay.height * pop)), Image.BICUBIC)
        a = min(1.0, (t - ev["s"] + 0.04) / 0.08)
        if a < 1:
            lay.putalpha(lay.getchannel("A").point(lambda v: int(v * a)))
        y0 = int(self.y - lay.height / 2)
        img.alpha_composite(lay, (int((self.W - lay.width) / 2), y0))
        return img
