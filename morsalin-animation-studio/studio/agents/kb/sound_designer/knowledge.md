# Sound knowledge

## Levels that work
Music bed 0.30, dipping by duck_depth under the voice (0.70 = about -10 dB; the old app mix uses 0.55 = -7 dB). Effects and ambience dip too when ducking is deeper than 0.55. Kids' stories: keep the voice 10 dB or more above everything else. Voice normalised to 0.9 peak before the mix.

## Measuring voice-over-music
Mix once with everything and once without the voice: during speech, compare RMS of the voice bus vs the
music+effects bus.

Measured (agent tests): with ambience at full level the voice is only ~10 dB above ambience alone, so ambience is the first thing to lower (ambience_level 0.6), then duck depth, then music volume. The voice/background figure comes from the mixer's own stems before the limiter (`voice_over_bg_db`); measuring the final file tops out near 10 dB.
