# Studio upgrade: what changed and how to use it

Read `AUDIT.md` first for the state before the upgrade. All earlier features still work. All 96 tests
pass (85 old plus 11 new, in `tests/test_upgrade.py`).

## One command: story in, MP4 out

```
python -m studio.cli produce stories/morsy_sky_village_demo.txt --hero sky --friend morsy ^
    --environment sunny_village --duration 30 --narrator-style deep --quality final --preview-first
```

The flow is:

1. script
2. shot director and storyboard
3. character and environment preparation
4. animation, with continuity check and fix
5. voices (emotion-aware), lip-sync
6. camera, three-point lighting
7. scene-by-scene Blender render
8. frame inspection and automatic re-render
9. VFX and compositor
10. edit, music and SFX mix, subtitles
11. QA report and H.264/AAC MP4

`--preview-first` renders the fast 720p preview, then the chosen quality.

The 12-agent route still works: `python -m studio.agents make "..."`, then `approve`. Its Quality Inspector
now also reports the continuity and frame checks and sends them to the Animator or the CGI Artist.

## New features by phase

| Phase | What is new | Where |
|---|---|---|
| 3 Characters | angry and worried faces. A dialogue line sets the speaker's emotion and the listener's reaction. `mover`, `solo` and `no_basket` scene flags let the friend do the action. | `modules/animation.py`, `modules/story.py`, `pipeline.py` |
| 3, 12 Continuity | Per scene: floating (snapped to the ground), clipping (eased sidestep), popping (blended), sliding (reported). Across scenes: the same model recipe for each character. | `modules/continuity.py` |
| 4 Environments | Types: village, forest, **park** (benches, pond, gravel walk) and **town** (taller houses, asphalt road with lane marks, curb, shops, more street lamps). Times: morning, noon, **golden**, sunset, **night** (moonlight, lit windows, lamp lights). Weather: clear, **rain** (overcast light plus rain streaks), **snow** (snowy ground plus flakes), **fog**. 4 new presets in `assets/environments/`. The GUI environment builder has a Weather choice. | `modules/environments.py`, `modules/vfx.py`, `blender/build_scene.py` |
| 5 Camera | New shots: **medium** (waist-up, lead room), **ots** (over the listener's shoulder, rule of thirds) and **dolly_in** (slow push on an emotional beat). A **shot director** picks every scene's shot from the action, dialogue and emotion. It opens on an establishing shot, ends on a crane-out, uses shot/reverse-shot in dialogue and close-up or dolly on anger and tears, never repeats a shot back to back, and uses a shot at most twice in four scenes. Set `camera_locked: true` on a scene to keep your own choice. | `modules/shots.py`, `modules/camera.py` |
| 6 Story | `output/production_timeline_<quality>.json` holds, for each scene: story beat (hook, rising, climax, falling, resolution), start and duration, environment, characters on screen, dialogue, emotions, body movement, camera, lighting, SFX, music cue, transition and effects. | `modules/production.py` |
| 7 Lighting | **Three-point lighting** that follows the subject: key, fill and rim area lights. They are stronger on close shots. At night the key is a warm lamp and the rim is cool moonlight; at sunset and golden hour the rim is warm. This adds to the existing sun, sky, AO, contact shadows, soft shadows, bloom and mist. | `pipeline.lighting_for`, `blender/build_scene.build_character_lights` |
| 8 Voice | **Emotion-aware delivery**: angry is faster and higher, sad is slower and lower, worried, surprised and happy each have their own setting (speed for Kokoro and Piper, rate and pitch for Edge). **Deep cinematic narrator**: `narrator_style: deep` uses Kokoro `am_onyx` (English) or Edge `bn-BD-PradeepNeural` (Bangla), lowers the pitch 10% and keeps the timing (FFmpeg asetrate and atempo), and adds low-end warmth and gentle compression. | `modules/narration.py` |
| 11 Render | **RAM-aware parallel renders**, so Blender processes never run out of memory. **Automatic recovery**: a crashed Blender scene starts again up to 2 times and resumes from the last good frame. New presets: `landscape_preview` (1280×720), `landscape` (1920×1080) and `high` (1080×1920, 64 samples). The default stays 1080×1920, 30 fps, H.264, AAC 48 kHz. | `modules/render.py`, `project.py` |
| 12 QA | After rendering, every frame is checked for missing, corrupt, black or blank frames. Bad frames are deleted and rendered again once. Anything still bad is listed in `frame_qa_<quality>.json` and in the QA report, not hidden. The QA report also covers continuity and transitions. | `modules/frame_qa.py`, `modules/qa_export.production_checks` |

## Old projects

Projects made before the upgrade keep their look and voices, so their render cache stays valid:
`emotion_voice` and `three_point` are off for them. To switch them on, set them to `true` in `project.json`.
The shot director runs when scenes are generated.

## Install requirements

The requirements have not changed. You need Python 3.11 or newer, Blender 4.0 to 4.4, FFmpeg, and
`requirements.txt` (numpy, Pillow, soundfile, PySide6, edge-tts, kokoro-onnx). The deep narrator uses the
FFmpeg filters `asetrate`, `atempo`, `bass` and `acompressor`, which are in every FFmpeg build. `psutil` is
optional; free RAM is read from the OS without it.

## RTX 3060 Ti (8 GB) notes

- EEVEE renders on the GPU automatically. With `"engine": "CYCLES"`, the builder picks OptiX, then CUDA,
  then CPU, and uses the OptiX denoiser.
- On a 16 GB PC, the RAM guard allows about 6 Blender processes. The best `--jobs` setting on the RTX is 2,
  because the GPU is shared.
- Suggested settings:
  - `final`: 1080×1920, 16 samples, motion blur.
  - `high`: 64 samples. Use it with Cycles on OptiX.

## Limitations (honest list)

- **Rig**: blocky characters have one-piece arms and legs, as Roblox-style avatars do, so there are no
  knees or elbows for IK to bend. Foot placement comes from the stride being tied to the distance moved;
  the continuity check reports any remaining skating instead of hiding it. A full Blender armature with
  IK is not used.
- **Interiors and schools**: interior rooms and a school building are not built yet. Town, park, village
  and forest are.
- **Bangla voices** need Edge TTS (internet) or the Piper `bn_BD` voice download.
- **This cloud machine** has no GPU, so demos here are rendered as 720p previews on the CPU.
