"""System check ("doctor"): inspects the installed software and hardware and gives recommendations.

    python -m studio.doctor          (also run by install.bat / install.sh and shown in the app's System tab)
"""
import importlib, json, os, platform, shutil, socket, subprocess, sys
from . import ROOT, VERSION
from .tools import find_blender, blender_version, find_ffmpeg, run

PACKAGES = [("PySide6", "desktop window", True), ("numpy", "maths", True), ("PIL", "images (Pillow)", True),
            ("soundfile", "audio files", True), ("edge_tts", "Edge TTS voices (English + Bangla, online)", True),
            ("imageio_ffmpeg", "bundled FFmpeg", False), ("kokoro_onnx", "Kokoro offline English voice", False),
            ("faster_whisper", "Whisper word timing / transcribe own recording", False)]


def ram_gb():
    try:
        if platform.system() == "Windows":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.ullTotalPhys / 2 ** 30, 1)
        with open("/proc/meminfo") as f:
            return round(int(f.readline().split()[1]) / 2 ** 20, 1)
    except Exception:
        return None


def cpu_name():
    try:
        if platform.system() == "Windows":
            out = run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True, timeout=20).stdout
            return out.strip() or platform.processor()
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor()


def gpus():
    smi = shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if os.path.exists(r"C:\Windows\System32\nvidia-smi.exe") else None)
    if smi:
        try:
            out = run([smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout
            return [{"name": l.split(",")[0].strip(), "vram": l.split(",")[1].strip(), "driver": l.split(",")[2].strip(), "vendor": "NVIDIA"}
                    for l in out.strip().splitlines() if l.strip()]
        except Exception:
            pass
    if platform.system() == "Windows":
        try:
            out = run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True, timeout=20).stdout
            return [{"name": l.strip(), "vendor": ""} for l in out.splitlines() if l.strip()]
        except Exception:
            pass
    return []


def internet(host="speech.platform.bing.com"):
    try:
        socket.getaddrinfo(host, 443)
        return True
    except Exception:
        return False


def check():
    r = {"app": VERSION, "os": f"{platform.system()} {platform.release()} ({platform.machine()})", "python": sys.version.split()[0],
         "cpu": cpu_name(), "cores": os.cpu_count(), "ram_gb": ram_gb(), "gpus": gpus()}
    bl = find_blender()
    r["blender"] = {"path": bl, "version": blender_version(bl) if bl else ""}
    ff = find_ffmpeg()
    r["ffmpeg"] = ff
    r["packages"] = {}
    for mod, what, required in PACKAGES:
        try:
            m = importlib.import_module(mod)
            r["packages"][mod] = {"ok": True, "version": getattr(m, "__version__", ""), "what": what, "required": required}
        except Exception:
            r["packages"][mod] = {"ok": False, "version": "", "what": what, "required": required}
    r["kokoro_model"] = (ROOT / "models" / "kokoro" / "kokoro-v1.0.onnx").exists()
    r["edge_online"] = internet()
    du = shutil.disk_usage(str(ROOT))
    r["disk_free_gb"] = round(du.free / 2 ** 30, 1)
    rec = []
    if not bl:
        rec.append("Install Blender 4.2 LTS (free, blender.org). Blender 4.0 - 4.4 are supported.")
    else:
        v = r["blender"]["version"]
        try:
            if tuple(int(x) for x in v.split(".")[:2]) >= (4, 5):
                rec.append(f"Blender {v} is newer than tested (4.0 - 4.4). If a render fails, install Blender 4.2 LTS next to it.")
        except Exception:
            pass
    if not ff:
        rec.append("FFmpeg missing: run the install script again (it installs imageio-ffmpeg).")
    for mod, info in r["packages"].items():
        if info["required"] and not info["ok"]:
            rec.append(f"Python package '{mod}' missing ({info['what']}): run the install script.")
    nv = [g for g in r["gpus"] if g.get("vendor") == "NVIDIA" or "NVIDIA" in g["name"].upper()]
    if nv:
        rec.append(f"GPU {nv[0]['name']}: EEVEE renders on it automatically. For the 'Cycles GPU' engine Blender will use OptiX (RTX) or CUDA.")
        rec.append("Use 1 parallel Blender job on a single GPU (8 GB VRAM). 2 jobs only for 'Draft' quality.")
    else:
        rec.append("No NVIDIA GPU found: rendering will be slow; use 'Fast preview 720p' or render scale 0.75.")
    if r["ram_gb"] and r["ram_gb"] < 12:
        rec.append("Less than 12 GB RAM: keep parallel jobs at 1.")
    if not r["edge_online"]:
        rec.append("Edge TTS server not reachable (offline?). English falls back to Kokoro; Bangla narration needs internet.")
    if not r["kokoro_model"]:
        rec.append("Optional offline English voice: run  python -m studio.download_kokoro  (about 340 MB).")
    if r["disk_free_gb"] < 10:
        rec.append("Less than 10 GB free disk: one 30 s 1080p video needs about 3 GB of frames while rendering.")
    r["recommendations"] = rec
    return r


def text(r):
    L = [f"Morsalin Animation Studio {r['app']} - system check", "",
         f"OS:        {r['os']}", f"Python:    {r['python']}", f"CPU:       {r['cpu']} ({r['cores']} threads)", f"RAM:       {r['ram_gb']} GB"]
    L += [f"GPU:       {g['name']} {g.get('vram', '')} driver {g.get('driver', '')}".rstrip() for g in r["gpus"]] or ["GPU:       none found"]
    L += [f"Blender:   {r['blender']['version'] or '-'}  {r['blender']['path'] or 'NOT FOUND'}", f"FFmpeg:    {r['ffmpeg'] or 'NOT FOUND'}",
          f"Edge TTS:  {'online' if r['edge_online'] else 'offline'}", f"Kokoro:    {'model installed' if r['kokoro_model'] else 'model not downloaded'}",
          f"Disk free: {r['disk_free_gb']} GB", "", "Python packages:"]
    for mod, i in r["packages"].items():
        L.append(f"  {'OK ' if i['ok'] else ('MISSING' if i['required'] else 'optional')}  {mod:15s} {i['version']:10s} {i['what']}")
    L += ["", "Recommendations:"] + [f"  - {x}" for x in r["recommendations"]]
    return "\n".join(L)


def main():
    r = check()
    print(text(r))
    (ROOT / "doctor_report.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
