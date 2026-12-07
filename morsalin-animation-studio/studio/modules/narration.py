"""Module 7 - Narration and lip-sync generator.

Voices (all free):
  * Edge TTS (online, free): English + Bangla neural voices, gives exact word timings.
  * Piper (offline, open-source ONNX voices, English + Bangla; models in models/piper).
  * Kokoro (offline, open-source ONNX model, English).
Word timings: Edge word boundaries > Whisper alignment (if faster-whisper / openai-whisper is installed) > estimate.
Lip-sync: per-frame mouth opening from the voice loudness envelope and mouth width from its brightness.
Whisper can also transcribe the user's own recorded narration into timed lines (transcribe()).
"""
import asyncio, json, os, re, shutil
from pathlib import Path
import numpy as np
import soundfile as sf
from .. import ROOT
from ..tools import stable_hash, decode_audio

SR = 48000
KOKORO_DIR = ROOT / "models" / "kokoro"


# ------------------------------------------------------------------------------------ engines
def edge_available():
    try:
        import edge_tts  # noqa
        return True
    except ImportError:
        return False


def kokoro_available():
    try:
        import kokoro_onnx  # noqa
    except ImportError:
        return False
    return (KOKORO_DIR / "kokoro-v1.0.onnx").exists() and (KOKORO_DIR / "voices-v1.0.bin").exists()


def whisper_backend():
    for mod in ("faster_whisper", "whisper"):
        try:
            __import__(mod)
            return mod
        except ImportError:
            pass
    return None


def voice_kind(voice):
    """edge: en-US-AnaNeural | piper: en_US-lessac-medium | kokoro: af_heart."""
    v = voice or ""
    if re.match(r"^[a-z]{2,3}_[A-Z]{2}-", v):
        return "piper"
    if v.count("-") >= 2:
        return "edge"
    return "kokoro" if "_" in v else ""


async def _edge(text, voice, rate, pitch, mp3_path):
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary", connect_timeout=8, max_retries=1)
    words = []
    with open(mp3_path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append({"w": ch["text"], "s": s, "e": s + ch["duration"] / 1e7})
    return words


def synth_edge(text, voice, rate="+0%", pitch="+0Hz", out=None):
    mp3 = str(out) + ".mp3"
    words = asyncio.run(_edge(text, voice, rate, pitch, mp3))
    audio = decode_audio(mp3, SR)
    os.remove(mp3)
    return audio, words


_KOKORO = None
_EDGE_DOWN = {"down": False}   # in "auto" mode skip Edge for the rest of the run once it failed (offline)


def synth_kokoro(text, voice, speed=1.0, lang="en-us"):
    global _KOKORO
    from kokoro_onnx import Kokoro
    if _KOKORO is None:
        _KOKORO = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
    samples, sr = _KOKORO.create(text, voice=voice, speed=speed, lang=lang)
    samples = np.asarray(samples, np.float32)
    if sr != SR:
        idx = np.linspace(0, len(samples) - 1, int(len(samples) * SR / sr))
        samples = np.interp(idx, np.arange(len(samples)), samples).astype(np.float32)
    return samples, []


def trim_silence(a, thr=0.01, pad=0.04):
    env = np.abs(a)
    nz = np.nonzero(env > thr * max(1e-6, env.max()))[0]
    if len(nz) == 0:
        return a, 0.0
    i0 = max(0, nz[0] - int(pad * SR))
    i1 = min(len(a), nz[-1] + int(pad * SR))
    return a[i0:i1], i0 / SR


# ------------------------------------------------------------------------------------ timings
def syllables(word):
    w = word.lower()
    if re.search(r"[ঀ-৿]", w):            # Bangla: count vowel signs + independent vowels
        return max(1, len(re.findall(r"[অ-ঔা-ৌ]", w)) + 1)
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def estimate_words(text, duration, audio=None):
    """Spread words over the clip by syllable weight, with pauses after punctuation, snapped to the voiced parts."""
    toks = text.split()
    if not toks:
        return []
    weights = [syllables(re.sub(r"\W", "", t) or "a") + (1.2 if re.search(r"[,;:]$", t) else 0) + (1.8 if re.search(r"[.!?।]$", t) else 0) for t in toks]
    total = sum(weights)
    words, acc = [], 0.0
    for tok, wgt in zip(toks, weights):
        syl = wgt - (1.2 if re.search(r"[,;:]$", tok) else 0) - (1.8 if re.search(r"[.!?।]$", tok) else 0)
        s = acc / total * duration
        e = (acc + syl) / total * duration
        words.append({"w": tok, "s": round(s, 3), "e": round(e, 3)})
        acc += wgt
    return words


def norm_word(w):
    return re.sub(r"[^\wঀ-৿]", "", w.lower())


def align_to_script(script_words, heard):
    """Map script words onto recognised words (Whisper) in order; unmatched words are interpolated."""
    out = [{"w": w, "s": None, "e": None} for w in script_words]
    j = 0
    for i, w in enumerate(script_words):
        nw = norm_word(w)
        for k in range(j, min(len(heard), j + 4)):
            if norm_word(heard[k]["w"]) == nw:
                out[i]["s"], out[i]["e"] = heard[k]["s"], heard[k]["e"]
                j = k + 1
                break
    # fill gaps
    known = [i for i, o in enumerate(out) if o["s"] is not None]
    if not known:
        return None
    for i, o in enumerate(out):
        if o["s"] is None:
            prev = max([k for k in known if k < i], default=None)
            nxt = min([k for k in known if k > i], default=None)
            s0 = out[prev]["e"] if prev is not None else 0.0
            s1 = out[nxt]["s"] if nxt is not None else s0 + 0.35 * (i - (prev or 0))
            span = (nxt if nxt is not None else len(out)) - (prev if prev is not None else -1) - 1
            pos = i - (prev if prev is not None else -1)
            o["s"] = s0 + (s1 - s0) * (pos - 1) / max(1, span)
            o["e"] = s0 + (s1 - s0) * pos / max(1, span)
    return out


_WHISPER = None
_WHISPER_ERR = None     # a model that failed to load (e.g. no internet for the first download) is not retried for every line


def whisper_words(wav_path, language="en"):
    """Word timestamps from Whisper (faster-whisper preferred)."""
    global _WHISPER, _WHISPER_ERR
    if _WHISPER_ERR:
        raise RuntimeError(_WHISPER_ERR)
    try:
        return _whisper_words(wav_path, language)
    except Exception as ex:
        if _WHISPER is None:
            _WHISPER_ERR = f"Whisper model could not be loaded: {str(ex)[:160]}"
            raise RuntimeError(_WHISPER_ERR) from ex
        raise


def _load_faster_whisper(WhisperModel, download_timeout=None):
    """Load from the local cache first; a first-time download gets a time limit, so a blocked network cannot hang a render."""
    name = os.environ.get("MAS_WHISPER_MODEL", "small")
    kw = dict(device=os.environ.get("MAS_WHISPER_DEVICE", "auto"), compute_type=os.environ.get("MAS_WHISPER_COMPUTE", "int8"))
    try:
        return WhisperModel(name, local_files_only=True, **kw)
    except Exception:
        pass
    import threading
    box = {}

    def load():
        try:
            box["m"] = WhisperModel(name, **kw)
        except Exception as ex:
            box["e"] = ex
    t = threading.Thread(target=load, daemon=True)
    t.start()
    t.join(download_timeout or float(os.environ.get("MAS_WHISPER_DOWNLOAD_TIMEOUT", "180")))
    if "m" in box:
        return box["m"]
    raise RuntimeError(f"Whisper model '{name}' could not be downloaded: " + (str(box["e"])[:160] if "e" in box else "no answer within the time limit"))


def _whisper_words(wav_path, language):
    global _WHISPER
    be = whisper_backend()
    if be == "faster_whisper":
        from faster_whisper import WhisperModel
        if _WHISPER is None:
            _WHISPER = _load_faster_whisper(WhisperModel)
        segs, _ = _WHISPER.transcribe(str(wav_path), language=language, word_timestamps=True)
        return [{"w": w.word.strip(), "s": w.start, "e": w.end} for s in segs for w in (s.words or [])], None
    if be == "whisper":
        import whisper
        if _WHISPER is None:
            _WHISPER = whisper.load_model(os.environ.get("MAS_WHISPER_MODEL", "small"))
        r = _WHISPER.transcribe(str(wav_path), language=language, word_timestamps=True)
        return [{"w": w["word"].strip(), "s": w["start"], "e": w["end"]} for s in r["segments"] for w in s.get("words", [])], None
    return None, "Whisper is not installed"


def transcribe(audio_path, language="en"):
    """Turn the user's own narration recording into timed script lines (one per sentence)."""
    words, err = whisper_words(audio_path, language)
    if words is None:
        raise RuntimeError(err)
    lines, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?।]$", w["w"]) or len(cur) >= 18:
            lines.append({"text": " ".join(x["w"] for x in cur), "s": cur[0]["s"], "e": cur[-1]["e"], "words": cur})
            cur = []
    if cur:
        lines.append({"text": " ".join(x["w"] for x in cur), "s": cur[0]["s"], "e": cur[-1]["e"], "words": cur})
    return lines


# ------------------------------------------------------------------------------------ main entry
# emotion -> (kokoro speed factor, edge rate change in %, edge pitch change in Hz)
EMOTION_DELIVERY = {"angry": (1.08, 8, 4), "sad": (0.9, -10, -6), "worried": (0.95, -5, -2), "surprised": (1.06, 6, 8),
                    "happy": (1.03, 3, 2), "determined": (1.02, 2, 0), "neutral": (1.0, 0, 0)}


def delivery(emotion, speed, rate, pitch):
    """Apply an emotion to the voice settings. rate like '+5%', pitch like '+0Hz'."""
    k, dr, dp = EMOTION_DELIVERY.get(emotion or "neutral", (1.0, 0, 0))
    r = int(str(rate).strip().rstrip("%") or 0) + dr
    pi = int(str(pitch).strip().rstrip("Hz").rstrip("hz") or 0) + dp
    return round(speed * k, 3), f"{r:+d}%", f"{pi:+d}Hz"


def deepen(audio, amount=0.9):
    """Deep cinematic narration: lower the pitch by `amount` while keeping the timing (FFmpeg asetrate + atempo),
    add some low-end warmth and gentle compression. Returns the audio unchanged if FFmpeg is missing."""
    import subprocess, tempfile
    from ..tools import find_ffmpeg
    ff = find_ffmpeg()
    if not ff or len(audio) == 0:
        return audio
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / "in.wav", Path(td) / "out.wav"
        sf.write(str(a), audio, SR)
        filt = (f"asetrate={SR}*{amount},aresample={SR},atempo={1 / amount:.5f},"
                "bass=g=3.5:f=120:w=0.7,acompressor=threshold=0.2:ratio=2.5:attack=8:release=120,volume=1.1")
        r = subprocess.run([ff, "-v", "error", "-y", "-i", str(a), "-af", filt, "-ar", str(SR), "-ac", "1", str(b)], capture_output=True)
        if r.returncode != 0 or not b.exists():
            return audio
        out, _ = sf.read(str(b), dtype="float32")
    if out.ndim > 1:
        out = out.mean(axis=1)
    peak = float(np.abs(out).max() or 1.0)
    return out / peak * 0.95 if peak > 0.99 else out


def synth_line(text, voice_edge, voice_kokoro, engine, language, cache_dir, rate="+0%", pitch="+0Hz", speed=1.0, align="none",
               voice_piper=None, deep=False):
    """Speak one line. Returns {"wav": path, "dur": seconds, "words": [...], "engine": used}. Cached on disk.
    engine: auto | edge | piper | kokoro. auto tries Edge (online), then Piper, then Kokoro (offline)."""
    from ..integrations import piper_tts
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    order = {"edge": ["edge"], "kokoro": ["kokoro"], "piper": ["piper"], "auto": ["edge", "piper", "kokoro"]}[engine]
    if language == "bn":     # Kokoro has no Bangla; Edge and Piper (bn_BD) do
        order = [e for e in order if e in ("edge", "piper")] or ["edge", "piper"]
    voice_piper = voice_piper or piper_tts.DEFAULT_VOICES.get(language, "")
    if engine == "auto":     # skip Piper quietly when its voice is not downloaded
        order = [e for e in order if e != "piper" or piper_tts.available(language, voice_piper)]
    errors = []
    if engine == "auto" and _EDGE_DOWN["down"] and len(order) > 1:
        order = [e for e in order if e != "edge"]
    for eng in order:
        vname = {"edge": voice_edge, "kokoro": voice_kokoro, "piper": voice_piper}[eng]
        key = stable_hash([text, eng, vname, rate, pitch, speed, language, 2] + (["deep"] if deep else []))
        wav, meta = cache_dir / f"tts_{key}.wav", cache_dir / f"tts_{key}.json"
        if wav.exists() and meta.exists():
            return json.loads(meta.read_text(encoding="utf-8"))
        try:
            if eng == "edge":
                if not edge_available():
                    raise RuntimeError("edge-tts is not installed")
                audio, words = synth_edge(text, voice_edge, rate, pitch, out=wav)
            elif eng == "piper":
                if not piper_tts.available(language, voice_piper):
                    raise RuntimeError(f"Piper voice {voice_piper} not found in models/piper "
                                       f"(python -m studio.integrations.piper_tts --download {voice_piper})")
                m = re.match(r"\s*([+-]?\d+)\s*%", str(rate))
                rate_k = 1 + int(m.group(1)) / 100 if m else 1.0
                audio, words = piper_tts.synth(text, voice_piper, length_scale=1.0 / max(0.5, speed * rate_k)), []
            else:
                if not kokoro_available():
                    raise RuntimeError("Kokoro model files not found in models/kokoro")
                audio, words = synth_kokoro(text, voice_kokoro, speed=speed)
        except Exception as ex:  # network down, voice missing...
            if eng == "edge" and engine == "auto" and len(order) > 1:
                _EDGE_DOWN["down"] = True
            errors.append(f"{eng}: {type(ex).__name__}: {str(ex)[:160]}")
            continue
        audio, off = trim_silence(audio)
        if deep:
            audio = deepen(audio)
        words = [{"w": w["w"], "s": round(w["s"] - off, 3), "e": round(w["e"] - off, 3)} for w in words]
        dur = len(audio) / SR
        sf.write(str(wav), audio, SR)
        src = "edge" if words else "estimate"
        if not words:
            if align == "whisper" and whisper_backend():
                try:
                    heard, _ = whisper_words(wav, "bn" if language == "bn" else "en")
                    words = align_to_script(text.split(), heard or []) or []
                    src = "whisper" if words else src
                except Exception as ex:
                    errors.append(f"whisper: {ex}")
            if not words:
                words = estimate_words(text, dur, audio)
        info = {"wav": str(wav), "dur": round(dur, 3), "words": words, "engine": eng, "timing": src}
        meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        return info
    raise RuntimeError("No voice engine worked. " + " | ".join(errors) +
                       ("" if engine != "kokoro" else " (run install script to download Kokoro)") +
                       (" Bangla narration needs Edge TTS and an internet connection." if language == "bn" else ""))


def lipsync(wav_path, fps=30, offset=0.0):
    """Mouth opening (0-1) and width (0-1) for every video frame of a voice clip."""
    a, sr = sf.read(str(wav_path))
    if a.ndim > 1:
        a = a.mean(1)
    hop = sr / fps
    n = int(len(a) / hop) + 1
    opn, wide = np.zeros(n), np.full(n, 0.5)
    for i in range(n):
        seg = a[int(i * hop): int((i + 1) * hop)]
        if len(seg) < 8:
            continue
        rms = np.sqrt(np.mean(seg ** 2))
        opn[i] = rms
        zc = np.mean(np.abs(np.diff(np.sign(seg)))) / 2      # brightness: "ee"/"s" wide, "oo" round
        wide[i] = zc
    if opn.max() > 0:
        opn = np.clip((opn / np.percentile(opn[opn > 0], 95)) ** 0.7, 0, 1)
    # mouth snaps open fast and closes a little slower, like real speech animation
    sm = np.zeros(n)
    for i in range(n):
        p = sm[i - 1] if i else 0
        sm[i] = p + (opn[i] - p) * (0.75 if opn[i] > p else 0.45)
    sm[sm < 0.08] = 0
    wide = np.clip((wide - 0.05) / 0.25, 0, 1)
    return np.round(sm, 3).tolist(), np.round(wide, 3).tolist()
