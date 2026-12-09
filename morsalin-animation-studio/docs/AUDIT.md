# Studio audit (before the upgrade, 7 Dec 2026)

Scope: every Python file in `studio/` (61 files, about 9,800 lines), the Blender builder, the assets, the
tests and the CLI and GUI entry points. Backup of the code before any change:
`studio_backup_before_upgrade.tgz` (in the session scratchpad), and the git history on branch
`ccr-62baef30-z16ks6` (commit `d094e44` is the last state before the upgrade).

## What was already real and working

| Area | State |
|---|---|
| Pipeline | Story → scenes → voices → timeline → per-scene Blender render → compositor → mix → MP4 → QA. 85 tests passed. |
| 12 agents | Director plus 11 specialists (`studio/agents/`), each a real class with `run()`, scores, retries, checkpoints and a report. There are no placeholder agents. The only `NotImplementedError`s are in the abstract base class. |
| Characters | Procedural models (human, blocky "Roblox-style", toon and animals), a hierarchical FK rig (root, body, head, shoulders, hips), expressions, blinks, idle motion, gestures, and lip-sync from the voice envelope. Walk and run cycles are driven by the distance travelled, so the feet do not skate. |
| Environment | Village and forest; morning, noon and sunset; PBR procedural materials; sun and sky; AO; mist haze; bloom. |
| Camera | 9 shots with handheld shake, zoom punch and DOF. |
| Audio | Generated original music in 4 moods, SFX from animation events, ambience, ducking under voice, −14 LUFS master. |
| Voices | Edge TTS (online; English and Bangla), Kokoro (offline English), Piper. Whisper word timing is optional. |
| Subtitles | Word-level timing and highlighting, safe area, wrapping, Bangla font, `.srt` file. |
| Render | Scene cache by spec hash, resumable frames, parallel Blender processes, OPTIX → CUDA → HIP → CPU detection for Cycles. |

## Problems and gaps found

| # | Finding | Severity | Fixed in this upgrade |
|---|---|---|---|
| 1 | Camera choice was a fixed action→shot table, with no over-the-shoulder, medium or dolly shot. Dialogue was mostly the same close-up again and again. | high | **yes**: `modules/shots.py` + 3 new shots |
| 2 | No angry or worried expression. Fight dialogue showed happy faces. | high | **yes** |
| 3 | The character moving was always the hero, even when the line names the friend (Sky shown running in "Morsy ran"). | high | **yes**: `mover`, `solo`, `no_basket` scene flags |
| 4 | Characters could pass through each other (Sky and Morsy scene 14). Nothing checked floating or popping. | high | **yes**: `modules/continuity.py` |
| 5 | QA only reported black or missing frames after export; nothing re-rendered them. | medium | **yes**: `modules/frame_qa.py` with automatic re-render |
| 6 | A Blender crash failed the whole render. | medium | **yes**: automatic retry that resumes the scene |
| 7 | Parallel renders could exhaust RAM (an OOM kill was seen on 16 GB with 8 Blender processes). | medium | **yes**: RAM-aware parallelism |
| 8 | No night, weather, park or town. | medium | **yes** |
| 9 | Lighting was sun plus sky only: no fill or rim on characters. | medium | **yes**: three-point lights that follow the subject |
| 10 | Voice delivery ignored emotion. There was no deep narrator. | medium | **yes** |
| 11 | No structured production document per scene. | low | **yes**: `production_timeline_<quality>.json` |
| 12 | No single "story in, MP4 out" CLI command (only `new` and then `render`, or the agents' `make`). | low | **yes**: `studio.cli produce` |
| 13 | No landscape or high-sample export presets. | low | **yes** |
| 14 | Edge TTS needs internet. Bangla narration has no offline voice except Piper `bn_BD` (download). | info | limitation, documented |
| 15 | This cloud machine has no GPU (render on CPU only). | info | environment; the RTX 3060 Ti path is detected automatically on the user's PC |
