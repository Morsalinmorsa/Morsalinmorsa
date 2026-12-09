"""PC setup edit, 15 s version: the 9.7 s edit (edit.py) plus a fast "drop" section and a SETUP ending.

0.0-3.6   wide push-in, "RTX" rises from behind the graphics card on three hits (camera-tracked)
3.6-8.4   detail shots on the 100 BPM grid (whip pan, zoom punch, flash cuts, glitch, zoom-through)
8.4-12.0  the drop: cuts every half beat, speed ramps, zoom pulse + RGB split + flash on every kick
12.0-15.0 back to the wide shot: "SETUP" rises letter by letter behind the card, big final boom, fade
Camera shake on every heavy hit. Original synthesized soundtrack (no song).

Usage: python edit_15s.py <uploads folder> [out.mp4]
"""
import json, subprocess, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import edit as E
from edit import W, H, FPS, SR, FONT, grade, load_shot, find, directional_blur, zoom, light_leak, glitch
from edit import tone, noise, put, reverb, write_wav, card_mask, ease_out_back

HERE = Path(__file__).resolve().parent
rng = np.random.default_rng(11)
TOTAL = 15.0
BEAT = 0.6
DROP_START = 8.4

# name, file prefix, source in-point, output start, output end, speed
SHOTS = [
    ("wide",     "13edd1b5", 0.00, 0.0, 3.6, 1.0),
    ("monitor",  "ffdbbb52", 1.20, 3.6, 4.8, 1.0),
    ("mouse",    "d0bf2300", 0.30, 4.8, 6.0, 1.0),
    ("keys",     "5eca0170", 0.80, 6.0, 6.3, 1.0),
    ("pad",      "6d117665", 0.50, 6.3, 6.6, 1.0),
    ("fans",     "713085b9", 2.00, 6.6, 7.2, 1.0),
    ("keyboard", "bdf10991", 0.00, 7.2, 7.8, 1.0),
    ("case",     "0236ef8a", 1.00, 7.8, 8.4, 1.0),
    # the drop
    ("d_fans",   "713085b9", 0.00, 8.4, 9.0, 2.0),     # speed ramp: double speed
    ("d_pad",    "6d117665", 1.70, 9.0, 9.3, 1.0),
    ("d_mouse",  "d0bf2300", 1.80, 9.3, 9.6, 1.0),
    ("d_screen", "bdf10991", 2.40, 9.6, 10.2, 1.6),
    ("d_keys",   "5eca0170", 1.70, 10.2, 10.8, 1.0),
    ("d_case",   "0236ef8a", 1.90, 10.8, 11.4, 1.5),
    ("d_wide",   "bdf10991", 1.20, 11.4, 12.0, 1.0),
    # outro
    ("outro",    "13edd1b5", 0.00, 12.0, 15.0, 1.0),
]
TEXTS = {   # shot -> word, hit times (output s), glitch-out window
    "wide":  ("RTX",   [0.10, 1.30, 2.50], (3.22, 3.60)),
    "outro": ("SETUP", [12.10, 12.40, 12.70, 13.00, 13.30], (14.25, 14.60)),
}
HEAVY = [0.10, 1.30, 2.50, 8.4, 12.10, 13.30]          # camera shake on these
LOOK = {"wide": (0.80, -0.35, 0.55), "monitor": (0.78, -0.2, 0.50), "mouse": (0.74, -0.45, 0.45),
        "keys": (0.76, -0.3, 0.5), "pad": (0.72, -0.5, 0.4), "fans": (0.80, -0.15, 0.62),
        "keyboard": (0.74, -0.35, 0.45), "case": (0.78, -0.25, 0.55),
        "d_fans": (0.84, -0.1, 0.7), "d_pad": (0.70, -0.55, 0.38), "d_mouse": (0.74, -0.4, 0.5),
        "d_screen": (0.76, -0.3, 0.45), "d_keys": (0.76, -0.25, 0.55), "d_case": (0.82, -0.15, 0.65),
        "d_wide": (0.74, -0.35, 0.42), "outro": (0.78, -0.4, 0.5)}


def word_layers(word, max_width=560, size=215):
    """Letters of `word` in frame-0 coordinates, sized to fit in front of the card, feet behind its top edge."""
    while True:
        font = ImageFont.truetype(str(FONT), size)
        widths = [font.getbbox(c)[2] - font.getbbox(c)[0] for c in word]
        gap = int(size * 0.12)
        total = sum(widths) + gap * (len(word) - 1)
        if total <= max_width or size < 120:
            break
        size -= 5
    x = 985 - total / 2
    base = 470 + int(size * 0.18)
    out = []
    for c, w in zip(word, widths):
        im = Image.new("L", (W, H), 0)
        bb = font.getbbox(c)
        ImageDraw.Draw(im).text((x - bb[0], base - bb[3]), c, font=font, fill=255)
        out.append(np.asarray(im, np.float32) / 255.0)
        x += w + gap
    return out, size


def text_overlay(frame, track_i, t, mats, letters, size, hits, out_win, card):
    acc = np.zeros((H, W), np.float32)
    flash = 0.0
    for a, h0 in zip(letters, hits):
        if t < h0:
            continue
        u = min(1.0, (t - h0) / 0.3)
        rise = (1 - ease_out_back(u)) * size * 1.15
        acc = np.maximum(acc, np.roll(a, int(round(rise)), axis=0))
        flash = max(flash, max(0.0, 1 - (t - h0) / 0.18))
    if acc.max() == 0:
        return frame
    acc = acc * (1 - card)
    acc = cv2.warpAffine(acc, np.array(mats[min(track_i, len(mats) - 1)], np.float32), (W, H), flags=cv2.INTER_LINEAR)
    g0, g1 = out_win
    if t > g0:
        acc = acc * (0.85 if rng.random() > (t - g0) / (g1 - g0) else 0.12)
    shadow = cv2.GaussianBlur(np.roll(np.roll(acc, 10, 0), 8, 1), (0, 0), 9) * 0.6
    glow = cv2.GaussianBlur(acc, (0, 0), 22) * (0.35 + 0.6 * flash)
    f = frame.astype(np.float32) / 255.0
    f = f * (1 - shadow[..., None]) + glow[..., None] * np.float32([1.0, 0.97, 0.92]) * 0.6
    f = f * (1 - acc[..., None]) + np.float32([0.97, 0.97, 0.96]) * acc[..., None]
    if t > g0 and rng.random() < 0.5:
        sh = int(rng.integers(6, 18))
        f[..., 2] = np.roll(f[..., 2], sh, 1)
        f[..., 0] = np.roll(f[..., 0], -sh, 1)
    return np.clip(f * 255, 0, 255).astype(np.uint8)


def shake(frame, t):
    """Handheld-style camera shake that kicks in on heavy hits and dies away."""
    amp = sum(28 * np.exp(-(t - h) / 0.12) for h in HEAVY if 0 <= t - h < 0.5)
    if amp < 0.5:
        return frame
    dx, dy = rng.normal(0, amp), rng.normal(0, amp * 0.7)
    M = np.float32([[1.03, 0, dx - W * 0.015], [0, 1.03, dy - H * 0.015]])
    return cv2.warpAffine(frame, M, (W, H), borderMode=cv2.BORDER_REFLECT)


def rgb_split(frame, px):
    f = frame.copy()
    f[..., 2] = np.roll(f[..., 2], px, 1)
    f[..., 0] = np.roll(f[..., 0], -px, 1)
    return f


def transition(frame, t, k, local, remain):
    name = SHOTS[k][0]
    f = 1 / FPS
    if name == "wide" and remain < 4 * f:
        n = int((4 * f - remain) / f) + 1
        frame = np.roll(directional_blur(frame, 18 * n), -90 * n, 1)
    if name == "monitor" and local < 4 * f:
        n = 4 - int(local / f)
        frame = light_leak(np.roll(directional_blur(frame, 18 * n), 90 * n, 1), 0.12 * n / 4, warm=False)
    if name == "mouse" and local < 6 * f:
        frame = zoom(frame, 1.14 - 0.14 * local / (6 * f))
    if name in ("keys", "pad", "fans") and local < f:
        frame = cv2.convertScaleAbs(frame, alpha=1.35, beta=40)
    if name in ("keys", "pad"):
        frame = zoom(frame, 1.03 + 0.25 * local)
    if name == "keyboard" and local < 3 * f:
        frame = glitch(frame)
    if name == "keyboard" and remain < 4 * f:
        n = 4 - int(remain / f)
        frame = zoom(frame, 1 + 0.12 * n, blur=0.04 * n)
    if name == "case" and local < 4 * f:
        n = 4 - int(local / f)
        frame = zoom(frame, 1 + 0.10 * n, blur=0.04 * n)
    if name == "case" and remain < 5 * f:                               # build-up: zoom in hard before the drop
        n = 5 - int(remain / f)
        frame = zoom(frame, 1 + 0.06 * n, blur=0.03 * n)
    if name.startswith("d_"):                                           # the drop: pulse on every half beat
        ph = ((t - DROP_START) % (BEAT / 2)) / (BEAT / 2)
        pulse = np.exp(-ph * 5)
        frame = zoom(frame, 1.0 + 0.06 * pulse)
        if pulse > 0.6:
            frame = rgb_split(frame, int(14 * pulse))
        if local < f:
            frame = cv2.convertScaleAbs(frame, alpha=1.25, beta=30)
        if name == "d_fans" and local < 2 * f:                          # white flash into the drop
            frame = cv2.addWeighted(frame, 0.35, np.full_like(frame, 255), 0.65, 0)
        if name == "d_screen" and local < 3 * f:
            frame = glitch(frame)
    if name == "d_wide" and remain < 4 * f:                             # whip into the outro
        n = 4 - int(remain / f)
        frame = np.roll(directional_blur(frame, 18 * n), -90 * n, 1)
    if name == "outro":
        if local < 4 * f:
            n = 4 - int(local / f)
            frame = light_leak(np.roll(directional_blur(frame, 18 * n), 90 * n, 1), 0.3 * n / 4)
        frame = (frame.astype(np.float32) * np.clip((TOTAL - t) / 0.6, 0, 1)).astype(np.uint8)
    return frame


def soundtrack():
    L = int((TOTAL + 0.5) * SR)
    mus, fx = np.zeros(L), np.zeros(L)
    t = np.arange(L) / SR
    pad = sum(np.sin(2 * np.pi * f * t + rng.random() * 6) * a for f, a in [(55, .5), (110, .35), (130.8, .2), (164.8, .18), (220, .08)])
    env = np.where(t < 3.6, 0.35 + 0.25 * t / 3.6, 0.5)
    env = np.where((t >= 8.4) & (t < 12.0), 0.3, env)                   # pad steps back in the drop
    pad *= np.clip(t / 0.8, 0, 1) * env * np.clip((TOTAL - t) / 1.2, 0, 1)
    mus += pad * 0.35

    def letter_hit(h, big=1.0):
        sw = noise(0.4, 10, 0.22, hp=8)[::-1] * np.linspace(0, 1, int(0.4 * SR)) ** 2
        put(fx, h - 0.4, sw * big)
        put(fx, h, tone(62, 1.4, 0.35, 1.0 * big, sweep=1.2))
        put(fx, h, sum(tone(f, 1.0, 0.25, a) for f, a in [(420, .25), (1130, .18), (1870, .12), (2650, .08)]) * big)
        put(fx, h, noise(0.12, 0.03, 0.5, hp=4))

    for h in TEXTS["wide"][1]:
        letter_hit(h)
    for i, h in enumerate(TEXTS["outro"][1]):
        letter_hit(h, 0.55 + 0.1 * i)
    n = int(1.0 * SR)
    rise = rng.normal(0, 1, n) * np.linspace(0, 1, n) ** 2
    rise = rise - np.convolve(rise, np.ones(30) / 30, "same")
    put(fx, 2.6, rise * 0.22)
    put(fx, 3.5, noise(0.5, 0.15, 0.4, hp=12))
    for k in range(8):                                                   # groove 3.6 - 8.4
        b = 3.6 + k * BEAT
        put(mus, b, tone(58, 0.4, 0.12, 0.9, sweep=6))
        put(mus, b + BEAT / 2, noise(0.08, 0.02, 0.12, hp=3))
        put(mus, b, noise(0.05, 0.012, 0.1, hp=3))
        if k % 2 == 1:
            put(mus, b, noise(0.25, 0.07, 0.35, hp=6))
            put(mus, b, tone(190, 0.2, 0.05, 0.3))
        put(mus, b, tone(55 if k % 4 < 2 else 49, BEAT * 0.9, 0.3, 0.35))
    for c in (4.8, 6.0, 6.3, 6.6, 7.2, 7.8):
        put(fx, c, tone(90, 0.5, 0.15, 0.6, sweep=2))
        put(fx, c, noise(0.15, 0.04, 0.3, hp=5))
    put(fx, 7.2, noise(0.2, 0.05, 0.25, hp=2))
    # build-up into the drop: snare roll + rising tone
    for i in range(16):
        tt = 7.8 + i * 0.6 / 16
        put(mus, tt, noise(0.08, 0.03, 0.08 + 0.25 * i / 16, hp=5))
    put(fx, 7.8, (np.sin(2 * np.pi * np.cumsum(np.linspace(200, 900, int(0.6 * SR))) / SR) * np.linspace(0, 0.25, int(0.6 * SR))))
    # the drop 8.4 - 12.0: kick every beat, extra kick on the off-beat, hats every quarter beat, big sub bass
    put(fx, 8.4, tone(45, 1.2, 0.4, 1.1, sweep=0.8))
    put(fx, 8.4, noise(0.6, 0.2, 0.5, hp=10))
    for k in range(12):
        b = 8.4 + k * BEAT / 2
        put(mus, b, tone(58, 0.3, 0.1, 0.9 if k % 2 == 0 else 0.6, sweep=6))
        put(mus, b, tone(41 if (k // 4) % 2 == 0 else 46, BEAT / 2 * 0.95, 0.25, 0.45))
        for q in range(2):
            put(mus, b + q * BEAT / 4, noise(0.04, 0.01, 0.09 if q else 0.13, hp=3))
        if k % 4 == 2:
            put(mus, b, noise(0.25, 0.07, 0.4, hp=6))
            put(mus, b, tone(200, 0.2, 0.05, 0.3))
    for c in (9.0, 9.3, 9.6, 10.2, 10.8, 11.4):
        put(fx, c, noise(0.1, 0.03, 0.25, hp=4))
    put(fx, 11.5, noise(0.5, 0.15, 0.4, hp=12))                         # whoosh into the outro
    put(fx, 13.9, tone(45, 2.6, 0.8, 1.1, sweep=0.4))                   # final boom after SETUP
    put(fx, 13.9, sum(tone(f, 2.2, 0.6, a) for f, a in [(330, .2), (880, .12), (1320, .08)]))
    mix = reverb(mus, 1.2, 0.18) + reverb(fx, 2.2, 0.35)
    mix = np.tanh(mix * 1.2)
    mix *= 0.53 / np.abs(mix).max()
    return mix


def main():
    uploads = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "PC_Setup_Edit_RTX_15s.mp4"
    mats = json.loads((HERE / "track.json").read_text())
    card = card_mask()
    words = {k: word_layers(v[0]) for k, v in TEXTS.items()}
    shots = []
    for name, pre, t_in, s, e, sp in SHOTS:
        shots.append(load_shot(find(uploads, pre), t_in, (e - s) * sp))
        print(f"loaded {name}: {len(shots[-1])} frames", flush=True)
    wav = HERE / "soundtrack_15s.wav"
    write_wav(wav, soundtrack())
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-af", "alimiter=limit=0.8:level=false", "-c:a", "aac", "-b:a", "256k",
                            "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    n = int(round(TOTAL * FPS))
    for i in range(n):
        t = i / FPS
        k = next(j for j, sh in enumerate(SHOTS) if sh[3] <= t + 1e-6 < sh[4])
        name, _, t_in, s, e, sp = SHOTS[k]
        local = t - s
        fi = min(int(round(local * FPS * sp)), len(shots[k]) - 1)
        img = grade(shots[k][fi], LOOK[name], t)
        if name in TEXTS:
            word, hits, win = TEXTS[name]
            letters, size = words[name]
            img = text_overlay(img, int(round(t_in * FPS)) + fi, t, mats, letters, size, hits, win, card)
        img = shake(img, t)
        img = transition(img, t, k, local, e - t - 1 / FPS)
        enc.stdin.write(img.tobytes())
        if i % 60 == 0:
            print(f"frame {i}/{n}", flush=True)
    enc.stdin.close()
    enc.wait()
    print("wrote", out)


if __name__ == "__main__":
    main()
