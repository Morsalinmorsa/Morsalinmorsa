"""One-beat mashup: 5 song clips locked to one tempo grid over one shared drum beat."""
import subprocess, numpy as np, soundfile as sf, librosa, sys, os

D = sys.argv[1]
SR = 44100
BPM = 105.0
BEAT = 60 / BPM
BAR = 4 * BEAT
# (file, start search time in s, bars to use)
ORDER = [(5, 3.0, 8), (2, 1.0, 8), (3, 1.0, 8), (4, 3.0, 8), (1, 27.0, 8)]
rng = np.random.default_rng(7)


def stretch(i, bpm):
    out = f"{D}/t{i}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{D}/s{i}.wav", "-af", f"atempo={BPM / bpm:.5f}", "-ar", str(SR), out], check=True)
    y, _ = sf.read(out)
    return y


def beat_slices(y, t0, n_beats):
    mono = y.mean(1)
    tempo, beats = librosa.beat.beat_track(y=mono, sr=SR, start_bpm=BPM, tightness=400, units="samples")
    onset = librosa.onset.onset_strength(y=mono, sr=SR)
    beats = beats[beats >= int(t0 * SR)]
    # pick the bar phase whose beats have the strongest onsets (a rough downbeat)
    st = [onset[librosa.samples_to_frames(beats[p::4][:8])].mean() for p in range(4)]
    beats = beats[int(np.argmax(st)):]
    return [y[beats[k]:beats[k + 1]] for k in range(min(n_beats, len(beats) - 1))]


def place(slices):
    n = int(BEAT * SR)
    out = np.zeros((n * len(slices), 2))
    fade = 64
    for k, s in enumerate(slices):
        seg = s[:n].copy()
        if len(seg) < n:                              # pad with a tail fade
            seg = np.vstack([seg, np.zeros((n - len(seg), 2))])
        seg[:fade] *= np.linspace(0, 1, fade)[:, None]
        seg[-fade:] *= np.linspace(1, 0, fade)[:, None]
        out[k * n:(k + 1) * n] = seg
    return out


def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def kick():
    n = int(0.35 * SR); t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t / 0.035)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.12) * 0.95


def snare():
    n = int(0.25 * SR); t = np.arange(n) / SR
    return (rng.standard_normal(n) * env(n, 0.001, 0.06) * 0.45 + np.sin(2 * np.pi * 190 * t) * env(n, 0.001, 0.05) * 0.4)


def hat(open_=False):
    n = int((0.18 if open_ else 0.05) * SR)
    x = np.diff(rng.standard_normal(n + 1))
    return x * env(n, 0.0005, 0.06 if open_ else 0.012) * 0.16


def drums(n_beats, fill_last_bar=True):
    n = int(BEAT * SR)
    out = np.zeros(n * n_beats + SR)
    K, S, H, O = kick(), snare(), hat(), hat(True)

    def add(x, pos):
        p = int(pos * SR)
        out[p:p + len(x)] += x[:len(out) - p]

    for b in range(n_beats):
        t = b * BEAT
        last_bar = fill_last_bar and b >= n_beats - 4
        add(K, t)
        if b % 2 == 1:
            add(S, t)
        add(O, t + BEAT / 2)                              # offbeat open hat
        for s in (0.25, 0.75):
            add(H, t + s * BEAT)
        if last_bar and b == n_beats - 1:                 # snare roll into the next song
            for r in range(8):
                add(S * (0.4 + r * 0.08), t + r * BEAT / 8)
        elif last_bar and b == n_beats - 2:
            for r in range(4):
                add(S * 0.35, t + r * BEAT / 4)
    return out[:n * n_beats]


def crash():
    n = int(1.6 * SR)
    x = np.diff(rng.standard_normal(n + 1)) * env(n, 0.001, 0.5) * 0.18
    return np.stack([x, np.roll(x, 37)], 1)


def riser(n):
    t = np.linspace(0, 1, n)
    x = rng.standard_normal(n) * t ** 2 * 0.12
    return np.stack([x, x], 1)


def sidechain(n_beats):
    n = int(BEAT * SR)
    one = 1 - 0.35 * np.exp(-np.arange(n) / SR / 0.09)
    return np.tile(one, n_beats)


def highpass_sweep(x):
    """Thin out the last bar (high-pass sweep) so the next song lands harder."""
    n = len(x)
    out = x.copy()
    lp = np.zeros(2)
    alpha = np.linspace(0.005, 0.25, n)                  # low-pass cutoff rises -> high-pass rises
    low = np.zeros_like(x)
    for k in range(n):                                   # one-pole low-pass, subtracted
        lp = lp + (x[k] - lp) * alpha[k]
        low[k] = lp
    return out - low * np.linspace(0, 0.9, n)[:, None]


parts = []
for i, t0, bars in ORDER:
    y, _ = sf.read(f"{D}/s{i}.wav")
    bpm = float(np.atleast_1d(librosa.beat.beat_track(y=y.mean(1), sr=SR)[0])[0])
    if bpm < 80:
        bpm *= 2
    ys = stretch(i, bpm)
    sl = beat_slices(ys, t0 * bpm / BPM, bars * 4)
    sl = sl[:len(sl) // 4 * 4]
    seg = place(sl)
    seg /= max(1e-6, np.sqrt(np.mean(seg ** 2))) / 0.12   # match loudness
    nb = len(sl)
    seg[-int(BAR * SR):] = highpass_sweep(seg[-int(BAR * SR):])
    parts.append((i, seg, nb))
    print(f"song {i}: {bpm:.1f} BPM -> {BPM}, {nb} beats")

# intro: 2 bars of the beat alone, then each song with its own fill and crash
intro_beats = 8
total_beats = intro_beats + sum(nb for _, _, nb in parts) + 8
n = int(BEAT * SR)
mix = np.zeros((total_beats * n + 2 * SR, 2))
dr = drums(total_beats, fill_last_bar=False)
pos = intro_beats
for _, seg, nb in parts:
    a = pos * n
    mix[a:a + len(seg)] += seg * sidechain(nb)[:len(seg), None]
    d = drums(nb)
    dr[a:a + len(d)] = d                                   # fills at the end of every song
    c = crash()
    mix[a:a + len(c)] += c
    r = riser(int(BAR * SR))
    mix[a - len(r):a] += r if a - len(r) >= 0 else 0
    pos += nb
# outro: the last song's tail fades over 2 bars of beat
mix[:len(dr)] += np.stack([dr, dr], 1) * 0.55
end = total_beats * n
mix = mix[:end + SR]
fade = int(2 * BAR * SR)
mix[end - fade:end] *= np.linspace(1, 0, fade)[:, None] ** 1.5
mix[end:] = 0
mix[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))[:, None]
mix /= np.abs(mix).max() / 0.95
sf.write(f"{D}/mashup_raw.wav", mix, SR)
print("length", round(len(mix) / SR, 1), "s")
