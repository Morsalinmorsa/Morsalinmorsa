# Voice knowledge

## Voices
Edge English: en-US-AnaNeural (child), en-US-JennyNeural, en-US-GuyNeural. Edge Bangla: bn-BD-NabanitaNeural (female),
bn-BD-PradeepNeural (male). Piper: en_US-lessac-medium, bn_BD-google-medium. Kokoro: af_heart, af_nicole, am_adam.

## Install Piper voices (once, ~60 MB each)
python -m studio.integrations.piper_tts --download en_US-lessac-medium bn_BD-google-medium

## Whisper check
faster-whisper "small" model, int8 on CPU or int8_float16 on the RTX. WER = word edits / script words.
