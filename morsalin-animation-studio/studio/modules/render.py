"""Module 11 - Blender rendering manager.

Runs Blender in the background, one process per scene (optionally several in parallel), reads its progress,
supports cancel (kills Blender) and resume (finished frames are kept; each frame is written to a temp file
and renamed, so a cancelled frame is never half-written). Scene folders are named by a hash of the scene
spec, so unchanged scenes are never rendered twice (cache), and changed scenes render fresh.
"""
import os, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .. import BLENDER_SCRIPT
from ..tools import popen, run

PROG = re.compile(r"\[MAS\] PROGRESS (\d+)/(\d+)")


class Cancelled(Exception):
    pass


def frames_done(out_dir):
    d = Path(out_dir)
    return len(list(d.glob("f_*.png"))) if d.exists() else 0


class RenderManager:
    def __init__(self, blender, parallel=1, log=print, progress=None, cancel=None):
        if not blender:
            raise RuntimeError("Blender was not found. Install Blender 4.x or set its path in Settings.")
        self.blender = blender
        self.parallel = max(1, int(parallel))
        self.log = log
        self.progress = progress or (lambda done, total: None)
        self.cancel = cancel or threading.Event()
        self.procs = []
        self.lock = threading.Lock()

    def _cmd(self, spec, extra=()):
        return [self.blender, "-b", "--factory-startup", "-noaudio", "-P", str(BLENDER_SCRIPT), "--", str(spec), *extra]

    def render_scenes(self, jobs):
        """jobs: [{"name", "spec", "out_dir", "frames"}]. Blocks until done / cancelled / failed."""
        total = sum(j["frames"] for j in jobs)
        done = {j["name"]: min(j["frames"], frames_done(j["out_dir"])) for j in jobs}
        self.progress(sum(done.values()), total)
        todo = [j for j in jobs if done[j["name"]] < j["frames"]]
        if not todo:
            self.log("All frames already rendered (cache).")
            return
        errors = []

        def work(job):
            if self.cancel.is_set():
                return
            t0 = time.time()
            self.log(f"Rendering {job['name']} ({job['frames'] - done[job['name']]} frames left)")
            p = popen(self._cmd(job["spec"]), stdout=-1, stderr=-2, text=True, encoding="utf-8", errors="replace", bufsize=1)
            with self.lock:
                self.procs.append(p)
            tail = []
            for line in p.stdout:
                if self.cancel.is_set():
                    p.kill()
                    break
                m = PROG.search(line)
                if m:
                    with self.lock:
                        done[job["name"]] = int(m.group(1))
                        self.progress(sum(done.values()), total)
                elif "Error" in line or "Traceback" in line or tail:
                    if "EGL" not in line:
                        tail.append(line.rstrip())
            p.wait()
            if self.cancel.is_set():
                return
            if p.returncode != 0 or frames_done(job["out_dir"]) < job["frames"]:
                errors.append(f"{job['name']}: Blender stopped (code {p.returncode}). " + " | ".join(tail[-8:]))
            else:
                self.log(f"{job['name']} done in {time.time() - t0:.0f}s")
        with ThreadPoolExecutor(self.parallel) as ex:
            list(ex.map(work, todo))
        if self.cancel.is_set():
            raise Cancelled("Rendering cancelled - press Resume to continue from the last finished frame.")
        if errors:
            raise RuntimeError("\n".join(errors))

    def still(self, spec, frame, out_png, timeout=900):
        """Render one frame (storyboard thumbnails, character preview)."""
        p = run(self._cmd(spec, ["--still", str(frame), str(out_png)]), capture_output=True, text=True, timeout=timeout,
                encoding="utf-8", errors="replace")
        if not Path(out_png).exists():
            raise RuntimeError("Blender preview failed: " + (p.stdout or "")[-600:] + (p.stderr or "")[-600:])
        return out_png

    def save_blend(self, spec, out_blend):
        p = run(self._cmd(spec, ["--save-blend", str(out_blend)]), capture_output=True, text=True, timeout=900)
        return Path(out_blend).exists()

    def stop(self):
        self.cancel.set()
        with self.lock:
            for p in self.procs:
                try:
                    p.kill()
                except Exception:
                    pass
