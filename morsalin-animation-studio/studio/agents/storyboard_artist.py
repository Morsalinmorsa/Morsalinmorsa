"""Storyboard Artist: shot plan (camera per scene, no repeats), storyboard sheet, optional ComfyUI concept frames."""
from pathlib import Path
from ..modules import storyboard
from ..integrations.comfyui import ComfyClient, txt2img_workflow, fit_size
from .base import Agent, Score, weighted

ALTERNATIVES = {"closeup": ["two_shot", "low_hero", "orbit"], "two_shot": ["orbit", "closeup", "low_wide"],
                "track_side": ["track_front", "low_wide"], "track_front": ["track_side", "low_hero"],
                "low_wide": ["establish", "two_shot"], "orbit": ["low_hero", "two_shot"], "low_hero": ["closeup", "orbit"],
                "establish": ["crane_out", "low_wide"], "crane_out": ["establish", "orbit"],
                "medium": ["ots", "closeup", "two_shot"], "ots": ["medium", "closeup"], "dolly_in": ["closeup", "ots", "medium"]}


def fix_repeats(cams, window=1):
    """Replace a camera that was used in the previous `window` scenes by the first unused alternative."""
    out = list(cams)
    for i in range(1, len(out)):
        recent = out[max(0, i - window):i]
        if out[i] in recent:
            for alt in ALTERNATIVES.get(out[i], []):
                if alt not in recent and (i + 1 >= len(out) or alt != out[i + 1]):
                    out[i] = alt
                    break
    return out


class StoryboardArtist(Agent):
    id = "storyboard_artist"
    title = "Storyboard Artist"

    def run(self, ctx):
        p = ctx.project
        scenes = p["scenes"]
        before = [s["camera"] for s in scenes]
        after = fix_repeats(before, int(self.param("variety_strength", 1)))
        for s, c in zip(scenes, after):
            s["camera"] = c
        changed = sum(a != b for a, b in zip(before, after))
        if changed:
            self.log(f"Changed {changed} repeated camera(s) for shot variety.")
        p.save()
        thumbs = {}
        if self.param("concept_frames", True) and ctx.comfy is not None and ctx.comfy.alive():
            thumbs = self.attempt("ComfyUI concept frames", lambda: self.concept_frames(ctx), [("storyboard without AI frames", lambda e: {})],
                                  project=p)
        out = p.output / "storyboard.png"
        self.attempt("draw storyboard", lambda: storyboard.make_storyboard(scenes, out, p.asset("hero")["body"], p.asset("friend")["body"],
                                                                           p["language"], thumbs), project=p)
        self.remember(p, cameras=after, concept_frames=len(thumbs))
        ctx.data["storyboard"] = str(out)
        return out

    def concept_frames(self, ctx):
        p = ctx.project
        c = ctx.comfy
        ckpts = c.checkpoints()
        if not ckpts:
            raise RuntimeError("ComfyUI has no checkpoint model installed")
        w, h = fit_size(9, 16, ctx.hp.comfyui_max_side)
        hero, friend = p.asset("hero"), p.asset("friend")
        thumbs = {}
        for s in p["scenes"]:
            prompt = (f"children's book illustration, soft colours, cute cartoon, {s['camera'].replace('_', ' ')} shot, "
                      f"{hero['name']} ({hero.get('noun') or 'child'}) and {friend['name']} ({friend.get('noun') or 'friend'}) in a village, {s['text']}")
            out = p.cache / "concept" / f"scene_{s['id']:02d}.png"
            if not out.exists():
                c.generate(txt2img_workflow(prompt, ckpt=ckpts[0], width=w, height=h, seed=p["seed"] * 100 + s["id"]), [out])
            thumbs[s["id"]] = str(out)
        c.free_memory()
        return thumbs

    def evaluate(self, ctx):
        p = ctx.project
        cams = [s["camera"] for s in p["scenes"]]
        n = max(1, len(cams))
        repeats = sum(a == b for a, b in zip(cams, cams[1:]))
        variety = len(set(cams)) / n
        sheet = Path(ctx.data.get("storyboard", p.output / "storyboard.png"))
        ok = sheet.exists() and sheet.stat().st_size > 10000
        m = {"shot_variety": round(variety, 2), "consecutive_repeats": repeats, "establishing_first": cams[0] == "establish" if cams else False,
             "sheet_ok": ok}
        issues = []
        if repeats:
            issues.append(f"{repeats} camera repeat(s) in a row")
        if not ok:
            issues.append("FAIL storyboard sheet missing")
        s = weighted([(min(100, variety * 160), 3), (100 - 35 * repeats, 3), (100 if m["establishing_first"] else 60, 1), (100 if ok else 0, 3)])
        return Score(self.id, s, m, issues, ["Use more camera types."] if variety < 0.5 else [])
