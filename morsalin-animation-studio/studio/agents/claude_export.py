"""Write the 12 agents as Claude Code subagents (.claude/agents/mas-<id>.md) from the same knowledge base,
so Morsalin can also ask Claude Code for "the Colorist" or "the Director" and get the same rules and learned lessons."""
import json
from pathlib import Path
from .base import KB, AGENT_DATA
from . import AGENT_IDS, safe_io

REPO = Path(__file__).resolve().parents[3]

DESCRIPTIONS = {
    "director": "Morsalin AI VFX Studio Director. Use to turn one video prompt into a finished MP4: writes the brief and runs "
                "python -m studio.agents make/approve, reads agent scores and reports.",
    "script_writer": "Writes or fixes short kids' story scripts (English/Bangla) for the studio, one line per scene, fitted to the speech rate.",
    "storyboard_artist": "Plans shots and cameras per scene and checks the storyboard sheet for variety and 9:16 composition.",
    "cgi_artist": "Blender Python API specialist: characters, environments, cameras, 2D/3D style, render settings for the RTX 3060 Ti.",
    "animator": "Character animation and lip sync specialist for the studio's animation module.",
    "vfx_artist": "Particles, time effects and the OpenCV finishing pass (bloom, grain, light leak).",
    "motion_designer": "Remotion titles, name labels and lesson cards in English and Bangla.",
    "video_editor": "Pacing, transitions, overlays, subtitles, end card and FFmpeg/NVENC export (1080p, optional 4K).",
    "colorist": "Measured colour grading and shot matching with OpenCV (Lab), per scene.",
    "voice_artist": "Edge TTS / Piper / Kokoro voices in English and Bangla, Whisper verification.",
    "sound_designer": "Music bed, SFX, ambience, ducking and -14 LUFS mastering.",
    "quality_inspector": "Broadcast-style QC of a finished studio video with FFmpeg, OpenCV and Whisper; routes issues to agents.",
}


def render_agent(aid):
    d = KB / aid
    prof = json.loads((d / "profile.json").read_text(encoding="utf-8"))
    body = (d / "instructions.md").read_text(encoding="utf-8").strip()
    am = AGENT_DATA / aid / "amendments.md"
    if am.exists() and am.read_text(encoding="utf-8").strip():
        body += "\n\n## Learned from test results\n" + am.read_text(encoding="utf-8").strip()
    body += "\n\n" + (d / "knowledge.md").read_text(encoding="utf-8").strip()
    body += "\n\n## Skills\n" + "\n".join(f"- {s}" for s in prof["skills"])
    body += "\n\n## Tools\n" + ", ".join(prof["tools"])
    body += "\n\n## Workflows\n" + "\n".join(f"- {k}: {' -> '.join(v)}" for k, v in prof["workflows"].items())
    body += ("\n\n## Code\nmorsalin-animation-studio/studio/agents/" + aid + ".py; knowledge base in studio/agents/kb/" + aid +
             "/; shared rules in studio/agents/kb/_shared_rules.md. Test and score with: python -m studio.agents evaluate --agents " + aid)
    head = f"---\nname: mas-{aid.replace('_', '-')}\ndescription: {DESCRIPTIONS[aid]}\ntools: Read, Write, Edit, Bash, Glob, Grep\n---\n\n"
    return head + body + "\n"


def export(out_dir=None):
    out = Path(out_dir) if out_dir else REPO / ".claude" / "agents"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for aid in AGENT_IDS:
        p = out / f"mas-{aid.replace('_', '-')}.md"
        safe_io.write_text(p, render_agent(aid), root=out.parent)
        written.append(str(p))
    return written
