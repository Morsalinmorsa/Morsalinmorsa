"""Finding external programs (Blender, FFmpeg) and small shared helpers."""
import glob, hashlib, json, os, platform, re, shutil, subprocess
from pathlib import Path


def stable_hash(obj) -> str:
    """Hash of any JSON-able object; used as a cache key."""
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def find_blender(custom: str = "") -> str:
    """Return the Blender executable: custom path, BLENDER env var, PATH, then the usual install folders."""
    for c in (custom, os.environ.get("BLENDER", "")):
        if c and Path(c).is_file():
            return str(c)
    exe = shutil.which("blender")
    if exe:
        return exe
    pats = []
    if platform.system() == "Windows":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
            if base:
                pats.append(os.path.join(base, "Blender Foundation", "Blender*", "blender.exe"))
        pats.append(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Steam", "steamapps", "common", "Blender", "blender.exe"))
    elif platform.system() == "Darwin":
        pats.append("/Applications/Blender*.app/Contents/MacOS/Blender")
    else:
        pats += ["/opt/blender*/blender", "/usr/local/bin/blender", os.path.expanduser("~/blender*/blender")]
    found = []
    for p in pats:
        found += glob.glob(p)
    if not found:
        return ""

    def ver(p):  # newest version first
        m = re.search(r"(\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    return sorted(found, key=ver)[-1]


def blender_version(exe: str) -> str:
    try:
        out = subprocess.run([exe, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"Blender (\d+\.\d+(\.\d+)?)", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def find_ffmpeg() -> str:
    """FFmpeg on PATH, else the copy shipped by the imageio-ffmpeg package."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def run(cmd, **kw):
    """subprocess.run that hides the console window on Windows."""
    if platform.system() == "Windows":
        kw.setdefault("creationflags", 0x08000000)  # CREATE_NO_WINDOW
    return subprocess.run(cmd, **kw)


def popen(cmd, **kw):
    if platform.system() == "Windows":
        kw.setdefault("creationflags", 0x08000000)
    return subprocess.Popen(cmd, **kw)


def decode_audio(path: str, sr: int = 48000):
    """Decode any audio file (mp3, wav, m4a...) to a mono float32 numpy array with FFmpeg."""
    import numpy as np
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("FFmpeg not found")
    p = run([ff, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[-400:])
    return np.frombuffer(p.stdout, np.float32).copy()
