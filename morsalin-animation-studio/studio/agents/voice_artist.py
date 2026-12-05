"""Voice Artist: records every line (Edge -> Piper -> Kokoro), keeps each character's voice, checks lines with Whisper."""
import json, re
from pathlib import Path
import numpy as np
import soundfile as sf
from ..modules import narration
from ..modules.story import word_count, WPS
from .base import Agent, Score, band, weighted


def norm_words(text):
    return [w for w in re.sub(r"[^\wঀ-৿']+", " ", text.lower()).split() if w]


def wer(ref, hyp):
    """Word error rate (Levenshtein on words)."""
    r, h = norm_words(ref), norm_words(hyp)
    if not r:
        return 0.0
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / len(r)


def silent_line(text, language, cache_dir):
    """Last-resort recovery: a silent clip of the natural speaking length, so timing and subtitles still work."""
    dur = max(1.2, word_count(text) / WPS.get(language, 2.4) + 0.3)
    wav = Path(cache_dir) / f"silent_{abs(hash((text, language))) % 10 ** 10}.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(wav), np.zeros(int(dur * narration.SR), np.float32), narration.SR)
    info = {"wav": str(wav), "dur": round(dur, 3), "words": narration.estimate_words(text, dur), "engine": "silent", "timing": "estimate"}
    wav.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


class VoiceArtist(Agent):
    id = "voice_artist"
    title = "Voice Artist"

    def record(self, ctx):
        p, pl = ctx.project, ctx.pl
        speed = float(self.param("speed", 1.0))

        def go(sp):
            v = pl.voices(speed=sp)
            d = pl.timeline(v)
            if sum(d) > float(p["duration"]) * 1.1 and sp < 1.12:
                self.log(f"Narration is long ({sum(d):.1f}s for {p['duration']}s): speaking {min(12, round((1.12 - sp) * 100))}% faster.")
                v = pl.voices(speed=min(1.12, sp * 1.12))
                d = pl.timeline(v)
            return v, d

        def offline(_):
            narration._EDGE_DOWN["down"] = True
            if p["voice_engine"] == "edge":
                p["voice_engine"] = "auto"
            return go(speed)

        def captions_only(_):
            self.log("WARNING: no voice engine works on this PC. Making a captions-only version (silent narration).")
            v = [silent_line(s["text"], p["language"], p.cache / "voice") if s["text"].strip() else None for s in p["scenes"]]
            ctx.data["voice_missing"] = True
            return v, pl.timeline(v)

        vinfo, durs = self.attempt("record voices", lambda: go(speed),
                                   [("use offline voices (Piper / Kokoro)", offline), ("captions-only timing", captions_only)], project=p)
        engines = sorted({v["engine"] for v in vinfo if v})
        cast = {}
        for s, v in zip(p["scenes"], vinfo):
            if v:
                cast.setdefault(s.get("role") or "narrator", v["engine"])
        mem = self.memory(p).get("cast", {})
        for role, eng in cast.items():
            if role in mem and mem[role] != eng:
                self.log(f"Note: {role} was voiced by {mem[role]} before and by {eng} now (engine availability changed).")
        self.remember(p, cast={**mem, **cast}, engines=engines)
        ctx.data["vinfo"], ctx.data["durs"] = vinfo, durs
        return vinfo

    def verify(self, ctx):
        """Voiceover stage: check every recorded line (clipping, speech rate, Whisper word error rate)."""
        p = ctx.project
        vinfo = ctx.data["vinfo"]
        res = []
        use_whisper = bool(self.param("verify_with_whisper", True)) and narration.whisper_backend() and not ctx.data.get("voice_missing")
        for s, v in zip(p["scenes"], vinfo):
            if not v:
                continue
            a, sr = sf.read(v["wav"])
            if a.ndim > 1:
                a = a.mean(1)
            peak = float(np.abs(a).max()) if len(a) else 0.0
            rate = word_count(s["text"]) / max(0.3, v["dur"])
            r = {"scene": s["id"], "engine": v["engine"], "peak": round(peak, 3), "rate": round(rate, 2), "dur": v["dur"]}
            if use_whisper and v["engine"] != "silent":
                try:
                    heard, _ = narration.whisper_words(v["wav"], "bn" if p["language"] == "bn" else "en")
                    r["heard"] = " ".join(w["w"] for w in heard or [])
                    r["wer"] = round(wer(s["text"], r["heard"]), 3)
                except Exception as ex:
                    r["whisper_error"] = str(ex)[:120]
            res.append(r)
        ctx.data["voice_check"] = res
        self.remember(p, last_check=res)
        return res

    def evaluate(self, ctx):
        res = ctx.data.get("voice_check")
        if res is None:
            res = self.verify(ctx)
        if ctx.data.get("voice_missing"):
            return Score(self.id, 15, {"lines": len(res), "engine": "silent"},
                         ["FAIL no voice engine worked: narration is silent"],
                         ["Connect to the internet for Edge TTS, or download Piper voices: "
                          "python -m studio.integrations.piper_tts --download en_US-lessac-medium bn_BD-google-medium"])
        clipped = sum(r["peak"] >= 0.999 for r in res)
        rates = [r["rate"] for r in res]
        wers = [r["wer"] for r in res if "wer" in r]
        lang = ctx.project["language"]
        good = (1.4, 3.3) if lang == "en" else (1.1, 3.0)
        mean_rate = float(np.mean(rates)) if rates else 0
        m = {"lines": len(res), "clipped": clipped, "mean_rate": round(mean_rate, 2), "engines": sorted({r["engine"] for r in res})}
        parts = [(100 - 50 * clipped, 2), (band(mean_rate, good[0], good[1], 0.5, 4.5), 2)]
        issues, sug = [], []
        if wers:
            m["wer"] = round(float(np.mean(wers)), 3)
            parts.append((band(m["wer"], 0, 0.12, 0, 0.6), 4))
            bad = [r for r in res if r.get("wer", 0) > 0.35]
            for r in bad[:3]:
                issues.append(f"Scene {r['scene']}: Whisper heard \"{r.get('heard', '')}\" (WER {r['wer']:.0%})")
        if clipped:
            issues.append(f"{clipped} line(s) clip")
        if not (good[0] <= mean_rate <= good[1]):
            issues.append(f"Speech rate {mean_rate:.2f} words/s is outside {good[0]}-{good[1]}")
        if "kokoro" in m["engines"] or "piper" in m["engines"]:
            sug.append("Offline voices were used; Edge TTS (online) sounds more natural and gives exact word timings.")
        return Score(self.id, weighted(parts), m, issues, sug)
