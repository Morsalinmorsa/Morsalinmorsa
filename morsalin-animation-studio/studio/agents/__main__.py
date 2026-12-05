import argparse, json, sys
from pathlib import Path


def log(msg):
    print(msg, flush=True)


_last = {}


def progress(stage, frac, msg=""):
    k = (stage, int(frac * 10))
    if _last.get(stage) != k:
        _last[stage] = k
        print(f"[{stage:7s}] {frac * 100:5.1f}%  {msg}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m studio.agents", description="Morsalin AI VFX Studio: one prompt -> finished video")
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make", help="prompt -> preview video (then approve for the final)")
    mk.add_argument("prompt")
    mk.add_argument("--folder")
    mk.add_argument("--final", action="store_true", help="skip the preview gate and render the final directly")
    mk.add_argument("--quality", choices=["draft", "preview", "final", "4k"])
    mk.add_argument("--duration", type=int)
    mk.add_argument("--style", choices=["3d", "2d"])
    mk.add_argument("--language", choices=["en", "bn"])
    mk.add_argument("--voice-engine", choices=["auto", "edge", "piper", "kokoro"])
    for name in ("approve", "resume", "status"):
        s = sub.add_parser(name)
        s.add_argument("project")
        if name == "approve":
            s.add_argument("--4k", dest="fourk", action="store_true", help="also make a 4K version")
        if name == "resume":
            s.add_argument("--quality", choices=["draft", "preview", "final", "4k"])
    sub.add_parser("hardware")
    sub.add_parser("tools")
    ev = sub.add_parser("evaluate", help="run the agents' test projects and score their real output")
    ev.add_argument("--agents", nargs="*")
    ev.add_argument("--full", action="store_true", help="also run the full draft production test")
    ex = sub.add_parser("export-claude-agents", help="write .claude/agents/*.md (subagents for Claude Code) from the knowledge base")
    ex.add_argument("--out", default="")
    a = ap.parse_args(argv)

    if a.cmd == "hardware":
        from .resources import profile, report_text
        print(report_text(profile()))
        return 0
    if a.cmd == "tools":
        from .integrations_status import summary
        for k, v in summary().items():
            print(f"{'OK     ' if v['ok'] else 'MISSING'} {k:9s} {v['detail']}")
        return 0
    if a.cmd == "evaluate":
        from .evaluate import run_all
        rep = run_all(a.agents, full=a.full, log=log)
        return 0 if rep["passed"] else 2
    if a.cmd == "export-claude-agents":
        from .claude_export import export
        for p in export(a.out or None):
            print("wrote", p)
        return 0

    from ..project import Project
    from .director import Director
    d = Director(log, progress)
    if a.cmd == "make":
        over = {"duration": a.duration, "style": a.style, "language": a.language}
        p, brief = d.new_project(a.prompt, a.folder, **over)
        if a.voice_engine:
            p["voice_engine"] = a.voice_engine
            p.save()
        log("Brief: " + json.dumps(brief, ensure_ascii=False))
        rep = d.make(p, quality=a.quality, approve=a.final)
    elif a.cmd == "approve":
        p = Project.load(a.project)
        if a.fourk:
            p["upscale_4k"] = True
            p.save()
        rep = d.make(p, approve=True)
    elif a.cmd == "resume":
        p = Project.load(a.project)
        st = json.loads((p.folder / "agents" / "state.json").read_text(encoding="utf-8")) if (p.folder / "agents" / "state.json").exists() else {}
        status = st.get("status", "")
        q = a.quality or (status.replace("running ", "") if status.startswith("running") else None) or \
            next((h["quality"] for h in reversed(st.get("history", []))), None)     # an interrupted run continues at its own quality
        rep = d.make(p, quality=q)
    else:  # status
        p = Path(a.project) / "agents" / "state.json"
        print(p.read_text(encoding="utf-8") if p.exists() else "No agent state yet.")
        return 0
    return 0 if rep["status"] in ("done", "awaiting approval") else 2


if __name__ == "__main__":
    sys.exit(main())
