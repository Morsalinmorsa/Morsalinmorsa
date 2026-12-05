"""Which tools are installed and usable right now (shown in every report as 'missing dependencies')."""
import importlib, shutil
from ..tools import find_blender, find_ffmpeg


def _mod(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:
        return False


def status_of(tool):
    t = tool.lower()
    if t == "blender":
        b = find_blender()
        return {"ok": bool(b), "detail": b or "Blender not found: install Blender 4.x"}
    if t == "ffmpeg":
        f = find_ffmpeg()
        return {"ok": bool(f), "detail": f or "FFmpeg not found"}
    if t == "opencv":
        return {"ok": _mod("cv2"), "detail": "opencv-python" if _mod("cv2") else "pip install opencv-python"}
    if t in ("python", "numpy", "pillow", "soundfile"):
        m = {"python": "json", "numpy": "numpy", "pillow": "PIL", "soundfile": "soundfile"}[t]
        return {"ok": _mod(m), "detail": m}
    if t == "whisper":
        from ..modules.narration import whisper_backend
        b = whisper_backend()
        return {"ok": bool(b), "detail": b or "pip install faster-whisper"}
    if t == "edge-tts":
        return {"ok": _mod("edge_tts"), "detail": "online voices (needs internet)" if _mod("edge_tts") else "pip install edge-tts"}
    if t == "piper":
        from ..integrations import piper_tts
        if not piper_tts.installed():
            return {"ok": False, "detail": "pip install piper-tts"}
        v = piper_tts.list_voices()
        return {"ok": bool(v), "detail": ", ".join(v) if v else
                "no voices: python -m studio.integrations.piper_tts --download en_US-lessac-medium bn_BD-google-medium"}
    if t == "kokoro":
        from ..modules.narration import kokoro_available
        return {"ok": kokoro_available(), "detail": "models/kokoro" if kokoro_available() else "run install script to download Kokoro"}
    if t == "comfyui":
        from ..integrations.comfyui import ComfyClient
        c = ComfyClient()
        alive = c.alive()
        return {"ok": alive, "detail": f"running at {c.url}" if alive else f"not running at {c.url} (optional: start ComfyUI with --lowvram)"}
    if t in ("remotion", "node"):
        from ..integrations import remotion
        if not shutil.which("node"):
            return {"ok": False, "detail": "Node.js not installed (optional: needed for Remotion titles)"}
        return {"ok": remotion.available(), "detail": "ready" if remotion.available() else "run npm install in studio/integrations/remotion"}
    return {"ok": True, "detail": ""}


ALL = ["blender", "ffmpeg", "opencv", "whisper", "edge-tts", "piper", "kokoro", "remotion", "comfyui"]


def summary():
    return {t: status_of(t) for t in ALL}
