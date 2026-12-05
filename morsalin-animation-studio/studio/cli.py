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
from .project import Project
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
    d.add_argument("--quality", choices=["draft", "preview", "final", "4k"], default="")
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
    r = sub.add_parser("render")
    r.add_argument("project")
    r.add_argument("--preview", action="store_true")
    r.add_argument("--quality", choices=["draft", "preview", "final", "4k"], default="")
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
