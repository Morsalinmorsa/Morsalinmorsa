"""PC setup cinematic edit in the style of Morsalin's reference (16:9, ~9.7 s).

- Opening: wide push-in on the PC; "R", "T", "X" rise from behind the GeForce RTX card on three heavy hits,
  tracked to the camera move (track.py) and hidden behind the card (text-behind-object).
- Then detail shots cut on a 100 BPM grid: monitor, mouse, rapid keyboard / controller / fans, keyboard,
  case, wide ending with a fade.
- Dark moody grade (crushed blacks, cool, low saturation, bloom on the LEDs, vignette, grain), mixed
  transitions (whip pan, zoom punch, flash cuts, glitch, zoom-through, fade) and an original synthesized
  soundtrack: no song is used.

Usage: python edit.py <uploads folder> [out.mp4]
"""
import json, subprocess, sys, wave
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
W, H, FPS = 1920, 1080, 30
SR = 48000
FONT = HERE / "fonts" / "Anton-Regular.ttf"
rng = np.random.default_rng(7)

# name, file (prefix in uploads), source in-point (s), output start, output end, crop for portrait
SHOTS = [
    ("wide",       "13edd1b5", 0.00, 0.0, 3.6),
    ("monitor",    "ffdbbb52", 1.20, 3.6, 4.8),
    ("mouse",      "d0bf2300", 0.30, 4.8, 6.0),
    ("keys",       "5eca0170", 0.80, 6.0, 6.3),
    ("pad",        "6d117665", 0.50, 6.3, 6.6),
    ("fans",       "713085b9", 2.00, 6.6, 7.2),
    ("keyboard",   "bdf10991", 0.00, 7.2, 7.8),
    ("case",       "0236ef8a", 1.00, 7.8, 8.4),
    ("end",        "13edd1b5", 0.25, 8.4, 9.7),         # back to the wide shot, like the reference
]
TOTAL = 9.7
HITS = [0.10, 1.30, 2.50]                 # one letter per hit
LETTERS = "RTX"
GPU_POLY = np.float32([[690, 478], [1275, 486], [1290, 700], [680, 690]])    # the graphics card in frame 0
# per-shot look: (exposure, warmth -1 cool .. +1 warm, saturation)
LOOK = {"wide": (0.80, -0.35, 0.55), "monitor": (0.78, -0.2, 0.50), "mouse": (0.74, -0.45, 0.45),
        "keys": (0.76, -0.3, 0.5), "pad": (0.72, -0.5, 0.4), "fans": (0.80, -0.15, 0.62),
        "keyboard": (0.74, -0.35, 0.45), "case": (0.78, -0.25, 0.55), "end": (0.76, -0.3, 0.5)}


def find(uploads, prefix):
    return next(Path(uploads).glob(prefix + "*.mp4"))


def load_shot(path, t_in, dur):
    """Decode a shot at 1920x1080 (portrait clips are cropped to the middle 16:9 band)."""
    w, h = map(int, subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                             "stream=width,height", "-of", "csv=p=0", str(path)], text=True).strip().split(","))
    vf = f"scale={W}:{H}" if w > h else f"crop={w}:{int(w * 9 / 16)}:0:{int((h - w * 9 / 16) * 0.67)},scale={W}:{H}:flags=lanczos,unsharp=5:5:0.8"
    n = int(round(dur * FPS))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t_in:.3f}", "-i", str(path), "-frames:v", str(n + 6), "-vf",
                          vf + f",fps={FPS}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    if len(fr) < n:
        fr = np.concatenate([fr, np.repeat(fr[-1:], n - len(fr), 0)])
    return fr


# ------------------------------------------------------------------ look
def vignette():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2)
    return np.clip(1.08 - 0.55 * d ** 1.8, 0.25, 1.0)[..., None]


VIG = vignette()


def grade(img, look, t):
    exp, warm, sat = look
    f = img.astype(np.float32) / 255.0
    # bloom from the LEDs before darkening
    bright = np.clip((f - 0.72) / 0.28, 0, 1) ** 2
    bloom = cv2.GaussianBlur(bright, (0, 0), 18) * 0.55 + cv2.GaussianBlur(bright, (0, 0), 5) * 0.25
    lum = f @ np.float32([0.114, 0.587, 0.299])
    f = lum[..., None] + (f - lum[..., None]) * sat                      # low saturation
    f = np.clip(f * exp, 0, 1)
    f = np.clip((f - 0.045) / 0.955, 0, 1)                               # crushed blacks
    f = f * f * (3 - 2 * f) * 0.55 + f * 0.45                            # S-curve
    shadow = (1 - lum)[..., None] ** 2
    tint = np.float32([0.05, 0.012, -0.03]) * (-warm)                   # BGR: cool shadows
    f = f + shadow * tint
    f = (f + bloom * np.float32([1.0, 0.95, 0.9])) * VIG
    g = rng.normal(0, 0.022, (H // 2, W // 2)).astype(np.float32)        # film grain
    f = f + cv2.resize(g, (W, H))[..., None] * (0.6 + 0.4 * (1 - lum[..., None]))
    return np.clip(f * 255, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ text behind the card
def letter_layers():
    """Each letter rendered once, with a soft shadow, in frame-0 coordinates (RGBA float)."""
    font = ImageFont.truetype(str(FONT), 215)
    widths = [font.getbbox(c)[2] - font.getbbox(c)[0] for c in LETTERS]
    gap = 26
    x = 985 - (sum(widths) + gap * (len(LETTERS) - 1)) / 2
    base = 470 + 38                                                      # the letters' feet stay hidden behind the card
    out = []
    for c, w in zip(LETTERS, widths):
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        bb = font.getbbox(c)
        d.text((x - bb[0], base - bb[3]), c, font=font, fill=255)
        a = np.asarray(im, np.float32) / 255.0
        out.append(a)
        x += w + gap
    return out


def card_mask():
    m = np.zeros((H, W), np.float32)
    cv2.fillConvexPoly(m, GPU_POLY.astype(np.int32), 1.0)
    return cv2.GaussianBlur(m, (0, 0), 1.2)


def ease_out_back(u):
    c = 1.9
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def text_overlay(frame, i, t, mats, letters, card):
    """Composite the rising letters for output time t onto graded frame (uint8 BGR)."""
    acc = np.zeros((H, W), np.float32)
    flash = 0.0
    for k, a in enumerate(letters):
        h0 = HITS[k]
        if t < h0:
            continue
        u = min(1.0, (t - h0) / 0.32)
        rise = (1 - ease_out_back(u)) * 240                             # pixels below its resting place
        shifted = np.roll(a, int(round(rise)), axis=0) if rise > 0 else np.roll(a, int(round(rise)), axis=0)
        acc = np.maximum(acc, shifted)
        flash = max(flash, max(0.0, 1 - (t - h0) / 0.18))
    if acc.max() == 0:
        return frame
    acc = acc * (1 - card)                                              # hidden behind the graphics card
    M = np.array(mats[min(i, len(mats) - 1)], np.float32)
    acc = cv2.warpAffine(acc, M, (W, H), flags=cv2.INTER_LINEAR)
    if t > 3.22:                                                        # glitch out before the cut
        on = rng.random() > (t - 3.22) / 0.38
        acc = acc * (0.85 if on else 0.15)
    shadow = cv2.GaussianBlur(np.roll(np.roll(acc, 10, 0), 8, 1), (0, 0), 9) * 0.6
    glow = cv2.GaussianBlur(acc, (0, 0), 22) * (0.35 + 0.6 * flash)
    f = frame.astype(np.float32) / 255.0
    f = f * (1 - shadow[..., None])
    f = f + glow[..., None] * np.float32([1.0, 0.97, 0.92]) * 0.6
    white = np.float32([0.97, 0.97, 0.96])
    f = f * (1 - acc[..., None]) + white * acc[..., None]
    if t > 3.22 and rng.random() < 0.5:                                 # RGB split on the glitch
        sh = rng.integers(6, 18)
        f[..., 2] = np.roll(f[..., 2], sh, 1)
        f[..., 0] = np.roll(f[..., 0], -sh, 1)
    return np.clip(f * 255, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ transitions
def directional_blur(img, k):
    if k < 2:
        return img
    ker = np.ones((1, k), np.float32) / k
    return cv2.filter2D(img, -1, ker)


def zoom(img, s, blur=0):
    M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, s)
    out = cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    if blur:
        out = cv2.addWeighted(out, 0.5, cv2.warpAffine(img, cv2.getRotationMatrix2D((W / 2, H / 2), 0, s * (1 + blur)), (W, H),
                                                       borderMode=cv2.BORDER_REFLECT), 0.5, 0)
    return out


def light_leak(img, amount, warm=True):
    y, x = np.mgrid[0:H:4, 0:W:4].astype(np.float32)
    blob = np.exp(-(((x - W * 0.85) / (W * 0.35)) ** 2 + ((y - H * 0.2) / (H * 0.5)) ** 2))
    blob = cv2.resize(blob, (W, H))[..., None]
    col = np.float32([60, 140, 255] if warm else [255, 180, 90])
    return np.clip(img.astype(np.float32) + blob * col * amount, 0, 255).astype(np.uint8)


def glitch(img):
    out = img.copy()
    for _ in range(7):
        y0 = rng.integers(0, H - 60)
        hgt = rng.integers(12, 90)
        out[y0:y0 + hgt] = np.roll(out[y0:y0 + hgt], rng.integers(-90, 90), 1)
    out[..., 2] = np.roll(out[..., 2], 12, 1)
    return out


def transition(frame, t, shot_idx, local_t, remain):
    """Hand-made transitions keyed to the cut points."""
    name = SHOTS[shot_idx][0]
    f = 1 / FPS
    if name == "wide" and remain < 4 * f:                               # whip pan out
        k = int((4 * f - remain) / f) + 1
        frame = np.roll(directional_blur(frame, 18 * k), -90 * k, 1)
    if name == "monitor" and local_t < 4 * f:                           # whip pan in
        k = 4 - int(local_t / f)
        frame = np.roll(directional_blur(frame, 18 * k), 90 * k, 1)
        frame = light_leak(frame, 0.12 * k / 4, warm=False)
    if name == "mouse" and local_t < 6 * f:                             # zoom punch on the beat
        frame = zoom(frame, 1.14 - 0.14 * local_t / (6 * f))
    if name in ("keys", "pad", "fans") and local_t < f:                 # flash cut
        frame = cv2.convertScaleAbs(frame, alpha=1.35, beta=40)
    if name in ("keys", "pad"):
        frame = zoom(frame, 1.03 + 0.25 * local_t)                     # quick push
    if name == "keyboard" and local_t < 3 * f:                          # glitch cut
        frame = glitch(frame)
    if name == "keyboard" and remain < 4 * f:                           # zoom-through out
        k = 4 - int(remain / f)
        frame = zoom(frame, 1 + 0.12 * k, blur=0.04 * k)
    if name == "case" and local_t < 4 * f:                              # zoom-through in
        k = 4 - int(local_t / f)
        frame = zoom(frame, 1 + 0.10 * k, blur=0.04 * k)
    if name == "end":
        if local_t < 3 * f:
            frame = light_leak(frame, 0.35 * (1 - local_t / (3 * f)))
        fade = np.clip((TOTAL - t) / 0.7, 0, 1)
        frame = (frame.astype(np.float32) * fade).astype(np.uint8)
    return frame


# ------------------------------------------------------------------ soundtrack (original, synthesized)
def tone(freq, dur, decay, vol=1.0, sweep=0.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq * np.exp(-sweep * t)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t / decay) * vol


def noise(dur, decay, vol=1.0, hp=0):
    n = int(dur * SR)
    x = rng.normal(0, 1, n)
    if hp:
        x = x - np.convolve(x, np.ones(hp) / hp, "same")
    return x * np.exp(-np.arange(n) / SR / decay) * vol


def put(buf, t, x, g=1.0):
    i = int(t * SR)
    if i < 0:                                  # a swell that starts before 0 s: keep only its end
        x, i = x[-i:], 0
    k = min(len(x), len(buf) - i)
    if k > 0:
        buf[i:i + k] += x[:k] * g


def reverb(x, secs=1.6, mix=0.25):
    ir = rng.normal(0, 1, int(secs * SR)) * np.exp(-np.arange(int(secs * SR)) / SR / (secs / 5))
    ir /= np.sqrt((ir ** 2).sum())
    from numpy.fft import rfft, irfft
    n = len(x) + len(ir)
    wet = irfft(rfft(x, n) * rfft(ir, n), n)[:len(x)]
    return x * (1 - mix) + wet * mix * 3


def soundtrack():
    L = int((TOTAL + 0.4) * SR)
    mus, fx = np.zeros(L), np.zeros(L)
    t = np.arange(L) / SR
    beat = 0.6                                                           # 100 BPM
    # dark pad: A minor, filter opens into the drop
    pad = sum(np.sin(2 * np.pi * f * t + rng.random() * 6) * a for f, a in [(55, .5), (110, .35), (130.8, .2), (164.8, .18), (220, .08)])
    pad *= np.clip(t / 0.8, 0, 1) * np.where(t < 3.6, 0.35 + 0.25 * t / 3.6, 0.5) * np.clip((TOTAL - t) / 1.0, 0, 1)
    mus += pad * 0.35
    # letter hits: reverse swell, sub boom, metallic clang
    for h in HITS:
        sw = noise(0.45, 10, 0.25, hp=8)[::-1] * np.linspace(0, 1, int(0.45 * SR)) ** 2
        put(fx, h - 0.45, sw)
        put(fx, h, tone(62, 1.4, 0.35, 1.0, sweep=1.2))
        put(fx, h, sum(tone(f, 1.0, 0.25, a) for f, a in [(420, .25), (1130, .18), (1870, .12), (2650, .08)]))
        put(fx, h, noise(0.12, 0.03, 0.5, hp=4))
    # riser into the cut + whoosh
    n = int(1.0 * SR)
    rise = rng.normal(0, 1, n) * np.linspace(0, 1, n) ** 2
    rise = rise - np.convolve(rise, np.ones(30) / 30, "same")
    put(fx, 2.6, rise * 0.22)
    put(fx, 3.5, noise(0.5, 0.15, 0.4, hp=12))
    # beat from 3.6
    for k in range(int((8.4 - 3.6) / beat) + 1):
        b = 3.6 + k * beat
        put(mus, b, tone(58, 0.4, 0.12, 0.9, sweep=6))                  # kick
        put(mus, b + beat / 2, noise(0.08, 0.02, 0.12, hp=3))          # hats
        put(mus, b, noise(0.05, 0.012, 0.1, hp=3))
        if k % 2 == 1:
            put(mus, b, noise(0.25, 0.07, 0.35, hp=6))                                 # clap
            put(mus, b, tone(190, 0.2, 0.05, 0.3))
        put(mus, b, tone(55 if k % 4 < 2 else 49, beat * 0.9, 0.3, 0.35))            # bass
    for c in (4.8, 6.0, 6.3, 6.6, 7.2, 7.8):                              # cut accents
        put(fx, c, tone(90, 0.5, 0.15, 0.6, sweep=2))
        put(fx, c, noise(0.15, 0.04, 0.3, hp=5))
    put(fx, 7.2, noise(0.2, 0.05, 0.25, hp=2))                          # glitch crackle
    put(fx, 8.4, tone(48, 2.5, 0.8, 1.0, sweep=0.5))                    # final boom
    put(fx, 8.4, sum(tone(f, 2.0, 0.6, a) for f, a in [(330, .2), (880, .12), (1320, .08)]))
    mix = reverb(mus, 1.2, 0.18) + reverb(fx, 2.2, 0.35)
    mix = np.tanh(mix * 1.2)
    mix *= 0.53 / np.abs(mix).max()                                    # about -14 LUFS, peaks under -1 dB
    return mix


def write_wav(path, x):
    st = np.stack([x, np.roll(x, 240) * 0.96], 1)
    pcm = (np.clip(st, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ main
def main():
    uploads = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "PC_Setup_Edit_RTX.mp4"
    mats = json.loads((HERE / "track.json").read_text())
    letters, card = letter_layers(), card_mask()
    shots = []
    for name, pre, t_in, s, e in SHOTS:
        shots.append(load_shot(find(uploads, pre), t_in, e - s))
        print(f"loaded {name}: {len(shots[-1])} frames", flush=True)
    wav = HERE / "soundtrack.wav"
    write_wav(wav, soundtrack())
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-af", "alimiter=limit=0.8:level=false", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE)
    n = int(round(TOTAL * FPS))
    for i in range(n):
        t = i / FPS
        k = next(j for j, sh in enumerate(SHOTS) if sh[3] <= t + 1e-6 < sh[4])
        name, _, _, s, e = SHOTS[k]
        local = t - s
        fr = shots[k][min(int(round(local * FPS)), len(shots[k]) - 1)]
        img = grade(fr, LOOK[name], t)
        if name == "wide":
            img = text_overlay(img, int(round(local * FPS)), t, mats, letters, card)
        img = transition(img, t, k, local, e - t - 1 / FPS)
        enc.stdin.write(img.tobytes())
        if i % 30 == 0:
            print(f"frame {i}/{n}", flush=True)
    enc.stdin.close()
    enc.wait()
    print("wrote", out)


if __name__ == "__main__":
    main()
