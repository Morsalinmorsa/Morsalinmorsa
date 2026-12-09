"""Hardware profile + automatic resource management.

Target PC: Windows, NVIDIA RTX 3060 Ti (8 GB VRAM), 16 GB RAM. The profile is detected at run time, so the same code
also runs on a laptop without a GPU (and in the cloud test machine).

What it decides:
  * Blender: EEVEE uses the GPU through OpenGL automatically; Cycles gets OPTIX (RTX) -> CUDA -> CPU.
  * Sequential rendering: one Blender process at a time when VRAM <= 8 GB for final quality (two only for drafts).
  * FFmpeg: h264_nvenc / hevc_nvenc when the driver supports it (tested with a real 1-frame encode), else libx264.
  * Whisper: CUDA float16 when CTranslate2 sees a GPU, else CPU int8.
  * ComfyUI: --lowvram on 8 GB cards, --novram below 4 GB; its models are unloaded before Blender renders.
  * RAM guard: waits (and lowers the compositor cache) when free RAM is low, instead of crashing.
"""
import json, os, platform, re, shutil, subprocess, tempfile, time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from ..tools import find_ffmpeg, run

try:
    import psutil
except Exception:          # psutil is optional; /proc/meminfo or Windows API are used instead
    psutil = None


def nvidia_smi():
    exe = shutil.which("nvidia-smi")
    if not exe and platform.system() == "Windows":
        for p in (r"C:\Windows\System32\nvidia-smi.exe", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
            if os.path.exists(p):
                exe = p
    return exe


def query_gpus():
    """[{name, vram_total_mb, vram_free_mb, driver}] for NVIDIA GPUs; [] when there is none."""
    smi = nvidia_smi()
    if not smi:
        return []
    try:
        out = run([smi, "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
                  capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return []
    res = []
    for line in out.strip().splitlines():
        parts = [x.strip() for x in line.split(",")]
        if len(parts) >= 4:
            try:
                res.append({"name": parts[0], "vram_total_mb": int(float(parts[1])), "vram_free_mb": int(float(parts[2])), "driver": parts[3]})
            except ValueError:
                pass
    return res


def ram_info():
    """(total_gb, available_gb)."""
    if psutil:
        vm = psutil.virtual_memory()
        return round(vm.total / 2 ** 30, 1), round(vm.available / 2 ** 30, 1)
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0])
        return round(info["MemTotal"] / 2 ** 20, 1), round(info.get("MemAvailable", info["MemFree"]) / 2 ** 20, 1)
    except Exception:
        return 0.0, 0.0


_ENC_CACHE = {}


def encoder_works(ffmpeg, codec):
    """Encode one tiny real frame with the codec: the only reliable test for NVENC (driver + GPU + build)."""
    key = (ffmpeg, codec)
    if key in _ENC_CACHE:
        return _ENC_CACHE[key]
    ok = False
    if ffmpeg:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "t.mp4"
            try:
                p = run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1", "-frames:v", "2",
                         "-c:v", codec, "-y", str(out)], capture_output=True, timeout=60)
                ok = p.returncode == 0 and out.exists() and out.stat().st_size > 0
            except Exception:
                ok = False
    _ENC_CACHE[key] = ok
    return ok


@dataclass
class HardwareProfile:
    os: str = ""
    cpu_threads: int = 1
    ram_total_gb: float = 0.0
    ram_free_gb: float = 0.0
    gpu: str = ""
    vram_gb: float = 0.0
    driver: str = ""
    low_vram: bool = True
    blender_engine: str = "EEVEE"
    cycles_device: str = "CPU"
    render_jobs_final: int = 1
    render_jobs_draft: int = 1
    video_encoder: str = "libx264"
    whisper_device: str = "cpu"
    whisper_compute: str = "int8"
    comfyui_args: list = field(default_factory=list)
    comfyui_max_side: int = 768
    compositor_cache: int = 12
    notes: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def detect(test_encoder=True):
    hp = HardwareProfile(os=f"{platform.system()} {platform.release()}", cpu_threads=os.cpu_count() or 1)
    hp.ram_total_gb, hp.ram_free_gb = ram_info()
    g = query_gpus()
    if g:
        hp.gpu, hp.driver = g[0]["name"], g[0]["driver"]
        hp.vram_gb = round(g[0]["vram_total_mb"] / 1024, 1)
    hp.low_vram = hp.vram_gb <= 8.5
    # Blender
    if hp.gpu:
        hp.cycles_device = "OPTIX" if "RTX" in hp.gpu.upper() else "CUDA"
        hp.notes.append(f"Blender: EEVEE renders on the {hp.gpu}; Cycles would use {hp.cycles_device}.")
    else:
        hp.notes.append("No NVIDIA GPU found: Blender renders on the CPU/integrated graphics (slow but works).")
    # Sequential rendering: one Blender at a time on 8 GB cards for final quality (two EEVEE scenes can exceed 8 GB at 1080p+DOF+motion blur).
    if hp.gpu:
        hp.render_jobs_final = 1 if hp.low_vram else 2
        hp.render_jobs_draft = 2
    else:
        hp.render_jobs_final = max(1, min(2, hp.cpu_threads // 4))
        hp.render_jobs_draft = max(1, min(3, hp.cpu_threads // 2))
    if hp.ram_total_gb and hp.ram_total_gb <= 16:
        hp.render_jobs_draft = min(hp.render_jobs_draft, 2)
        hp.compositor_cache = 8
    # FFmpeg encoder
    ff = find_ffmpeg()
    if test_encoder and hp.gpu and encoder_works(ff, "h264_nvenc"):
        hp.video_encoder = "h264_nvenc"
        hp.notes.append("FFmpeg: NVENC hardware encoding is on.")
    else:
        hp.video_encoder = "libx264"
    # Whisper (faster-whisper / CTranslate2)
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            hp.whisper_device, hp.whisper_compute = "cuda", "int8_float16" if hp.low_vram else "float16"
    except Exception:
        pass
    # ComfyUI
    if not hp.gpu:
        hp.comfyui_args = ["--cpu"]
        hp.comfyui_max_side = 512
    elif hp.vram_gb < 4:
        hp.comfyui_args = ["--novram"]
        hp.comfyui_max_side = 512
    elif hp.low_vram:
        hp.comfyui_args = ["--lowvram", "--preview-method", "none"]
        hp.comfyui_max_side = 768
        hp.notes.append("ComfyUI: low-VRAM mode (--lowvram), SD 1.5 sized images (max 768 px), models unloaded before Blender renders.")
    else:
        hp.comfyui_max_side = 1024
    return hp


_PROFILE = {}


def profile(refresh=False):
    if refresh or "p" not in _PROFILE:
        _PROFILE["p"] = detect()
    return _PROFILE["p"]


def encoder_args(encoder, quality="final"):
    """FFmpeg video encoder arguments. NVENC: constant quality VBR. x264: CRF."""
    if encoder == "h264_nvenc":
        cq = "19" if quality in ("final", "4k") else "25"
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", cq, "-b:v", "0", "-profile:v", "high"]
    crf = "18" if quality in ("final", "4k") else "23"
    preset = "medium" if quality in ("final", "4k") else "veryfast"
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-profile:v", "high"]


class ResourceManager:
    """Wait for RAM/VRAM before heavy steps and free ComfyUI's VRAM before Blender uses the GPU."""

    def __init__(self, hp=None, log=print, comfy=None):
        self.hp = hp or profile()
        self.log = log
        self.comfy = comfy

    def free_gpu_for_blender(self):
        if self.comfy is not None:
            try:
                if self.comfy.alive():
                    self.comfy.free_memory()
                    self.log("[resources] Unloaded ComfyUI models to free VRAM for Blender.")
            except Exception as ex:
                self.log(f"[resources] Could not free ComfyUI memory: {ex}")

    def wait_for(self, min_ram_gb=2.0, min_vram_mb=0, timeout=600, poll=5.0):
        """Block until enough memory is free. Returns True when ready, False on timeout (then the caller lowers settings)."""
        t0 = time.time()
        warned = False
        while True:
            _, free = ram_info()
            vram_ok = True
            if min_vram_mb:
                g = query_gpus()
                vram_ok = not g or g[0]["vram_free_mb"] >= min_vram_mb
            if (free == 0.0 or free >= min_ram_gb) and vram_ok:
                return True
            if not warned:
                self.log(f"[resources] Waiting for memory (free RAM {free:.1f} GB, need {min_ram_gb} GB)...")
                warned = True
            if time.time() - t0 > timeout:
                return False
            time.sleep(poll)

    def jobs_for(self, quality):
        return self.hp.render_jobs_final if quality in ("final", "4k") else self.hp.render_jobs_draft


def report_text(hp):
    lines = [f"OS: {hp.os}", f"CPU threads: {hp.cpu_threads}", f"RAM: {hp.ram_total_gb} GB (free {hp.ram_free_gb} GB)",
             f"GPU: {hp.gpu or 'none found'}" + (f" ({hp.vram_gb} GB VRAM, driver {hp.driver})" if hp.gpu else ""),
             f"Low-VRAM mode: {'on' if hp.low_vram else 'off'}", f"Blender: {hp.blender_engine}, Cycles device {hp.cycles_device}",
             f"Render jobs: final {hp.render_jobs_final} (sequential when 1), draft {hp.render_jobs_draft}",
             f"Video encoder: {hp.video_encoder}", f"Whisper: {hp.whisper_device} {hp.whisper_compute}",
             f"ComfyUI flags: {' '.join(hp.comfyui_args) or '(default)'}, max image side {hp.comfyui_max_side}"]
    return "\n".join(lines + ["- " + n for n in hp.notes])


def simulate_rtx3060ti():
    """The profile the target PC gets (used by tests and shown in docs)."""
    hp = HardwareProfile(os="Windows 11", cpu_threads=12, ram_total_gb=16.0, ram_free_gb=11.0, gpu="NVIDIA GeForce RTX 3060 Ti",
                         vram_gb=8.0, driver="566.36", low_vram=True, cycles_device="OPTIX", render_jobs_final=1, render_jobs_draft=2,
                         video_encoder="h264_nvenc", whisper_device="cuda", whisper_compute="int8_float16",
                         comfyui_args=["--lowvram", "--preview-method", "none"], comfyui_max_side=768, compositor_cache=8)
    return hp
