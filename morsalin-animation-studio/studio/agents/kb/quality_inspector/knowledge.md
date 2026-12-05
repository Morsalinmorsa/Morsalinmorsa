# QC knowledge

## Thresholds
Black frame: mean luma < 8 (outside the first/last 0.4 s fades). Frozen: no pixel change for > 1.5 s.
Flicker: 95th percentile luma jitter > 3. Loudness: -16.5 to -12 LUFS. WER pass: < 0.3 (mix with music).

## Routing table
frames missing -> CGI Artist; dark/bright -> CGI Artist (exposure) or Colorist; scene jumps in colour -> Colorist;
flicker -> VFX Artist; loudness/music too loud -> Sound Designer; misheard words -> Voice Artist;
subtitles off-screen -> Video Editor; frozen -> Video Editor/Animator.
