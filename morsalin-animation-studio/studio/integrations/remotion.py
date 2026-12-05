"""Remotion (React motion graphics) -> transparent PNG frames that the Video Editor lays over the film.

Compositions (studio/integrations/remotion/src): TitleCard, LowerThird, LessonCard. Fonts come from assets/fonts.
Setup once:  cd studio/integrations/remotion && npm install
Remotion's own license is free for individuals and small teams.
"""
import json, os, platform, shutil, subprocess
from pathlib import Path
from .. import ASSETS
from ..tools import run

PROJECT = Path(__file__).resolve().parent / "remotion"


def npx():
    return shutil.which("npx.cmd" if platform.system() == "Windows" else "npx") or shutil.which("npx")


def browser():
    """A Chrome/Chromium to drive (Remotion downloads its own when none is given)."""
    for p in (os.environ.get("REMOTION_BROWSER", ""), "/opt/pw-browsers/chromium", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if p and Path(p).exists():
            if Path(p).is_dir():
                for c in Path(p).glob("chrome-linux*/chrome"):
                    return str(c)
                continue
            return p
    return ""


def available():
    return bool(npx()) and (PROJECT / "node_modules" / "remotion").exists()


def render(composition, props, out_dir, timeout=900):
    """Render a composition as RGBA PNG frames into out_dir (element-XX.png). Returns the sorted frame list."""
    if not available():
        raise RuntimeError("Remotion is not installed: run 'npm install' in studio/integrations/remotion (needs Node.js 18+)")
    out_dir = Path(out_dir).resolve()          # Remotion runs in its own folder: a relative path would land there
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("element-*.png"):
        f.unlink()
    errors = []
    for attempt, (conc, log) in enumerate([("2", "error"), ("1", "verbose")]):   # a second, gentler try with a full log
        cmd = [npx(), "remotion", "render", "src/index.ts", composition, str(out_dir), "--sequence", "--image-format=png",
               f"--public-dir={ASSETS / 'fonts'}", f"--props={json.dumps(props, ensure_ascii=False)}", f"--log={log}", f"--concurrency={conc}"]
        b = browser()
        if b:
            cmd.append(f"--browser-executable={b}")
        try:
            p = run(cmd, cwd=str(PROJECT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            code, text = p.returncode, (p.stderr or "") + (p.stdout or "")
        except Exception as ex:          # timeout or npx missing
            code, text = -1, f"{type(ex).__name__}: {ex}"
        frames = sorted(out_dir.glob("element-*.png"))
        if code == 0 and frames:
            return [str(f) for f in frames]
        (out_dir / f"remotion_error_{attempt + 1}.log").write_text(text, encoding="utf-8")
        errors.append(f"try {attempt + 1}: exit {code}, {len(frames)} frames, {text.strip()[-400:] or 'no output'}")
    raise RuntimeError("Remotion render failed: " + " | ".join(errors))
