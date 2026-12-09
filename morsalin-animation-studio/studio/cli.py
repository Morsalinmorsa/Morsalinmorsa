"""Command line: make videos without the window.

  python -m studio.cli demo                       render the 30 s demo story
  python -m studio.cli new "My Title" story.txt   create a project from a story file (script mode)
  python -m studio.cli idea "My Title" "a kitten helps a bear, teach kindness" --duration 45
  python -m studio.cli render projects/my_title [--preview]
  python -m studio.cli storyboard projects/my_title
  python -m studio.cli doctor                     check installed software
"""
import argparse, sys
from pathlib import Path
from . import ROOT
from .project import Project, QUALITY
from .pipeline import Pipeline


def log(msg):
    print(msg, flush=True)


_last = {}


def progress(stage, frac, msg=""):
    k = (stage, int(frac * 20))
    if _last.get(stage) != k:
        _last[stage] = k
        print(f"[{stage:7s}] {frac * 100:5.1f}%  {msg}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="studio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--preview", action="store_true")
    d.add_argument("--quality", choices=list(QUALITY), default="")
    d.add_argument("--jobs", type=int, default=1)
    d.add_argument("--render-scale", type=float, default=1.0)
    for name in ("new", "idea"):
        n = sub.add_parser(name)
        n.add_argument("title")
        n.add_argument("text")
        n.add_argument("--duration", type=int, default=30)
        n.add_argument("--language", default="en", choices=["en", "bn"])
        n.add_argument("--hero", default="tara")
        n.add_argument("--friend", default="dadu")
        n.add_argument("--environment", default="sunny_village")
        n.add_argument("--voice-engine", default="auto", choices=["auto", "edge", "piper", "kokoro"])
        n.add_argument("--narrator", default="")
        n.add_argument("--music", default="happy")
    pr = sub.add_parser("produce", help="story -> finished MP4 in one command (script, storyboard, voices, animation, "
                                            "camera, lighting, render, VFX, edit, mix, subtitles, QA, export)")
    pr.add_argument("story", help="a story file (one line per scene) or an idea in quotes")
    pr.add_argument("--title", default="")
    pr.add_argument("--hero", default="sky")
    pr.add_argument("--friend", default="morsy")
    pr.add_argument("--environment", default="sunny_village")
    pr.add_argument("--duration", type=int, default=30)
    pr.add_argument("--language", default="en", choices=["en", "bn"])
    pr.add_argument("--voice-engine", default="auto", choices=["auto", "edge", "piper", "kokoro"])
    pr.add_argument("--narrator", default="")
    pr.add_argument("--narrator-style", default="normal", choices=["normal", "deep"])
    pr.add_argument("--music", default="happy")
    pr.add_argument("--quality", default="final", choices=list(QUALITY))
    pr.add_argument("--preview-first", action="store_true", help="render a fast preview first, then the chosen quality")
    pr.add_argument("--jobs", type=int, default=2, help="Blender processes in parallel")
    pr.add_argument("--render-scale", type=float, default=1.0)
    pr.add_argument("--fps", type=int, default=30)
    r = sub.add_parser("render")
    r.add_argument("project")
    r.add_argument("--preview", action="store_true")
    r.add_argument("--quality", choices=list(QUALITY), default="")
    r.add_argument("--jobs", type=int, default=0)
    sb = sub.add_parser("storyboard")
    sb.add_argument("project")
    sb.add_argument("--stills", action="store_true")
    sub.add_parser("doctor")
    a = ap.parse_args(argv)
    if a.cmd == "doctor":
        from .doctor import main as dm
        return dm()
    if a.cmd == "demo":
        p = Project({"title": "Tara and the Rolling Mangoes", "story_text": (ROOT / "examples" / "demo_story.txt").read_text(encoding="utf-8"),
                     "duration": 30, "voice_engine": "auto", "narrator_voice": "en-US-AnaNeural", "parallel_jobs": a.jobs,
                     "render_scale": a.render_scale}, ROOT / "projects" / "demo")
        p.save()
        pl = Pipeline(p, log, progress)
        pl.generate_scenes()
        mp4, rep = pl.run_all(a.quality or ("preview" if a.preview else "final"))
        return 0 if rep["ok"] else 2
    if a.cmd in ("new", "idea"):
        txt = Path(a.text).read_text(encoding="utf-8") if a.cmd == "new" and Path(a.text).exists() else a.text
        nv = a.narrator or ("bn-BD-NabanitaNeural" if a.language == "bn" else "en-US-AnaNeural")
        p = Project({"title": a.title, "story_text": txt, "story_mode": "script" if a.cmd == "new" else "idea", "duration": a.duration,
                     "language": a.language, "hero": a.hero, "friend": a.friend, "environment": a.environment,
                     "voice_engine": a.voice_engine, "narrator_voice": nv, "music_mood": a.music})
        Pipeline(p, log, progress).generate_scenes()
        for s in p["scenes"]:
            log(f"  {s['id']:2d}. [{s['action']:9s} {s['camera']:11s}] {(s['speaker'] + ': ') if s['speaker'] else ''}{s['text']}")
        log(f"Saved {p.folder / 'project.json'}  ->  python -m studio.cli render {p.folder}")
        return 0
    if a.cmd == "produce":
        src = Path(a.story)
        txt = src.read_text(encoding="utf-8") if src.exists() else a.story
        mode = "script" if len([l for l in txt.splitlines() if l.strip()]) >= 3 else "idea"
        title = a.title or (src.stem.replace("_", " ").title() if src.exists() else txt[:40])
        nv = a.narrator or ("bn-BD-NabanitaNeural" if a.language == "bn" else ("am_onyx" if a.narrator_style == "deep" else "en-US-AnaNeural"))
        p = Project({"title": title, "story_text": txt, "story_mode": mode, "duration": a.duration, "language": a.language,
                     "hero": a.hero, "friend": a.friend, "environment": a.environment, "voice_engine": a.voice_engine,
                     "narrator_voice": nv, "narrator_style": a.narrator_style, "music_mood": a.music,
                     "parallel_jobs": a.jobs, "render_scale": a.render_scale, "fps": a.fps})
        p.save()
        pl = Pipeline(p, log, progress)
        pl.generate_scenes()
        for s in p["scenes"]:
            log(f"  {s['id']:2d}. [{s['action']:9s} {s['camera']:9s} {s['expr_hero']}/{s['expr_friend']}] "
                f"{(s['speaker'] + ': ') if s['speaker'] else ''}{s['text']}")
        rep = {"ok": True}
        if a.preview_first and a.quality != "preview":
            mp4, rep = pl.run_all("preview")
            log(f"Preview ready: {mp4}")
        mp4, rep = pl.run_all(a.quality)
        log(f"Production timeline: {p.output / f'production_timeline_{a.quality}.json'}")
        return 0 if rep["ok"] else 2
    if a.cmd == "render":
        p = Project.load(a.project)
        if a.jobs:
            p["parallel_jobs"] = a.jobs
        mp4, rep = Pipeline(p, log, progress).run_all(a.quality or ("preview" if a.preview else "final"))
        return 0 if rep["ok"] else 2
    if a.cmd == "storyboard":
        p = Project.load(a.project)
        pl = Pipeline(p, log, progress)
        out = pl.storyboard_stills() if a.stills else pl.make_storyboard()
        log(f"Storyboard: {out}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
