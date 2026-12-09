# Agent evaluation 2026-12-05 12:32:17 (1.1 min)

| Agent | Score | Tests | Learned changes | Suggestions |
|---|---|---|---|---|
| Director | 100 | brief_en 100; brief_bn 100; full_draft 100 | - | - |
| Script Writer | 93 | idea_en 100; idea_bn 100; long_line 80 | - | End with one sentence that says the lesson.; Shorten lines or raise the duration. |
| Storyboard Artist | 99 | repeats 98; board_sheet 100 | - | - |
| VFX Artist | 100 | bloom_clip 100 | bloom 0.08->0.04 | - |
| CGI Artist | 100 | sheet 100; consistency_drift 100 | - | - |
| Animator | 100 | lipsync 100 | - | - |
| Motion Designer | 100 | title_en 100; title_bn 100 | - | - |
| Video Editor | 100 | encode_check 100 | - | - |
| Colorist | 88 | dark_and_dull 88 | - | - |
| Voice Artist | 50 | line_en 100; line_bn 0 | - | Bangla needs Edge TTS (internet) or the Piper Bangla voice: python -m studio.integrations.piper_tts --download bn_BD-google-medium; Download the Whisper model o |
| Sound Designer | 100 | mix_levels 100 | - | - |
| Quality Inspector | 100 | black_frame_detect 100 | - | - |

## Issues found
- Script Writer: Too many words for 15s (3.00 words/s)
- Script Writer: The last scene does not state the lesson
- Colorist: Scenes still differ in colour (Delta E 11.03)
- Voice Artist: Words not checked: Whisper model not available
- Voice Artist: FAIL RuntimeError: No voice engine worked. edge: ClientConnectorDNSError: Cannot connect to host speech.platform.bing.com:443 ssl:<ssl.SSLContext object at 0x7fc318bf1b30> [Name or service not known] Bangla narration needs Edge TTS and an 
