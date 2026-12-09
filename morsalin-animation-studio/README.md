# Morsalin Animation Studio

An automated animation generator for vertical cartoon shorts. It puts 2D-style cartoon characters (flat cel
shading, thick ink outlines, big expressive eyes) inside realistic 3D environments (sun and sky lighting,
ambient occlusion, haze, depth of field, motion blur). You write a story, and the studio builds the scenes,
voices, animation, camera work, effects, subtitles, music and a finished **1080×1920, 30 fps, H.264 MP4** for
YouTube Shorts, TikTok and Facebook Reels.

All characters, environments, stories and music are original. Everything runs with free, open-source tools
(Blender, FFmpeg, Python), and no paid AI service is needed.

Demo video (33 s), episode 1 of the Golpo Gram channel: `demo/Tara_and_the_Rolling_Mangoes_1080x1920.mp4`.
The earlier animal version is in `demo/Kiko_and_the_Rolling_Apples_1080x1920.mp4`.

---

## 1. Install (Windows 10/11)

1. Install **Python 3.11 or 3.12** from python.org and tick *Add python.exe to PATH*.
2. Install **Blender 4.2 LTS** from blender.org. Blender 4.0 to 4.4 are supported; 4.0.2 is the version tested.
3. Double-click **`install.bat`**. It will:
   - create a private Python environment in `.venv`;
   - install PySide6, Edge TTS, NumPy, Pillow, SoundFile, FFmpeg (through imageio-ffmpeg) and Kokoro;
   - ask whether to install Whisper (optional) and download the offline Kokoro voice (optional, about 340 MB);
   - run a **system check** that lists your Python, Blender, FFmpeg, GPU, RAM and packages, with tips.
4. Double-click **`launch.bat`** to open the app.

You can run the system check again at any time with `python -m studio.doctor`, or from the app's
**System check** tab.

On Linux or macOS, use `./install.sh` and `./launch.sh`.

## 2. Make a video in the app

**Tab 1: Story & Scenes**

1. Type a title and your story. One line is one scene. Dialogue is written as
   `Tara: "I will help you!"`. Use **Load demo story** to see an example.
   - *Story mode: Write a story from my idea*: type just an idea, for example
     `Arif shares his books with Tara`, and the studio writes a full moral story for the chosen length.
2. Choose the **language** (English or Bangla), **video length** (15 to 90 s), **voice engine**,
   **narrator voice**, **music** (original generated music in 4 moods, or your own file) and the subtitle settings, the **channel name** shown on the end card, and an optional credit line
   (empty by default).
3. Press **Generate scenes**. The table shows each scene's line, speaker, action, camera and effects, and
   every cell can be edited:
   - Actions: walk, run, drop, notice, talk, help, jump, celebrate, together, idle.
   - Cameras: establish, track_side, track_front, low_wide, closeup, two_shot, low_hero, orbit, crane_out.
   - Effects: leaves, dust, freeze, slowmo, shake, zoom_punch, sparkle.
4. **Storyboard (sketch)** draws the storyboard instantly. **Storyboard with Blender stills** renders one real
   frame per scene.

**Tab 2: Characters & World**

- Pick the **hero**, **friend** and **environment** from the library.
- **New character** and **Edit** open the character creator. Choose a species: **human** (cartoon people) or an
  animal (cat, bunny, bear, pup, fox). Then set colours, eye size, height, chubbiness, outline thickness, accessory,
  and voices per language and engine. For a human, *body* is the shirt colour, *belly* is the skin colour and
  *accent* is the hair colour; you also choose the hair style and trouser colour.
  **Preview in Blender** renders the character.
- **New environment** and **Edit** open the environment builder: village or forest; morning, noon or sunset;
  layout seed; number of houses, trees and flowers; path type; grass colour; haze; leaves; dust.
- Characters and environments are saved as small JSON files in `assets/` and can be reused in every project.

**Tab 3: Preview, Render & Export**

- **Preview animation (720p)**: a fast 720×1280 version, played inside the app.
- **Render video**: uses the selected quality.
  - *Draft animatic* (540×960): checks the motion in minutes.
  - *Fast preview* (720p).
  - *Final 1080p*.
- **Cancel** stops Blender at once and keeps every finished frame. **Resume** continues from there.
- **Export MP4 to...** copies the video, plus an `.srt` caption file for uploading.
- The **QA report** checks frames, codec, size, fps, duration, audio level and platform length limits.
- Projects are saved with **File → Save** (`projects/<name>/project.json`) and reopened with **File → Open**.

## 3. Make videos from the command line

```bat
.venv\Scripts\activate
python -m studio.cli demo                                   :: the 30 s demo story (final 1080p)
python -m studio.cli new "Arif's Picnic" mystory.txt --duration 45 --hero arif --friend nanu
python -m studio.cli idea "Honest Arif" "Arif finds a lost ball and returns it, teach honesty" --duration 30
python -m studio.cli idea "সত্যি বন্ধু" "বিড়ালছানা ভালুককে সাহায্য করে" --language bn --duration 30
python -m studio.cli render projects\arifs_picnic                       :: final 1080p
python -m studio.cli render projects\arifs_picnic --quality draft       :: quick animatic first
python -m studio.cli storyboard projects\arifs_picnic --stills
:: one command, story in -> MP4 out (preview first, then final 1080p, deep cinematic narrator)
python -m studio.cli produce stories\morsy_sky_village_demo.txt --hero sky --friend morsy --narrator-style deep --preview-first
```

New in the upgrade (see `docs/UPGRADE.md` and `docs/AUDIT.md`): automatic shot director (over-the-shoulder,
medium, dolly-in), three-point character lighting, night / golden hour, rain / snow / fog, park and town
scenes, emotion-aware voices, continuity checks, automatic re-render of broken frames, a per-scene production
timeline, landscape and high-quality presets.

`make_demo.bat` renders the demo without opening the window.

## 4. How it works: the 12 modules

| # | Module | File | What it does |
|---|--------|------|--------------|
| 1 | Story & script generator | `studio/modules/story.py` | Parses your script (narration plus `Name: "dialogue"`), or writes a moral story from an idea (offline, rule-based, English and Bangla). Picks an action, expressions, a prop, a camera and effects for each line. |
| 2 | Storyboard generator | `storyboard.py` | Storyboard sheet with a framing sketch per shot, or real Blender stills, plus timings. |
| 3 | Character creator | `characters.py` | Builds a rig of separate body parts (head, eyes, pupils, brows, mouth, cheeks, ears, arms, legs, tail, accessories) with toon materials and ink outlines. |
| 4 | Environment builder | `environments.py` | Procedural village or forest layout (houses with tiled roofs and timber beams, trees, well, market stall with bunting, fences, lamps, flowers, grass, rocks, hills) plus time-of-day lighting. |
| 5 | Character animation | `animation.py` | Walk and run cycles with footsteps, jumps with squash and stretch, trip, pick-up, catch, gestures, nods, blinks, pupils, 5 expressions, lip-sync, rolling and bouncing props. Every part moves independently. |
| 6 | Cinematic camera | `camera.py` | Crane, tracking, leading, low-angle, close-up and over-shoulder, two-shot arc, orbit (bullet time) and crane-out shots, with dynamic zoom punches, handheld and impact shake, and focus pulls for depth of field. |
| 7 | Narration & lip-sync | `narration.py` | Edge TTS (free, online, English and Bangla, exact word timings) or Kokoro (offline English). Optional Whisper alignment. Lip-sync from voice loudness and brightness. |
| 8 | Visual effects | `vfx.py` | Freeze-frame (world stops, camera keeps moving), slow motion, falling leaves, glowing dust motes, dust puffs, sparkles, flash, speed lines. |
| 9 | Subtitles | `subtitles.py` | Word-timed captions: white words, the spoken word in yellow, black outline, pop-in, safe-area placement, `.srt` export. |
| 10 | Music & sound effects | `audio.py` | Original generated music (happy, gentle, adventure, emotional) or your own file. Footsteps, whooshes, boing, thuds, plops, dings and ambience, with the music ducked under the voice. |
| 11 | Blender rendering manager | `render.py` + `blender/build_scene.py` | Builds each scene in Blender and renders it with EEVEE (or Cycles with OptiX or CUDA). Shows progress, cancels, resumes and runs parallel jobs. A scene-hash cache means unchanged scenes are never re-rendered. |
| 12 | QA & export | `qa_export.py` | Transitions (whip pan, zoom-through, flash, cut, fade), grade, vignette, grain, title and credits cards, an H.264 and AAC MP4 at -14 LUFS, and automatic quality checks. |

`studio/pipeline.py` connects the modules, `studio/gui/` is the desktop app and `studio/cli.py` is the
command line.

## 5. Settings for your PC (Ryzen 5 3600, RTX 3060 Ti 8 GB, 16 GB RAM)

- Use the **EEVEE** engine (the default). It renders on the RTX card and gives the cartoon look.
- Keep **Parallel Blender jobs = 1** for 1080p, because one job already fills the GPU. Use 2 only for *Draft*.
- **Cycles GPU** uses OptiX on RTX cards with the OptiX denoiser. It is slower and the characters get a
  softer toon shade; use 64 to 128 samples.
- Workflow: *Draft animatic* to check the motion, then *Final 1080p*.
- Disk: a 30 s 1080p video needs about 3 GB of frames while rendering. You can delete
  `projects/<name>/renders` afterwards.
- Caching: voices, scene plans and rendered frames are reused. Changing one scene re-renders only that scene.

## 6. Folder layout

```
assets/characters/*.json     reusable characters (Tara, Arif, Dadu, Nanu; Kiko, Grandpa Bear, Pip, Rafi + yours)
assets/branding/logo.png     channel logo shown on the end card
assets/environments/*.json   reusable worlds (Sunny Village, Sunset Village, Forest Meadow + yours)
assets/music/                put your own music files here (or use the app's "Add my music file")
assets/fonts/                Outfit + Hind Siliguri (Bangla), SIL Open Font License
models/kokoro/               offline voice model (downloaded by the installer)
projects/<name>/             project.json, cache/, renders/, output/ (MP4, SRT, storyboard, QA report)
studio/                      source code
tests/                       automated tests:  python -m pytest -q tests
```

## 7. Troubleshooting

- **"Blender was not found"**: install Blender, or set the path to `blender.exe` in Render settings.
- **No voice / "No voice engine worked"**: Edge TTS needs internet. For offline English, run
  `python -m studio.download_kokoro`. Bangla narration needs Edge TTS (internet).
- **A render stopped**: press **Resume** (or run the same command again). Finished frames are kept.
- **Blender 4.5 or newer fails**: install Blender 4.2 LTS next to it and choose it in Render settings.
- Check the log box in the Render tab, and the `*_qa.txt` report next to the video.

## 8. What was tested, and what was not

Tested in the build environment (Linux, Blender 4.0.2, Python 3.13, no GPU):

- 66 automated tests:
  - story parsing and the idea writer (English and Bangla);
  - every character species and accessory;
  - every environment;
  - every action's animation, camera and effects;
  - time remapping, lip-sync and subtitles (English and Bangla);
  - music and sound-effect mixing;
  - project and asset save/load;
  - MP4 export and QA;
  - Blender character preview, render resume, render cancel;
  - the desktop window: story, table, Bangla voice list, save/reopen, idea mode, dialogs.
- The demo video was rendered end to end with the Kokoro offline voice.

Not testable in that environment, so please report problems:

- Live Edge TTS: its servers were blocked there. The Edge code path is tested with a simulated stream.
- Downloading Whisper models.
- Cycles on an NVIDIA GPU.
- Windows `.bat` scripts.
- Blender 4.2 to 4.4. The code checks the version and handles API differences, but only 4.0.2 was run.

End card on every video: logo, *The End*, channel name and a *Subscribe* button. There is no editor credit.

## 9. YouTube channel art

`python -m studio.branding` renders the channel logo, banner, watermark and an episode thumbnail from the real
characters, and writes them to `../golpo-gram-channel/`. Use `--name` and `--bn` to change the channel name.

## 10. AI VFX Studio: 12 agents, one prompt -> finished video

A Director agent turns one prompt into a finished MP4 by handing work to 11 specialist agents, checking each
result, and retrying or fixing what fails.

```
python -m studio.agents make "Tara helps Dadu pick up mangoes, kindness, 40 seconds"      # draft preview first
python -m studio.agents approve projects/<name>          # final 1080p (add --4k for a 4K copy)
python -m studio.agents resume projects/<name>           # continue an interrupted run
python -m studio.agents status projects/<name>
python -m studio.agents hardware                          # GPU, VRAM, RAM, encoder, low-VRAM plan
python -m studio.agents tools                             # which tools are installed
python -m studio.agents evaluate [--agents colorist ...] [--full]   # test projects + scores
python -m studio.agents export-claude-agents              # .claude/agents/mas-*.md for Claude Code
```

Bangla prompts work too: `python -m studio.agents make "তারা আর দাদু, ধৈর্যের গল্প, ৩০ সেকেন্ড" --style 2d`.
Options: `--duration`, `--style 2d|3d`, `--language en|bn`, `--voice-engine auto|edge|piper|kokoro`, `--final`.

**Pipeline:** Idea -> Script -> Storyboard -> Assets -> Voice -> Animation -> CGI -> VFX -> Render -> Editing ->
Color -> Voiceover check -> Sound -> Quality inspection -> Export. The voice is recorded before animation because
lip sync and scene timing come from it; the Voiceover stage then checks it (level, speed, Whisper word errors).

| Agent | Does | Tools |
|---|---|---|
| Director | reads the brief, runs stages, judges scores, retries, writes the report | all |
| Script Writer | story or script, fitted to the speaking speed, lesson line | story module |
| Storyboard Artist | shot plan, camera variety, storyboard sheet | ComfyUI (optional) |
| CGI Artist | characters, sets, cameras, 2D/3D style, character locks, renders | Blender Python API |
| Animator | body animation, blinks, lip sync | numpy |
| VFX Artist | particles, bloom, light leak, grain, vignette | OpenCV |
| Motion Designer | title, name labels, lesson card (en/bn) | Remotion |
| Video Editor | cuts, transitions, subtitles, end card, master, 4K upscale | FFmpeg (NVENC) |
| Colorist | measured per-scene grade, shot matching | OpenCV (Lab) |
| Voice Artist | voices, cast memory, Whisper check | Edge TTS, Piper, Kokoro, Whisper |
| Sound Designer | music, SFX, ducking, -14 LUFS | FFmpeg |
| Quality Inspector | black/frozen/flicker frames, levels, speech, credits, end card; sends issues to the right agent | FFmpeg, OpenCV, Whisper |

Every agent has `studio/agents/kb/<agent>/instructions.md`, `knowledge.md` and `profile.json` (skills, tools,
workflows, tests, settings, learning rules). What they learn is saved in `agent_data/<agent>/`: changed settings,
successful techniques, errors and recoveries, and new rules added to their instructions. Each project keeps
its own agent memory in `projects/<name>/agents/`. Files are never overwritten without a copy in `backups/`.

**Your PC (Windows, RTX 3060 Ti 8 GB, 16 GB RAM):** the hardware check picks Cycles on CUDA/OptiX, NVENC
encoding, Whisper on the GPU, and low-VRAM mode: renders run one at a time, ComfyUI memory is freed before
Blender starts, and jobs wait when RAM is low. Extra setup:

- Piper voices (offline Bangla): `python -m studio.integrations.piper_tts --download`
- Remotion titles: install Node.js 18+, then `cd studio/integrations/remotion && npm install`
- ComfyUI (optional concept frames): start it with `python main.py --lowvram`; the agents find it on port 8188.

No paid API is used. Edge TTS is a free online voice; everything else runs on your PC.

---

### বাংলায় সংক্ষেপে

১. Python 3.12 আর Blender 4.2 ইনস্টল করুন। তারপর `install.bat`, তারপর `launch.bat`।
২. ট্যাব ১-এ গল্প লিখুন (প্রতি লাইন একটা দৃশ্য, সংলাপ `Tara: "..."`), ভাষা ও ভয়েস বেছে **Generate scenes** চাপুন।
৩. ট্যাব ২-এ চরিত্র ও পরিবেশ বেছে নিন বা নতুন বানান।
৪. ট্যাব ৩-এ আগে **Draft** দিয়ে দেখে নিন, তারপর **Final 1080p** রেন্ডার করুন। থামলে **Resume** চাপুন।
৫. ভিডিও তৈরি হয় `projects/<নাম>/output/` ফোল্ডারে, সাথে সাবটাইটেলের `.srt` ফাইল।
৬. এজেন্ট দিয়ে এক লাইনে ভিডিও: `python -m studio.agents make "আপনার গল্পের আইডিয়া"`, দেখে ভালো লাগলে `approve`।
