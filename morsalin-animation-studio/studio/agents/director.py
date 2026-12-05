"""Director: one prompt -> finished MP4. Writes the brief, delegates every stage to the 11 specialists, checks their
scores, retries cheap stages, gates the final render behind a preview, saves checkpoints and writes the report."""
import json, re, time, threading
from pathlib import Path
from .. import PROJECTS
from ..assets import list_assets, slug
from ..modules import story, render as render_mod
from ..project import Project
from ..tools import find_ffmpeg, run, stable_hash
from .base import Agent, Score, weighted
from .context import Ctx, STAGES, QUALITY_STAGES
from .script_writer import ScriptWriter
from .storyboard_artist import StoryboardArtist
from .cgi_artist import CGIArtist
from .animator import Animator
from .vfx_artist import VFXArtist
from .motion_designer import MotionDesigner
from .video_editor import VideoEditor
from .colorist import Colorist
from .voice_artist import VoiceArtist
from .sound_designer import SoundDesigner
from .quality_inspector import QualityInspector
from . import safe_io

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
BN_NAMES = {"তারা": "tara", "আরিফ": "arif", "দাদু": "dadu", "নানু": "nanu"}
LESSON_TITLE = {"en": {"kind": "Kindness", "share": "Sharing", "honest": "Honesty", "patient": "Patience"},
                "bn": {"kind": "দয়ার", "share": "ভাগ করে নেওয়ার", "honest": "সততার", "patient": "ধৈর্যের"}}
CHEAP_RETRY = {"script", "storyboard", "animation", "color", "sound", "editing"}


def parse_brief(prompt, characters=None):
    """Prompt (English or Bangla) -> production settings."""
    text = prompt.strip()
    low = text.lower()
    digits = text.translate(BN_DIGITS)
    bn = bool(re.search(r"[ঀ-৿]", text)) or bool(re.search(r"\b(bangla|bengali)\b", low))
    dur = 30
    m = re.search(r"(\d+(?:\.\d+)?)\s*-?\s*(?:min|mins|minute|minutes|মিনিট)(?![a-z])", digits, re.I)
    if m:
        dur = float(m.group(1)) * 60
    else:
        m = re.search(r"(\d+)\s*-?\s*(?:s|sec|secs|second|seconds|সেকেন্ড)(?![a-z])", digits, re.I)
        if m:
            dur = int(m.group(1))
    dur = int(max(10, min(180, dur)))
    style = "2d" if re.search(r"\b2\s?d\b|\bflat\b|drawing|২ডি|টুডি", low) else "3d"
    quality = "4k" if re.search(r"\b4k\b|2160", low) else "final"
    chars = characters if characters is not None else [c for c in list_assets("character")]
    found = []
    for c in chars:
        names = {c["name"].lower(), c["id"].lower()} | {bn_name for bn_name, cid in BN_NAMES.items() if cid == c["id"]}
        pos = min((low.find(n.lower()) for n in names if n and low.find(n.lower()) >= 0), default=-1)
        if pos >= 0:
            found.append((pos, c["id"]))
    found = [cid for _, cid in sorted(found)]
    hero = found[0] if found else "tara"
    friend = found[1] if len(found) > 1 else ("dadu" if hero != "dadu" else "tara")
    mood = "happy"
    for k, words in (("emotional", ["sad", "emotional", "দুঃখ"]), ("adventure", ["adventure", "brave", "অভিযান"]),
                     ("gentle", ["calm", "gentle", "bedtime", "sleep", "ঘুম"])):
        if any(w in low for w in words):
            mood = k
    lesson = story.lesson_kind(text)
    lang = "bn" if bn else "en"
    names = {c["id"]: (c.get("name_bn") or c["name"]) if bn else c["name"] for c in chars}
    q = re.search(r"[\"“']([^\"”']{3,60})[\"”']", text)
    if q:
        title = q.group(1).strip()
    elif lang == "bn":
        title = f"{names.get(hero, hero)} আর {names.get(friend, friend)}: {LESSON_TITLE['bn'][lesson]} গল্প"
    else:
        title = f"{names.get(hero, hero)} and {names.get(friend, friend)}: A Story of {LESSON_TITLE['en'][lesson]}"
    lines = [l for l in text.splitlines() if l.strip()]
    mode = "script" if len(lines) >= 3 else "idea"
    return {"title": title, "language": lang, "duration": dur, "style": style, "quality": quality, "hero": hero, "friend": friend,
            "music_mood": mood, "lesson": lesson, "story_mode": mode, "story_text": text, "seed": int(stable_hash(text)[:6], 16) % 997 + 3,
            "narrator_voice": "bn-BD-NabanitaNeural" if bn else "en-US-AnaNeural"}


class Director(Agent):
    id = "director"
    title = "Director"

    def __init__(self, log=print, progress=None, comfy=None, hp=None):
        super().__init__(log)
        self.progress = progress
        self.comfy = comfy
        self.hp = hp
        self.crew = {a.id: a for a in (ScriptWriter(log), StoryboardArtist(log), CGIArtist(log), Animator(log), VFXArtist(log),
                                       MotionDesigner(log), VideoEditor(log), Colorist(log), VoiceArtist(log), SoundDesigner(log),
                                       QualityInspector(log))}

    # ------------------------------------------------------------------ project creation
    def new_project(self, prompt, folder=None, **over):
        b = parse_brief(prompt)
        b.update({k: v for k, v in over.items() if v is not None})
        folder = Path(folder) if folder else PROJECTS / slug(b["title"])
        if (folder / "project.json").exists():
            p = Project.load(folder)
            self.log(f"Project already exists: resuming {folder}")
            return p, b
        data = {k: b[k] for k in ("title", "language", "duration", "style", "hero", "friend", "music_mood", "story_mode", "story_text",
                                  "seed", "narrator_voice")}
        data["prompt"] = prompt
        data["target_quality"] = b["quality"]
        p = Project(data, folder)
        p.save()
        return p, b

    # ------------------------------------------------------------------ running
    def make(self, project, quality=None, approve=False, cancel=None):
        """Run the pipeline. Without approve: preview quality, then stop for approval. With approve: final quality."""
        p = project
        target = p.get("target_quality", "final")
        if quality is None:
            quality = target if (approve or self.param("auto_final", False)) else self.param("preview_quality", "draft")
        ctx = Ctx(p, quality, self.log_fn, self.progress, cancel or threading.Event(), self.hp, self.comfy)
        ctx.data["tail"] = float(self.crew["video_editor"].param("transition_seconds", 0.34))
        ctx.state["status"] = f"running {quality}"
        ctx.state.setdefault("brief", {k: p.get(k) for k in ("title", "language", "duration", "style", "hero", "friend", "music_mood")})
        ctx.save_state()
        t0 = time.time()
        failed = []
        for st in STAGES:
            if ctx.cancel.is_set():
                break
            # "assets" always runs: it is cheap (cached sheet) and loads the layout and character recipes later stages need
            if st not in QUALITY_STAGES and st != "assets" and ctx.done(st) and (st != "script" or p["scenes"]):
                self.log(f"Stage '{st}' already done (checkpoint).")
                if st == "script":
                    ctx.data["scenes"] = p["scenes"]
                continue
            ctx.progress("stage", STAGES.index(st) / len(STAGES), st)
            self.log(f"--- Stage: {st} ({ctx.quality}) ---")
            ok = self.stage(ctx, st)
            if not ok:
                failed.append(st)
            if st == "qa" and not ok:
                self.fix_from_qa(ctx)
        if ctx.cancel.is_set():
            ctx.state["status"] = "cancelled (run again to resume)"
        elif failed:
            ctx.state["status"] = "finished with problems"
        else:
            ctx.state["status"] = "awaiting approval" if quality != target else "done"
        report = self.report(ctx, failed, time.time() - t0)
        ctx.state["history"].append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "quality": quality, "failed": failed,
                                     "scores": {k: v.score for k, v in ctx.scores.items()}})
        ctx.save_state()
        for aid, sc in ctx.scores.items():          # learning for next time
            ag = self.crew.get(aid, self)
            changes = ag.learn(sc, p["title"])
            for prm, old, new in changes:
                self.log(f"Learned: {ag.title} {prm} {old} -> {new}")
        self.learn(Score(self.id, report["overall"], {"failed_stages": len(failed)}), p["title"])
        return report

    def score(self, ctx, aid):
        ag = self.crew[aid]
        try:
            sc = ag.evaluate(ctx)
        except Exception as ex:
            sc = Score(aid, 0, {}, [f"FAIL evaluation crashed: {type(ex).__name__}: {str(ex)[:160]}"], [])
        ctx.scores[aid] = sc
        self.log(f"Score {ag.title}: {sc.score:.0f}/100" + (f" | {'; '.join(sc.issues[:3])}" if sc.issues else ""))
        return sc

    def stage(self, ctx, st):
        c = self.crew
        p = ctx.project
        retries = int(self.param("max_agent_retries", 1))
        jobs = {
            "idea": (lambda: None, []),
            "script": (lambda: c["script_writer"].run(ctx), ["script_writer"]),
            "storyboard": (lambda: c["storyboard_artist"].run(ctx), ["storyboard_artist"]),
            "assets": (lambda: c["cgi_artist"].assets(ctx), []),
            "voice": (lambda: c["voice_artist"].record(ctx), []),
            "animation": (lambda: c["animator"].run(ctx), ["animator"]),
            "cgi": (lambda: c["cgi_artist"].cgi(ctx), []),
            "vfx": (lambda: c["vfx_artist"].run(ctx), []),
            "render": (lambda: (c["cgi_artist"].build_plan(ctx), c["cgi_artist"].render(ctx)), ["cgi_artist"]),
            "editing": (lambda: (c["video_editor"].edit(ctx), c["motion_designer"].run(ctx)), ["motion_designer"]),
            "color": (lambda: c["colorist"].run(ctx), ["colorist"]),
            "voiceover": (lambda: c["voice_artist"].verify(ctx), ["voice_artist"]),
            "sound": (lambda: c["sound_designer"].run(ctx), []),
            "qa": (lambda: self.qa(ctx), ["video_editor", "vfx_artist", "sound_designer", "quality_inspector"]),
            "export": (lambda: c["video_editor"].export(ctx), []),
        }
        fn, judges = jobs[st]
        for attempt in range(retries + 1):
            try:
                fn()
            except render_mod.Cancelled:
                raise
            except Exception as ex:
                self.log(f"Stage '{st}' failed: {type(ex).__name__}: {ex}")
                ctx.state["stages"][ctx.stage_key(st)] = {"done": False, "error": f"{type(ex).__name__}: {str(ex)[:400]}"}
                ctx.save_state()
                return False
            scores = [self.score(ctx, a) for a in judges]
            bad = [s for s in scores if not s.passed]
            if not bad or st not in CHEAP_RETRY or attempt == retries:
                break
            changed = []
            for s in bad:
                changed += self.crew[s.agent].learn(s, p["title"])
            if not changed:
                break
            self.log(f"Redoing '{st}' with adjusted settings: {changed}")
        main = scores[0] if scores else None
        ctx.mark(st, main)
        return all(s.passed or not any(i.startswith("FAIL") for i in s.issues) for s in scores)

    def qa(self, ctx):
        c = self.crew
        master = ctx.data.get("master")
        if not master or not Path(master).exists():
            c["video_editor"].master(ctx)
        c["quality_inspector"].inspect(ctx)

    def fix_from_qa(self, ctx):
        """One automatic repair round for problems that are cheap to fix (grade, mix, finishing), then re-inspect."""
        rep = ctx.data.get("qa_report") or {}
        agents = {r["agent"] for r in rep.get("routes", [])}
        fixable = agents & {"colorist", "sound_designer", "vfx_artist"}
        if not fixable:
            return
        changed = []
        for aid in fixable:
            if aid in ctx.scores:
                changed += self.crew[aid].learn(ctx.scores[aid], ctx.project["title"])
        if not changed:
            return
        self.log(f"QA repair round: {sorted(fixable)} with {changed}")
        if "colorist" in fixable:
            self.crew["colorist"].run(ctx)
        if "vfx_artist" in fixable:
            ctx.data["finish"] = {k: float(self.crew["vfx_artist"].param(k)) for k in ("bloom", "grain", "light_leak", "vignette")}
        if "sound_designer" in fixable:
            self.crew["sound_designer"].run(ctx)
        ctx.data.pop("master", None)
        self.stage(ctx, "qa")

    # ------------------------------------------------------------------ report
    def contact_sheet(self, ctx):
        mp4 = ctx.data.get("exports", {}).get("mp4") or ctx.data.get("master")
        if not mp4 or not Path(mp4).exists():
            return None
        out = ctx.project.output / f"contact_{ctx.quality}.png"
        tmp = ctx.project.cache / "contact.png"
        total = ctx.data["plan"]["total"]
        r = run([find_ffmpeg(), "-v", "error", "-y", "-i", str(mp4), "-vf", f"fps={12 / total:.4f},scale=216:384,tile=6x2", "-frames:v", "1", str(tmp)],
                capture_output=True)
        if tmp.exists():
            safe_io.place_file(tmp, out, root=ctx.project.folder, move=True)
            return str(out)
        return None

    def report(self, ctx, failed, seconds):
        p = ctx.project
        sheet = self.contact_sheet(ctx)
        scores = {aid: s.to_dict() for aid, s in ctx.scores.items()}
        overall = weighted([(s.score, 1) for s in ctx.scores.values()]) if ctx.scores else 0
        from .integrations_status import summary
        rep = {"project": str(p.folder), "title": p["title"], "quality": ctx.quality, "status": ctx.state["status"],
               "minutes": round(seconds / 60, 1), "overall": overall, "failed_stages": failed, "scores": scores,
               "exports": ctx.data.get("exports", {}), "contact_sheet": sheet, "tools": summary(),
               "hardware": {k: getattr(ctx.hp, k) for k in ("gpu", "vram_gb", "ram_total_gb", "video_encoder", "render_jobs_final", "low_vram")},
               "next": ("Check the preview, then approve: python -m studio.agents approve " + str(p.folder))
               if ctx.state["status"] == "awaiting approval" else ""}
        ctx.save_json(f"agent_report_{ctx.quality}.json", rep)
        lines = [f"# {p['title']} ({ctx.quality})", "", f"Status: **{rep['status']}** in {rep['minutes']} min. Overall score {overall:.0f}/100.", "",
                 "| Agent | Score | Issues |", "|---|---|---|"]
        for aid, s in ctx.scores.items():
            lines.append(f"| {self.crew[aid].title} | {s.score:.0f} | {'; '.join(s.issues[:3]) or '-'} |")
        if failed:
            lines += ["", "Failed stages: " + ", ".join(failed)]
        miss = [f"{k}: {v['detail']}" for k, v in rep["tools"].items() if not v["ok"]]
        if miss:
            lines += ["", "Missing or unavailable tools:"] + [f"- {x}" for x in miss]
        if rep["exports"]:
            lines += ["", "Files:"] + [f"- {k}: {v}" for k, v in rep["exports"].items()]
        if rep["next"]:
            lines += ["", "Next: " + rep["next"], "", "বাংলায়: প্রিভিউ তৈরি হয়েছে। দেখে ঠিক থাকলে approve দিন, তারপর ফাইনাল ভিডিও রেন্ডার হবে।"]
        safe_io.write_text(p.output / f"agent_report_{ctx.quality}.md", "\n".join(lines) + "\n", root=p.folder)
        self.log("\n".join(lines))
        return rep

    def evaluate(self, ctx):
        return Score(self.id, weighted([(s.score, 1) for s in ctx.scores.values()]) if ctx.scores else 0, {}, [], [])
