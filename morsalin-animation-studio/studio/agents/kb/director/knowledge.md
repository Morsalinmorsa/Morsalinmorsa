# Director knowledge

## Stage owners
| Stage | Agent | Output |
|---|---|---|
| idea | Director | brief (title, language, duration, style, cast, lesson, mood) |
| script | Script Writer | scenes with action, camera, speaker, text |
| storyboard | Storyboard Artist | storyboard.png (+ AI concept frames when ComfyUI runs) |
| assets | CGI Artist | locked character recipes + environment layout + character sheet |
| voice | Voice Artist | one WAV per line, word timings |
| animation | Animator | body, face and lip-sync curves per scene |
| cgi | CGI Artist | camera moves + Blender scene specs |
| vfx | VFX Artist | particles, time effects, finishing settings |
| render | CGI Artist | PNG frames (resumable) |
| editing | Video Editor + Motion Designer | edit decision list, transitions, titles, labels |
| color | Colorist | per-scene grade, shot matching |
| voiceover | Voice Artist | voice stem check (clipping, rate, Whisper accuracy) |
| sound | Sound Designer | music + SFX + ambience mix, -14 LUFS |
| qa | Video Editor (master encode) + Quality Inspector | master MP4 inspected, issues routed back |
| export | Video Editor | final MP4 + SRT + optional 4K + report |

## Prompt parsing hints
- Duration: "45 sec", "1 minute", "৩০ সেকেন্ড". Clamp 10-180 s.
- Bangla detection: any character in U+0980-U+09FF.
- Lesson words: kindness/help, honesty/truth, sharing, patience, sorry, teamwork, elders.
- Characters: match names from assets/characters (Tara, Arif, Dadu, Nanu...). Default hero Tara, friend Dadu.

## Timing on the target PC (RTX 3060 Ti)
- Draft (270x480 render): about 0.3 s per frame. 30 s video = about 5 minutes.
- Final 1080p EEVEE: about 1.5-3 s per frame, sequential. 30 s video = 25-45 minutes.
- 4K: about 4x the 1080p time. Offer it, don't default to it.
