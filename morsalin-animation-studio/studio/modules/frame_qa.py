"""Rendered-frame inspection and automatic repair.

After Blender renders a scene, every frame is checked:
* missing     - the PNG is not there;
* unreadable  - the file is cut short / corrupt (a crashed render);
* black       - almost no light (a failed render, missing world or broken lighting);
* blank       - one flat colour (the scene did not build: missing models or textures).
Bad frames are deleted so the resumable renderer draws only those frames again. The pipeline calls
`repair_scenes` once more after the second pass; anything still broken is reported, never hidden.
"""
from pathlib import Path
from PIL import Image, ImageStat

BLACK_MEAN = 6.0        # 0..255
BLANK_STD = 1.5


def inspect_frame(path):
    p = Path(path)
    if not p.exists():
        return "missing"
    try:
        with Image.open(p) as im:
            im.draft("RGB", (64, 64))
            small = im.convert("L").resize((48, 85))
    except Exception:
        return "unreadable"
    st = ImageStat.Stat(small)
    if st.mean[0] < BLACK_MEAN:
        return "black"
    if st.stddev[0] < BLANK_STD:
        return "blank"
    return None


def scan_scene(out_dir, frames):
    """Return {frame number: problem} for one rendered scene."""
    bad = {}
    for f in range(1, frames + 1):
        prob = inspect_frame(Path(out_dir) / f"f_{f:04d}.png")
        if prob:
            bad[f] = prob
    return bad


def repair_scenes(plan, rerender, log=print):
    """Scan every scene; delete bad frames and let `rerender(jobs)` draw them again (once).
    Returns a report: {"scenes": {id: {"bad": n, "repaired": n, "unresolved": {frame: problem}}}, "ok": bool}."""
    report = {}
    todo = []
    for s in plan["scenes"]:
        bad = scan_scene(s["out_dir"], s["frames"])
        report[s["id"]] = {"bad": len(bad), "repaired": 0, "unresolved": {}}
        if bad:
            log(f"Scene {s['id']}: {len(bad)} bad frame(s) ({', '.join(sorted(set(bad.values())))}), rendering them again")
            for f, prob in bad.items():
                fp = Path(s["out_dir"]) / f"f_{f:04d}.png"
                if prob != "missing" and fp.exists():
                    fp.unlink()
            todo.append((s, bad))
    if todo:
        rerender([s for s, _ in todo])
        for s, bad in todo:
            still = scan_scene(s["out_dir"], s["frames"])
            report[s["id"]]["repaired"] = len(bad) - len([f for f in bad if f in still])
            report[s["id"]]["unresolved"] = {str(f): p for f, p in still.items()}
    ok = all(not r["unresolved"] for r in report.values())
    return {"ok": ok, "scenes": report}
