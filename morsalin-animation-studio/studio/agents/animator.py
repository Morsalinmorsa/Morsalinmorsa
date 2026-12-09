"""Animator: character motion, expressions, blinks, idle and audio-driven lip sync for every scene."""
import numpy as np
import soundfile as sf
from ..modules import animation, narration, vfx
from .base import Agent, Score, band, weighted

LEAD = 0.3


def rms_envelope(wav, fps):
    a, sr = sf.read(wav)
    if a.ndim > 1:
        a = a.mean(1)
    hop = sr / fps
    n = int(len(a) / hop) + 1
    return np.array([np.sqrt(np.mean(a[int(i * hop): int((i + 1) * hop)] ** 2)) if int((i + 1) * hop) > int(i * hop) else 0 for i in range(n)])


class Animator(Agent):
    id = "animator"
    title = "Animator"

    def run(self, ctx):
        p = ctx.project
        fps = int(p["fps"])
        durs, vinfo = ctx.data["durs"], ctx.data["vinfo"]
        tail_len = ctx.data.get("tail", 0.34)
        hero, friend = p.asset("hero"), p.asset("friend")
        scenes = [dict(s) for s in p["scenes"]]
        gain = float(self.param("lipsync_gain", 1.0))
        effects, taus = [], []
        for i, (sc, D) in enumerate(zip(scenes, durs)):
            tail = tail_len if i < len(scenes) - 1 else 0.0
            ef = vfx.time_effects(sc)
            A, tau = animation.time_warp(D + tail, fps, ef)
            sc["_A"] = A
            effects.append(ef)
            taus.append(tau)
        xs, v_prev = animation.plan_story(scenes, durs, hero["height"], friend["height"])
        anchor = next((i for i, s in enumerate(scenes) if s["action"] in ("drop", "notice", "talk", "help")), len(scenes))
        state = {"items": "basket", "friend_x": animation.X_MEET}
        anims, all_lines = [], []
        for i, sc in enumerate(scenes):
            vi = vinfo[i]
            lines = []
            if vi:
                ln = {"role": sc.get("role"), "s": LEAD, "e": LEAD + vi["dur"]}
                if sc.get("role") and vi.get("engine") != "silent":
                    mouth, wide = narration.lipsync(vi["wav"], fps)
                    ln["mouth"] = np.clip(np.array(mouth) * gain, 0, 1).round(3).tolist()
                    ln["wide"] = wide
                lines.append(ln)
            x0 = xs[i] if i <= anchor else state.get("hero_x", xs[i])
            an, state = self.attempt(f"animate scene {sc['id']}",
                                     lambda: animation.plan_scene(sc, sc["_A"], taus[i], fps, x0, v_prev[i], state, hero, friend, lines,
                                                                  p["seed"] * 100 + i),
                                     [("plan as idle scene", lambda e: animation.plan_scene({**sc, "action": "idle"}, sc["_A"], taus[i], fps,
                                                                                             x0, v_prev[i], state, hero, friend, lines,
                                                                                             p["seed"] * 100 + i))], project=p)
            anims.append(an)
            all_lines.append(lines)
        ctx.data.update(anim=anims, lines=all_lines, taus=taus, effects=effects, scene_dicts=scenes)
        return anims

    def evaluate(self, ctx):
        anims, lines, vinfo = ctx.data["anim"], ctx.data["lines"], ctx.data["vinfo"]
        fps = int(ctx.project["fps"])
        nan = 0
        jumps = 0
        moving = 0
        blinks = 0
        for an in anims:
            for who in ("hero", "friend"):
                ch = an[who]
                for k, v in ch.items():
                    a = np.asarray(v, float)
                    if not np.all(np.isfinite(a)):
                        nan += 1
                x = np.asarray(ch["x"], float)
                jumps += int(np.sum(np.abs(np.diff(x)) > 0.5))       # > 0.5 m in one frame = a pop
                motion = sum(float(np.ptp(np.asarray(ch[k], float))) for k in ("x", "z", "head_rx", "head_ry", "body_sz"))
                moving += motion > 0.02
                blinks += int(np.sum(np.diff((np.asarray(ch["eye_sz"], float) < 0.5).astype(int)) == 1))
        corrs = []
        for i, (an, lns) in enumerate(zip(anims, lines)):
            for ln in lns:
                if not ln.get("mouth") or not vinfo[i]:
                    continue
                env = rms_envelope(vinfo[i]["wav"], fps)
                i0 = int(round(ln["s"] * fps))
                mouth = np.asarray(an[ln["role"]]["mouth_open"], float)[i0:i0 + len(env)]
                k = min(len(mouth), len(env))
                if k > 8 and np.std(mouth[:k]) > 1e-6 and np.std(env[:k]) > 1e-9:
                    corrs.append(float(np.corrcoef(mouth[:k], env[:k])[0, 1]))
        n_ch = 2 * len(anims)
        m = {"scenes": len(anims), "nan_channels": nan, "position_pops": jumps, "characters_moving": f"{moving}/{n_ch}",
             "blinks": blinks, "lipsync_lines": len(corrs)}
        parts = [(100 if nan == 0 else 0, 3), (100 - 30 * jumps, 2), (100 * moving / max(1, n_ch), 2), (min(100, 40 + 15 * blinks), 1)]
        issues = []
        if corrs:
            m["lipsync_corr"] = round(float(np.mean(corrs)), 3)
            parts.append((band(m["lipsync_corr"], 0.6, 1.0, 0.1, 1.0), 3))
        elif any(s.get("role") for s in ctx.project["scenes"]) and not ctx.data.get("voice_missing"):
            issues.append("No lip sync was measured for the dialogue lines")
        if nan:
            issues.append(f"FAIL {nan} animation channel(s) contain invalid numbers")
        if jumps:
            issues.append(f"{jumps} position pop(s) between frames")
        return Score(self.id, weighted(parts), m, issues, [])
