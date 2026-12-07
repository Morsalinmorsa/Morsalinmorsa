"""Module 2 - Storyboard generator.

Draws a storyboard sheet (PNG): one card per scene with a framing sketch for the chosen camera shot
(or the real rendered still once a preview exists), the timing, action, camera, effects and the line.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .. import ASSETS

CAM_INFO = {  # how big the characters are in frame and where (x of hero, x of friend, scale, horizon)
    "establish": (0.45, None, 0.12, 0.55, "High crane down to the hero"),
    "track_side": (0.42, None, 0.30, 0.62, "Side tracking shot, camera walks with hero"),
    "track_front": (0.5, None, 0.36, 0.60, "Leading 3/4 front, hero runs at camera"),
    "low_wide": (0.30, 0.66, 0.30, 0.72, "Low wide shot, punch-in zoom on impact"),
    "closeup": (0.5, None, 0.75, 0.50, "Close-up on speaker, slow push in"),
    "two_shot": (0.33, 0.68, 0.40, 0.62, "Two-shot, slow arc"),
    "low_hero": (0.5, None, 0.45, 0.80, "Low angle hero shot, shake on landing"),
    "orbit": (0.40, 0.62, 0.38, 0.62, "Orbit around both characters"),
    "crane_out": (0.45, 0.58, 0.22, 0.55, "Crane up and pull back (ending)"),
    "medium": (0.40, None, 0.55, 0.55, "Medium shot, waist up, lead room toward the listener"),
    "ots": (0.36, 0.80, 0.62, 0.52, "Over the listener's shoulder onto the speaker"),
    "dolly_in": (0.42, None, 0.62, 0.52, "Slow dolly in on an emotional moment"),
}


def _font(size, lang="en"):
    name = "HindSiliguri-Bold.ttf" if lang == "bn" else "Outfit-Bold.ttf"
    try:
        return ImageFont.truetype(str(ASSETS / "fonts" / name), size)
    except OSError:
        return ImageFont.load_default()


def _wrap(d, text, font, maxw):
    words, rows = text.split(), [""]
    for w in words:
        t = (rows[-1] + " " + w).strip()
        if d.textlength(t, font=font) <= maxw:
            rows[-1] = t
        else:
            rows.append(w)
    return rows


def _sketch(cam, w, h, hero_col, friend_col, two):
    im = Image.new("RGB", (w, h), (232, 240, 248))
    d = ImageDraw.Draw(im)
    hx, fx, sc, hor, _ = CAM_INFO.get(cam, CAM_INFO["two_shot"])
    d.rectangle((0, int(h * hor), w, h), fill=(190, 215, 170))
    d.line((0, int(h * hor), w, int(h * hor)), fill=(90, 120, 80), width=2)
    for i in range(4):  # houses on the horizon
        x = int(w * (0.08 + i * 0.25))
        d.rectangle((x, int(h * hor) - 26, x + 30, int(h * hor)), outline=(120, 120, 140), width=2)
        d.polygon([(x - 4, int(h * hor) - 26), (x + 15, int(h * hor) - 42), (x + 34, int(h * hor) - 26)], outline=(120, 120, 140))

    def char(x, col, s):
        r = s * h * 0.22
        cx, base = x * w, h * min(0.97, hor + 0.08 + s * 0.35)
        d.ellipse((cx - r * 0.55, base - r * 1.6, cx + r * 0.55, base - r * 0.2), fill=col, outline=(20, 20, 20), width=3)
        d.ellipse((cx - r * 0.75, base - r * 2.9, cx + r * 0.75, base - r * 1.4), fill=col, outline=(20, 20, 20), width=3)
        for ex in (-0.28, 0.28):
            d.ellipse((cx + ex * r - r * 0.17, base - r * 2.35, cx + ex * r + r * 0.17, base - r * 1.95), fill="white", outline=(20, 20, 20), width=2)
    char(hx, hero_col, sc)
    if two and fx is not None:
        char(fx, friend_col, sc * 1.1)
    d.rectangle((0, 0, w - 1, h - 1), outline=(40, 40, 40), width=3)
    return im


def make_storyboard(scenes, out_path, hero_col="#F2994A", friend_col="#9A6A45", language="en", thumbs=None, timeline=None):
    """Write the storyboard PNG. thumbs: {scene_id: image path}. timeline: {scene_id: (start, end)}."""
    thumbs = thumbs or {}
    cols, cw, ch = 3, 420, 720
    rows = (len(scenes) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + 40, rows * ch + 120), (250, 247, 240))
    d = ImageDraw.Draw(sheet)
    d.text((20, 30), "Storyboard", font=_font(48), fill=(40, 30, 60))
    ft, fs, fb = _font(26), _font(22), _font(24, language)
    for i, s in enumerate(scenes):
        x0, y0 = 20 + (i % cols) * cw, 110 + (i // cols) * ch
        fw, fh = cw - 40, int((cw - 40) * 16 / 9 * 0.62)
        tp = thumbs.get(s["id"])
        if tp and Path(tp).exists():
            im = Image.open(tp).convert("RGB").resize((int(fh * 9 / 16), fh))
            frame = Image.new("RGB", (fw, fh), (30, 30, 30))
            frame.paste(im, ((fw - im.width) // 2, 0))
        else:
            two = s["action"] in ("drop", "help", "celebrate", "together", "idle") or s["camera"] in ("two_shot", "orbit", "crane_out", "low_wide")
            frame = _sketch(s["camera"], fw, fh, hero_col, friend_col, two)
        sheet.paste(frame, (x0, y0))
        y = y0 + fh + 10
        tl = f"  {timeline[s['id']][0]:.1f}-{timeline[s['id']][1]:.1f}s" if timeline and s["id"] in timeline else f"  ~{s['est']:.1f}s"
        d.text((x0, y), f"Scene {s['id']}{tl}", font=ft, fill=(200, 80, 40))
        y += 34
        d.text((x0, y), f"Action: {s['action']}   Camera: {s['camera']}", font=fs, fill=(40, 40, 60))
        y += 28
        d.text((x0, y), "FX: " + (", ".join(s["fx"]) or "-"), font=fs, fill=(90, 90, 110))
        y += 32
        txt = (s["speaker"] + ": " if s.get("speaker") else "") + s["text"]
        for r in _wrap(d, txt, fb, fw)[:5]:
            d.text((x0, y), r, font=fb, fill=(20, 20, 30))
            y += 32
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return out_path
