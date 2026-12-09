"""The full pipeline: story -> scenes -> voices -> timeline -> animation/camera/effects -> Blender -> audio -> MP4 + QA."""
import json, threading, time
from pathlib import Path
import numpy as np
from . import ASSETS, ROOT
from .project import Project, QUALITY
from .tools import find_blender, find_ffmpeg, stable_hash
from .assets import slug
from .modules import story, storyboard, characters, environments, animation, camera, narration, vfx, subtitles, audio, render, qa_export
from .modules import continuity, frame_qa, production

LEAD = 0.3            # pause before each line
TAIL = 0.34           # extra frames rendered at the end of a scene for the transition into the next
CREDITS = 2.4         # end card
MIN_DUR = {"walk": 2.8, "run": 2.4, "drop": 3.6, "notice": 2.4, "talk": 2.2, "help": 5.4, "jump": 2.6, "celebrate": 3.0,
           "together": 3.0, "idle": 2.0}
EXTRA_W = {"walk": 2, "run": 1, "help": 2, "celebrate": 2, "together": 2, "drop": 1}
TRANSITION = {"walk": "fade", "run": "whip", "drop": "zoom", "notice": "cut", "talk": "cut", "help": "whip", "jump": "zoom",
              "celebrate": "flash", "together": "fade", "idle": "fade"}


CLOSE_SHOTS = ("closeup", "ots", "medium", "dolly_in", "low_hero")


def lighting_for(sc, layout, subject_char):
    """Per-scene character lighting: three-point on close shots, a gentle rim + fill on wide ones; stronger area
    key at night (the sun is the key in daylight). Values are watts for Blender area lights."""
    night = layout.get("time") == "night"
    close = sc.get("camera") in CLOSE_SHOTS
    role = sc.get("role") if sc.get("role") in ("hero", "friend") else "hero"
    lg = {"subject": role, "height": float(subject_char.get("height", 1.0)),
          "key": (90.0 if close else 45.0) if night else (25.0 if close else 0.0),
          "fill": 14.0 if close else 6.0,
          "rim": (70.0 if close else 40.0) * (1.3 if night else 1.0)}
    if night:
        lg["key_color"], lg["rim_color"], lg["fill_color"] = (1.0, 0.78, 0.5), (0.6, 0.72, 1.0), (0.55, 0.62, 0.9)
    elif layout.get("time") in ("sunset", "golden"):
        lg["rim_color"] = (1.0, 0.7, 0.42)
    return lg


class Pipeline:
    def __init__(self, project: Project, log=print, progress=None, cancel=None):
        self.p = project
        self.log = log
        self.progress_cb = progress or (lambda stage, frac, msg="": None)
        self.cancel = cancel or threading.Event()
        self.renderer = None

    def progress(self, stage, frac, msg=""):
        self.progress_cb(stage, max(0.0, min(1.0, frac)), msg)

    # ------------------------------------------------------------------ 1 + 2: story and storyboard
    def generate_scenes(self):
        p = self.p
        p.refresh_assets()
        hero, friend, env = p.asset("hero"), p.asset("friend"), p.asset("environment")
        text = p["story_text"].strip()
        if p["story_mode"] == "idea" or not text:
            text = story.write_story(text or "a kind little hero helps a friend", hero, friend, env, p["duration"], p["language"], p["seed"])
            p["script"] = text
        else:
            p["script"] = text
        lines = story.parse_script(text)
        if not lines:
            raise ValueError("The story is empty.")
        p["scenes"] = story.build_scenes(lines, hero, friend, p["language"])
        p.save()
        return p["scenes"]

    def make_storyboard(self, thumbs=None, timeline=None):
        p = self.p
        out = p.output / "storyboard.png"
        return storyboard.make_storyboard(p["scenes"], out, p.asset("hero")["body"], p.asset("friend")["body"], p["language"], thumbs, timeline)

    # ------------------------------------------------------------------ 7: voices
    def voices(self, speed=1.0):
        p = self.p
        hero, friend = p.asset("hero"), p.asset("friend")
        res = []
        rate = f"+{int(round((speed - 1) * 100))}%"
        for i, sc in enumerate(p["scenes"]):
            if self.cancel.is_set():
                raise render.Cancelled("Cancelled")
            self.progress("voices", i / len(p["scenes"]), f"Voice {i + 1}/{len(p['scenes'])}")
            if not sc["text"].strip():
                res.append(None)
                continue
            vp = None
            if sc.get("role") in ("hero", "friend"):
                c = hero if sc["role"] == "hero" else friend
                ve = c["voices"].get("edge_bn" if p["language"] == "bn" else "edge_en")
                vk = c["voices"].get("kokoro", "af_heart")
                vp = c["voices"].get("piper_bn" if p["language"] == "bn" else "piper_en")
                pitch, crate = c.get("pitch", "+0Hz"), c.get("rate", "+0%")
                r = f"{int(crate.strip('%')) + int(rate.strip('%')):+d}%"
                sp = speed
                if p.get("emotion_voice"):
                    emo = sc.get("expr_hero") if sc["role"] == "hero" else sc.get("expr_friend")
                    sp, r, pitch = narration.delivery(emo, speed, r, pitch)
                deep = False
            else:
                nv, kind = p["narrator_voice"], narration.voice_kind(p["narrator_voice"])
                ve = nv if kind == "edge" else ("bn-BD-NabanitaNeural" if p["language"] == "bn" else "en-US-AnaNeural")
                vk = nv if kind == "kokoro" else "af_heart"
                vp = nv if kind == "piper" else None
                pitch, r = "+0Hz", rate
                sp = speed
                deep = p.get("narrator_style") == "deep"
                if deep:
                    if kind != "kokoro":
                        vk = "am_onyx"
                    if kind != "edge":
                        ve = "bn-BD-PradeepNeural" if p["language"] == "bn" else "en-US-AndrewNeural"
                    sp, r = speed * 0.94, f"{int(rate.strip('%')) - 6:+d}%"
            info = narration.synth_line(sc["text"], ve, vk, p["voice_engine"], p["language"], p.cache / "voice", rate=r, pitch=pitch, speed=sp,
                                        align="whisper" if p.get("whisper_align") else "none", voice_piper=vp, deep=deep)
            res.append(info)
        self.progress("voices", 1.0, "Voices ready")
        return res

    # ------------------------------------------------------------------ timeline + 5, 6, 8: plans for Blender
    def timeline(self, vinfo):
        p = self.p
        scenes = p["scenes"]
        durs = []
        for sc, vi in zip(scenes, vinfo):
            d = vi["dur"] if vi else 0.0
            hold = sum(e.get("hold", 0) for e in vfx.time_effects(sc))
            durs.append(max(MIN_DUR.get(sc["action"], 2.4) + hold, LEAD + d + 0.45))
        durs[-1] += CREDITS
        total = sum(durs)
        target = float(p["duration"])
        if total < target:
            w = [EXTRA_W.get(s["action"], 0.5) for s in scenes]
            extra = target - total
            durs = [d + extra * wi / sum(w) for d, wi in zip(durs, w)]
        return durs

    def plan(self, quality="final"):
        p = self.p
        p.ensure_dirs()
        q = QUALITY[quality]
        fps = int(p["fps"])
        W, H = q["out"]
        rs = float(p.get("render_scale", 1.0))
        rw, rh = int(round(q["render"][0] * rs / 2) * 2), int(round(q["render"][1] * rs / 2) * 2)
        vinfo = self.voices()
        durs = self.timeline(vinfo)
        if sum(durs) > p["duration"] * 1.1:
            self.log(f"Narration is long ({sum(durs):.1f}s for a {p['duration']}s video): speaking 12% faster.")
            vinfo = self.voices(speed=1.12)
            durs = self.timeline(vinfo)
        hero, friend, envs = p.asset("hero"), p.asset("friend"), p.asset("environment")
        rc = {"hero": characters.build_recipe(hero), "friend": characters.build_recipe(friend)}
        layout = environments.build_layout(envs)
        scenes = [dict(s) for s in p["scenes"]]
        effects, taus = [], []
        for i, (sc, D) in enumerate(zip(scenes, durs)):
            tail = TAIL if i < len(scenes) - 1 else 0.0
            ef = vfx.time_effects(sc)
            A, tau = animation.time_warp(D + tail, fps, ef)
            sc["_A"] = A
            effects.append(ef)
            taus.append(tau)
        xs, v_prev = animation.plan_story(scenes, durs, hero["height"], friend["height"])
        anchor = next((i for i, s in enumerate(scenes) if s["action"] in ("drop", "notice", "talk", "help")), len(scenes))
        state = {"items": "basket", "friend_x": animation.X_MEET}
        t0 = 0.0
        plan = {"scenes": [], "fps": fps, "W": W, "H": H, "render": [rw, rh], "quality": quality}
        sub_lines, nar, events, trans = [], [], [], []
        cont_issues, looks = [], []
        for i, sc in enumerate(scenes):
            D, tau, A = durs[i], taus[i], sc["_A"]
            n = len(tau)
            vi = vinfo[i]
            lines = []
            if vi:
                ln = {"role": sc.get("role"), "s": LEAD, "e": LEAD + vi["dur"]}
                if sc.get("role"):
                    ln["mouth"], ln["wide"] = narration.lipsync(vi["wav"], fps)
                lines.append(ln)
                sub_lines.append({"start": t0 + LEAD, "words": vi["words"]})
                nar.append((t0 + LEAD, vi["wav"]))
            x0 = xs[i] if i <= anchor else state.get("hero_x", xs[i])
            an, state = animation.plan_scene(sc, A, tau, fps, x0, v_prev[i], state, hero, friend, lines, p["seed"] * 100 + i)
            cont_issues += continuity.check_scene(sc, an, fps, solo=bool(sc.get("solo")))
            # "mover": "friend" -> the friend character plays the moving part (the story names the friend as the doer)
            # "solo": true -> the other character is off screen; "no_basket": true -> basket and items hidden
            sc_chars = rc
            if sc.get("mover") == "friend":
                sc_chars = {"hero": rc["friend"], "friend": rc["hero"]}
            if sc.get("solo"):    # frame the camera on the one character, then send the other far away
                an["friend"]["x"] = list(an["hero"]["x"])
            if sc.get("solo") or sc.get("no_basket") or sc.get("mover") == "friend":
                an["basket"]["z"] = [-50.0] * len(an["basket"]["z"])
                for trk in an["items"]:
                    trk["z"] = [-50.0] * len(trk["z"])
            cam = camera.plan_camera(sc, an, n, fps, hero["height"], friend["height"], lines, seed=p["seed"] + i,
                                     zoom_punch="zoom_punch" in sc.get("fx", []))
            if sc.get("solo"):
                an["friend"]["x"] = [v + 200.0 for v in an["friend"]["x"]]
            parts = vfx.particles(sc, envs, an, tau, cam["loc"], seed=p["seed"] + 31 * i, fps=fps)
            post = vfx.post_effects(effects[i], A, tau, fps)
            spec = {"scene": sc["id"], "frames": n, "fps": fps, "res": [rw, rh], "engine": p["engine"], "samples": q["samples"],
                    "cycles_samples": p["cycles_samples"], "motion_blur": q["motion_blur"], "dof": p["dof"], "env": layout,
                    "characters": sc_chars, "anim": {k: an[k] for k in ("hero", "friend", "items", "basket")}, "camera": cam,
                    "particles": parts, "prop": sc.get("prop", "apple")}
            looks.append((sc["id"], sc_chars, sc_chars is not rc))
            if p.get("three_point", True):
                spec["lighting"] = lighting_for(sc, layout, hero if sc_chars is rc else friend)
            if p.get("style", "3d") == "2d":      # only added for 2D, so existing 3D render caches stay valid
                spec["style"] = "2d"
            h = stable_hash(spec)
            out_dir = p.renders / f"{quality}_{rw}x{rh}" / f"scene_{sc['id']:02d}_{h}"
            spec["out_dir"] = str(out_dir)
            spec_path = p.cache / "specs" / f"scene_{sc['id']:02d}_{quality}.json"
            spec_path.parent.mkdir(parents=True, exist_ok=True)
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            for e in an["events"]:
                if e["t"] <= D:
                    events.append({**e, "t": t0 + e["t"]})
            for fx in post:
                if fx["kind"] == "freeze":
                    events.append({"t": t0 + fx["t0"], "kind": "freeze"})
            tr = TRANSITION.get(sc["action"], "fade") if i else "cut"
            if i and tr in ("whip", "zoom", "flash"):
                trans.append(t0)
            plan["scenes"].append({"id": sc["id"], "start": round(t0, 4), "dur": D, "tail": TAIL if i < len(scenes) - 1 else 0.0,
                                   "frames": n, "out_dir": str(out_dir), "spec": str(spec_path), "transition": tr, "post": post,
                                   "action": sc["action"], "camera": sc["camera"], "mid": int(n * 0.55) + 1})
            t0 += D
        plan["total"] = round(t0, 3)
        plan["subtitles"] = subtitles.build_events(sub_lines)
        plan["narration"] = nar
        plan["events"] = events
        plan["transitions"] = trans
        cont_issues += continuity.check_appearance(looks)
        plan["continuity"] = continuity.summary(cont_issues)
        plan["continuity"]["issues_list"] = cont_issues
        if cont_issues:
            self.log(f"Continuity: {len(cont_issues)} issue(s), {plan['continuity']['fixed']} fixed automatically")
        try:
            tl = production.build_timeline(p["title"], scenes, plan, envs, hero, friend, events, p["music_mood"])
            (p.output / f"production_timeline_{quality}.json").write_text(json.dumps(tl, indent=1, ensure_ascii=False), encoding="utf-8")
        except Exception as e:      # the timeline is documentation; never stop a render for it
            self.log(f"Production timeline not written: {e}")
        (p.output / f"timeline_{quality}.json").write_text(json.dumps({k: v for k, v in plan.items() if k != "events"}, indent=1), encoding="utf-8")
        self.log(f"Plan ready: {len(scenes)} scenes, {plan['total']:.1f}s, render {rw}x{rh} -> {W}x{H}")
        return plan

    # ------------------------------------------------------------------ 11: render
    def make_renderer(self):
        self.renderer = render.RenderManager(find_blender(self.p.get("blender_path", "")), self.p.get("parallel_jobs", 1),
                                             log=self.log, progress=lambda d, t: self.progress("render", d / max(1, t), f"Frame {d}/{t}"),
                                             cancel=self.cancel)
        return self.renderer

    def render(self, plan):
        def jobs_for(scs):
            return [{"name": f"Scene {s['id']}", "spec": s["spec"], "out_dir": s["out_dir"], "frames": s["frames"]} for s in scs]
        r = self.make_renderer()
        r.render_scenes(jobs_for(plan["scenes"]))
        if self.cancel.is_set():
            return
        # inspect every frame; broken ones are drawn again once, the rest is reported
        rep = frame_qa.repair_scenes(plan, lambda scs: r.render_scenes(jobs_for(scs)), log=self.log)
        plan["frame_qa"] = rep
        (self.p.output / f"frame_qa_{plan['quality']}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")

    def storyboard_stills(self):
        """Render one still per scene (fast preview settings) and put them into the storyboard."""
        plan = self.plan("preview")
        r = self.make_renderer()
        thumbs, tl = {}, {}
        for i, s in enumerate(plan["scenes"]):
            if self.cancel.is_set():
                raise render.Cancelled("Cancelled")
            self.progress("stills", i / len(plan["scenes"]), f"Still {i + 1}/{len(plan['scenes'])}")
            out = self.p.cache / "stills" / f"scene_{s['id']:02d}_{Path(s['out_dir']).name}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            if not out.exists():
                spec = json.loads(Path(s["spec"]).read_text(encoding="utf-8"))
                spec["res"] = [360, 640]
                spec["samples"] = 4
                sp = self.p.cache / "specs" / f"still_{s['id']:02d}.json"
                sp.write_text(json.dumps(spec), encoding="utf-8")
                r.still(sp, s["mid"], out)
            thumbs[s["id"]] = str(out)
            tl[s["id"]] = (s["start"], s["start"] + s["dur"])
        self.progress("stills", 1.0, "Storyboard stills ready")
        return self.make_storyboard(thumbs, tl)

    # ------------------------------------------------------------------ 10 + 12: audio, export, QA
    def mix(self, plan):
        p = self.p
        out = p.output / f"soundtrack_{plan['quality']}.wav"
        stats = audio.mix(plan["total"], plan["narration"], plan["events"], plan["transitions"], p["music_mood"], p.get("music_file", ""),
                          float(p["music_volume"]), p.asset("environment").get("time", "morning"), p["seed"], out)
        return out, stats

    def export(self, plan, wav, stats):
        p = self.p
        ff = find_ffmpeg()
        if not ff:
            raise RuntimeError("FFmpeg not found. Run the install script.")
        name = f"{slug(p['title'])}_{plan['W']}x{plan['H']}" + ("_preview" if plan["quality"] == "preview" else "")
        mp4 = p.output / f"{name}.mp4"
        engines = sorted({json.loads(Path(w.replace('.wav', '.json')).read_text(encoding='utf-8'))['engine'] for _, w in plan["narration"]})
        logo = ASSETS / "branding" / "logo.png"
        comp = qa_export.Compositor(plan, plan["W"], plan["H"], plan["fps"], p["language"], p["title"], p.get("credit", ""), [],
                                    plan["subtitles"] if p["subtitles"] else None,
                                    channel=p.get("channel", ""), logo=logo if logo.exists() else None)
        qa_export.export(comp, wav, mp4, ff, progress=lambda k, n: self.progress("export", k / n, f"Encoding {k}/{n}"), cancel=self.cancel)
        subtitles.write_srt(plan["subtitles"], mp4.with_suffix(".srt"))
        rep = qa_export.run_qa(plan, mp4, ff, plan["W"], plan["H"], plan["fps"], stats, plan["subtitles"], p["language"])
        rep["checks"] += qa_export.production_checks(plan)
        rep["ok"] = all(c["ok"] for c in rep["checks"])
        mp4.with_name(mp4.stem + "_qa.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
        mp4.with_name(mp4.stem + "_qa.txt").write_text(qa_export.report_text(rep), encoding="utf-8")
        self.log(qa_export.report_text(rep))
        return mp4, rep

    def run_all(self, quality="final"):
        t0 = time.time()
        p = self.p
        if not p["scenes"]:
            self.generate_scenes()
        self.make_storyboard()
        plan = self.plan(quality)
        self.render(plan)
        self.progress("audio", 0.2, "Mixing audio")
        wav, stats = self.mix(plan)
        mp4, rep = self.export(plan, wav, stats)
        p.save()
        self.log(f"Finished in {(time.time() - t0) / 60:.1f} min: {mp4}")
        return mp4, rep

    def stop(self):
        self.cancel.set()
        if self.renderer:
            self.renderer.stop()


def character_preview(char_spec, out_png, env_spec=None, blender_path=""):
    """Character creator: render one character still with Blender."""
    from .assets import get_asset
    env = env_spec or get_asset("environment", "sunny_village")
    spec = {"mode": "character", "frames": 1, "fps": 30, "res": [480, 640], "engine": "EEVEE", "samples": 8, "dof": False,
            "env": environments.build_layout(env), "characters": {"hero": characters.build_recipe(char_spec)}}
    sp = Path(out_png).with_suffix(".json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(spec), encoding="utf-8")
    r = render.RenderManager(find_blender(blender_path))
    return r.still(sp, 1, out_png)
