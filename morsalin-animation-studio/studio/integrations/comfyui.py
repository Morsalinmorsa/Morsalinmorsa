"""ComfyUI client (local, free). Used for optional AI concept frames, painted backdrops and textures.

ComfyUI runs as its own program (https://github.com/comfyanonymous/ComfyUI). On the RTX 3060 Ti start it with
low-VRAM flags (the hardware profile chooses them):

    python main.py --lowvram --preview-method none        (or: python -m studio.integrations.comfyui --launch C:\\ComfyUI)

The studio talks to its HTTP API on http://127.0.0.1:8188:
  POST /prompt  (queue a workflow)  ->  GET /history/<id>  (poll)  ->  GET /view (download image)
  POST /free    (unload models: done automatically before Blender renders so both never fight for 8 GB VRAM)
No paid service is used. If ComfyUI is not running, every caller falls back to Blender stills.
"""
import json, os, random, subprocess, sys, time, urllib.parse, urllib.request, uuid
from pathlib import Path

DEFAULT_URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")


class ComfyError(RuntimeError):
    pass


class ComfyClient:
    def __init__(self, url=DEFAULT_URL, timeout=10):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.client_id = uuid.uuid4().hex

    def _get(self, path, raw=False, timeout=None):
        with urllib.request.urlopen(self.url + path, timeout=timeout or self.timeout) as r:
            data = r.read()
        return data if raw else json.loads(data.decode("utf-8"))

    def _post(self, path, obj, timeout=None):
        req = urllib.request.Request(self.url + path, data=json.dumps(obj).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            data = r.read()
        return json.loads(data.decode("utf-8")) if data.strip() else {}

    def alive(self):
        try:
            self._get("/system_stats", timeout=2)
            return True
        except Exception:
            return False

    def system_stats(self):
        return self._get("/system_stats")

    def vram_free_mb(self):
        try:
            devs = self.system_stats().get("devices", [])
            return int(devs[0]["vram_free"] / 2 ** 20) if devs else None
        except Exception:
            return None

    def checkpoints(self):
        try:
            info = self._get("/object_info/CheckpointLoaderSimple")
            return info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        except Exception:
            return []

    def free_memory(self):
        return self._post("/free", {"unload_models": True, "free_memory": True})

    def queue(self, workflow):
        r = self._post("/prompt", {"prompt": workflow, "client_id": self.client_id})
        if "prompt_id" not in r:
            raise ComfyError(f"ComfyUI refused the workflow: {json.dumps(r)[:400]}")
        return r["prompt_id"]

    def wait(self, prompt_id, timeout=900, poll=1.0):
        t0 = time.time()
        while time.time() - t0 < timeout:
            h = self._get(f"/history/{prompt_id}")
            if prompt_id in h:
                item = h[prompt_id]
                st = item.get("status", {})
                if st.get("status_str") == "error":
                    raise ComfyError("ComfyUI workflow error: " + json.dumps(st.get("messages", []))[:600])
                return item
            time.sleep(poll)
        raise ComfyError(f"ComfyUI did not finish in {timeout}s")

    def images(self, item):
        out = []
        for node in item.get("outputs", {}).values():
            for im in node.get("images", []):
                q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
                out.append(self._get(f"/view?{q}", raw=True, timeout=60))
        return out

    def generate(self, workflow, out_paths, timeout=900):
        pid = self.queue(workflow)
        item = self.wait(pid, timeout)
        imgs = self.images(item)
        if not imgs:
            raise ComfyError("ComfyUI returned no images")
        saved = []
        for data, p in zip(imgs, out_paths):
            Path(p).parent.mkdir(parents=True, exist_ok=True)
            Path(p).write_bytes(data)
            saved.append(str(p))
        return saved


def txt2img_workflow(prompt, negative="", ckpt="v1-5-pruned-emaonly.safetensors", width=512, height=768, steps=22, cfg=6.5,
                     seed=None, sampler="dpmpp_2m", scheduler="karras", prefix="mas"):
    """The standard SD txt2img graph in ComfyUI API format. Sizes are snapped to multiples of 64."""
    w, h = max(256, int(width) // 64 * 64), max(256, int(height) // 64 * 64)
    seed = random.randint(0, 2 ** 31) if seed is None else int(seed)
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative or "blurry, lowres, text, watermark, deformed", "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": cfg, "sampler_name": sampler, "scheduler": scheduler,
                                                   "denoise": 1.0, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["8", 0]}},
    }


def fit_size(aspect_w, aspect_h, max_side):
    """Largest size with the given aspect whose long side is max_side (low-VRAM safe)."""
    if aspect_h >= aspect_w:
        return int(max_side * aspect_w / aspect_h) // 64 * 64, max_side // 64 * 64
    return max_side // 64 * 64, int(max_side * aspect_h / aspect_w) // 64 * 64


def launch(comfy_dir, args, python=None):
    """Start ComfyUI in the background with the hardware profile's flags. Returns the process."""
    comfy_dir = Path(comfy_dir)
    if not (comfy_dir / "main.py").exists():
        raise ComfyError(f"ComfyUI main.py not found in {comfy_dir}")
    py = python or (comfy_dir / "python_embeded" / "python.exe" if (comfy_dir / "python_embeded" / "python.exe").exists() else sys.executable)
    return subprocess.Popen([str(py), "main.py", *args], cwd=str(comfy_dir))


if __name__ == "__main__":
    import argparse
    from ..agents.resources import profile
    ap = argparse.ArgumentParser()
    ap.add_argument("--launch", help="ComfyUI folder")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.launch:
        p = launch(a.launch, profile().comfyui_args)
        print("Started ComfyUI, pid", p.pid, "flags", profile().comfyui_args)
    c = ComfyClient()
    print("ComfyUI running:", c.alive(), "checkpoints:", c.checkpoints() if c.alive() else "-")
