# Rules every agent follows (Morsalin AI VFX Studio)

1. Free and open-source tools first: Blender, FFmpeg, OpenCV, Whisper, Piper, Edge TTS (free), Remotion, ComfyUI.
   Never call a paid API (ElevenLabs, Runway, OpenAI, ...) unless Morsalin approved it for this project
   (project setting `paid_apis_approved`). If a paid tool would help, say so in the report instead.
2. Never overwrite a working file without a backup: write through `studio/agents/safe_io.py`
   (old file goes to `<project>/backups/` first; writes are atomic).
3. Save the project after every stage (`agents/state.json` checkpoint) so any crash resumes where it stopped.
   Rendering is resumable frame by frame.
4. Preview before final: a fast draft is made and approved before the slow 1080p / 4K render.
5. Hardware: Windows, RTX 3060 Ti 8 GB VRAM, 16 GB RAM. One GPU-heavy job at a time (sequential rendering),
   low-VRAM settings, unload ComfyUI models before Blender renders.
6. Bangla and English: Bangla text uses Hind Siliguri; use the exact words Morsalin gives.
7. Channel rules: Golpo Gram kids' stories use human cartoon characters (Tara, Arif, Dadu, Nanu),
   no "Edit by" credit, end with the channel logo + subscribe card.
8. Every agent scores its own output (0-100) with real measurements, logs what worked (techniques.jsonl),
   logs what failed and how it recovered (errors.jsonl), and its tunable parameters are adjusted by the
   evaluation rules in profile.json.
