"""Shared production state passed from agent to agent, with on-disk checkpoints (resume after a crash)."""
import json, threading, time
from pathlib import Path
from ..pipeline import Pipeline
from . import safe_io
from .resources import ResourceManager, profile

STAGES = ["idea", "script", "storyboard", "assets", "voice", "animation", "cgi", "vfx", "render", "editing", "color",
          "voiceover", "sound", "qa", "export"]
# stages whose output depends on the render quality (redone for the final after the preview was approved)
QUALITY_STAGES = ["voice", "animation", "cgi", "vfx", "render", "editing", "color", "voiceover", "sound", "qa", "export"]


class Ctx:
    def __init__(self, project, quality="draft", log=print, progress=None, cancel=None, hp=None, comfy=None):
        self.project = project
        self.quality = quality
        self.log = log
        self.progress = progress or (lambda stage, frac, msg="": None)
        self.cancel = cancel or threading.Event()
        self.hp = hp or profile()
        self.comfy = comfy
        self.rm = ResourceManager(self.hp, log, comfy)
        self.pl = Pipeline(project, log, self.progress, self.cancel)
        self.data = {}            # in-memory results of this run (scenes, voice info, animation, plan, grade...)
        self.scores = {}          # agent id -> Score
        self.state = self._load_state()

    # ------------------------------------------------------------------ checkpoints
    @property
    def state_path(self):
        return self.project.folder / "agents" / "state.json"

    def _load_state(self):
        p = self.state_path
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return {"stages": {}, "status": "new", "history": []}

    def save_state(self):
        self.project.save()
        safe_io.write_json(self.state_path, self.state, root=self.project.folder)

    def stage_key(self, stage):
        return f"{stage}@{self.quality}" if stage in QUALITY_STAGES else stage

    def done(self, stage):
        return self.state["stages"].get(self.stage_key(stage), {}).get("done", False)

    def mark(self, stage, score=None, **extra):
        rec = {"done": True, "time": time.strftime("%Y-%m-%d %H:%M:%S"), **extra}
        if score is not None:
            rec["score"] = score.score
            rec["passed"] = score.passed
            rec["issues"] = score.issues[:8]
        self.state["stages"][self.stage_key(stage)] = rec
        self.save_state()

    def reset_from(self, stage):
        """Forget a stage and everything after it for the current quality (used by retries)."""
        i = STAGES.index(stage)
        for s in STAGES[i:]:
            self.state["stages"].pop(self.stage_key(s), None)
        self.save_state()

    # ------------------------------------------------------------------ files
    @property
    def plan_path(self):
        return self.project.output / f"agent_plan_{self.quality}.json"

    def save_plan(self, plan):
        safe_io.write_json(self.plan_path, plan, root=self.project.folder, indent=None)

    def load_plan(self):
        return json.loads(self.plan_path.read_text(encoding="utf-8")) if self.plan_path.exists() else None

    def save_json(self, name, obj):
        safe_io.write_json(self.project.output / name, obj, root=self.project.folder)

    def load_json(self, name, default=None):
        p = self.project.output / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
