"""Piper TTS: free, offline neural voices (English and Bangla) that run on the CPU, or on CUDA when onnxruntime-gpu is installed.

Voices live in models/piper/<voice>.onnx (+ .onnx.json). Download once (about 60 MB each):

    python -m studio.integrations.piper_tts --download en_US-lessac-medium bn_BD-google-medium
    python -m studio.integrations.piper_tts --say "Hello" --voice en_US-lessac-medium --out hello.wav
"""
import argparse, json, sys, urllib.request, warnings
from pathlib import Path
import numpy as np
from .. import ROOT

PIPER_DIR = ROOT / "models" / "piper"
DEFAULT_VOICES = {"en": "en_US-lessac-medium", "bn": "bn_BD-google-medium"}
URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/{fam}/{code}/{name}/{q}/{voice}{ext}?download=true"
_CACHE = {}


def _module():
    try:
        import piper_tts as m
        return m
    except ImportError:
        pass
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import piper as m
    return m


def installed():
    try:
        _module()
        return True
    except Exception:
        return False


def voice_path(voice):
    return PIPER_DIR / f"{voice}.onnx"


def available(language="en", voice=None):
    v = voice or DEFAULT_VOICES.get(language)
    return bool(v) and installed() and voice_path(v).exists() and voice_path(v).with_suffix(".onnx.json").exists()


def list_voices():
    return sorted(p.stem for p in PIPER_DIR.glob("*.onnx") if p.with_suffix(".onnx.json").exists())


def download(voice, dest=PIPER_DIR, log=print):
    """Download one voice (model + config) from the official rhasspy/piper-voices repository."""
    code, name, q = voice.split("-", 2)
    fam = code.split("_")[0]
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for ext in (".onnx.json", ".onnx"):
        out = dest / f"{voice}{ext}"
        if out.exists() and out.stat().st_size > 1000:
            continue
        url = URL.format(fam=fam, code=code, name=name, q=q, voice=voice, ext=ext)
        log(f"Downloading {url.split('?')[0]}")
        tmp = out.with_name(out.name + ".part")
        with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        tmp.replace(out)
    return voice_path(voice)


def load(voice, use_cuda=False):
    key = (voice, use_cuda)
    if key not in _CACHE:
        m = _module()
        _CACHE[key] = m.PiperVoice.load(str(voice_path(voice)), use_cuda=use_cuda)
    return _CACHE[key]


def synth(text, voice, length_scale=1.0, use_cuda=False, sr_out=48000):
    """Speak text. Returns float32 mono audio at sr_out Hz."""
    m = _module()
    v = load(voice, use_cuda)
    cfg = m.SynthesisConfig(length_scale=float(length_scale), normalize_audio=True)
    chunks, sr = [], None
    for ch in v.synthesize(text, syn_config=cfg):
        a = np.asarray(ch.audio_float_array, np.float32)
        sr = ch.sample_rate
        chunks.append(a)
    if not chunks:
        raise RuntimeError("Piper returned no audio")
    a = np.concatenate(chunks)
    if sr != sr_out:
        x_old = np.linspace(0, 1, len(a), endpoint=False)
        x_new = np.linspace(0, 1, int(len(a) * sr_out / sr), endpoint=False)
        a = np.interp(x_new, x_old, a).astype(np.float32)
    return a


def main(argv=None):
    ap = argparse.ArgumentParser(prog="piper_tts")
    ap.add_argument("--download", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--say")
    ap.add_argument("--voice", default=DEFAULT_VOICES["en"])
    ap.add_argument("--out", default="piper_test.wav")
    a = ap.parse_args(argv)
    if a.download is not None:
        for v in a.download or DEFAULT_VOICES.values():
            print("Saved", download(v))
    if a.list:
        print("\n".join(list_voices()) or "No Piper voices installed in models/piper")
    if a.say:
        import soundfile as sf
        sf.write(a.out, synth(a.say, a.voice), 48000)
        print("Wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
