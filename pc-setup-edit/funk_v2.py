"""15 s PC setup edit, HARD funk version: 128 BPM Brazilian funk / phonk + deep voice. All original (synthesized
music, offline Kokoro voice pitched down) - no song or sample is used.

Every cut sits on the 128 BPM grid (one beat = 0.469 s, 32 beats = 15.0 s):
beats 0-8    wide push-in, RTX letters on beats 0.5 / 3 / 5.5, deep voice says each letter; filtered beat
beats 8-17   full funk: monitor, mouse, keys / pad / fans, keyboard
beats 17-20  case + build (snare roll, riser), deep voice "Let's go!"
beats 20-28  the drop: a new shot every beat, harder 808 and cowbell
beats 28-36  slow motion: fans, keys, controller, case at quarter speed (optical-flow in-betweens), half-time beat
beats 36-40  wide shot, SETUP rises letter by letter, "Welcome to my setup", final 808 slide + boom

Usage: python funk_v2.py <uploads folder> [out.mp4]
"""
import sys
from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
import edit_15s as E15
from edit import SR, tone, noise, put, reverb
from funk_15s import fft_filter, clap, hat, note

HERE = Path(__file__).resolve().parent
VOICE = False                     # deep voice lines on/off (music only when False)
rng = np.random.default_rng(31)
BPM = 128
B = 60 / BPM                      # one beat
S16 = B / 4
SLOW = 8                          # beats of the slow-motion section after the drop
TOTAL = (32 + SLOW) * B           # 18.75 s


def at(beat):
    return round(beat * B, 4)


SHOTS = [
    ("wide",     "13edd1b5", 0.00, at(0), at(8), 0.96),
    ("monitor",  "ffdbbb52", 1.20, at(8), at(10.5), 1.0),
    ("mouse",    "d0bf2300", 0.30, at(10.5), at(13), 1.0),
    ("keys",     "5eca0170", 0.80, at(13), at(13.5), 1.0),
    ("pad",      "6d117665", 0.50, at(13.5), at(14), 1.0),
    ("fans",     "713085b9", 2.00, at(14), at(15), 1.0),
    ("keyboard", "bdf10991", 0.00, at(15), at(17), 1.0),
    ("case",     "0236ef8a", 1.00, at(17), at(20), 1.0),
    ("d_fans",   "713085b9", 0.00, at(20), at(21), 2.0),
    ("d_pad",    "6d117665", 1.70, at(21), at(22), 1.0),
    ("d_mouse",  "d0bf2300", 1.80, at(22), at(23), 1.0),
    ("d_screen", "bdf10991", 2.40, at(23), at(24), 1.6),
    ("d_keys",   "5eca0170", 1.70, at(24), at(25), 1.0),
    ("d_case",   "0236ef8a", 1.90, at(25), at(26), 1.5),
    ("d_wide",   "bdf10991", 1.20, at(26), at(27), 1.0),
    ("d_fans2",  "713085b9", 2.30, at(27), at(28), 1.0),
    ("s_fans",   "713085b9", 1.00, at(28), at(30), 1.0),
    ("s_keys",   "5eca0170", 2.20, at(30), at(32), 1.0),
    ("s_pad",    "6d117665", 1.00, at(32), at(34), 1.0),
    ("s_case",   "0236ef8a", 2.60, at(34), at(36), 1.0),
    ("outro",    "13edd1b5", 0.00, at(36), TOTAL, 1.0),
]
RTX_HITS = [at(0.5), at(3), at(5.5)]
SETUP_HITS = [at(36.25), at(36.75), at(37.25), at(37.75), at(38.25)]
TEXTS = {"wide": ("RTX", RTX_HITS, (at(6.9), at(8))),
         "outro": ("SETUP", SETUP_HITS, (TOTAL - 0.35, TOTAL))}
HEAVY = RTX_HITS + [at(20), SETUP_HITS[0], SETUP_HITS[-1]]
LOOK = dict(E15.LOOK, d_fans2=(0.84, -0.2, 0.68), s_fans=(0.9, -0.25, 0.8), s_keys=(0.95, 0.25, 0.55),
            s_pad=(0.88, 0.05, 0.6), s_case=(0.9, -0.15, 0.85))


# ------------------------------------------------------------------ harder instruments
def kick_hard(vol=1.0):
    n = int(0.55 * SR)
    t = np.arange(n) / SR
    f = 46 + 170 * np.exp(-t / 0.025)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.28)
    click = fft_filter(rng.normal(0, 1, n), 2500) * np.exp(-t / 0.004) * 0.8
    return np.tanh((body * 1.3 + click) * 3.5) * 0.9 * vol           # clipped, punchy


def tom(freq, vol=1.0):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f = freq * (1 + 0.6 * np.exp(-t / 0.02))
    return np.tanh(np.sin(2 * np.pi * np.cumsum(f) / SR) * 2) * np.exp(-t / 0.08) * 0.5 * vol


def cowbell_hard(freq, vol=1.0, length=0.16):
    n = int(length * SR)
    t = np.arange(n) / SR
    sq = np.sign(np.sin(2 * np.pi * freq * t)) + np.sign(np.sin(2 * np.pi * freq * 1.48 * t)) * 0.8
    env = np.exp(-t / 0.045) * 0.75 + np.exp(-t / 0.14) * 0.25
    x = fft_filter(sq, freq * 0.7, freq * 5) * env
    return np.tanh(x * 2.5) * 0.4 * vol                               # distorted


def bass_hard(freq, dur, vol=1.0, glide_from=None):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = np.full(n, freq, float) if not glide_from else freq + (glide_from - freq) * np.exp(-t / 0.05)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    x = np.tanh(x * 5) * 0.7 + np.tanh(np.sin(4 * np.pi * np.cumsum(f) / SR) * 3) * 0.15   # heavy drive + growl
    env = np.minimum(1, t / 0.004) * np.exp(-t / (dur * 1.1))
    return x * env * 0.6 * vol


KICK = [1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0]          # funk tresillo
CLAP = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1]
TOMS = [0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
BASS = [(0, 0, 3), (3, 0, 3), (6, -2, 4), (10, 0, 3), (13, 3, 3)]
RIFF = [12, None, 12, 15, None, 12, 10, None, 12, None, 7, 10, None, 15, 12, None]
RIFF2 = [19, None, 17, 15, None, 19, 22, None, 19, None, 17, 15, None, 10, 12, None]


def bar(mus, t0, section, n16=16):
    drop = section == "drop"
    for i in range(n16):
        t = t0 + i * S16
        if KICK[i]:
            put(mus, t, kick_hard(1.0 if section != "intro" else 0.85))
        if drop and i in (8, 15):
            put(mus, t, kick_hard(0.75))
        if CLAP[i]:
            put(mus, t, clap(1.2))
            if drop:
                put(mus, t + 0.012, clap(0.6))
        if TOMS[i] and section != "intro":
            put(mus, t, tom(130 if i < 8 else 98, 0.9 if drop else 0.7))
        put(mus, t, hat(0.13 if i % 2 else 0.2, open_=(i == 14)))
        if section in ("groove", "drop"):
            r = (RIFF2 if drop and int(round(t0 / (16 * S16))) % 2 else RIFF)[i]
            if r is not None:
                put(mus, t, cowbell_hard(note(r, 440.0), 1.0 if drop else 0.8))
    for st, semi, ln in BASS:
        if st >= n16:
            continue
        put(mus, t0 + st * S16, bass_hard(note(semi, 55.0), ln * S16, 1.15 if drop else 1.0,
                                          glide_from=note(semi + 7, 55.0) if st in (0, 6) else None))


# ------------------------------------------------------------------ deep voice
def deep_voice(name, semis=-6):
    """Kokoro line pitched down (slower + deeper), an octave-down layer, drive and a dark room."""
    a, sr = sf.read(HERE / "voice" / f"{name}.wav")
    a = a.astype(float)
    a = np.interp(np.arange(0, len(a), sr / SR), np.arange(len(a)), a)            # to 48 kHz
    r = 2 ** (semis / 12)
    v = np.interp(np.arange(0, len(a), r), np.arange(len(a)), a)                    # pitch + speed down
    sub = np.interp(np.arange(0, len(a), r / 2), np.arange(len(a)), a)[:len(v)]     # octave lower layer
    v = v + np.pad(sub, (0, len(v) - len(sub))) * 0.35
    v = fft_filter(v, 70, 6000)
    v = np.tanh(v / (np.abs(v).max() + 1e-9) * 2.2)
    return reverb(v, 1.4, 0.25) * 0.75


def slow_section(L):
    """Half-time, dreamy funk under the slow motion: deep 808 notes, a soft pad, reverb cowbell, slow claps."""
    x = np.zeros(L)
    t0 = at(28)
    for bar_i in range(2):
        b0 = t0 + bar_i * 4 * B
        for off in (0, 2.5):
            put(x, b0 + off * B, kick_hard(0.9))
        put(x, b0 + 2 * B, clap(1.0))
        for k in range(8):
            put(x, b0 + k * B / 2, hat(0.07))
    chords = [(0, [0, 3, 7]), (2, [-4, 0, 3]), (4, [-2, 2, 5]), (6, [-5, -2, 2])]    # Am F G Em
    pad = np.zeros(L)
    for beat, ch in chords:
        n = int(2 * B * SR)
        tt = np.arange(n) / SR
        env = np.minimum(1, tt / 0.25) * np.minimum(1, (n / SR - tt) / 0.3)
        put(x, t0 + beat * B, bass_hard(note(ch[0], 55.0), 2 * B, 1.0))
        for semi in ch:
            for det in (0.997, 1.003):
                f = note(semi, 220.0) * det
                put(pad, t0 + beat * B, (2 * ((tt * f) % 1) - 1) * env * 0.05)
    x += reverb(fft_filter(pad, 0, 1800), 1.5, 0.4)
    bell = np.zeros(L)
    for k, r in enumerate([12, 15, 19, 15, 12, 10, 7, 10]):
        put(bell, t0 + k * B, cowbell_hard(note(r, 440.0), 0.7, 0.3))
    x += reverb(fft_filter(bell, 0, 2500), 2.0, 0.5)
    return x


def soundtrack():
    L = int((TOTAL + 0.8) * SR)
    t = np.arange(L) / SR
    intro, groove, drop, fx, vox = (np.zeros(L) for _ in range(5))
    bar_len = 16 * S16
    bar(intro, 0, "intro")
    bar(intro, bar_len, "intro")                                       # beats 0-8, filtered
    bar(groove, at(8), "groove")
    bar(groove, at(12), "groove")                                      # beats 8-16
    bar(groove, at(16), "groove", n16=4)                               # beat 16-17, then the build
    bar(drop, at(20), "drop")
    bar(drop, at(24), "drop")                                          # beats 20-28
    intro = fft_filter(intro, 0, 380)
    mus = intro * np.clip(t / 0.3, 0, 1) * (t < at(8)) * 0.85 + groove * ((t >= at(8)) & (t < at(17))) \
        + drop * ((t >= at(20)) & (t < at(28)))
    # build beats 17-20: filtered groove, snare roll doubling up, riser
    tail = np.zeros(L)
    bar(tail, at(16), "groove")
    mus += fft_filter(tail, 0, 700) * ((t >= at(17)) & (t < at(19))) * 0.7
    for i in range(12):
        put(fx, at(17) + i * B / 4, clap(0.3 + 0.4 * i / 12))
    for i in range(16):
        put(fx, at(19) + i * B / 16, clap(0.6 + 0.4 * i / 16))
    n = int(3 * B * SR)
    put(fx, at(17), fft_filter(rng.normal(0, 1, n), 1500) * np.linspace(0, 0.4, n) ** 2)
    # impacts
    for h in RTX_HITS:
        sw = noise(0.4, 10, 0.25, hp=8)[::-1] * np.linspace(0, 1, int(0.4 * SR)) ** 2
        put(fx, h - 0.4, sw)
        put(fx, h, tone(55, 1.3, 0.35, 1.1, sweep=1.4))
        put(fx, h, cowbell_hard(note(12, 440.0), 1.0, 0.3))
    put(fx, at(7.6), noise(0.45, 0.15, 0.45, hp=12))                   # whoosh into the beat
    put(fx, at(20), tone(42, 1.4, 0.5, 1.2, sweep=0.8))                # drop impact
    put(fx, at(20), noise(0.7, 0.25, 0.55, hp=10))
    put(fx, at(27.6), noise(0.45, 0.15, 0.45, hp=12))
    mus += slow_section(L) * ((t >= at(28)) & (t < at(36)))
    put(fx, at(28), tone(40, 2.2, 0.9, 1.0, sweep=0.5))               # slow-mo boom
    n = int(2 * B * SR)
    put(fx, at(34), (fft_filter(rng.normal(0, 1, n), 3000) * np.linspace(0, 0.35, n) ** 3))  # swell into SETUP
    put(fx, at(35.6), noise(0.45, 0.15, 0.45, hp=12))
    for i, h in enumerate(SETUP_HITS):
        put(fx, h, cowbell_hard(note([12, 15, 19, 22, 24][i], 440.0), 1.0, 0.25))
        put(fx, h, kick_hard(0.7 + 0.06 * i))
    put(fx, at(38.75), bass_hard(55.0, 2.2, 1.3, glide_from=110.0))   # final 808 slide + boom
    put(fx, at(38.75), tone(42, 2.6, 0.8, 1.0, sweep=0.4))
    put(fx, at(38.75), clap(1.2))
    # deep voice
    if VOICE:
        for name, h in zip("rtx", RTX_HITS):
            put(vox, h + 0.05, deep_voice(name, -7))
        put(vox, at(18.5), deep_voice("letsgo", -6))
        put(vox, at(36) - 0.05, deep_voice("welcome", -5))
    # duck the music under the voice
    env = np.convolve(np.abs(vox), np.ones(2400) / 2400, "same")
    duck = 1 - 0.45 * np.clip(env / (env.max() + 1e-9) * 3, 0, 1)
    mix = (mus * 0.9 + reverb(fx, 1.6, 0.25)) * duck + vox * 1.1
    mix = np.tanh(mix * 1.6)                                           # loud, saturated master
    mix *= np.clip((TOTAL + 0.6 - t) / 0.8, 0, 1)
    mix *= 0.36 / np.abs(mix).max()
    return mix


# ------------------------------------------------------------------ smooth slow motion + speed ramps
# speed profile per shot: a number (constant) or ("velocity", fast, slow, knee): fast until `knee` of the shot,
# eased down to slow-mo; ("ramp", v0, v1): eased from v0 to v1 over the shot.
SPEED = {"wide": 0.96, "monitor": ("velocity", 2.6, 0.4, 0.3), "mouse": 0.45, "keys": 1.0, "pad": 1.0,
         "fans": 0.4, "keyboard": ("velocity", 2.4, 0.5, 0.35), "case": ("ramp", 1.0, 0.22), "outro": 0.5}
SPEED.update(s_fans=0.25, s_keys=0.25, s_pad=0.25, s_case=0.25)
for _n in ("d_fans", "d_pad", "d_mouse", "d_screen", "d_keys", "d_case", "d_wide", "d_fans2"):
    SPEED[_n] = ("velocity", 3.0, 0.35, 0.35)


def speed_at(spec, u):
    if not isinstance(spec, tuple):
        return float(spec)
    ease = lambda x: 0.5 - 0.5 * np.cos(np.pi * np.clip(x, 0, 1))
    if spec[0] == "velocity":
        _, fast, slow, knee = spec
        return fast + (slow - fast) * ease((u - knee) / 0.3)
    _, v0, v1 = spec
    return v0 + (v1 - v0) * ease(u)


def time_map(spec, dur):
    """Source seconds for each output frame of the shot, and the speed at that frame."""
    n = int(round(dur * E15.FPS))
    fine = 20
    u = (np.arange(n * fine) + 0.5) / (n * fine)
    sp = np.array([speed_at(spec, x) for x in u])
    src = np.concatenate([[0], np.cumsum(sp) * dur / (n * fine)])
    return src[::fine][:n], sp[::fine][:n]


class Smooth:
    """Frames at any fractional source time: optical-flow in-betweens (slow-mo) or real-frame blur (fast)."""
    def __init__(self, frames):
        self.f = frames
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.cache = {}
        h, w = frames.shape[1:3]
        self.grid = np.dstack(np.meshgrid(np.arange(w), np.arange(h))).astype(np.float32)

    def flows(self, i):
        if i not in self.cache:
            g = [cv2.cvtColor(cv2.resize(self.f[j], (960, 540)), cv2.COLOR_BGR2GRAY) for j in (i, i + 1)]
            f01 = cv2.resize(self.dis.calc(g[0], g[1], None), (self.grid.shape[1], self.grid.shape[0])) * 2
            f10 = cv2.resize(self.dis.calc(g[1], g[0], None), (self.grid.shape[1], self.grid.shape[0])) * 2
            self.cache = {i: (f01, f10)}
        return self.cache[i]

    def at(self, s, speed):
        x = s * E15.FPS
        i = int(np.floor(x))
        a = x - i
        last = len(self.f) - 1
        if i >= last:
            return self.f[last]
        if speed > 1.5:                                   # fast: blend the real frames passed this frame (motion blur)
            k = max(2, int(round(speed)))
            idx = [min(last, max(0, int(round(x - d)))) for d in np.linspace(0, speed * 0.8, k)]
            return np.mean([self.f[j].astype(np.float32) for j in idx], 0).astype(np.uint8)
        if a < 0.04:
            return self.f[i]
        if a > 0.96:
            return self.f[i + 1]
        f01, f10 = self.flows(i)
        w0 = cv2.remap(self.f[i], (self.grid - np.float32(a) * f01).astype(np.float32), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        w1 = cv2.remap(self.f[i + 1], (self.grid - np.float32(1 - a) * f10).astype(np.float32), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return cv2.addWeighted(w0, 1 - a, w1, a, 0)


def smooth_zoom_cut(img, local, remain, f):
    """Motion-blurred zoom between drop shots: out of the old shot, into the new one."""
    if remain < 2 * f:
        n = 2 - int(remain / f)
        img = E15.zoom(img, 1 + 0.08 * n, blur=0.05 * n)
    if local < 2 * f:
        n = 2 - int(local / f)
        img = E15.zoom(img, 1 + 0.08 * n, blur=0.05 * n)
    return img


def slow_fx(img, local, remain, name):
    """Dreamy slow-motion look: soft glow, gentle push-in, blur-dissolve in and out of each shot."""
    img = E15.zoom(img, 1.0 + 0.06 * local / (2 * B))
    img = cv2.addWeighted(img, 0.85, cv2.GaussianBlur(img, (0, 0), 18), 0.3, 0)
    if local < 0.25:
        a = local / 0.25
        img = E15.zoom(img, 1.12 - 0.12 * a, blur=0.06 * (1 - a))
        if name == "s_fans":
            img = cv2.addWeighted(img, a, np.full_like(img, 255), 1 - a, 0)
        else:
            img = (img.astype(np.float32) * (0.3 + 0.7 * a)).astype(np.uint8)
    if remain < 0.2:
        img = (img.astype(np.float32) * (0.3 + 0.7 * remain / 0.2)).astype(np.uint8)
    return img


def render(uploads, out):
    import json, subprocess
    E15.SHOTS, E15.TEXTS, E15.HEAVY, E15.LOOK = SHOTS, TEXTS, HEAVY, LOOK
    E15.TOTAL, E15.BEAT, E15.DROP_START = TOTAL, B, at(20)
    FPS, W, H = E15.FPS, E15.W, E15.H
    mats = json.loads((HERE / "track.json").read_text())
    card = E15.card_mask()
    words = {k: E15.word_layers(v[0]) for k, v in TEXTS.items()}
    plans = []
    for name, pre, t_in, s, e, _ in SHOTS:
        src, sp = time_map(SPEED[name], e - s)
        path = E15.find(uploads, pre)
        clip_len = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                                  str(path)], text=True))
        need = src[-1] + 0.15
        t_in = max(0.0, min(t_in, clip_len - need - 0.05))          # keep slow-mo / ramps inside the clip
        frames = E15.load_shot(path, t_in, need)
        plans.append((name, t_in, s, e, src, sp, Smooth(frames)))
        print(f"{name}: {e - s:.2f}s from {src[-1]:.2f}s of source (in {t_in:.2f})", flush=True)
    wav = HERE / "soundtrack_hard.wav"
    E15.write_wav(wav, soundtrack())
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-af", "alimiter=limit=0.85:level=false", "-c:a", "aac", "-b:a", "256k",
                            "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    n = int(round(TOTAL * FPS))
    f = 1 / FPS
    for i in range(n):
        t = i / FPS
        k = next(j for j, p in enumerate(plans) if p[2] <= t + 1e-6 < p[3])
        name, t_in, s, e, src, sp, sm = plans[k]
        j = min(int(round((t - s) * FPS)), len(src) - 1)
        img = E15.grade(sm.at(src[j], sp[j]), LOOK[name], t)
        if name in TEXTS:
            word, hits, win = TEXTS[name]
            letters, size = words[name]
            x = (t_in + src[j]) * FPS                                  # camera track at the exact (fractional) source time
            i0 = min(int(x), len(mats) - 2)
            a = min(1.0, x - i0)
            M = (1 - a) * np.array(mats[i0]) + a * np.array(mats[i0 + 1])
            img = E15.text_overlay(img, 0, t, [M.tolist()], letters, size, hits, win, card)
        img = E15.shake(img, t)
        if name.startswith("d_"):
            img = smooth_zoom_cut(img, t - s, e - t - f, f)
            ph = ((t - at(20)) % (B / 2)) / (B / 2)                    # soft glow pulse on the beat (no harsh split)
            pulse = np.exp(-ph * 6)
            img = E15.zoom(img, 1 + 0.035 * pulse)
            img = cv2.addWeighted(img, 1.0, cv2.GaussianBlur(img, (0, 0), 25), 0.35 * pulse, 0)
            if name == "d_fans" and t - s < 2 * f:
                img = cv2.addWeighted(img, 0.35, np.full_like(img, 255), 0.65, 0)
        elif name.startswith("s_"):
            img = slow_fx(img, t - s, e - t - f, name)
        else:
            img = E15.transition(img, t, k, t - s, e - t - f)
        enc.stdin.write(img.tobytes())
        if i % 60 == 0:
            print(f"frame {i}/{n}", flush=True)
    enc.stdin.close()
    enc.wait()
    print("wrote", out)


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "PC_Setup_Edit_RTX_Funk_Hard.mp4")
