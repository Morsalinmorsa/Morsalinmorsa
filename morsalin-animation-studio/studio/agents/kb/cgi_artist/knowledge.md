# CGI knowledge

## Render settings that work
| Quality | Render size | EEVEE samples | Motion blur | Time per frame (3060 Ti, estimate) |
|---|---|---|---|---|
| draft | 270x480 | 1 | off | ~0.3 s |
| preview | 720x1280 | 4 | off | ~0.8 s |
| final | 1080x1920 | 16 | on | ~2 s |
| 4k | 2160x3840 | 16 | on | ~7 s |

## 2D style
spec "style": "2d": two flat toon bands, ink outline x1.7, no shadows, orthographic camera with the same framing
(ortho_scale = focus * 36 / lens).

## Blender Python API notes
- Run headless: blender -b --factory-startup -noaudio -P studio/blender/build_scene.py -- spec.json
- Bulk keyframes with fcurve.keyframe_points.foreach_set (fast). Blender 4.4+ uses channelbags.
- EEVEE Next (4.2+) has no use_bloom: glare comes from the compositor Glare node.
