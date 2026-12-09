"""Mashup v2: the last song's music (song 1) is the one beat; the other 4 songs ride on top of it."""
import subprocess, sys, numpy as np, soundfile as sf, librosa
sys.argv = [sys.argv[0], sys.argv[1]]
D = sys.argv[1]
import importlib.util
spec = importlib.util.spec_from_file_location("m1", D + "/../mashup.py")
SR = 44100
BPM = 110.0
BEAT = 60 / BPM
BAR = 4 * BEAT
N = int(round(BEAT * SR))
rng = np.random.default_rng(3)
KEYS = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
BEAT_KEY = 1                                  # C# (song 1)
# song, its tonic (major-equivalent), start time in the original clip
SONGS = [(5, 4, 3.0), (2, 3, 1.0), (3, 4, 1.0), (4, 5, 3.0)]   # E, Cm->D#, C#m->E, F

def rb(src, dst, tempo, semis, af=""):
    f = f"rubberband=tempo={tempo:.5f}:pitch={2 ** (semis / 12):.5f}:pitchq=quality"
    if af:
        f += "," + af
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", f, "-ar", str(SR), "-ac", "2", dst], check=True)
    return sf.read(dst)[0]

def slices(y, t0, n):
    mono = y.mean(1)
    _, b = librosa.beat.beat_track(y=mono, sr=SR, start_bpm=BPM, tightness=400, units="samples")
    on = librosa.onset.onset_strength(y=mono, sr=SR)
    b = b[b >= int(t0 * SR)]
    st = [on[librosa.samples_to_frames(b[p::4][:8])].mean() for p in range(4)]
    b = b[int(np.argmax(st)):]
    s = [y[b[k]:b[k + 1]] for k in range(min(n, len(b) - 1))]
    return s[:len(s) // 4 * 4]

def place(sl):
    out = np.zeros((N * len(sl), 2))
    for k, s in enumerate(sl):
        seg = s[:N].copy()
        if len(seg) < N:
            seg = np.vstack([seg, np.zeros((N - len(seg), 2))])
        seg[:48] *= np.linspace(0, 1, 48)[:, None]
        seg[-48:] *= np.linspace(1, 0, 48)[:, None]
        out[k * N:(k + 1) * N] = seg
    return out

def rms_to(x, r):
    return x * (r / max(1e-6, np.sqrt(np.mean(x ** 2))))

def env(n, d):
    return np.exp(-np.arange(n) / SR / d)

def snare_roll():
    out = np.zeros((4 * N, 2))
    n = int(0.2 * SR)
    for r in range(16):
        p = int((2 * N) + r * N / 8) if r >= 0 else 0
        if p + n > len(out):
            break
        x = rng.standard_normal(n) * env(n, 0.05) * (0.15 + r * 0.02)
        out[p:p + n] += x[:, None]
    return out

def crash():
    n = int(1.8 * SR)
    x = np.diff(rng.standard_normal(n + 1)) * env(n, 0.55) * 0.16
    return np.stack([x, x], 1)

def riser():
    n = 4 * N
    x = rng.standard_normal(n) * np.linspace(0, 1, n) ** 2.5 * 0.09
    return np.stack([x, x], 1)

# 1) the beat: 8 bars of song 1's music, cut to the grid, one copy per key
y1, _ = sf.read(D + "/s1.wav")
bpm1 = float(np.atleast_1d(librosa.beat.beat_track(y=y1.mean(1), sr=SR)[0])[0])
print("beat song tempo", round(bpm1, 1))
beats = {}
def beat_in(semis):
    if semis not in beats:
        y = rb(D + "/s1.wav", f"{D}/beat_{semis}.wav", BPM / bpm1, semis)
        beats[semis] = rms_to(place(slices(y, 27.0 * bpm1 / BPM, 32)), 0.11)
    return beats[semis]

def bed(semis, n_beats):
    b = beat_in(semis)
    reps = int(np.ceil(n_beats * N / len(b)))
    return np.vstack([b] * reps)[:n_beats * N]

parts = []
for i, tonic, t0 in SONGS:
    d = (tonic - BEAT_KEY + 6) % 12 - 6               # -6..5 semitones apart
    beat_shift = int(round(d / 2))
    voc_shift = -(d - beat_shift)
    y, _ = sf.read(f"{D}/s{i}.wav")
    bpm = float(np.atleast_1d(librosa.beat.beat_track(y=y.mean(1), sr=SR)[0])[0])
    v = rb(f"{D}/s{i}.wav", f"{D}/v{i}.wav", BPM / bpm, voc_shift,
           "highpass=f=220,lowpass=f=7500,equalizer=f=2500:t=q:w=1:g=3")
    seg = rms_to(place(slices(v, t0 * bpm / BPM, 32)), 0.13)
    parts.append((seg, beat_shift))
    print(f"song {i}: {bpm:.1f}->{BPM} BPM, key {KEYS[tonic]}, beat {beat_shift:+d}, vocal {voc_shift:+d}, {len(seg) // N} beats")

# 2) arrange: intro (beat alone) -> 4 songs over the beat -> outro (beat alone, fade)
intro, outro = 16, 16
total = intro + sum(len(s) // N for s, _ in parts) + outro
mix = np.zeros((total * N + 2 * SR, 2))
mix[:intro * N] += bed(0, intro)
pos = intro
for seg, bs in parts:
    nb = len(seg) // N
    a = pos * N
    duck = np.tile(1 - 0.25 * np.exp(-np.arange(N) / SR / 0.08), nb)[:, None]   # beat pumps under the voice
    mix[a:a + nb * N] += bed(bs, nb) * duck + seg
    c = crash(); mix[a:a + len(c)] += c
    r = riser(); mix[a - len(r):a] += r
    s = snare_roll(); mix[a - len(s):a] += s
    pos += nb
mix[pos * N:(pos + outro) * N] += bed(0, outro)
c = crash(); mix[pos * N:pos * N + len(c)] += c
r = riser(); mix[pos * N - len(r):pos * N] += r
end = (pos + outro) * N
f = 8 * N
mix[end - f:end] *= np.linspace(1, 0, f)[:, None] ** 1.5
mix = mix[:end + SR // 2]
mix[:256] *= np.linspace(0, 1, 256)[:, None]
mix /= np.abs(mix).max() / 0.95
sf.write(D + "/mashup2_raw.wav", mix, SR)
print("length", round(len(mix) / SR, 1), "s")
