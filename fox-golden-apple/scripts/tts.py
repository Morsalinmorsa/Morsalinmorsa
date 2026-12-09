import json, sys, soundfile as sf, numpy as np
from kokoro_onnx import Kokoro
F = sys.argv[1]; voice = sys.argv[2] if len(sys.argv) > 2 else "af_heart"
k = Kokoro(F + "/kokoro/kokoro-v1.0.onnx", F + "/kokoro/voices-v1.0.bin")
L = json.load(open(F + "/scripts/story.json"))
for i, l in enumerate(L):
    a, sr = k.create(l["text"], voice=voice, speed=0.88, lang="en-us")
    # trim silence
    nz = np.where(np.abs(a) > 0.01)[0]; a = a[max(0, nz[0] - 800): nz[-1] + 2400]
    sf.write(f"{F}/tts/{voice}_{i:02d}.wav", a, sr); print(i, round(len(a) / sr, 2))
