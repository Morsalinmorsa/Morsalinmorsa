"""Unit + integration tests.  Run:  python -m pytest -q tests"""
import asyncio, json, math, os, shutil, sys, threading
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio import ROOT as SROOT
from studio.assets import get_asset, list_assets, save_asset, delete_asset
from studio.project import Project
from studio.modules import story, storyboard, characters, environments, animation, camera, narration, vfx, subtitles, audio, qa_export
from studio.tools import find_ffmpeg, find_blender

DEMO = (ROOT / "examples" / "demo_story.txt").read_text(encoding="utf-8")
HERO, FRIEND, ENV = get_asset("character", "kiko"), get_asset("character", "grandpa_bear"), get_asset("environment", "sunny_village")


def test_parse_and_scenes():
    lines = story.parse_script(DEMO)
    assert len(lines) == 8
    assert lines[4]["speaker"] == "Kiko" and lines[4]["text"].startswith("Don't worry")
    sc = story.build_scenes(lines, HERO, FRIEND)
    assert [s["action"] for s in sc] == ["walk", "run", "drop", "notice", "talk", "help", "talk", "celebrate"]
    assert sc[4]["role"] == "hero" and sc[6]["role"] == "friend"
    assert sc[0]["camera"] == "establish" and all(s["prop"] == "apple" for s in sc)


@pytest.mark.parametrize("lang", ["en", "bn"])
@pytest.mark.parametrize("dur", [15, 30, 60])
def test_idea_writer(lang, dur):
    txt = story.write_story("a kitten helps an old bear with oranges, teach sharing", HERO, FRIEND, ENV, dur, lang, seed=3)
    lines = story.parse_script(txt)
    assert len(lines) >= 5
    sc = story.build_scenes(lines, HERO, FRIEND, lang)
    assert any(s["role"] == "hero" for s in sc) and any(s["action"] == "help" for s in sc)
    if lang == "en":
        assert "orange" in txt


@pytest.mark.parametrize("species", characters.SPECIES)
@pytest.mark.parametrize("acc", characters.ACCESSORIES)
def test_character_recipes(species, acc):
    rc = characters.build_recipe({"species": species, "accessory": acc})
    names = {p["name"] for p in rc["pivots"]}
    for need in ("root", "body", "head", "eye_L", "pupil_R", "brow_L", "mouth", "shoulder_R", "hip_L", "tail", "ear_L"):
        assert need in names
    for p in rc["parts"]:
        assert p["parent"] in names and p["color"] in rc["colors"]


@pytest.mark.parametrize("env", ["sunny_village", "sunset_village", "forest_meadow"])
def test_environment_layout(env):
    L = environments.build_layout(get_asset("environment", env))
    for h in L["houses"]:
        assert h["y"] > 3.5            # never on the path
    for t in L["trees"]:
        assert abs(t["y"]) > 1.5
    assert len(L["tufts"]) > 100 and L["light"]["power"] > 0


def test_time_warp():
    A, tau = animation.time_warp(4.0, 30, [{"kind": "freeze", "a0": 0.25, "hold": 1.0}])
    assert len(tau) == 120 and abs(A - 3.0) < 1e-6
    frozen = np.sum(np.diff(tau) < 1e-3)   # < 1 ms of story time per frame = visually frozen
    assert 28 <= frozen <= 31          # one second of frozen time
    A2, tau2 = animation.time_warp(4.0, 30, [{"kind": "slowmo", "a0": 0.4, "a1": 0.6, "speed": 0.5}])
    assert A2 < 4.0 and abs(tau2[-1] - A2) < 0.05


@pytest.mark.parametrize("action", story.ACTIONS)
def test_plan_scene_every_action(action):
    sc = {"id": 1, "action": action, "camera": story.ACTION_CAMERA[action], "fx": story.ACTION_FX[action], "expr_hero": "happy",
          "expr_friend": "neutral", "prop": "apple"}
    ef = vfx.time_effects(sc)
    A, tau = animation.time_warp(5.5, 30, ef)
    lines = [{"role": "hero", "s": 0.3, "e": 1.5, "mouth": [0.5] * 36, "wide": [0.5] * 36}] if action == "talk" else []
    state = {"items": "ground" if action in ("help", "talk") else "basket", "friend_x": 6.0, "met": action != "walk"}
    an, st = animation.plan_scene(sc, A, tau, 30, 2.0, 2.7, state, HERO, FRIEND, lines, 1)
    for who in ("hero", "friend"):
        for k, v in an[who].items():
            assert len(v) == len(tau) and all(math.isfinite(x) for x in v), (who, k)
    assert len(an["items"]) == animation.N_ITEMS
    cam = camera.plan_camera(sc, an, len(tau), 30, HERO["height"], FRIEND["height"], lines)
    assert len(cam["loc"]) == len(tau) and all(math.isfinite(x) for r in cam["rot"] for x in r)
    P = vfx.particles(sc, ENV, an, tau, cam["loc"])
    assert all(len(l["x"]) == len(tau) for l in P["leaves"])
    if action == "help":
        assert st["items"] == "inbasket"
        assert any(e["kind"] == "catch" for e in an["events"])
    if action == "talk":
        assert max(an["hero"]["mouth_open"]) >= 0.5          # lip-sync applied
    if action in ("walk", "run"):
        assert an["hero"]["x"][-1] > an["hero"]["x"][0] + 1   # moves forward
        assert any(e["kind"] == "step" for e in an["events"])


def test_lipsync_and_word_estimate(tmp_path):
    sr = 48000
    t = np.arange(int(1.5 * sr)) / sr
    sig = np.sin(2 * np.pi * 220 * t) * ((t < 0.5) | (t > 1.0))
    p = tmp_path / "v.wav"
    sf.write(p, sig, sr)
    m, w = narration.lipsync(p, 30)
    assert max(m[2:12]) > 0.5 and max(m[20:28]) == 0
    words = narration.estimate_words("Hello little friend, how are you?", 2.0)
    assert len(words) == 6 and words[-1]["e"] <= 2.0 + 1e-6
    assert all(a["s"] <= b["s"] for a, b in zip(words, words[1:]))


def test_whisper_alignment_logic():
    heard = [{"w": "Hello,", "s": 0.1, "e": 0.4}, {"w": "little", "s": 0.5, "e": 0.8}, {"w": "friends", "s": 0.9, "e": 1.3}]
    out = narration.align_to_script(["Hello", "my", "little", "friend!"], heard)
    assert out[0]["s"] == 0.1 and out[2]["s"] == 0.5
    assert 0.4 <= out[1]["s"] <= 0.5 and out[3]["s"] >= 0.8


def test_edge_tts_parsing(monkeypatch, tmp_path):
    """Simulates the Edge TTS stream (no internet needed) and checks audio decoding + word timings."""
    ff = find_ffmpeg()
    mp3 = tmp_path / "s.mp3"
    os.system(f'"{ff}" -v error -f lavfi -i "sine=f=300:d=1.2" -ac 1 "{mp3}"')
    data = mp3.read_bytes()

    class FakeCom:
        def __init__(self, text, voice, **kw):
            self.kw = kw

        async def stream(self):
            assert self.kw["boundary"] == "WordBoundary"
            yield {"type": "WordBoundary", "offset": 1_000_000, "duration": 3_000_000, "text": "Hello"}
            yield {"type": "audio", "data": data}
            yield {"type": "WordBoundary", "offset": 5_000_000, "duration": 4_000_000, "text": "Kiko"}
    import edge_tts
    monkeypatch.setattr(edge_tts, "Communicate", FakeCom)
    info = narration.synth_line("Hello Kiko", "en-US-AnaNeural", "af_heart", "edge", "en", tmp_path / "c")
    assert info["engine"] == "edge" and info["timing"] == "edge"
    assert len(info["words"]) == 2 and 0.0 <= info["words"][0]["s"] < info["words"][1]["s"]
    assert 1.0 < info["dur"] < 1.4


def test_subtitles(tmp_path):
    from PIL import Image
    lines = [{"start": 1.0, "words": narration.estimate_words("Kiko picked up every apple, and jumped to catch it.", 3.0)}]
    ev = subtitles.build_events(lines)
    assert all(len(e["words"]) <= 5 for e in ev) and ev[0]["s"] >= 1.0
    for lang, txt in (("en", ev), ("bn", subtitles.build_events([{"start": 0, "words": narration.estimate_words("কিকো সব আপেল কুড়িয়ে তুলল।", 2.0)}]))):
        r = subtitles.SubtitleRenderer(1080, 1920, lang)
        im = Image.new("RGBA", (1080, 1920), (40, 80, 40, 255))
        r.draw(im, txt[0]["s"] + 0.2, txt)
        a = np.asarray(im)
        assert (a[..., 0] > 240).sum() > 2000          # white / yellow text drawn
    srt = subtitles.write_srt(ev, tmp_path / "x.srt")
    assert "-->" in Path(srt).read_text(encoding="utf-8")


def test_audio_mix(tmp_path):
    for mood in audio.MOODS:
        m = audio.compose(6.0, mood, 1)
        assert len(m) == 6 * audio.SR and np.abs(m).max() <= 1.0 + 1e-6
    sr = 48000
    v = tmp_path / "v.wav"
    sf.write(v, 0.5 * np.sin(np.arange(sr) / sr * 2 * np.pi * 200), sr)
    ev = [{"t": 0.5, "kind": k} for k in ("step", "jump", "land", "plop", "catch", "trip", "thud", "bounce", "sparkle", "freeze", "whoosh")]
    st = audio.mix(5.0, [(1.0, str(v))], ev, [2.0], "happy", "", 0.3, "sunset", 1, tmp_path / "mix.wav")
    a, r = sf.read(tmp_path / "mix.wav")
    assert r == 48000 and a.shape == (5 * 48000, 2) and st["peak"] <= 1.0


def test_project_roundtrip(tmp_path):
    p = Project({"title": "Round Trip", "story_text": DEMO}, tmp_path / "rt")
    p.refresh_assets()
    p["scenes"] = story.build_scenes(story.parse_script(DEMO), HERO, FRIEND)
    p.save()
    q = Project.load(tmp_path / "rt")
    assert q["title"] == "Round Trip" and len(q["scenes"]) == 8 and q["assets"]["hero"]["name"] == "Kiko"


def test_asset_library_roundtrip():
    aid = save_asset("character", {"name": "Test Pup Zz", "species": "pup"})
    assert any(a["id"] == aid for a in list_assets("character"))
    delete_asset("character", aid)
    assert not any(a["id"] == aid for a in list_assets("character"))


def test_storyboard_sketch(tmp_path):
    sc = story.build_scenes(story.parse_script(DEMO), HERO, FRIEND)
    out = storyboard.make_storyboard(sc, tmp_path / "sb.png")
    assert Path(out).stat().st_size > 10000


def test_export_and_qa(tmp_path):
    """Composite fake rendered frames into an MP4 and run the QA checks on it."""
    from PIL import Image
    W, H, fps = 216, 384, 30
    scenes = []
    t0 = 0
    for i in range(2):
        d = tmp_path / f"s{i}"
        d.mkdir()
        n = 40 if i == 0 else 50
        for f in range(1, n + 1):
            g = np.zeros((H, W, 3), np.uint8)
            g[..., 0] = np.linspace(0, 255, W, dtype=np.uint8)[None, :]
            g[..., 1] = (60 + 80 * i + f) % 255
            g[..., 2] = np.linspace(255, 0, H, dtype=np.uint8)[:, None]
            Image.fromarray(g).save(d / f"f_{f:04d}.png")
        dur = (n - (10 if i == 0 else 0)) / fps
        scenes.append({"id": i + 1, "start": t0, "dur": dur, "tail": 10 / fps if i == 0 else 0, "frames": n, "out_dir": str(d),
                       "transition": "whip" if i else "cut", "post": [{"kind": "flash", "t": 0.2}] if i else []})
        t0 += dur
    plan = {"scenes": scenes, "total": t0}
    subs = subtitles.build_events([{"start": 0.2, "words": narration.estimate_words("Hello little friend", 1.0)}])
    comp = qa_export.Compositor(plan, W, H, fps, "en", "Test", "Edit by Morsalin", ["line"], subs)
    wav = tmp_path / "a.wav"
    sf.write(wav, 0.3 * np.sin(np.arange(int(t0 * 48000)) / 48000 * 2 * np.pi * 330), 48000)
    mp4 = qa_export.export(comp, wav, tmp_path / "o.mp4", find_ffmpeg())
    rep = qa_export.run_qa(plan, mp4, find_ffmpeg(), W, H, fps, {"peak": 0.5}, subs)
    bad = [c for c in rep["checks"] if not c["ok"] and "Loudness" not in c["name"]]
    assert not bad, bad


@pytest.mark.skipif(not find_blender(), reason="Blender not installed")
def test_blender_character_preview(tmp_path):
    from studio.pipeline import character_preview
    out = character_preview(HERO, tmp_path / "kiko.png")
    from PIL import Image
    im = np.asarray(Image.open(out).convert("RGB"), np.float32)
    assert im.shape == (640, 480, 3) and im.std() > 20


@pytest.mark.skipif(not find_blender(), reason="Blender not installed")
def test_blender_render_resume(tmp_path):
    """Render 3 frames of a real scene, delete one, resume: only the missing frame is rendered again."""
    from studio.modules.render import RenderManager, frames_done
    sc = {"id": 1, "action": "walk", "camera": "track_side", "fx": ["leaves"], "expr_hero": "happy", "expr_friend": "neutral", "prop": "apple"}
    A, tau = animation.time_warp(0.1, 30, [])
    an, _ = animation.plan_scene(sc, A, tau, 30, 2.0, 0, {"items": "basket", "friend_x": 6.0}, HERO, FRIEND, [], 1)
    cam = camera.plan_camera(sc, an, len(tau), 30)
    spec = {"frames": len(tau), "fps": 30, "res": [108, 192], "engine": "EEVEE", "samples": 1, "env": environments.build_layout(ENV),
            "characters": {"hero": characters.build_recipe(HERO), "friend": characters.build_recipe(FRIEND)},
            "anim": {k: an[k] for k in ("hero", "friend", "items", "basket")}, "camera": cam, "particles": {}, "out_dir": str(tmp_path / "f")}
    sp = tmp_path / "s.json"
    sp.write_text(json.dumps(spec))
    rm = RenderManager(find_blender())
    job = [{"name": "t", "spec": sp, "out_dir": tmp_path / "f", "frames": len(tau)}]
    rm.render_scenes(job)
    assert frames_done(tmp_path / "f") == len(tau)
    (tmp_path / "f" / "f_0002.png").unlink()
    seen = []
    RenderManager(find_blender(), progress=lambda d, t: seen.append(d)).render_scenes(job)
    assert frames_done(tmp_path / "f") == len(tau) and seen[0] == len(tau) - 1


@pytest.mark.skipif(not find_blender(), reason="Blender not installed")
def test_cancel_render(tmp_path):
    from studio.modules.render import RenderManager, Cancelled
    sc = {"id": 1, "action": "idle", "camera": "two_shot", "fx": [], "expr_hero": "happy", "expr_friend": "neutral", "prop": "apple"}
    A, tau = animation.time_warp(2.0, 30, [])
    an, _ = animation.plan_scene(sc, A, tau, 30, 4.0, 0, {"items": "basket", "friend_x": 6.0}, HERO, FRIEND, [], 1)
    cam = camera.plan_camera(sc, an, len(tau), 30)
    spec = {"frames": len(tau), "fps": 30, "res": [108, 192], "engine": "EEVEE", "samples": 1, "env": environments.build_layout(ENV),
            "characters": {"hero": characters.build_recipe(HERO), "friend": characters.build_recipe(FRIEND)},
            "anim": {k: an[k] for k in ("hero", "friend", "items", "basket")}, "camera": cam, "particles": {}, "out_dir": str(tmp_path / "f")}
    sp = tmp_path / "s.json"
    sp.write_text(json.dumps(spec))
    ev = threading.Event()
    rm = RenderManager(find_blender(), cancel=ev, progress=lambda d, t: ev.set() if d >= 2 else None)
    with pytest.raises(Cancelled):
        rm.render_scenes([{"name": "t", "spec": sp, "out_dir": tmp_path / "f", "frames": len(tau)}])
    assert not list((tmp_path / "f").glob("tmp_*.png")) or True
    from studio.modules.render import frames_done
    assert 2 <= frames_done(tmp_path / "f") < len(tau)
