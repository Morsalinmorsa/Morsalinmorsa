"""15 s PC setup edit with an original Brazilian funk / phonk beat (no samples, no song: all synthesized).

Same picture as edit_15s.py. The beat runs at 100 BPM so every cut lands on it:
0.0-3.6   muffled funk groove (filtered) under the three RTX hits, opens up into the first cut
3.6-7.8   full funk: tresillo kick, claps, 16th hats, distorted 808 bass, cowbell riff
7.8-8.4   build: snare roll, riser, everything filters down
8.4-12.0  the drop: double cowbell riff, harder 808, extra kicks
12.0-15.0 beat stops; a cowbell + boom on every SETUP letter, final 808 slide and boom

Usage: python funk_15s.py <uploads folder> [out.mp4]
"""
import sys
from pathlib import Path
import numpy as np
import edit_15s as E15
from edit import SR, tone, noise, put, reverb

HERE = Path(__file__).resolve().parent
rng = np.random.default_rng(23)
BPM = 100
S16 = 60 / BPM / 4                         # one 16th note = 0.15 s
TOTAL = E15.TOTAL


# ------------------------------------------------------------------ filters (FFT, numpy only)
def fft_filter(x, lo=0.0, hi=None):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    if hi:
        g *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * g, len(x))


# ------------------------------------------------------------------ instruments
def kick(vol=1.0):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    f = 50 + 120 * np.exp(-t / 0.03)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.18)
    click = rng.normal(0, 1, n) * np.exp(-t / 0.003) * 0.4
    return np.tanh((body + click) * 2.2) * vol


def clap(vol=1.0):
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    env = sum(np.exp(-np.maximum(t - d, 0) / 0.012) * (t >= d) for d in (0, 0.011, 0.022)) + np.exp(-t / 0.09) * 0.6
    return fft_filter(rng.normal(0, 1, n), 900, 5000) * env * 0.5 * vol


def hat(vol=1.0, open_=False):
    n = int((0.25 if open_ else 0.06) * SR)
    t = np.arange(n) / SR
    return fft_filter(rng.normal(0, 1, n), 7000) * np.exp(-t / (0.08 if open_ else 0.015)) * vol


def cowbell(freq, vol=1.0, length=0.18):
    """The phonk cowbell: two detuned square tones through a band-pass."""
    n = int(length * SR)
    t = np.arange(n) / SR
    sq = np.sign(np.sin(2 * np.pi * freq * t)) + np.sign(np.sin(2 * np.pi * freq * 1.48 * t)) * 0.8
    env = np.exp(-t / 0.05) * 0.7 + np.exp(-t / 0.16) * 0.3
    return fft_filter(sq, freq * 0.8, freq * 4) * env * 0.35 * vol


def bass808(freq, dur, vol=1.0, glide_from=None):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = np.full(n, freq, float)
    if glide_from:
        f = freq + (glide_from - freq) * np.exp(-t / 0.06)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR)
    env = np.minimum(1, t / 0.005) * np.exp(-t / (dur * 0.9))
    return np.tanh(x * 3.2) * env * 0.55 * vol                       # distorted 808


def note(semi, base=440.0):
    return base * 2 ** (semi / 12)


# ------------------------------------------------------------------ arrangement
KICK = [1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0]              # funk tresillo over a bar of 16ths
CLAP = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1]
BASS = [(0, 0, 3), (3, 0, 3), (6, -2, 4), (10, 0, 3), (13, 3, 3)]   # (16th, semitone, length in 16ths), A minor
RIFF = [0, None, 3, 0, None, 7, 5, None, 3, None, 0, 3, None, 10, 7, None]   # cowbell riff, semitones from A5
RIFF2 = [12, None, 10, 7, None, 12, 15, None, 12, None, 10, 7, None, 3, 5, None]


def bar(mus, t0, section):
    """One bar (16 sixteenths) of funk starting at t0."""
    for i in range(16):
        t = t0 + i * S16
        if KICK[i]:
            put(mus, t, kick(1.0 if section != "intro" else 0.8))
        if section == "drop" and i in (8, 14):
            put(mus, t, kick(0.7))
        if CLAP[i]:
            put(mus, t, clap(1.0))
        put(mus, t, hat(0.10 if i % 2 else 0.16, open_=(i == 14)))
        if section in ("groove", "drop"):
            r = (RIFF2 if section == "drop" and (t0 // (16 * S16)) % 2 else RIFF)[i]
            if r is not None:
                put(mus, t, cowbell(note(r, 880.0 * (0.5 if section == "groove" else 1.0)), 0.9))
    for st, semi, ln in BASS:
        if section == "intro" and st > 6:
            continue
        put(mus, t0 + st * S16, bass808(note(semi, 55.0), ln * S16, 1.1 if section == "drop" else 0.9,
                                         glide_from=note(semi + 12, 55.0) if section == "drop" and st == 0 else None))


def soundtrack():
    L = int((TOTAL + 0.6) * SR)
    t = np.arange(L) / SR
    intro, groove, drop, fx = (np.zeros(L) for _ in range(4))
    bar_len = 16 * S16                                                 # 2.4 s
    for b in range(2):                                                 # 0 - 4.8 (intro bars, filtered)
        bar(intro, -1.2 + b * bar_len, "intro")
    bar(groove, 3.6, "groove")
    bar(groove, 3.6 + bar_len, "groove")                               # 3.6 - 8.4 (bar 2 is cut at 7.8 by the build)
    for b in range(2):                                                 # 8.4 - 13.2, drop bars (cut at 12.0)
        bar(drop, 8.4 + b * bar_len, "drop")
    intro = fft_filter(intro, 0, 450)                                  # muffled, like behind a door
    gi = np.clip((t - 0.0) / 0.4, 0, 1) * np.clip((3.6 - t) / 0.05, 0, 1)
    gg = (t >= 3.6) * np.clip((7.8 - t) / 0.05, 0, 1)
    gd = (t >= 8.4) * np.clip((12.0 - t) / 0.03, 0, 1)
    mus = intro * gi * 0.8 + groove * gg + drop * gd

    # build 7.8 - 8.4: snare roll + cowbell rising + riser, filtered groove tail
    for i in range(16):
        put(fx, 7.8 + i * 0.6 / 16, clap(0.25 + 0.7 * i / 16))
    for i, s in enumerate([0, 3, 5, 7, 10, 12]):
        put(fx, 7.8 + i * 0.1, cowbell(note(s, 880.0), 0.5 + 0.1 * i, 0.1))
    n = int(0.6 * SR)
    put(fx, 7.8, fft_filter(rng.normal(0, 1, n), 2000) * np.linspace(0, 0.35, n))
    tail = np.zeros(L)
    bar(tail, 7.8, "groove")
    mus += fft_filter(tail, 0, 600) * ((t >= 7.8) & (t < 8.4)) * 0.6

    # RTX letters: boom + metallic hit + reverse swell (as before) + a cowbell stab
    for h in E15.TEXTS["wide"][1]:
        sw = noise(0.4, 10, 0.22, hp=8)[::-1] * np.linspace(0, 1, int(0.4 * SR)) ** 2
        put(fx, h - 0.4, sw)
        put(fx, h, tone(62, 1.4, 0.35, 1.0, sweep=1.2))
        put(fx, h, sum(tone(f, 1.0, 0.25, a) for f, a in [(420, .25), (1130, .18), (1870, .12), (2650, .08)]))
        put(fx, h, cowbell(note(0, 880.0), 0.8, 0.3))
    put(fx, 3.45, noise(0.45, 0.15, 0.4, hp=12))                       # whoosh into the beat
    put(fx, 8.4, tone(45, 1.2, 0.4, 1.0, sweep=0.8))                   # drop impact
    put(fx, 8.4, noise(0.6, 0.2, 0.45, hp=10))
    put(fx, 11.55, noise(0.45, 0.15, 0.4, hp=12))                      # whoosh into the outro
    # SETUP letters: cowbell going up + boom on each
    for i, h in enumerate(E15.TEXTS["outro"][1]):
        put(fx, h, cowbell(note([0, 3, 7, 10, 12][i], 880.0), 1.0, 0.25))
        put(fx, h, kick(0.6 + 0.1 * i))
    put(fx, 13.9, bass808(55.0, 1.8, 1.2, glide_from=110.0))           # final 808 slide + boom
    put(fx, 13.9, tone(45, 2.6, 0.8, 0.9, sweep=0.4))
    put(fx, 13.9, clap(1.0))

    mix = mus * 0.9 + reverb(fx, 1.8, 0.3)
    mix = mix + reverb(fft_filter(mus, 1500), 1.0, 0.5) * 0.15          # a little room on the tops
    mix = np.tanh(mix * 1.3)
    mix *= 0.42 / np.abs(mix).max()                                    # about -13 LUFS
    return mix


if __name__ == "__main__":
    E15.soundtrack = soundtrack
    out = sys.argv[2] if len(sys.argv) > 2 else str(HERE / "PC_Setup_Edit_RTX_15s_Funk.mp4")
    sys.argv = [sys.argv[0], sys.argv[1], out]
    E15.main()
