"""A project = story + settings + generated scenes, saved as projects/<name>/project.json."""
import copy, json
from pathlib import Path
from . import PROJECTS, VERSION
from .assets import slug, get_asset

QUALITY = {
    "draft": {"out": (540, 960), "render": (270, 480), "samples": 1, "motion_blur": False, "label": "Draft animatic (fast check)"},
    # name: output size, render size, eevee samples, motion blur, fps
    "preview": {"out": (720, 1280), "render": (720, 1280), "samples": 4, "motion_blur": False, "label": "Fast preview 720p"},
    "final": {"out": (1080, 1920), "render": (1080, 1920), "samples": 16, "motion_blur": True, "label": "Final 1080p"},
    "4k": {"out": (2160, 3840), "render": (2160, 3840), "samples": 16, "motion_blur": True, "label": "Final 4K (slow, optional)"},
    "landscape_preview": {"out": (1280, 720), "render": (1280, 720), "samples": 4, "motion_blur": False, "label": "Landscape 16:9 preview 720p"},
    "landscape": {"out": (1920, 1080), "render": (1920, 1080), "samples": 16, "motion_blur": True, "label": "Landscape 16:9 1080p (YouTube)"},
    "high": {"out": (1080, 1920), "render": (1080, 1920), "samples": 64, "motion_blur": True, "label": "High quality 1080p (64 samples, GPU)"},
}

DEFAULTS = {
    "version": VERSION,
    "title": "My Story",
    "story_text": "",
    "story_mode": "script",        # "script" = use my text, "idea" = write a story from my idea
    "language": "en",              # en | bn
    "duration": 30,                # target seconds
    "fps": 30,
    "voice_engine": "auto",        # auto | edge | piper | kokoro
    "narrator_voice": "en-US-AnaNeural",
    "music_mood": "happy",         # happy | gentle | adventure | emotional | none
    "music_file": "",              # optional own music from the asset library
    "music_volume": 0.30,
    "hero": "tara",
    "friend": "dadu",
    "environment": "sunny_village",
    "quality": "final",
    "render_scale": 1.0,           # <1 renders smaller frames and upscales (slow PCs)
    "engine": "EEVEE",             # EEVEE | CYCLES
    "style": "3d",                 # 3d (toon characters in a 3D world) | 2d (flat colours, thick ink, flat camera)
    "cycles_samples": 64,
    "parallel_jobs": 1,
    "blender_path": "",
    "dof": True,
    "subtitles": True,
    "whisper_align": False,        # use Whisper for word timings when the voice engine gives none (downloads a model once)
    "credit": "",
    "emotion_voice": True,         # voice delivery follows the character's emotion (faster when angry, slower when sad)
    "narrator_style": "normal",    # normal | deep (deep cinematic male narration)
    "three_point": True,           # three-point character lighting (key, fill, rim) on every shot
    "channel": "Golpo Gram",
    "seed": 7,
    "scenes": [],
    "assets": {},                  # snapshot of the character/environment JSON used (keeps old projects reproducible)
}


class Project:
    def __init__(self, data=None, folder=None):
        self.data = copy.deepcopy(DEFAULTS)
        if data:
            self.data.update(data)
        self.folder = Path(folder) if folder else PROJECTS / slug(self.data["title"])

    # -- dict-like access
    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v

    def get(self, k, d=None):
        return self.data.get(k, d)

    # -- folders
    @property
    def cache(self):
        return self.folder / "cache"

    @property
    def renders(self):
        return self.folder / "renders"

    @property
    def output(self):
        return self.folder / "output"

    def ensure_dirs(self):
        for d in (self.folder, self.cache, self.renders, self.output):
            d.mkdir(parents=True, exist_ok=True)

    # -- assets
    def refresh_assets(self):
        """Copy the chosen characters + environment from the library into the project."""
        snap = {}
        for role, kind in (("hero", "character"), ("friend", "character"), ("environment", "environment")):
            aid = self.data[role]
            try:
                snap[role] = get_asset(kind, aid)
            except FileNotFoundError:
                if role in self.data.get("assets", {}):
                    snap[role] = self.data["assets"][role]
                else:
                    raise
        self.data["assets"] = snap

    def asset(self, role):
        if role not in self.data.get("assets", {}):
            self.refresh_assets()
        return self.data["assets"][role]

    # -- save / load
    def save(self, folder=None):
        if folder:
            self.folder = Path(folder)
        self.ensure_dirs()
        p = self.folder / "project.json"
        p.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path):
        p = Path(path)
        if p.is_dir():
            p = p / "project.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        # projects made before an upgrade keep their look and voices (their render cache stays valid);
        # switch the new features on in the project settings
        for key in ("emotion_voice", "three_point"):
            data.setdefault(key, False)
        return cls(data, p.parent)
