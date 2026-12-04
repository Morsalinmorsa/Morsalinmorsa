# Assemble the 1080x1920 Shorts video: rendered shots + transitions + title + subtitles + end card + soundtrack
# python3 assemble.py FOXDIR OUT.mp4 [--preview t1,t2,...]
import json, sys, os, math, subprocess, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

F = sys.argv[1]; OUT = sys.argv[2]
PREVIEW = [float(x) for x in sys.argv[sys.argv.index("--preview") + 1].split(",")] if "--preview" in sys.argv else None
TL = json.load(open(F + "/timeline.json")); TOT = TL["total"]
W, H, FPS, TAIL = 1080, 1920, 24, 0.5
FD = "/mnt/skills/examples/canvas-design/canvas-fonts/"
def font(n, s): return ImageFont.truetype(FD + n, s)
SUB = font("Outfit-Bold.ttf", 60); TITLE1 = font("Outfit-Bold.ttf", 104); TITLE2 = font("Outfit-Bold.ttf", 78)
SMALL = font("Outfit-Regular.ttf", 40); MID = font("Outfit-Bold.ttf", 66)
SHOTS = TL["shots"]
FR = {s["shot"]: sorted(glob.glob(f"{F}/renders/s{s['shot']}/f_*.png")) for s in SHOTS}
CACHE = {}
def shot_frame(k, lt):
    fs = FR[k]
    if not fs: return np.zeros((H, W, 3), np.float32)
    i = min(len(fs) - 1, max(0, int(round(lt * FPS))))
    key = (k, i)
    if key not in CACHE:
        if len(CACHE) > 8: CACHE.clear()
        CACHE[key] = np.asarray(Image.open(fs[i]).convert("RGB").resize((W, H), Image.LANCZOS), np.float32)
    return CACHE[key]
def ss(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
TRANS = {2: "fade", 3: "white", 4: "zoom", 5: "fade", 6: "fade", 7: "fade", 8: "white", 9: "zoom", 10: "fade"}
def zoom(img, z):
    if abs(z - 1) < 1e-3: return img
    im = Image.fromarray(img.astype(np.uint8)); w2, h2 = int(W / z), int(H / z)
    return np.asarray(im.crop(((W - w2) // 2, (H - h2) // 2, (W + w2) // 2, (H + h2) // 2)).resize((W, H), Image.BILINEAR), np.float32)
def base(t):
    cur = [s for s in SHOTS if s["s"] <= t][-1]; k = cur["shot"]
    img = shot_frame(k, t - cur["s"])
    j = SHOTS.index(cur)
    if j > 0:
        prev = SHOTS[j - 1]; u = (t - cur["s"]) / TAIL
        if u < 1:
            a = ss(u); tr = TRANS.get(k, "fade"); pimg = shot_frame(prev["shot"], t - prev["s"])
            if tr == "white":
                wv = math.sin(math.pi * u); img = pimg * (1 - a) + img * a; img = img * (1 - 0.85 * wv) + 255 * 0.85 * wv
            elif tr == "zoom":
                img = zoom(pimg, 1 + 0.25 * a) * (1 - a) + zoom(img, 1.12 - 0.12 * a) * a
            else: img = pimg * (1 - a) + img * a
    # gentle vignette + warmth
    return img
YY, XX = np.mgrid[0:H, 0:W]; VIG = (1 - 0.28 * (((XX - W / 2) / (W * 0.75)) ** 2 + ((YY - H / 2) / (H * 0.75)) ** 2))[..., None].astype(np.float32)

def outlined(d, xy, text, fnt, fill, stroke=(70, 30, 10), sw=6, anchor="mm"):
    d.text(xy, text, font=fnt, fill=fill, stroke_width=sw, stroke_fill=stroke, anchor=anchor)
def wrap(text, fnt, maxw):
    words = text.split(); lines = [""]
    for w in words:
        tt = (lines[-1] + " " + w).strip()
        if fnt.getlength(tt) <= maxw: lines[-1] = tt
        else: lines.append(w)
    return lines
# subtitle chunks: split each line into chunks of <= 2 rows, timed by length
CHUNKS = []
for l in TL["lines"]:
    rows = wrap(l["text"], SUB, 880)
    groups = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    total = sum(len(" ".join(g)) for g in groups); t = l["s"]
    for g in groups:
        d = (l["e"] - l["s"]) * len(" ".join(g)) / total
        CHUNKS.append((t, t + d, g)); t += d
def subtitle(pil, t):
    for (s, e, g) in CHUNKS:
        if s - 0.05 <= t <= e + 0.15:
            a = min(ss((t - s + 0.05) / 0.18), ss((e + 0.15 - t) / 0.15))
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
            y0 = 1430 - 38 * (len(g) - 1) + int(14 * (1 - a))
            wmax = max(SUB.getlength(r) for r in g)
            d.rounded_rectangle((W / 2 - wmax / 2 - 34, y0 - 50, W / 2 + wmax / 2 + 34, y0 + 76 * (len(g) - 1) + 50), 34, fill=(30, 20, 50, int(120 * a)))
            for i, r in enumerate(g):
                d.text((W / 2, y0 + 76 * i), r, font=SUB, fill=(255, 255, 255, int(255 * a)), stroke_width=4, stroke_fill=(40, 25, 60, int(255 * a)), anchor="mm")
            pil.alpha_composite(lay)
SPARK = np.random.default_rng(3).uniform(0, 1, (40, 4))
def title(pil, t):
    if t > 5.0: return
    a = ss((t - 0.4) / 0.6) * (1 - ss((t - 4.3) / 0.6))
    if a <= 0: return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    pop = 1 + 0.15 * math.exp(-max(0, t - 0.4) * 6) * math.cos((t - 0.4) * 18)
    for txt, fnt, y, col in (("The Little Fox", TITLE1, 430, (255, 255, 255)), ("and the", TITLE2, 545, (255, 240, 200)), ("Golden Apple", TITLE1, 655, (255, 205, 40))):
        tl = Image.new("RGBA", (W, 260), (0, 0, 0, 0)); td = ImageDraw.Draw(tl)
        td.text((W / 2 + 5, 135), txt, font=fnt, fill=(60, 25, 5, 160), anchor="mm")
        td.text((W / 2, 128), txt, font=fnt, fill=col, stroke_width=8, stroke_fill=(110, 45, 10), anchor="mm")
        tl = tl.resize((int(W * pop), int(260 * pop)), Image.LANCZOS)
        lay.alpha_composite(tl, (int(W / 2 - tl.width / 2), int(y - tl.height / 2)))
    for (x, y, ph, s) in SPARK:   # twinkles around the title
        tw = max(0, math.sin(t * 4 + ph * 20)) ** 3
        if tw > 0.05:
            cx, cy, r = 120 + x * 840, 330 + y * 420, 6 + 16 * s * tw
            d.polygon([(cx, cy - r * 2), (cx + r * 0.35, cy - r * 0.35), (cx + r * 2, cy), (cx + r * 0.35, cy + r * 0.35), (cx, cy + r * 2), (cx - r * 0.35, cy + r * 0.35), (cx - r * 2, cy), (cx - r * 0.35, cy - r * 0.35)], fill=(255, 240, 170, int(230 * tw)))
    lay.putalpha(Image.fromarray((np.asarray(lay.split()[3], np.float32) * a).astype(np.uint8)))
    pil.alpha_composite(lay)
END0 = TL["lines"][-1]["e"] + 0.4
def endcard(pil, t):
    if t < END0: return
    a = ss((t - END0) / 0.7)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.rounded_rectangle((90, 300, W - 90, 820), 50, fill=(255, 250, 235, int(215 * a)), outline=(255, 200, 60, int(255 * a)), width=6)
    outlined(d, (W / 2, 410), "The End", font("Outfit-Bold.ttf", 110), (255, 200, 40, int(255 * a)), (110, 45, 10, int(255 * a)), 7)
    d.text((W / 2, 545), "Kindness grows", font=MID, fill=(90, 50, 120, int(255 * a)), anchor="mm")
    d.text((W / 2, 625), "when we share!", font=MID, fill=(90, 50, 120, int(255 * a)), anchor="mm")
    hx, hy, r = W / 2, 735, 26 + 4 * math.sin(t * 5)
    d.ellipse((hx - r * 1.05, hy - r * 0.9, hx + 0.05 * r, hy + 0.15 * r), fill=(255, 90, 130, int(255 * a)))
    d.ellipse((hx - 0.05 * r, hy - r * 0.9, hx + r * 1.05, hy + 0.15 * r), fill=(255, 90, 130, int(255 * a)))
    d.polygon([(hx - r * 1.0, hy - r * 0.2), (hx + r * 1.0, hy - r * 0.2), (hx, hy + r * 1.1)], fill=(255, 90, 130, int(255 * a)))
    b = ss((t - END0 - 1.0) / 0.7)
    d.text((W / 2, 1560), "Edit by Morsalin", font=font("Outfit-Bold.ttf", 46), fill=(255, 255, 255, int(240 * b)), stroke_width=3, stroke_fill=(50, 30, 60, int(200 * b)), anchor="mm")
    d.text((W / 2, 1620), "Original story · original music", font=SMALL, fill=(255, 255, 255, int(210 * b)), stroke_width=3, stroke_fill=(50, 30, 60, int(180 * b)), anchor="mm")
    pil.alpha_composite(lay)
def frame(t):
    img = base(t) * VIG
    if t > TOT - 0.8: img *= max(0, (TOT - t) / 0.8)
    if t < 0.5: img *= t / 0.5
    pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    title(pil, t); subtitle(pil, t); endcard(pil, t)
    return np.asarray(pil.convert("RGB"))
if PREVIEW:
    ims = [Image.fromarray(frame(t)).resize((360, 640)) for t in PREVIEW]
    s = Image.new("RGB", (360 * len(ims), 640)); [s.paste(im, (i * 360, 0)) for i, im in enumerate(ims)]; s.save(OUT); sys.exit()
NFR = int(TOT * FPS)
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                      "-i", F + "/soundtrack.wav", "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                      "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", OUT], stdin=subprocess.PIPE)
for i in range(NFR):
    p.stdin.write(frame(i / FPS).tobytes())
p.stdin.close(); p.wait(); print("done", p.returncode)
