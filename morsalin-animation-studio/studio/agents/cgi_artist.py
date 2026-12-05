"""CGI Artist: locked characters, environment, cinematic cameras, Blender scene specs and resumable rendering."""
import json, time
from pathlib import Path
import numpy as np
from PIL import Image
from ..modules import characters, environments, camera, render, subtitles
from ..project import QUALITY
from ..tools import find_blender, stable_hash
from ..integrations import cv_metrics
from .base import Agent, Score, band, weighted
from . import safe_io

LEAD = 0.3


class CGIArtist(Agent):
    id = "cgi_artist"
    title = "CGI Artist"

    # ------------------------------------------------------------------ assets: character locks + sheet
    def assets(self, ctx):
        p = ctx.project
        mem = self.memory(p)
        locks = mem.get("locks", {})
        drift = []
        for role in ("hero", "friend"):
            spec = p.asset(role)
            h = stable_hash(characters.build_recipe(spec))
            lk = locks.get(role)
            if lk and lk["id"] == p[role] and lk["hash"] != h:
                drift.append(role)
                self.log(f"{spec['name']} changed in the library since this project started: keeping the locked look.")
                p["assets"][role] = lk["spec"]
            elif not lk or lk["id"] != p[role]:
                locks[role] = {"id": p[role], "hash": h, "spec": spec, "since": time.strftime("%Y-%m-%d")}
        p.save()
        self.remember(p, locks=locks, drift=drift)
        ctx.data["layout"] = environments.build_layout(p.asset("environment"))
        ctx.data["recipes"] = {"hero": characters.build_recipe(p.asset("hero")), "friend": characters.build_recipe(p.asset("friend"))}
        sheet = self.attempt("character sheet", lambda: self.character_sheet(ctx), [("skip the sheet", lambda e: None)], project=p)
        ctx.data["sheet"] = sheet
        ctx.data["drift"] = drift
        return sheet

    def character_sheet(self, ctx):
        from ..pipeline import character_preview
        p = ctx.project
        out = p.output / "character_sheet.png"
        ims = []
        for role in ("hero", "friend"):
            spec = p.asset(role)
            png = p.cache / "sheet" / f"{role}_{stable_hash(characters.build_recipe(spec))}.png"
            if not png.exists():
                character_preview(spec, png, p.asset("environment"), p.get("blender_path", ""))
            ims.append(Image.open(png).convert("RGB"))
        w = sum(i.width for i in ims)
        sheet = Image.new("RGB", (w, ims[0].height), (240, 240, 240))
        x = 0
        for i in ims:
            sheet.paste(i, (x, 0))
            x += i.width
        tmp = p.cache / "sheet" / "sheet_new.png"
        sheet.save(tmp)
        safe_io.place_file(tmp, out, root=p.folder, move=True)
        return str(out)

    # ------------------------------------------------------------------ cgi: cameras + scene specs (in memory)
    def cgi(self, ctx):
        p = ctx.project
        fps = int(p["fps"])
        q = QUALITY[ctx.quality]
        rs = float(p.get("render_scale", 1.0))
        rw, rh = int(round(q["render"][0] * rs / 2) * 2), int(round(q["render"][1] * rs / 2) * 2)
        hero, friend = p.asset("hero"), p.asset("friend")
        scenes, anims, lines, taus = ctx.data["scene_dicts"], ctx.data["anim"], ctx.data["lines"], ctx.data["taus"]
        specs, cams = [], []
        exposure = float(self.param("exposure", -0.3))
        for i, sc in enumerate(scenes):
            an = anims[i]
            n = len(taus[i])
            cam = camera.plan_camera(sc, an, n, fps, hero["height"], friend["height"], lines[i], seed=p["seed"] + i,
                                     zoom_punch="zoom_punch" in sc.get("fx", []))
            spec = {"scene": sc["id"], "frames": n, "fps": fps, "res": [rw, rh], "engine": p["engine"], "samples": q["samples"],
                    "cycles_samples": p["cycles_samples"], "motion_blur": q["motion_blur"], "dof": p["dof"], "env": ctx.data["layout"],
                    "characters": ctx.data["recipes"], "anim": {k: an[k] for k in ("hero", "friend", "items", "basket")}, "camera": cam,
                    "particles": {}, "prop": sc.get("prop", "apple")}
            if p.get("style", "3d") == "2d":
                spec["style"] = "2d"
            if abs(exposure + 0.3) > 1e-6:
                spec["exposure"] = exposure
            specs.append(spec)
            cams.append(cam)
        ctx.data.update(specs=specs, cams=cams, render_size=[rw, rh])
        return specs

    # ------------------------------------------------------------------ render: write specs, build plan, render frames
    def build_plan(self, ctx):
        p = ctx.project
        q = QUALITY[ctx.quality]
        W, H = q["out"]
        fps = int(p["fps"])
        rw, rh = ctx.data["render_size"]
        scenes, durs, vinfo = ctx.data["scene_dicts"], ctx.data["durs"], ctx.data["vinfo"]
        tail_len = ctx.data.get("tail", 0.34)
        plan = {"scenes": [], "fps": fps, "W": W, "H": H, "render": [rw, rh], "quality": ctx.quality}
        sub_lines, nar, events = [], [], []
        t0 = 0.0
        for i, sc in enumerate(scenes):
            spec = ctx.data["specs"][i]
            D, n = durs[i], spec["frames"]
            vi = vinfo[i]
            if vi:
                sub_lines.append({"start": t0 + LEAD, "words": vi["words"]})
                if vi.get("engine") != "silent":
                    nar.append((t0 + LEAD, vi["wav"]))
            h = stable_hash(spec)
            out_dir = p.renders / f"{ctx.quality}_{rw}x{rh}" / f"scene_{sc['id']:02d}_{h}"
            spec["out_dir"] = str(out_dir)
            spec_path = p.cache / "specs" / f"scene_{sc['id']:02d}_{ctx.quality}.json"
            spec_path.parent.mkdir(parents=True, exist_ok=True)
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            for e in ctx.data["anim"][i]["events"]:
                if e["t"] <= D:
                    events.append({**e, "t": t0 + e["t"]})
            for fx in ctx.data["post"][i]:
                if fx["kind"] == "freeze":
                    events.append({"t": t0 + fx["t0"], "kind": "freeze"})
            plan["scenes"].append({"id": sc["id"], "start": round(t0, 4), "dur": D, "tail": tail_len if i < len(scenes) - 1 else 0.0,
                                   "frames": n, "out_dir": str(out_dir), "spec": str(spec_path), "transition": "cut", "post": ctx.data["post"][i],
                                   "action": sc["action"], "camera": sc["camera"], "mid": int(n * 0.55) + 1})
            t0 += D
        plan["total"] = round(t0, 3)
        plan["subtitles"] = subtitles.build_events(sub_lines)
        plan["narration"] = nar
        plan["events"] = events
        plan["transitions"] = []
        ctx.save_plan(plan)
        ctx.data["plan"] = plan
        return plan

    def render(self, ctx):
        plan = ctx.data.get("plan") or self.build_plan(ctx)
        p = ctx.project
        ctx.rm.free_gpu_for_blender()
        jobs_n = int(p.get("parallel_jobs") or 0) or ctx.rm.jobs_for(ctx.quality)
        if not ctx.rm.wait_for(min_ram_gb=1.5 * jobs_n, timeout=300):
            jobs_n = 1
            self.log("Low free RAM: rendering one scene at a time.")
        self.log(f"Rendering {len(plan['scenes'])} scenes with {jobs_n} Blender job(s) "
                 f"({'sequential' if jobs_n == 1 else 'parallel'}), engine {p['engine']}.")
        jobs = [{"name": f"Scene {s['id']}", "spec": s["spec"], "out_dir": s["out_dir"], "frames": s["frames"]} for s in plan["scenes"]]

        def go(n):
            rm = render.RenderManager(find_blender(p.get("blender_path", "")), n, log=self.log,
                                      progress=lambda d, t: ctx.progress("render", d / max(1, t), f"Frame {d}/{t}"), cancel=ctx.cancel)
            rm.render_scenes(jobs)

        def sequential_retry(_):     # out of memory / crashed Blender: retry one scene at a time (finished frames are kept)
            go(1)

        def eevee_retry(_):          # Cycles/GPU problem: fall back to EEVEE
            for s in plan["scenes"]:
                sp = json.loads(Path(s["spec"]).read_text(encoding="utf-8"))
                sp["engine"] = "EEVEE"
                Path(s["spec"]).write_text(json.dumps(sp), encoding="utf-8")
            go(1)

        self.attempt("render frames", lambda: go(jobs_n), [("render sequentially (one Blender at a time)", sequential_retry),
                                                           ("switch to EEVEE", eevee_retry)], project=p)
        return plan

    # ------------------------------------------------------------------ evaluation
    def evaluate(self, ctx):
        plan = ctx.data.get("plan")
        p = ctx.project
        m, issues, parts = {}, [], []
        hashes = {stable_hash(s["characters"]) for s in ctx.data.get("specs", [])}
        m["character_versions"] = len(hashes)
        parts.append((100 if len(hashes) <= 1 else 0, 3))
        if len(hashes) > 1:
            issues.append("FAIL characters differ between scenes")
        if ctx.data.get("drift"):
            issues.append("Library characters changed; the locked versions were used")
        sheet = ctx.data.get("sheet")
        if sheet and Path(sheet).exists():
            st = cv_metrics.image_stats(cv_metrics.load(sheet, 640))
            m["sheet_sharpness"] = round(st["sharpness"], 1)
            parts.append((band(st["sharpness"], 60, 1e9, 5, 1e9), 1))
        else:
            issues.append("No character sheet")
            parts.append((50, 1))
        if plan:
            missing = [s["id"] for s in plan["scenes"] if render.frames_done(s["out_dir"]) < s["frames"]]
            m["scenes_missing_frames"] = missing
            parts.append((100 if not missing else 0, 4))
            if missing:
                issues.append(f"FAIL scenes {missing} are missing frames")
            lumas, sharp = [], []
            for s in plan["scenes"]:
                st = cv_metrics.frame_folder_stats(s["out_dir"], samples=3, max_side=360)
                if st:
                    lumas.append(st["luma"])
                    sharp.append(st["sharpness"])
            if lumas:
                m["frame_luma"] = round(float(np.mean(lumas)), 1)
                m["darkest_scene_luma"] = round(float(np.min(lumas)), 1)
                parts.append((band(m["frame_luma"], 95, 180, 40, 235), 3))
                if m["frame_luma"] < 95 or m["frame_luma"] > 180:
                    issues.append(f"Mean frame brightness {m['frame_luma']} (good: 95-180)")
                m["sharpness"] = round(float(np.mean(sharp)), 1)
        return Score(self.id, weighted(parts) if parts else 0, m, issues, [])
