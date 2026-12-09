# Original cheerful music + small sound effects, synthesized from scratch (no samples, copyright-safe)
import json, sys, numpy as np, soundfile as sf
F = sys.argv[1]; SR = 44100
TL = json.load(open(F + "/timeline.json")); TOT = TL["total"]
N = int(TOT * SR) + SR
rng = np.random.default_rng(5)
BPM = 100; BEAT = 60 / BPM; BAR = 4 * BEAT
def hz(m): return 440 * 2 ** ((m - 69) / 12)
def sh(k): return [s for s in TL["shots"] if s["shot"] == k][0]
def ln(k, j): return [l for l in TL["lines"] if l["shot"] == k][j]

# chords as midi roots + quality
C, G, Am, F_, Em, Dm = (48, "M"), (43, "M"), (45, "m"), (41, "M"), (40, "m"), (50, "m")
def tones(ch): r, q = ch; return [r, r + (4 if q == "M" else 3), r + 7]
def section(t):
    if t < sh(2)["s"]: return "intro" if t < 4.8 else "a"
    if t < sh(5)["s"]: return "a"
    if t < sh(7)["s"]: return "soft"
    if t < sh(8)["s"]: return "a"
    if t < sh(9)["s"]: return "magic"
    if t < sh(10)["s"]: return "party"
    return "end"
PROG = {"intro": [F_, G, C, C], "a": [C, G, Am, F_], "soft": [Am, F_, C, G], "magic": [F_, G, Em, Am], "party": [C, G, Am, F_], "end": [F_, G, C, C]}

out = {k: np.zeros(N) for k in ("pluck", "glock", "bass", "shaker", "pad", "fx")}
def add(bus, t, sig):
    i = int(t * SR)
    if i >= N or i < 0: return
    n = min(len(sig), N - i); out[bus][i:i + n] += sig[:n]
def pluck(f, dur=1.2, bright=0.5):
    p = max(2, int(SR / f)); buf = rng.uniform(-1, 1, p) * 0.5; n = int(dur * SR); y = np.zeros(n)
    for i in range(n):
        y[i] = buf[i % p]; buf[i % p] = (buf[i % p] + buf[(i + 1) % p]) * 0.5 * (0.994 + 0.005 * bright)
    return y * np.exp(-np.linspace(0, 3, n))
PL = {}
def pl(m, dur=1.0):
    k = (m, dur)
    if k not in PL: PL[k] = pluck(hz(m), dur)
    return PL[k]
def bell(f, dur=1.6, amp=0.3):
    t = np.arange(int(dur * SR)) / SR
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 3) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7) + 0.18 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 12)
    return amp * y * np.minimum(1, t * 400)
def bassn(f, dur):
    t = np.arange(int(dur * SR)) / SR
    return 0.5 * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 1.6) * np.minimum(1, t * 200)
def pad(ms, dur):
    t = np.arange(int(dur * SR)) / SR; y = 0
    for m in ms:
        for d in (-0.08, 0.08): y = y + np.sin(2 * np.pi * hz(m + 12) * (1 + d / 100) * t + rng.uniform(0, 6))
    env = np.minimum(1, t / 0.6) * np.minimum(1, (dur - t) / 0.6)
    return 0.06 * y * env
def shaker(dur=0.08, amp=0.06):
    n = int(dur * SR); x = rng.uniform(-1, 1, n); x = np.diff(np.concatenate([[0], x]))
    return amp * x * np.exp(-np.linspace(0, 6, n))

# melody: an original 4-bar tune (scale degrees in C major, None = rest), reused with variation
SCALE = [60, 62, 64, 65, 67, 69, 71, 72, 74, 76, 77, 79]
TUNE = [[4, None, 2, 4, 5, None, 4, None], [3, None, 1, 3, 4, 3, 2, None], [2, 4, 7, None, 5, 4, 2, None], [3, 2, 1, None, 0, None, None, None]]
TUNE_SOFT = [[2, None, None, 4, 2, None, 1, None], [0, None, None, 2, 3, None, None, None], [2, None, 4, None, 7, None, 5, None], [4, None, None, None, 3, None, None, None]]
t = 0.0; bar = 0
while t < TOT - 1.5:
    s = section(t); ch = PROG[s][bar % 4]; tn = tones(ch)
    # pluck arpeggio (8ths)
    if True:
        soft = s in ("soft", "intro")
        pat = [0, 1, 2, 1, 2, 1, 0, 2] if not soft else [0, 2, 1, 2]
        step = BEAT / 2 if not soft else BEAT
        for i, d in enumerate(pat):
            add("pluck", t + i * step + rng.uniform(0, 0.008), pl(tn[d] + 12, 0.9) * (0.9 if i % 2 == 0 else 0.6))
    # bass
    if s not in ("intro",):
        add("bass", t, bassn(hz(ch[0] - 12 + 12), BEAT * 1.8))
        if s in ("a", "party", "magic"): add("bass", t + 2 * BEAT, bassn(hz(ch[0] - 12 + 19), BEAT * 1.8))
    # pad
    if s in ("intro", "soft", "magic", "end"): add("pad", t, pad(tn, BAR + 0.5))
    # shaker
    if s in ("a", "party"):
        for i in range(8): add("shaker", t + i * BEAT / 2, shaker(amp=0.05 if i % 2 else 0.03))
    if s == "party":
        for b in (1, 3): add("shaker", t + b * BEAT, shaker(0.12, 0.16))   # clap-ish
    # melody
    tune = TUNE_SOFT if s in ("soft", "end", "intro") else TUNE
    row = tune[bar % 4]
    for i, d in enumerate(row):
        if d is None: continue
        m = SCALE[d] + (12 if s in ("magic", "party") and bar % 2 else 0)
        add("glock", t + i * BEAT / 2, bell(hz(m), 1.4, 0.22))
    t += BAR; bar += 1
# final chord
add("pad", t, pad(tones(C), 2.5)); add("glock", t, bell(hz(72), 2.5, 0.25)); add("glock", t + 0.05, bell(hz(76), 2.5, 0.18)); add("bass", t, bassn(hz(36), 2.5))

# ---- sound effects ----
s3 = sh(3)["s"]; land = ln(3, 0)["s"] + 0.05
tt = np.arange(int(0.35 * SR)) / SR; plop = 0.5 * np.sin(2 * np.pi * (500 * np.exp(-tt * 9) + 180) * tt) * np.exp(-tt * 14)
add("fx", land, plop)
for i, m in enumerate([84, 88, 91, 96]): add("fx", land + 0.03 + i * 0.05, bell(hz(m), 0.8, 0.07))
split = ln(7, 0)["s"] + 2.2
for i, m in enumerate([79, 84, 88, 91, 96, 100]): add("fx", split - 0.05 + i * 0.04, bell(hz(m), 1.0, 0.08))
g0 = ln(8, 0)["s"] + 2.5; g1 = ln(8, 0)["e"] + 1.8
for i in range(28):  # rising harp glissando while the tree grows
    m = SCALE[i % 12] + 12 * (i // 12); add("fx", g0 + (g1 - g0) * i / 28, pluck(hz(m + 12), 1.2) * 0.35)
for i, m in enumerate([72, 76, 79, 84]): add("fx", g1 + i * 0.12, bell(hz(m), 1.5, 0.12))
heart = ln(6, 0)["s"] + 4.0
for i, m in enumerate([76, 79, 84]): add("fx", heart + i * 0.09, bell(hz(m), 1.2, 0.07))

mus = 0.85 * out["pluck"] + 0.9 * out["glock"] + 0.8 * out["bass"] + 0.45 * out["shaker"] + out["pad"]
# simple reverb (feedback delays)
rev = np.zeros_like(mus)
for d, g in ((0.031, 0.35), (0.047, 0.3), (0.071, 0.25), (0.113, 0.2)):
    k = int(d * SR); y = mus.copy()
    for _ in range(5): y[k:] += g * y[:-k]
    rev += y * 0.08
mus = mus + rev
mus = mus[:int(TOT * SR)]; fx = out["fx"][:int(TOT * SR)]
mus /= np.max(np.abs(mus)) + 1e-9
# narration + ducking
nar, nsr = sf.read(F + "/narration.wav")
idx = np.linspace(0, len(nar) - 1, len(mus)); nar = np.interp(idx, np.arange(len(nar)), nar)
env = np.abs(nar); w = int(0.25 * SR); env = np.convolve(env, np.ones(w) / w, "same"); env = np.convolve((env > 0.01).astype(float), np.ones(int(0.4 * SR)) / int(0.4 * SR), "same")
duck = 0.30 - 0.17 * np.clip(env, 0, 1)
tt = np.arange(len(mus)) / SR
fade = np.clip((TOT - tt) / 2.5, 0, 1) * np.clip(tt / 1.0, 0, 1)
nar = nar / (np.max(np.abs(nar)) + 1e-9) * 0.85
mix = nar + mus * duck * fade + fx * 0.8
mix /= max(1.0, np.max(np.abs(mix)) / 0.97)
st = np.stack([mix, mix], 1)
sf.write(F + "/soundtrack.wav", st, SR); sf.write(F + "/music_only.wav", mus * fade * 0.3, SR)
print("ok", len(mix) / SR)
