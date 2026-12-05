"""Fast tests for the agent system (no rendering). Slow, real-output tests: python -m studio.agents evaluate."""
import json, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import numpy as np
import pytest


@pytest.fixture(autouse=True)
def agent_data(tmp_path, monkeypatch):
    """Keep learning files of tests out of the real agent_data folder."""
    from studio.agents import base
    monkeypatch.setattr(base, "AGENT_DATA", tmp_path / "agent_data")
    return tmp_path / "agent_data"


def test_safe_io_backup_and_atomic(tmp_path):
    from studio.agents import safe_io
    f = tmp_path / "proj" / "out" / "video.txt"
    assert safe_io.write_text(f, "v1", root=tmp_path / "proj") is None
    assert safe_io.write_text(f, "v1", root=tmp_path / "proj") is None          # same content: no backup
    b = safe_io.write_text(f, "v2", root=tmp_path / "proj")
    assert b and Path(b).read_text() == "v1" and "backups" in str(b)
    assert f.read_text() == "v2"
    src = tmp_path / "new.txt"
    src.write_text("v3")
    b2 = safe_io.place_file(src, f, root=tmp_path / "proj", move=True)
    assert Path(b2).read_text() == "v2" and f.read_text() == "v3" and not src.exists()


def test_hardware_profile_and_encoder_args():
    from studio.agents.resources import detect, simulate_rtx3060ti, encoder_args, report_text
    hp = detect(test_encoder=False)
    assert hp.render_jobs_final >= 1 and hp.ram_total_gb > 0
    rtx = simulate_rtx3060ti()
    assert rtx.low_vram and rtx.render_jobs_final == 1 and "--lowvram" in rtx.comfyui_args and rtx.cycles_device == "OPTIX"
    assert "h264_nvenc" in encoder_args("h264_nvenc", "final") and "-crf" in encoder_args("libx264", "draft")
    assert "RTX 3060 Ti" in report_text(rtx)


def test_parse_brief_english_bangla():
    from studio.agents.director import parse_brief
    b = parse_brief("A 45 sec 2D story: Arif and Nanu share books, 4K")
    assert (b["duration"], b["style"], b["quality"], b["hero"], b["friend"], b["lesson"]) == (45, "2d", "4k", "arif", "nanu", "share")
    b = parse_brief("তারা আর দাদুর ১ মিনিটের গল্প")
    assert b["language"] == "bn" and b["duration"] == 60 and b["hero"] == "tara" and b["friend"] == "dadu"
    assert "তারা" in b["title"]
    assert parse_brief("Make 3 stories about Tara")["duration"] == 30        # "3 stories" is not 3 seconds


def test_script_writer_split_and_fit():
    from studio.agents.script_writer import split_line, ScriptWriter
    long = "Tara walked to the big school fair with her red bag, and her friend Arif was very excited about the painting contest."
    parts = split_line(long, 12)
    assert len(parts) >= 2 and all(len(p.split()) <= 12 for p in parts)
    d = split_line('Dadu: "Thank you so much Tara, you are the kindest girl in the whole village, and I am very happy today."', 10)
    assert all(p.startswith('Dadu: "') for p in d)
    lines = ["One morning Tara ran to the fair.", "Suddenly Dadu tripped and the mangoes rolled everywhere!", "Tara stopped.",
             'Tara: "I will help you!"', "Tara picked up every mango and caught the last one.", "Tara learned that kindness matters."]
    fit = ScriptWriter.fit(lines, 12, "en")
    assert len(fit) <= 4 and fit[-1] == lines[-1] and 'Tara: "I will help you!"' in fit and lines[1] in fit


def test_storyboard_fix_repeats():
    from studio.agents.storyboard_artist import fix_repeats
    out = fix_repeats(["establish", "closeup", "closeup", "closeup", "two_shot", "two_shot"])
    assert all(a != b for a, b in zip(out, out[1:]))


def test_wer():
    from studio.agents.voice_artist import wer
    assert wer("Thank you, Tara!", "thank you tara") == 0
    assert abs(wer("one two three four", "one two four") - 0.25) < 1e-9
    assert wer("আমি সাহায্য করব।", "আমি সাহায্য করব") == 0


def test_grade_and_finisher_are_sane():
    from studio.agents.colorist import apply_grade, lab_to_rgb_offset
    from studio.agents.vfx_artist import Finisher
    img = np.full((64, 36, 3), 90, np.float32)
    g = {"gain": 1.3, "contrast": 1.05, "saturation": 1.2, "warmth": 0.2, "offset": lab_to_rgb_offset([120, 128, 128], np.array([3.0, -2.0]))}
    out = apply_grade(img, g)
    assert out.mean() > img.mean() and np.isfinite(out).all() and out.max() <= 255
    f = Finisher(36, 64, bloom=0.2, grain=3, light_leak=0.1)
    o = f.apply(np.full((64, 36, 3), 250, np.float32), 0, 0.5)
    assert o.shape == (64, 36, 3) and np.isfinite(o).all()


def test_agent_learning_rules_and_amendments():
    from studio.agents.colorist import Colorist
    from studio.agents.base import Score
    c = Colorist(lambda m: None)
    assert c.param("match_strength") == 0.6
    changes = c.learn(Score("colorist", 60, {"scene_delta_e": 12.0, "saturation_out": 130}))
    assert changes == [("match_strength", 0.6, 0.7)]
    assert Colorist(lambda m: None).param("match_strength") == 0.7                # persisted
    assert "strength raised to 0.7" in c.instructions
    c.learn(Score("colorist", 60, {"scene_delta_e": 12.0}))
    assert c.instructions.count("rule:match") == 1                                # amendment replaced, not duplicated
    c.learn(Score("colorist", 95, {"scene_delta_e": 2.0, "saturation_out": 120}))
    assert c.techniques(90) and c.techniques(90)[-1]["technique"] == "lab_match"


def test_attempt_recovery_is_logged(tmp_path):
    from studio.agents.sound_designer import SoundDesigner
    from studio.agents.base import RecoveryFailed
    a = SoundDesigner(lambda m: None)
    calls = []

    def boom():
        raise OSError("music file missing")
    assert a.attempt("mix", boom, [("first fix", lambda e: (_ for _ in ()).throw(ValueError("no"))), ("second fix", lambda e: "ok")]) == "ok"
    errs = (a.data / "errors.jsonl").read_text()
    assert "music file missing" in errs and "second fix" in errs
    with pytest.raises(RecoveryFailed):
        a.attempt("mix", boom, [])


def test_profiles_complete():
    from studio.agents import AGENT_IDS
    from studio.agents.base import KB
    for aid in AGENT_IDS:
        prof = json.loads((KB / aid / "profile.json").read_text(encoding="utf-8"))
        for k in ("skills", "tools", "workflows", "tests", "params", "rules"):
            assert k in prof, (aid, k)
        assert (KB / aid / "instructions.md").read_text(encoding="utf-8").strip()
        assert (KB / aid / "knowledge.md").read_text(encoding="utf-8").strip()
        assert prof["tests"], aid
        for r in prof["rules"]:
            assert r["param"] in prof["params"], (aid, r["param"])


def test_crew_has_12_agents():
    from studio.agents import crew, AGENT_IDS
    c = crew(lambda m: None)
    assert sorted(c) == sorted(AGENT_IDS) and len(c) == 12


class _FakeComfy(BaseHTTPRequestHandler):
    queued = []

    def log_message(self, *a):
        pass

    def _send(self, obj, raw=False, ctype="application/json"):
        data = obj if raw else json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/system_stats":
            self._send({"devices": [{"name": "cuda:0 NVIDIA GeForce RTX 3060 Ti", "vram_total": 8 << 30, "vram_free": 6 << 30}]})
        elif self.path.startswith("/object_info/CheckpointLoaderSimple"):
            self._send({"CheckpointLoaderSimple": {"input": {"required": {"ckpt_name": [["v1-5-pruned-emaonly.safetensors"]]}}}})
        elif self.path.startswith("/history/"):
            pid = self.path.split("/")[-1]
            self._send({pid: {"status": {"status_str": "success"}, "outputs": {"9": {"images": [{"filename": "mas_0001.png", "subfolder": "", "type": "output"}]}}}})
        elif self.path.startswith("/view"):
            from io import BytesIO
            from PIL import Image
            b = BytesIO()
            Image.new("RGB", (64, 64), (200, 100, 50)).save(b, "PNG")
            self._send(b.getvalue(), raw=True, ctype="image/png")
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/prompt":
            _FakeComfy.queued.append(body["prompt"])
            self._send({"prompt_id": "abc123"})
        elif self.path == "/free":
            _FakeComfy.queued.append({"free": body})
            self._send({})


def test_comfyui_client_with_mock_server(tmp_path):
    from studio.integrations.comfyui import ComfyClient, txt2img_workflow, fit_size
    srv = HTTPServer(("127.0.0.1", 0), _FakeComfy)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        c = ComfyClient(f"http://127.0.0.1:{srv.server_port}")
        assert c.alive() and c.vram_free_mb() == 6144 and c.checkpoints() == ["v1-5-pruned-emaonly.safetensors"]
        w, h = fit_size(9, 16, 768)
        assert h == 768 and w % 64 == 0 and w <= 432
        wf = txt2img_workflow("a girl helps her grandpa", width=w, height=h, seed=1)
        out = c.generate(wf, [tmp_path / "c.png"])
        assert Path(out[0]).stat().st_size > 50
        assert _FakeComfy.queued[0]["3"]["inputs"]["seed"] == 1
        c.free_memory()
        assert _FakeComfy.queued[-1] == {"free": {"unload_models": True, "free_memory": True}}
        from studio.agents.resources import ResourceManager, simulate_rtx3060ti
        logs = []
        ResourceManager(simulate_rtx3060ti(), logs.append, c).free_gpu_for_blender()
        assert any("Unloaded ComfyUI" in l for l in logs)
    finally:
        srv.shutdown()


def test_piper_routing_without_voices(tmp_path, monkeypatch):
    """Piper is skipped quietly in auto mode when its voice is not installed; asked for directly it explains how to get it."""
    from studio.modules import narration
    from studio.integrations import piper_tts
    monkeypatch.setattr(piper_tts, "PIPER_DIR", tmp_path / "none")
    with pytest.raises(RuntimeError) as e:
        narration.synth_line("Hello there.", "en-US-AnaNeural", "af_heart", "piper", "en", tmp_path)
    assert "piper_tts --download" in str(e.value)
    assert narration.voice_kind("en_US-lessac-medium") == "piper"
    assert narration.voice_kind("bn-BD-NabanitaNeural") == "edge"
    assert narration.voice_kind("af_heart") == "kokoro"


def test_piper_synth_resamples(monkeypatch):
    """The Piper wrapper with a stand-in voice object (real models are 60 MB downloads)."""
    from studio.integrations import piper_tts

    class Chunk:
        sample_rate = 22050
        audio_float_array = np.sin(np.arange(22050) / 10).astype(np.float32)

    class Voice:
        def synthesize(self, text, syn_config=None):
            assert abs(syn_config.length_scale - 0.9) < 1e-6
            yield Chunk()
    monkeypatch.setattr(piper_tts, "load", lambda v, use_cuda=False: Voice())
    a = piper_tts.synth("hello", "en_US-lessac-medium", length_scale=0.9)
    assert a.dtype == np.float32 and abs(len(a) - 48000) <= 2


def test_cv_scan_detects_black_and_frozen(tmp_path):
    from studio.tools import find_ffmpeg, run
    from studio.integrations import cv_metrics
    mp4 = tmp_path / "t.mp4"
    r = run([find_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=30:d=1.5", "-f", "lavfi", "-i", "color=c=black:s=160x120:r=30:d=1",
             "-f", "lavfi", "-i", "testsrc2=s=160x120:r=30:d=1", "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]",
             "-pix_fmt", "yuv420p", str(mp4)], capture_output=True)
    assert r.returncode == 0
    s = cv_metrics.scan_video(mp4, max_side=160)
    assert any(1.5 <= t <= 2.5 for t in s["black_seconds"])


def test_claude_agent_export(tmp_path):
    from studio.agents.claude_export import export
    files = export(tmp_path / "agents")
    assert len(files) == 12
    txt = Path(files[0]).read_text(encoding="utf-8")
    assert txt.startswith("---\nname: mas-") and "description:" in txt


def test_2d_style_in_source():
    from studio import BLENDER_SCRIPT
    src = BLENDER_SCRIPT.read_text(encoding="utf-8")
    assert 'STYLE2D = SPEC.get("style", "3d") == "2d"' in src and 'cd.type = "ORTHO"' in src


def test_resume_reloads_assets_for_later_stages(monkeypatch):
    """A resumed run skips finished stages but must still give CGI/VFX the layout and character recipes."""
    from studio.agents import director as dmod
    from studio.agents.cgi_artist import CGIArtist
    from studio.agents.evaluate import TestEnv
    monkeypatch.setattr(CGIArtist, "character_sheet", lambda self, ctx: None)        # no Blender in fast tests
    env = TestEnv("resume", story_text='Tara walked to the fair.\nDadu: "Thank you, Tara!"\nTara learned to be kind.',
                  story_mode="script", duration=12, voice_engine="kokoro")
    try:
        monkeypatch.setattr(dmod, "STAGES", ["idea", "script", "storyboard", "assets"])
        dmod.Director(lambda m: None).make(env.p, quality="draft")
        monkeypatch.setattr(dmod, "STAGES", ["idea", "script", "storyboard", "assets", "voice", "animation", "cgi", "vfx"])
        rep = dmod.Director(lambda m: None).make(env.p, quality="draft")          # a new Director = a new process resuming
        st = json.loads((env.p.folder / "agents" / "state.json").read_text())["stages"]
        assert not rep["failed_stages"], rep["failed_stages"]
        assert st["cgi@draft"]["done"] and st["vfx@draft"]["done"]
    finally:
        env.close()


def test_bangla_word_count_and_file_names():
    from studio.modules import story
    from studio.assets import slug
    assert story.word_count("হঠাৎ নানু হোঁচট খেলেন,") == 4             # vowel signs do not split words
    assert story.word_count("Don't worry, Dadu!") == 4                   # English unchanged
    a, b = slug("তারা আর নানু: ধৈর্যের গল্প"), slug("আরিফ আর দাদু: সততার গল্প")
    assert a.startswith("tara_ar_nanu") and b.startswith("ariph_ar_dadu") and a != b   # Bangla projects get their own folders
    assert slug("Tara and Dadu: A Story of Kindness") == "tara_and_dadu_a_story_of_kindness"
