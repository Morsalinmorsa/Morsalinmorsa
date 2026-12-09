"""Sound Designer: music bed, SFX from animation events, transition whooshes, ambience, ducking and loudness."""
import numpy as np
import soundfile as sf
from ..modules import audio
from .base import Agent, Score, band, weighted

SR = audio.SR


class SoundDesigner(Agent):
    id = "sound_designer"
    title = "Sound Designer"

    def music_volume(self, p):
        v = float(p["music_volume"])
        return float(self.param("music_volume", 0.30)) if abs(v - 0.30) < 1e-6 else v     # a user-set volume wins

    def run(self, ctx):
        p, plan = ctx.project, ctx.data["plan"]
        out = p.output / f"soundtrack_{ctx.quality}.wav"
        mv = self.music_volume(p)
        env_time = p.asset("environment").get("time", "morning")

        def mix(path, narration):
            return audio.mix(plan["total"], narration, plan["events"], plan["transitions"], p["music_mood"], p.get("music_file", ""),
                             mv, env_time, p["seed"], path,
                             duck=float(self.param("duck_depth", 0.7)), amb_gain=float(self.param("ambience_level", 0.6)))

        def no_music(_):
            self.log("Music file could not be used: using the studio's generated music instead.")
            p["music_file"] = ""
            return mix(out, plan["narration"])

        stats = self.attempt("mix soundtrack", lambda: mix(out, plan["narration"]), [("generated music", no_music)], project=p)
        ctx.data.update(wav=str(out), audio_stats=stats, music_volume_used=mv, duck_used=self.param("duck_depth", 0.7), ambience_used=self.param("ambience_level", 0.6))
        self.remember(p, music_volume=mv, mood=p["music_mood"], sfx_events=len(plan["events"]), whooshes=len(plan["transitions"]))
        return out

    def voice_bus(self, plan, n):
        """The narration exactly as the mixer places it (normalised to 0.9 peak)."""
        v = np.zeros(n)
        for t0, wav in plan["narration"]:
            a, sr = sf.read(wav)
            a = a.mean(1) if a.ndim > 1 else a
            if sr != SR:
                a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * SR / sr)), np.arange(len(a)), a)
            i0 = int(t0 * SR)
            k = max(0, min(len(a), n - i0))
            v[i0:i0 + k] += a[:k]
        peak = np.abs(v).max()
        return v / peak * 0.9 if peak > 0 else v

    def evaluate(self, ctx):
        plan = ctx.data["plan"]
        full, _ = sf.read(ctx.data["wav"])
        full = full.mean(1) if full.ndim > 1 else full
        n = len(full)
        voice = self.voice_bus(plan, n)
        env = np.convolve(np.abs(voice), np.ones(int(0.05 * SR)) / int(0.05 * SR), "same")
        mask = env > 0.02                                   # samples where someone is speaking
        m = {"peak": round(float(np.abs(full).max()), 3), "sfx_events": len(plan["events"]), "whooshes": len(plan["transitions"]),
             "music_volume": ctx.data.get("music_volume_used"), "duck_depth": ctx.data.get("duck_used"), "ambience_level": ctx.data.get("ambience_used")}
        parts = [(100 if m["peak"] <= 1.0 else 0, 2), (min(100, 40 + 6 * m["sfx_events"]), 1)]
        issues = []
        stem_db = (ctx.data.get("audio_stats") or {}).get("voice_over_bg_db")
        if stem_db is not None:                             # exact: the mixer measured its own stems before the limiter
            m["voice_over_music_db"] = stem_db
            m["measured"] = "stems"
            parts.append((band(stem_db, 10, 30, 2, 45), 4))
            if stem_db < 10:
                issues.append(f"Voice only {stem_db} dB above music/effects")
        elif mask.sum() > SR * 0.5:                         # an old mix without stem levels: estimate from the final file
            fv, vv = full[mask], voice[mask]
            g = float(np.dot(fv, vv) / (np.dot(vv, vv) + 1e-12))   # the voice's real gain in the mix (the soft limiter changes it)
            rest = fv - g * vv                              # music + effects + ambience under the voice
            v_rms = float(abs(g) * np.sqrt(np.mean(vv ** 2)) + 1e-9)
            b_rms = float(np.sqrt(np.mean(rest ** 2)) + 1e-9)
            m["voice_over_music_db"] = round(20 * np.log10(v_rms / b_rms), 1)
            parts.append((band(m["voice_over_music_db"], 10, 30, 2, 45), 4))
            if m["voice_over_music_db"] < 10:
                issues.append(f"Voice only {m['voice_over_music_db']} dB above music/effects")
        lufs = ctx.data.get("qa_lufs")
        if lufs is not None:
            m["lufs"] = lufs
            parts.append((band(lufs, -15.0, -13.0, -20, -9), 3))
            if not -16.5 <= lufs <= -12:
                issues.append(f"Loudness {lufs} LUFS (target -14)")
        if m["peak"] > 1.0:
            issues.append("FAIL the mix clips")
        return Score(self.id, weighted(parts), m, issues, [])
