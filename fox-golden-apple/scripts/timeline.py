import json, sys, soundfile as sf, numpy as np
F = sys.argv[1]; V = "af_heart"
L = json.load(open(F + "/scripts/story.json"))
EXTRA_BEFORE = {0: 5.0, 2: 0.6, 3: 0.3, 4: 0.6, 7: 0.5, 8: 0.6, 9: 0.8, 10: 2.6, 11: 1.0}   # holds for action
EXTRA_AFTER = {12: 6.0}
sr = 24000; t = 0.0; lines = []; out = []
for i, l in enumerate(L):
    a, sr = sf.read(f"{F}/tts/{V}_{i:02d}.wav")
    gap = 0 if i == 0 else (0.75 if L[i - 1]["shot"] == l["shot"] else 1.25)
    t += gap + EXTRA_BEFORE.get(i, 0)
    lines.append(dict(i=i, shot=l["shot"], text=l["text"], s=round(t, 3), e=round(t + len(a) / sr, 3))); out.append((t, a))
    t += len(a) / sr + EXTRA_AFTER.get(i, 0)
total = t
shots = {}
for l in lines: shots.setdefault(l["shot"], []).append(l)
ks = sorted(shots); bounds = {}
for j, k in enumerate(ks):
    st = 0.0 if j == 0 else shots[k][0]["s"] - 0.45
    bounds[k] = st
SH = []
for j, k in enumerate(ks):
    en = total if j == len(ks) - 1 else bounds[ks[j + 1]]
    SH.append(dict(shot=k, s=round(bounds[k], 3), e=round(en, 3)))
print("total", round(total, 2))
json.dump(dict(total=total, lines=lines, shots=SH), open(F + "/timeline.json", "w"), indent=1)

mix = np.zeros(int((total + 1) * sr))
for st, a in out: i0 = int(st * sr); mix[i0:i0 + len(a)] += a
sf.write(F + "/narration.wav", mix[:int(total * sr)], sr)
for x in SH: print(x)
