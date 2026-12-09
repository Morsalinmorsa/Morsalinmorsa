"""Tests for the studio upgrade: environments, shot director, continuity, frame QA, timeline, voice delivery."""
import json
import numpy as np
from PIL import Image
from studio.modules import environments, shots, continuity, frame_qa, production, narration, story, camera, vfx
from studio.project import Project, QUALITY
from studio.assets import get_asset


def test_environment_types_times_weather():
    for t in environments.TYPES:
        for w in environments.WEATHER:
            for tm in environments.TIMES:
                L = environments.build_layout({"type": t, "weather": w, "time": tm})
                assert L["weather"] == w and L["time"] == tm
    town = environments.build_layout({"type": "town"})
    assert town["path"] == "road" and max(h["h"] for h in town["houses"]) > 3.4
    park = environments.build_layout({"type": "park"})
    assert not park["houses"] and any(p["kind"] == "bench" for p in park["props"]) and any(p["kind"] == "pond" for p in park["props"])
    rain = environments.build_layout({"weather": "rain"})
    clear = environments.build_layout({})
    assert rain["light"]["power"] < clear["light"]["power"] and rain["haze"] > clear["haze"]
    assert environments.build_layout({"weather": "tornado"})["weather"] == "clear"


def test_weather_particles():
    tau = np.arange(48) / 24
    an = {"hero": {"x": [0] * 48}, "friend": {"x": [1] * 48}, "events": []}
    cam = [[0, -3, 1]] * 48
    r = vfx.particles({"fx": [], "action": "walk"}, {"weather": "rain"}, an, tau, cam, fps=24)
    assert len(r["rain"]) > 100 and len(r["rain"][0]["z"]) == 48 and not r["snow"]
    s = vfx.particles({"fx": [], "action": "walk"}, {"weather": "snow"}, an, tau, cam, fps=24)
    assert len(s["snow"]) > 100 and min(s["snow"][0]["z"]) >= 0


def _scenes():
    txt = open("stories/sky_and_morsy.txt", encoding="utf-8").read()
    lines = story.parse_script(txt, ("Sky", "Morsy"))
    return story.build_scenes(lines, get_asset("character", "sky"), get_asset("character", "morsy"))


def test_shot_director_rules():
    sc = _scenes()
    cams = [s["camera"] for s in sc]
    assert cams[0] == "establish"
    assert all(a != b for a, b in zip(cams, cams[1:])), cams
    assert set(cams) & {"ots", "medium"} and len(set(cams)) >= 7
    for i in range(len(cams) - 3):
        assert max(cams[i:i + 4].count(c) for c in cams[i:i + 4]) <= 2
    assert all(c in story.CAMERAS for c in cams)


def test_emotions_from_dialogue():
    sc = {s["id"]: s for s in _scenes()}
    assert sc[9]["expr_hero"] == "angry"            # Sky: "I shout because you are always late!"
    assert sc[17]["expr_friend"] == "worried"       # Morsy: "Why did I shout at her?"
    assert sc[29]["expr_hero"] != "angry"           # "I love you too"


def test_new_camera_shots_frame_subject():
    n = 48
    an = {"hero": {"x": [4.5] * n, "y": [0.0] * n, "z": [0.0] * n}, "friend": {"x": [6.0] * n, "y": [0.05] * n, "z": [0.0] * n}, "events": []}
    for shot in ("medium", "ots", "dolly_in"):
        c = camera.plan_camera({"camera": shot, "action": "talk", "fx": []}, an, n, 24, 1.0, 1.0, [{"role": "hero", "s": 0, "e": 1}])
        loc = np.array(c["loc"])
        assert loc.shape == (n, 3) and np.all(loc[:, 1] < 0)           # camera on the -Y side, in front
        assert np.all(np.isfinite(c["lens"]))
    ots = np.array(camera.plan_camera({"camera": "ots", "action": "talk", "fx": []}, an, n, 24, 1.0, 1.0,
                                      [{"role": "hero", "s": 0, "e": 1}])["loc"])
    assert np.all(ots[:, 0] > 6.0)                                      # behind the listener (friend at x=6)


def _track(n, x, z=0.0, y=0.0, swing=20.0):
    return {"x": list(np.broadcast_to(x, n).astype(float)), "y": [y] * n, "z": [z] * n, "hip_L_rx": [swing] * n}


def test_continuity_fixes_floating_clipping_popping():
    n = 72
    hx = np.linspace(0, 4, n)
    an = {"hero": _track(n, hx), "friend": _track(n, 2.0, z=0.2, y=0.05, swing=0)}
    issues = continuity.check_scene({"id": 3, "action": "run"}, an, 24)
    kinds = {i["check"] for i in issues}
    assert {"floating", "clipping"} <= kinds
    assert max(an["friend"]["z"]) <= 0.0
    d = np.hypot(np.array(an["hero"]["x"]) - np.array(an["friend"]["x"]), np.array(an["hero"]["y"]) - np.array(an["friend"]["y"]))
    assert d.min() >= continuity.MIN_GAP - 1e-3
    assert np.abs(np.diff(an["friend"]["y"])).max() < 0.12               # eased sidestep, no pop
    x = np.zeros(n)
    x[30:] = 3.0
    an2 = {"hero": _track(n, x), "friend": _track(n, 9.0)}
    iss2 = continuity.check_scene({"id": 4, "action": "walk"}, an2, 24)
    assert any(i["check"] == "popping" for i in iss2)
    assert np.abs(np.diff(an2["hero"]["x"])).max() < 3.0
    sl = {"hero": _track(n, np.linspace(0, 6, n), swing=0.0), "friend": _track(n, 20.0)}
    assert any(i["check"] == "sliding" and not i["fixed"] for i in continuity.check_scene({"id": 5, "action": "walk"}, sl, 24))


def test_continuity_appearance():
    a, b = {"body": 1}, {"body": 2}
    ok = continuity.check_appearance([(1, {"hero": a, "friend": b}, False), (2, {"hero": b, "friend": a}, True)])
    assert ok == []
    bad = continuity.check_appearance([(1, {"hero": a, "friend": b}, False), (2, {"hero": {"body": 9}, "friend": b}, False)])
    assert bad and bad[0]["check"] == "appearance"


def test_frame_qa_detects_and_repairs(tmp_path):
    d = tmp_path / "scene"
    d.mkdir()
    rng = np.random.default_rng(1)
    for f in range(1, 6):
        Image.fromarray((rng.random((64, 36, 3)) * 255).astype("uint8")).save(d / f"f_{f:04d}.png")
    Image.new("RGB", (36, 64), (0, 0, 0)).save(d / "f_0002.png")
    Image.new("RGB", (36, 64), (120, 120, 120)).save(d / "f_0003.png")
    (d / "f_0004.png").write_bytes(b"\x89PNG broken")
    (d / "f_0005.png").unlink()
    bad = frame_qa.scan_scene(d, 5)
    assert bad == {2: "black", 3: "blank", 4: "unreadable", 5: "missing"}

    def rerender(scs):                                                 # a renderer that fixes everything
        for f in range(1, 6):
            p = d / f"f_{f:04d}.png"
            if not p.exists():
                Image.fromarray((rng.random((64, 36, 3)) * 255).astype("uint8")).save(p)
    rep = frame_qa.repair_scenes({"scenes": [{"id": 1, "out_dir": str(d), "frames": 5}]}, rerender, log=lambda *a: None)
    assert rep["ok"] and rep["scenes"][1]["repaired"] == 4
    Image.new("RGB", (36, 64), (0, 0, 0)).save(d / "f_0001.png")
    rep2 = frame_qa.repair_scenes({"scenes": [{"id": 1, "out_dir": str(d), "frames": 5}]}, lambda s: None, log=lambda *a: None)
    assert not rep2["ok"] and rep2["scenes"][1]["unresolved"]          # reported, not hidden


def test_story_beats_and_music_cues():
    sc = _scenes()
    beats = production.story_beats(sc)
    assert beats[0] == "hook" and beats[-1] == "resolution" and beats.count("climax") == 1
    assert production.music_cue({"expr_hero": "angry", "expr_friend": "sad", "fx": []}, "happy") == "tense"
    assert production.music_cue({"expr_hero": "happy", "expr_friend": "happy", "fx": [], "action": "celebrate"}, "happy") == "uplifting"


def test_voice_delivery():
    assert narration.delivery("angry", 1.0, "+0%", "+0Hz") == (1.08, "+8%", "+4Hz")
    assert narration.delivery("sad", 1.0, "+5%", "+2Hz") == (0.9, "-5%", "-4Hz")
    assert narration.delivery(None, 1.1, "+0%", "+0Hz") == (1.1, "+0%", "+0Hz")
    tone = np.sin(np.arange(48000) / 48000 * 2 * np.pi * 220).astype("float32") * 0.5
    deep = narration.deepen(tone)
    assert abs(len(deep) - len(tone)) < 2400                           # timing kept
    f = np.fft.rfftfreq(len(deep), 1 / 48000)[np.argmax(np.abs(np.fft.rfft(deep)))]
    assert 180 < f < 210                                               # pitch lowered (220 Hz * 0.9 = 198 Hz)


def test_presets_and_old_projects(tmp_path):
    assert QUALITY["final"]["out"] == (1080, 1920)
    assert QUALITY["landscape"]["out"] == (1920, 1080)
    p = Project({"title": "x"})
    assert p["fps"] == 30 and p["emotion_voice"] and p["three_point"]
    (tmp_path / "project.json").write_text(json.dumps({"title": "old"}), encoding="utf-8")
    old = Project.load(tmp_path)
    assert old["emotion_voice"] is False and old["three_point"] is False   # old projects keep their render cache


def test_comforting_line_and_ram_guard():
    assert story.expressions("talk", "Do not be sad. I will share mine with you.", "friend") == ("sad", "determined")
    from studio.modules import render
    assert render.safe_parallel(1) == 1
    assert render.safe_parallel(64, gb_per_job=1e9) == 1     # never zero, never more than memory allows
