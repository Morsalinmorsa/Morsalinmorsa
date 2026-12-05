"""Module 10 - Background music and sound effects manager.

* Original background music, composed by rules (chords + a new seeded melody every time) and synthesized
  from scratch: copyright-free. Moods: happy, gentle, adventure, emotional. Or the user's own music file
  from assets/music (any format FFmpeg reads), looped and faded.
* Sound effects synthesized from the animation events: footsteps, whooshes (runs + transitions), jump boing,
  landing thud, apple bounces, basket plops, catch ding, freeze-frame hit, sparkles, plus ambience
  (birds by day, crickets at sunset, soft wind).
* Mix: narration on top, music ducked under the voice, soft limiter.
"""
from pathlib import Path
import numpy as np
import soundfile as sf
from .. import ASSETS
from ..tools import decode_audio

SR = 48000
MOODS = {
    #           bpm, key root (midi), scale, progression (scale degrees, 0-based), feel
    "happy": (112, 60, [0, 2, 4, 5, 7, 9, 11], [0, 4, 5, 3], "bouncy"),
    "gentle": (84, 65, [0, 2, 4, 5, 7, 9, 11], [0, 3, 5, 4], "soft"),
    "adventure": (124, 62, [0, 2, 3, 5, 7, 8, 10], [0, 5, 6, 4], "drive"),
    "emotional": (72, 57, [0, 2, 3, 5, 7, 8, 10], [0, 5, 2, 6], "soft"),
}


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env_exp(n, k):
    return np.exp(-np.arange(n) / SR * k)


def pluck(f, dur=0.8, bright=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for h in range(1, 7):
        y += (0.6 ** (h - 1)) * bright ** (h - 1) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (3 + 2.2 * h))
    return y * np.minimum(1, t * 600)


def bell(f, dur=1.4, amp=0.3):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 3) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7) + 0.15 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 12)
    return amp * y * np.minimum(1, t * 500)


def bass(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return 0.5 * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 1.8) * np.minimum(1, t * 250)


def pad(ms, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for m in ms:
        for d in (-0.1, 0.1):
            y += np.sin(2 * np.pi * hz(m) * (1 + d / 100) * t + rng.uniform(0, 6))
    return 0.05 * y * np.minimum(1, t / 0.5) * np.minimum(1, np.maximum(0, dur - t) / 0.5)


def noise_burst(dur, k, rng, lp=0.0):
    n = int(dur * SR)
    x = rng.uniform(-1, 1, n)
    if lp > 0:  # one-pole low-pass
        a = lp
        y = np.zeros(n)
        acc = 0.0
        for i in range(n):
            acc += a * (x[i] - acc)
            y[i] = acc
        x = y / (np.abs(y).max() + 1e-9)
    return x * env_exp(n, k)


def sweep(f0, f1, dur, k=6.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * k) * np.minimum(1, t * 400)


class Track:
    def __init__(self, seconds):
        self.y = np.zeros(int(seconds * SR) + SR)

    def add(self, t, sig, gain=1.0):
        i = int(t * SR)
        if i < 0:
            sig, i = sig[-i:], 0
        if i >= len(self.y):
            return
        n = min(len(sig), len(self.y) - i)
        self.y[i:i + n] += sig[:n] * gain


# ------------------------------------------------------------------------------------ music
def compose(seconds, mood="happy", seed=7):
    bpm, root, scale, prog, feel = MOODS.get(mood, MOODS["happy"])
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = 4 * beat
    tr = {k: Track(seconds) for k in ("pluck", "bell", "bass", "pad", "perc")}

    def deg(d, octave=0):
        return root + scale[d % 7] + 12 * (d // 7) + 12 * octave
    # an original 4-bar melody (random walk on chord tones), repeated with variation
    motif = []
    cur = 4
    for b in range(4):
        row = []
        for s in range(8):
            if rng.random() < (0.35 if feel == "soft" else 0.25) and s % 2:
                row.append(None)
                continue
            cur = int(np.clip(cur + rng.choice([-2, -1, 0, 1, 1, 2]), 0, 11))
            if s == 0:
                cur = prog[b] + rng.choice([0, 2, 4])
            row.append(cur)
        motif.append(row)
    t, b = 0.0, 0
    while t < seconds:
        ch = prog[b % 4]
        tones = [deg(ch), deg(ch + 2), deg(ch + 4)]
        intro = t < bar
        if feel == "bouncy":
            for i, k in enumerate([0, 1, 2, 1, 2, 1, 0, 2]):
                tr["pluck"].add(t + i * beat / 2 + rng.uniform(0, 0.006), pluck(hz(tones[k] + 12), 0.5), 0.5 if i % 2 else 0.75)
            for i in range(8):
                tr["perc"].add(t + i * beat / 2, noise_burst(0.05, 70, rng) * 0.08 * (1.4 if i % 2 else 0.8))
        elif feel == "drive":
            for i in range(8):
                tr["pluck"].add(t + i * beat / 2, pluck(hz(tones[i % 3]), 0.35, 1.3), 0.55)
            for i in (0, 2):
                tr["perc"].add(t + i * beat, sweep(140, 45, 0.3, 10) * 0.7)
            for i in (1, 3):
                tr["perc"].add(t + i * beat, noise_burst(0.15, 25, rng) * 0.22)
        else:
            for i, k in enumerate([0, 2, 1, 2]):
                tr["pluck"].add(t + i * beat, pluck(hz(tones[k] + 12), 1.2, 0.8), 0.45)
            tr["pad"].add(t, pad(tones, bar + 0.4, rng))
        if not intro:
            tr["bass"].add(t, bass(hz(tones[0] - 12), beat * 1.9))
            tr["bass"].add(t + 2 * beat, bass(hz(tones[0 if feel == "soft" else 2] - 12), beat * 1.9))
            row = motif[b % 4]
            for i, d in enumerate(row):
                if d is not None and not (b % 8 >= 4 and i == 7):
                    tr["bell"].add(t + i * beat / 2, bell(hz(deg(d, 1)), 1.3, 0.2))
        t += bar
        b += 1
    mix = 0.8 * tr["pluck"].y + 0.85 * tr["bell"].y + 0.8 * tr["bass"].y + tr["pad"].y + 0.7 * tr["perc"].y
    # light room reverb
    rev = np.zeros_like(mix)
    for d, g in ((0.029, 0.3), (0.043, 0.27), (0.067, 0.22), (0.101, 0.18)):
        k = int(d * SR)
        y = mix.copy()
        for _ in range(4):
            y[k:] += g * y[:-k]
        rev += y * 0.06
    mix = (mix + rev)[:int(seconds * SR)]
    return mix / (np.abs(mix).max() + 1e-9)


def load_music_file(path, seconds):
    p = Path(path)
    if not p.is_absolute():
        p = ASSETS / "music" / p
    a = decode_audio(str(p), SR)
    n = int(seconds * SR)
    if len(a) < n:
        a = np.tile(a, n // max(1, len(a)) + 1)
    a = a[:n]
    return a / (np.abs(a).max() + 1e-9)


# ------------------------------------------------------------------------------------ effects
def layer(*sigs):
    """Add sounds of different lengths."""
    n = max(len(x) for x in sigs)
    out = np.zeros(n)
    for x in sigs:
        out[:len(x)] += x
    return out


def sfx_for_event(kind, rng, run=0.0):
    if kind == "step":
        return 0.25 * layer(sweep(160 + rng.uniform(-20, 20), 70, 0.08, 40), 0.4 * noise_burst(0.05, 80, rng)) * (1.3 if run > 0.3 else 0.7)
    if kind in ("whoosh", "transition"):
        n = int(0.42 * SR)
        x = noise_burst(0.42, 0.1, rng)
        t = np.arange(n) / SR
        env = np.sin(np.pi * np.clip(t / 0.42, 0, 1)) ** 2
        lp = np.convolve(x, np.ones(9) / 9, "same")
        return 0.35 * (lp * env + 0.3 * (x - lp) * env)
    if kind == "jump":
        return 0.35 * sweep(260, 760, 0.22, 8)
    if kind == "land":
        return layer(0.6 * sweep(120, 45, 0.25, 14), 0.15 * noise_burst(0.12, 30, rng))
    if kind in ("bounce",):
        return 0.3 * sweep(240, 120, 0.12, 25)
    if kind == "thud":
        return layer(0.5 * sweep(140, 60, 0.3, 12), 0.12 * noise_burst(0.15, 25, rng))
    if kind == "trip":
        return layer(0.4 * sweep(500, 140, 0.35, 6), 0.25 * noise_burst(0.3, 10, rng))
    if kind == "plop":
        return layer(0.35 * sweep(700, 260, 0.12, 22), 0.1 * sweep(1800, 1200, 0.05, 60))
    if kind == "pickup":
        return 0.12 * bell(hz(84 + rng.integers(0, 5)), 0.4, 1.0)
    if kind == "catch":
        return layer(bell(hz(88), 0.9, 0.35), bell(hz(95), 0.9, 0.2))
    if kind == "sparkle":
        out = np.zeros(int(1.4 * SR))
        for i, m in enumerate([84, 88, 91, 96, 100]):
            s = bell(hz(m), 0.9, 0.12)
            out[int(i * 0.09 * SR):int(i * 0.09 * SR) + len(s)] += s[:len(out) - int(i * 0.09 * SR)]
        return out
    if kind == "freeze":
        return layer(0.25 * noise_burst(0.5, 6, rng) * np.linspace(1, 0, int(0.5 * SR)), bell(hz(91), 1.2, 0.3))
    return None


def ambience(seconds, time_of_day, rng):
    tr = Track(seconds)
    wind = np.convolve(rng.uniform(-1, 1, int(seconds * SR)), np.ones(400) / 400, "same")
    tr.add(0, wind * 1.6 * (0.6 + 0.4 * np.sin(np.arange(len(wind)) / SR * 0.4)))
    t = rng.uniform(0.3, 1.5)
    while t < seconds:
        if time_of_day == "sunset":     # crickets
            n = int(0.25 * SR)
            tt = np.arange(n) / SR
            c = np.sin(2 * np.pi * 4300 * tt) * (np.sin(2 * np.pi * 30 * tt) > 0.3) * np.exp(-tt * 4)
            tr.add(t, c * 0.03)
            t += rng.uniform(0.5, 1.5)
        else:                           # birds: little chirps
            f0 = rng.uniform(2500, 4200)
            for k in range(int(rng.integers(2, 5))):
                tr.add(t + k * 0.09, sweep(f0, f0 * rng.uniform(1.2, 1.6), 0.07, 20) * 0.035)
            t += rng.uniform(1.2, 3.5)
    return tr.y[:int(seconds * SR)]


def mix(total, narration, events, transitions, music_mood, music_file, music_volume, time_of_day, seed, out_path, duck=0.55, sfx_gain=0.55, amb_gain=1.0):
    """narration: [(global start, wav path)], events: [{t, kind, run}], transitions: [t].
    duck: how far music drops under the voice (0.55 = about -7 dB); sfx_gain / amb_gain: effects and ambience levels, also lowered under speech when duck > 0.55."""
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    voice = Track(total)
    for t0, wav in narration:
        a, sr = sf.read(wav)
        if a.ndim > 1:
            a = a.mean(1)
        if sr != SR:
            a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a)
        voice.add(t0, a)
    v = voice.y[:n]
    if music_file:
        mus = load_music_file(music_file, total)
    elif music_mood != "none":
        mus = compose(total, music_mood, seed)
    else:
        mus = np.zeros(n)
    mus = np.pad(mus, (0, max(0, n - len(mus))))[:n]
    # duck the music under the voice
    env = np.convolve(np.abs(v), np.ones(int(0.05 * SR)) / int(0.05 * SR), "same")
    gate = (env > 0.01).astype(float)
    gate = np.convolve(gate, np.ones(int(0.35 * SR)) / int(0.35 * SR), "same")
    t = np.arange(n) / SR
    fade = np.clip(t / 1.0, 0, 1) * np.clip((total - t) / 2.0, 0, 1)
    music = mus * music_volume * (1 - duck * np.clip(gate, 0, 1)) * fade
    fx = Track(total)
    for e in events:
        s = sfx_for_event(e["kind"], rng, e.get("run", 0.0))
        if s is not None:
            fx.add(e["t"], s, 0.6 if e["kind"] == "step" else 1.0)
    for tt in transitions:
        fx.add(tt - 0.2, sfx_for_event("transition", rng), 0.8)
    amb = ambience(total, time_of_day, rng) * amb_gain
    vn = v / (np.abs(v).max() + 1e-9) * 0.9 if np.abs(v).max() > 0 else v
    under = 1 - max(0.0, duck - 0.55) * np.clip(gate, 0, 1)      # deeper ducking also lowers effects and ambience under speech
    out = vn + music + (sfx_gain * fx.y[:n] + amb) * under
    out = np.tanh(out * 1.1) / np.tanh(1.1)        # soft limiter
    out *= min(1.0, 0.98 / (np.abs(out).max() + 1e-9))   # never clip
    stereo = np.stack([out, np.roll(out, 0)], 1)
    stereo[:, 1] = out * 0.98 + 0.02 * np.roll(music, int(0.012 * SR))
    sf.write(str(out_path), stereo.astype(np.float32), SR)
    stats = {"peak": float(np.abs(out).max()), "voice_peak": float(np.abs(vn).max() if len(vn) else 0)}
    speech = gate > 0.5                       # voice vs everything else while someone speaks, measured on the stems
    if speech.sum() > SR * 0.3:
        bg = (music + (sfx_gain * fx.y[:n] + amb) * under)[speech]
        stats["voice_over_bg_db"] = round(float(20 * np.log10(np.sqrt(np.mean(vn[speech] ** 2)) / (np.sqrt(np.mean(bg ** 2)) + 1e-9))), 1)
    return stats
