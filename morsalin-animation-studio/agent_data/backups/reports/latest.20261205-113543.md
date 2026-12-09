# Agent evaluation 2026-12-05 11:33:55 (1.6 min)

| Agent | Score | Tests | Learned changes | Suggestions |
|---|---|---|---|---|
| Video Editor | 100 | encode_check 100 | - | - |
| Voice Artist | 50 | line_en 100; line_bn 0 | - | Bangla needs Edge TTS (internet) or the Piper Bangla voice: python -m studio.integrations.piper_tts --download bn_BD-google-medium; Download the Whisper model o |
| Sound Designer | 71 | mix_levels 71 | music_volume 0.3->0.26 | - |
| Script Writer | 93 | idea_en 100; idea_bn 100; long_line 80 | - | End with one sentence that says the lesson.; Shorten lines or raise the duration. |

## Issues found
- Voice Artist: Words not checked: Whisper model not available
- Voice Artist: FAIL RuntimeError: No voice engine worked. edge: ClientConnectorDNSError: Cannot connect to host speech.platform.bing.com:443 ssl:<ssl.SSLContext object at 0x7f4ccf790e10> [Name or service not known] Bangla narration needs Edge TTS and an 
- Sound Designer: Voice only 5.9 dB above music/effects
- Script Writer: Too many words for 15s (3.00 words/s)
- Script Writer: The last scene does not state the lesson
