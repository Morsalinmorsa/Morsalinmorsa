# Animator knowledge

## Channels per character
x, y, z, yaw, body squash/stretch, body tilt, head rotation, arms, legs, expression (smile, brows, mouth open,
eye wide, blush), lip-sync mouth and width.

## Lip sync quality
Measured as the correlation between the mouth-open curve and the voice loudness envelope (good: > 0.6).
lipsync_gain scales the mouth opening (1.0 = default).

## Timing
Time warp handles slow motion and freeze frames: animation time (A) vs real time (tau).
