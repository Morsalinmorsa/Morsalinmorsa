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
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("element-*.png"):
        f.unlink()
    cmd = [npx(), "remotion", "render", "src/index.ts", composition, str(out_dir), "--sequence", "--image-format=png",
           f"--public-dir={ASSETS / 'fonts'}", f"--props={json.dumps(props, ensure_ascii=False)}", "--log=error", "--concurrency=2"]
    b = browser()
    if b:
        cmd.append(f"--browser-executable={b}")
    p = run(cmd, cwd=str(PROJECT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    frames = sorted(out_dir.glob("element-*.png"))
    if p.returncode != 0 or not frames:
        raise RuntimeError("Remotion render failed: " + (p.stderr or p.stdout or "")[-800:])
    return [str(f) for f in frames]
