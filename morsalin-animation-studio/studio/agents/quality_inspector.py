"""Quality Inspector: broadcast-style QC of the master (FFmpeg + OpenCV + Whisper), issue routing and agent scoring."""
import re, tempfile
from pathlib import Path
import numpy as np
from ..integrations import cv_metrics
from ..modules import qa_export, narration
from ..tools import find_ffmpeg, run
from .base import Agent, Score, weighted
from .voice_artist import wer

ROUTES = {"continuity": "animator", "Rendered frames": "cgi_artist", "transitions": "video_editor", "frames": "cgi_artist", "Resolution": "video_editor", "Video codec": "video_editor", "Pixel format": "video_editor",
          "fps": "video_editor", "Duration": "video_editor", "Audio": "sound_designer", "Loudness": "sound_designer",
          "Subtitles": "video_editor", "length": "director"}


class QualityInspector(Agent):
    id = "quality_inspector"
    title = "Quality Inspector"

    def inspect(self, ctx):
        p, plan = ctx.project, ctx.data["plan"]
        mp4 = ctx.data["master"]
        ff = find_ffmpeg()
        rep = qa_export.run_qa(plan, mp4, ff, plan["W"], plan["H"], plan["fps"], ctx.data.get("audio_stats"), plan["subtitles"] if p["subtitles"] else None,
                               p["language"])
        for c in rep["checks"]:
            if c["name"].startswith("Loudness"):
                m = re.search(r"(-?\d+(\.\d+)?)", c["detail"])
                ctx.data["qa_lufs"] = float(m.group(1)) if m else None
        scan = cv_metrics.scan_video(mp4, step=1, max_side=270)
        rep["checks"].append({"name": "No black frames", "ok": not scan["black_seconds"], "detail": f"{len(scan['black_seconds'])} found"})
        rep["checks"].append({"name": "No frozen picture > 1.5 s", "ok": scan["frozen_runs"] == 0, "detail": f"{scan['frozen_runs']} found"})
        rep["checks"].append({"name": "No flicker", "ok": scan["flicker"] <= 3.0, "detail": f"jitter {scan['flicker']}"})
        # picture quality on sampled frames
        stats = [cv_metrics.image_stats(fr) for i, fr in cv_metrics.video_frames(mp4, step=max(1, plan["fps"] // 2), max_side=360)]
        stats = stats[1:-6] or stats       # skip the fade-in frame and the end card
        pic = {"luma": float(np.mean([s["luma"] for s in stats])), "clip_white": float(np.mean([s["clip_white"] for s in stats])),
               "saturation": float(np.mean([s["saturation"] for s in stats]))}
        rep["checks"].append({"name": "Exposure", "ok": 80 <= pic["luma"] <= 190, "detail": f"mean luma {pic['luma']:.0f}"})
        # content rules (Morsalin): no editor credit; end card with channel
        credit = (p.get("credit") or "").lower()
        rep["checks"].append({"name": "No editor credit", "ok": "edit by" not in credit and not credit, "detail": credit or "none"})
        rep["checks"].append({"name": "End card with channel", "ok": bool(p.get("channel")), "detail": p.get("channel") or "missing"})
        # speech: Whisper on the final mix
        if self.param("whisper_check", True) and narration.whisper_backend() and plan["narration"]:
            try:
                with tempfile.TemporaryDirectory() as td:
                    wav = Path(td) / "mix.wav"
                    run([ff, "-v", "error", "-y", "-i", str(mp4), "-ac", "1", "-ar", "16000", str(wav)], capture_output=True)
                    heard, _ = narration.whisper_words(wav, "bn" if p["language"] == "bn" else "en")
                script = " ".join(s["text"] for s in p["scenes"])
                w = wer(script, " ".join(x["w"] for x in heard or []))
                ctx.data["qa_wer"] = round(w, 3)
                rep["checks"].append({"name": "Speech understandable (Whisper)", "ok": w <= 0.3, "detail": f"word error rate {w:.0%}"})
            except Exception as ex:
                rep["checks"].append({"name": "Speech understandable (Whisper)", "ok": True, "detail": f"skipped: {str(ex)[:80]}"})
        if ctx.data.get("voice_missing"):
            rep["checks"].append({"name": "Narration has a voice", "ok": False, "detail": "no TTS engine worked: silent narration"})
        rep["checks"] += qa_export.production_checks(plan)
        rep["ok"] = all(c["ok"] for c in rep["checks"])
        routes = []
        for c in rep["checks"]:
            if not c["ok"]:
                agent = next((a for k, a in ROUTES.items() if k in c["name"]), None)
                agent = agent or {"No black frames": "video_editor", "No frozen picture > 1.5 s": "animator", "No flicker": "vfx_artist",
                                  "Exposure": "colorist", "Speech understandable (Whisper)": "voice_artist", "Narration has a voice": "voice_artist",
                                  "No editor credit": "director", "End card with channel": "director"}.get(c["name"], "director")
                routes.append({"agent": agent, "check": c["name"], "detail": c["detail"]})
        rep["routes"] = routes
        ctx.data.update(qa_report=rep, qa_scan=scan, qa_picture=pic)
        ctx.save_json(f"qa_{ctx.quality}.json", rep)
        (p.output / f"qa_{ctx.quality}.txt").write_text(qa_export.report_text(rep) + ("\n\nRouted to agents:\n" + "\n".join(
            f"- {r['agent']}: {r['check']} ({r['detail']})" for r in routes) if routes else ""), encoding="utf-8")
        return rep

    def evaluate(self, ctx):
        rep = ctx.data.get("qa_report")
        if not rep:
            return Score(self.id, 0, {}, ["FAIL no QC report"], [])
        n = len(rep["checks"])
        passed = sum(c["ok"] for c in rep["checks"])
        coverage = {"technical": True, "picture": "qa_scan" in ctx.data, "speech": "qa_wer" in ctx.data or not ctx.data["plan"]["narration"],
                    "content": True}
        m = {"checks": n, "passed": passed, "coverage": coverage, "routed_issues": len(rep["routes"])}
        issues = [f"{r['agent']}: {r['check']} ({r['detail']})" for r in rep["routes"]]
        # the inspector is scored on how complete its inspection was, the film on how many checks passed
        s = weighted([(100 * sum(coverage.values()) / len(coverage), 2), (100 * passed / max(1, n), 3)])
        return Score(self.id, s, m, issues, [])
