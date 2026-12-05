"""Testing and evaluation: every agent runs its practical test projects (kb/<id>/profile.json "tests"), its REAL output
is scored 0-100, the learning rules adjust its parameters/instructions, and a report with suggestions is written to
agent_data/reports/.

    python -m studio.agents evaluate                 # all agents, quick tests (~5-10 min on a CPU)
    python -m studio.agents evaluate --full          # + a full draft production through the Director
    python -m studio.agents evaluate --agents colorist sound_designer
"""
import json, math, shutil, tempfile, time, traceback
from pathlib import Path
import numpy as np
import soundfile as sf
from PIL import Image
from .. import ROOT
from ..assets import get_asset
from ..project import Project
from ..tools import find_ffmpeg, run
from ..modules import narration
from . import AGENT_IDS, safe_io
from .base import AGENT_DATA, Score, weighted, band

REPORTS = AGENT_DATA / "reports"


class TestEnv:
    """A throw-away project folder for tests."""

    def __init__(self, name, **data):
        self.dir = Path(tempfile.mkdtemp(prefix=f"mas_{name}_"))
        base = {"title": f"Test {name}", "duration": 15, "voice_engine": "auto", "hero": "tara", "friend": "dadu", "seed": 5}
        base.update(data)
        self.p = Project(base, self.dir / "project")
        self.p.save()

    def ctx(self, quality="draft", log=print):
        from .context import Ctx
        return Ctx(self.p, quality, log)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# ------------------------------------------------------------------ per-agent tests (each returns [Score, ...])
def t_director(crew, log):
    from .director import parse_brief
    want = {"brief_en": {"language": "en", "duration": 30, "style": "2d", "hero": "arif", "lesson": "honest"},
            "brief_bn": {"language": "bn", "duration": 45, "hero": "tara", "friend": "nanu", "lesson": "patient"},
            "full_draft": {"language": "en", "duration": 12, "hero": "tara", "friend": "dadu", "lesson": "kind"}}
    out = []
    for t in crew["director"].profile["tests"]:
        b = parse_brief(t["prompt"])
        exp = want[t["name"]]
        ok = {k: b[k] == v for k, v in exp.items()}
        out.append(Score("director", 100 * sum(ok.values()) / len(ok), {"test": t["name"], **{f"ok_{k}": v for k, v in ok.items()}},
                         [f"{t['name']}: {k} parsed as {b[k]!r}, expected {exp[k]!r}" for k, v in ok.items() if not v], []))
    return out


def t_script_writer(crew, log):
    ag = crew["script_writer"]
    out = []
    for t in ag.profile["tests"]:
        env = TestEnv("script", language=t["language"], duration=t["duration"], story_mode="script" if "script" in t else "idea",
                      story_text=t.get("script") or t.get("idea"), hero="arif" if "Arif" in t.get("idea", "") else "tara",
                      friend="nanu" if "নানু" in t.get("idea", "") else "dadu")
        try:
            ctx = env.ctx(log=log)
            ag.run(ctx)
            s = ag.evaluate(ctx)
            s.metrics["test"] = t["name"]
            out.append(s)
        finally:
            env.close()
    return out


def t_storyboard_artist(crew, log):
    from .storyboard_artist import fix_repeats
    ag = crew["storyboard_artist"]
    out = []
    for t in ag.profile["tests"]:
        fixed = fix_repeats(t["cameras"], int(ag.param("variety_strength", 1)))
        reps = sum(a == b for a, b in zip(fixed, fixed[1:]))
        var = len(set(fixed)) / len(fixed)
        out.append(Score(ag.id, weighted([(100 - 40 * reps, 3), (min(100, var * 160), 2)]), {"test": t["name"], "fixed": fixed,
                         "consecutive_repeats": reps, "shot_variety": round(var, 2)}, [f"{reps} repeats left"] if reps else [], []))
    env = TestEnv("board", story_mode="idea", story_text="Tara helps Dadu, kindness", duration=30)
    try:
        ctx = env.ctx(log=log)
        crew["script_writer"].run(ctx)
        ag.run(ctx)
        s = ag.evaluate(ctx)
        s.metrics["test"] = "board_sheet"
        out.append(s)
    finally:
        env.close()
    return out


def t_voice_artist(crew, log):
    ag = crew["voice_artist"]
    from .voice_artist import wer
    out = []
    for t in ag.profile["tests"]:
        cache = Path(tempfile.mkdtemp(prefix="mas_voice_"))
        try:
            nv = "bn-BD-NabanitaNeural" if t["language"] == "bn" else "en-US-AnaNeural"
            info = narration.synth_line(t["text"], nv, "af_nicole", "auto", t["language"], cache)
            a, _ = sf.read(info["wav"])
            m = {"test": t["name"], "engine": info["engine"], "dur": info["dur"], "peak": round(float(np.abs(a).max()), 3),
                 "rate": round(len(t["text"].split()) / max(0.3, info["dur"]), 2)}
            rate_s = band(m["rate"], 1.4, 3.3, 0.6, 4.5) if t["language"] == "en" else band(m["rate"], 1.1, 3.0, 0.5, 4.2)
            try:
                heard, _ = narration.whisper_words(info["wav"], t["language"])
                w = wer(t["text"], " ".join(x["w"] for x in heard or []))
                m["wer"] = round(w, 3)
                out.append(Score(ag.id, weighted([(band(w, 0, 0.12, 0, 0.6), 4), (rate_s, 1), (100 if m["peak"] < 0.999 else 30, 1)]), m,
                                 [f"Whisper WER {w:.0%}"] if w > 0.25 else [], []))
            except Exception as ex:      # no Whisper model: judge level and speed only, and say the words were not checked
                m["whisper"] = str(ex)[:120]
                out.append(Score(ag.id, weighted([(rate_s, 2), (100 if m["peak"] < 0.999 else 30, 1)]), m,
                                 ["Words not checked: Whisper model not available"],
                                 ["Download the Whisper model once with internet (it is cached after the first run)."]))
        except Exception as ex:
            out.append(Score(ag.id, 0, {"test": t["name"]}, [f"FAIL {type(ex).__name__}: {str(ex)[:220]}"],
                             ["Bangla needs Edge TTS (internet) or the Piper Bangla voice: "
                              "python -m studio.integrations.piper_tts --download bn_BD-google-medium"] if t["language"] == "bn" else []))
        finally:
            shutil.rmtree(cache, ignore_errors=True)
    return out


def _planned_ctx(log, text, duration=12, quality="draft", **kw):
    """Script -> voice -> animation -> cgi -> vfx for a tiny project (no rendering)."""
    env = TestEnv("plan", story_text=text, story_mode="script", duration=duration, **kw)
    ctx = env.ctx(quality, log)          # the character sheet is only rendered in the CGI test
    from .director import Director
    d = Director(log)
    c = d.crew
    c["script_writer"].run(ctx)
    from ..modules import characters, environments
    p = ctx.project
    ctx.data["layout"] = environments.build_layout(p.asset("environment"))
    ctx.data["recipes"] = {"hero": characters.build_recipe(p.asset("hero")), "friend": characters.build_recipe(p.asset("friend"))}
    c["voice_artist"].record(ctx)
    c["animator"].run(ctx)
    c["cgi_artist"].cgi(ctx)
    c["vfx_artist"].run(ctx)
    return env, ctx, c


def t_animator(crew, log):
    env, ctx, c = _planned_ctx(log, 'Tara walked to the fair.\nDadu: "Thank you, Tara! You are so kind."\nTara jumped with joy.', 12)
    try:
        s = crew["animator"].evaluate(ctx)
        s.metrics["test"] = "lipsync"
        return [s]
    finally:
        env.close()


def t_vfx_artist(crew, log):
    from .vfx_artist import Finisher
    from ..integrations import cv_metrics
    ag = crew["vfx_artist"]
    img = np.full((480, 270, 3), 120, np.float32)
    img[100:200, 80:190] = 245                                  # a bright window that bloom can blow out
    f = Finisher(270, 480, ag.param("bloom"), ag.param("grain"), ag.param("light_leak"), ag.param("vignette"))
    outs = [np.clip(f.apply(img.copy(), k, k / 30), 0, 255).astype(np.uint8) for k in range(8)]
    clip = float(np.mean([(o.mean(2) >= 250).mean() * 100 for o in outs]))
    lum = np.array([o.mean() for o in outs])
    flick = float(np.abs(np.diff(lum)).max())
    m = {"test": "bloom_clip", "clip_white": round(clip, 2), "flicker": round(flick, 3), "bloom": ag.param("bloom")}
    return [Score(ag.id, weighted([(band(clip, 0, 6, 0, 15), 2), (band(flick, 0, 1.0, 0, 4), 2)]), m,
                  [f"bloom clips {clip:.1f}% of pixels"] if clip > 6 else [], [])]


def t_cgi_artist(crew, log):
    ag = crew["cgi_artist"]
    env = TestEnv("cgi", story_mode="idea", story_text="Tara helps Dadu, kindness")
    out = []
    try:
        ctx = env.ctx(log=log)
        crew["script_writer"].run(ctx)
        ag.assets(ctx)
        s = ag.evaluate(ctx)
        s.metrics["test"] = "sheet"
        out.append(s)
        # consistency drift: the library changes after the project started -> the locked look must be kept
        p = ctx.project
        locked = json.dumps(p.asset("hero"), sort_keys=True)
        p["assets"]["hero"] = {**p.asset("hero"), "body": "#00FF00"}
        mem = ag.memory(p)
        mem["locks"]["hero"]["hash"] = "different"                 # pretend the library version differs from the lock
        ag.remember(p, locks=mem["locks"])
        ag.assets(ctx)
        kept = json.dumps(p.asset("hero"), sort_keys=True) == locked
        out.append(Score(ag.id, 100 if kept else 0, {"test": "consistency_drift", "locked_version_kept": kept},
                         [] if kept else ["FAIL character changed mid-project"], []))
    finally:
        env.close()
    return out


def _frames_dir(tmp, n=6, dark=False):
    """Test frames from the demo render if present, else drawn ones."""
    src = sorted((ROOT / "projects" / "demo" / "renders").glob("draft_*/scene_0*/f_00*.png"))[:n]
    d = Path(tmp) / ("dark" if dark else "norm")
    d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        if src:
            im = np.asarray(Image.open(src[i % len(src)]).convert("RGB"), np.float32)
        else:
            yy, xx = np.mgrid[0:480, 0:270]
            im = np.stack([120 + 60 * np.sin(xx / 30), 140 + 50 * np.cos(yy / 40), 110 + 0 * xx], 2).astype(np.float32)
        if dark:
            g = im.mean(2, keepdims=True)
            im = (g + (im - g) * 0.45) * 0.55                   # dark and dull scene
        Image.fromarray(np.clip(im, 0, 255).astype(np.uint8)).save(d / f"f_{i + 1:04d}.png")
    return d


def t_colorist(crew, log):
    ag = crew["colorist"]
    tmp = tempfile.mkdtemp(prefix="mas_color_")
    env = TestEnv("color")
    try:
        ctx = env.ctx(log=log)
        a, b = _frames_dir(tmp, dark=False), _frames_dir(tmp, dark=True)
        ctx.data["plan"] = {"scenes": [{"id": 1, "out_dir": str(a), "action": "walk", "frames": 6},
                                       {"id": 2, "out_dir": str(b), "action": "help", "frames": 6}]}
        ag.run(ctx)
        s = ag.evaluate(ctx)
        s.metrics["test"] = "dark_and_dull"
        if s.metrics.get("scene_delta_e", 99) >= s.metrics.get("scene_delta_e_in", 0):
            s.issues.append("Grading did not bring the scenes closer together")
        return [s]
    finally:
        env.close()
        shutil.rmtree(tmp, ignore_errors=True)


def t_motion_designer(crew, log):
    from ..integrations import remotion
    ag = crew["motion_designer"]
    out = []
    for t in ag.profile["tests"]:
        env = TestEnv("motion", title=t["text"], language="bn" if "title_bn" == t["name"] else "en")
        try:
            ctx = env.ctx(log=log)
            ctx.data["plan"] = {"W": 540, "H": 960, "fps": 30, "total": 6.0, "scenes": [{"start": 0, "dur": 6.0}]}
            ctx.project["scenes"] = [{"id": 1, "role": None, "action": "walk", "text": t["text"]}]
            if remotion.available():
                ctx.data["overlays"] = [{"kind": "title", "t0": 0, "fps": 30, "scale": float(ag.param("title_scale", 1.0)),
                                         "frames": ag.graphic(ctx, "TitleCard", t["text"], "", 1.5, 3)}]
            else:
                ctx.data["overlays"], ctx.data["builtin_title"] = [], True
            s = ag.evaluate(ctx)
            s.metrics["test"] = t["name"]
            out.append(s)
        except Exception as ex:
            out.append(Score(ag.id, 0, {"test": t["name"]}, [f"FAIL {type(ex).__name__}: {str(ex)[:200]}"], []))
        finally:
            env.close()
    return out


def t_sound_designer(crew, log):
    env, ctx, c = _planned_ctx(log, 'Tara walked to the fair.\nDadu: "Thank you, Tara!"\nTara jumped with joy.', 12)
    try:
        c["cgi_artist"].build_plan(ctx)
        c["video_editor"].edit(ctx)
        crew["sound_designer"].run(ctx)
        s = crew["sound_designer"].evaluate(ctx)
        s.metrics["test"] = "mix_levels"
        return [s]
    finally:
        env.close()


def t_video_editor(crew, log):
    """Edit + encode a 2-scene film from test frames, then check the delivery spec with ffprobe-style checks."""
    from ..modules import qa_export
    from .video_editor import encode, StudioCompositor
    ag = crew["video_editor"]
    tmp = Path(tempfile.mkdtemp(prefix="mas_edit_"))
    try:
        a, b = _frames_dir(tmp, 30), _frames_dir(tmp, 30, dark=True)
        plan = {"W": 270, "H": 480, "fps": 30, "quality": "draft", "total": 2.0, "subtitles": [], "narration": [], "events": [], "transitions": [],
                "scenes": [{"id": 1, "start": 0.0, "dur": 1.0, "tail": 0.2, "frames": 30, "out_dir": str(a), "transition": "cut", "post": [],
                            "action": "walk", "camera": "establish"},
                           {"id": 2, "start": 1.0, "dur": 1.0, "tail": 0.0, "frames": 30, "out_dir": str(b), "transition": "cut", "post": [],
                            "action": "run", "camera": "track_front"}]}
        wav = tmp / "a.wav"
        sf.write(str(wav), (0.1 * np.sin(np.arange(96000) * 2 * np.pi * 220 / 48000)).astype(np.float32), 48000)

        class C:
            quality = "draft"
            data = {"plan": plan}
            def save_plan(self, p): pass
            def save_json(self, n, o): pass
        ctx = C()
        ag.edit(ctx)
        comp = StudioCompositor(plan, 270, 480, 30, "en", "Test", "Golpo Gram", None, None, None, {"bloom": 0.1, "grain": 2}, [])
        mp4 = tmp / "t.mp4"
        from .resources import profile
        encode(comp, wav, mp4, find_ffmpeg(), profile().video_encoder, "draft")
        info = qa_export.probe(find_ffmpeg(), mp4)
        ok = {"h264": info.get("vcodec") == "h264", "yuv420p": info.get("pix_fmt") == "yuv420p", "size": (info.get("w"), info.get("h")) == (270, 480),
              "duration": abs(info.get("duration", 0) - 2.0) < 0.15, "aac": info.get("acodec") == "aac"}
        m = {"test": "encode_check", **ok, "transition_2": plan["scenes"][1]["transition"]}
        return [Score(ag.id, 100 * sum(ok.values()) / len(ok), m, [f"FAIL {k}" for k, v in ok.items() if not v], [])]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_quality_inspector(crew, log):
    """A test video with a known 1 s black gap and a 2 s frozen stretch: the inspector's scan must find both."""
    from ..integrations import cv_metrics
    tmp = Path(tempfile.mkdtemp(prefix="mas_qc_"))
    try:
        mp4 = tmp / "qc.mp4"
        ff = find_ffmpeg()
        r = run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=2",
                 "-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=1",
                 "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=0.04",
                 "-filter_complex", "[2:v]loop=loop=59:size=1:start=0,setpts=N/30/TB[f];[0:v][1:v][f]concat=n=3:v=1:a=0[v]",
                 "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-300:])
        scan = cv_metrics.scan_video(mp4, max_side=160)
        black_ok = any(2.0 <= t <= 3.05 for t in scan["black_seconds"])
        frozen_ok = scan["frozen_runs"] >= 1
        m = {"test": "black_frame_detect", "black_found": black_ok, "frozen_found": frozen_ok, "black_seconds": scan["black_seconds"][:3],
             "frozen_runs": scan["frozen_runs"]}
        return [Score("quality_inspector", 50 * black_ok + 50 * frozen_ok, m,
                      ([] if black_ok else ["FAIL black frames not detected"]) + ([] if frozen_ok else ["FAIL frozen picture not detected"]), [])]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


TESTS = {"director": t_director, "script_writer": t_script_writer, "storyboard_artist": t_storyboard_artist, "voice_artist": t_voice_artist,
         "animator": t_animator, "vfx_artist": t_vfx_artist, "cgi_artist": t_cgi_artist, "colorist": t_colorist,
         "motion_designer": t_motion_designer, "sound_designer": t_sound_designer, "video_editor": t_video_editor,
         "quality_inspector": t_quality_inspector}


def run_all(agents=None, full=False, log=print):
    from . import crew as make_crew
    quiet = lambda m: None
    crew = make_crew(quiet)
    agents = agents or AGENT_IDS
    results = {}
    t0 = time.time()
    for aid in agents:
        ts = time.time()
        log(f"== Testing {crew[aid].title} ==")
        try:
            scores = TESTS[aid](crew, quiet)
        except Exception as ex:
            scores = [Score(aid, 0, {"test": "crashed"}, [f"FAIL test crashed: {type(ex).__name__}: {str(ex)[:300]}"], [])]
            log(traceback.format_exc()[-1200:])
        overall = weighted([(s.score, 1) for s in scores])
        changes = []
        for s in scores:
            changes += crew[aid].learn(s, "evaluation")
        results[aid] = {"score": overall, "tests": [s.to_dict() for s in scores], "seconds": round(time.time() - ts, 1),
                        "param_changes": [{"param": a, "old": b, "new": c} for a, b, c in changes],
                        "suggestions": sorted({x for s in scores for x in s.suggestions})}
        for s in scores:
            log(f"  {s.metrics.get('test', '')}: {s.score:.0f}/100" + (f"  | {'; '.join(s.issues[:3])}" if s.issues else ""))
        for c in changes:
            log(f"  learned: {c[0]} {c[1]} -> {c[2]}")
    if full:
        log("== Full draft production (Director + all agents) ==")
        from .director import Director
        d = Director(log=quiet)
        folder = Path(tempfile.mkdtemp(prefix="mas_full_")) / "project"
        p, _ = d.new_project("Tara helps Dadu pick up mangoes, kindness, 12 seconds", folder)
        rep = d.make(p)
        results["full_production"] = {"score": rep["overall"], "status": rep["status"], "failed_stages": rep["failed_stages"],
                                      "agent_scores": {k: v["score"] for k, v in rep["scores"].items()}}
        log(f"  full production: {rep['overall']:.0f}/100, status {rep['status']}")
    rep = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "minutes": round((time.time() - t0) / 60, 1), "results": results,
           "passed": all(r["score"] >= 70 for k, r in results.items() if k != "full_production")}
    REPORTS.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe_io.write_json(REPORTS / f"eval_{stamp}.json", rep, root=AGENT_DATA)
    lines = [f"# Agent evaluation {rep['time']} ({rep['minutes']} min)", "", "| Agent | Score | Tests | Learned changes | Suggestions |", "|---|---|---|---|---|"]
    for aid, r in results.items():
        if aid == "full_production":
            continue
        tests = "; ".join(f"{t['metrics'].get('test', '')} {t['score']:.0f}" for t in r["tests"])
        ch = "; ".join(f"{c['param']} {c['old']}->{c['new']}" for c in r["param_changes"]) or "-"
        lines.append(f"| {crew[aid].title} | {r['score']:.0f} | {tests} | {ch} | {'; '.join(r['suggestions'])[:160] or '-'} |")
    issues = [(crew[aid].title, i) for aid, r in results.items() if aid != "full_production" for t in r["tests"] for i in t["issues"]]
    if issues:
        lines += ["", "## Issues found"] + [f"- {a}: {i}" for a, i in issues]
    if "full_production" in results:
        f = results["full_production"]
        lines += ["", f"## Full production: {f['score']:.0f}/100 ({f['status']})"] + [f"- {k}: {v:.0f}" for k, v in f["agent_scores"].items()]
    safe_io.write_text(REPORTS / f"eval_{stamp}.md", "\n".join(lines) + "\n", root=AGENT_DATA)
    safe_io.write_text(REPORTS / "latest.md", "\n".join(lines) + "\n", root=AGENT_DATA)
    log("\n".join(lines))
    rep["report"] = str(REPORTS / f"eval_{stamp}.md")
    return rep
