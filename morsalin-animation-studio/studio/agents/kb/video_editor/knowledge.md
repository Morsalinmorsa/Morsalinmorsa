# Editing knowledge

## Encoders
NVENC: -c:v h264_nvenc -preset p5 -tune hq -rc vbr -cq 19 (fast on RTX 3060 Ti).
x264: -preset medium -crf 18 (CPU).

## Platform limits
YouTube Shorts <= 180 s, TikTok <= 600 s, Facebook Reels <= 90 s. 9:16 1080x1920 30 fps.
