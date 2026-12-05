"""OpenCV measurements used by the agents to judge their own output (images, frame folders and finished MP4s)."""
from pathlib import Path
import cv2
import numpy as np


def load(path, max_side=0):
    im = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if im is None:
        raise FileNotFoundError(path)
    if max_side and max(im.shape[:2]) > max_side:
        s = max_side / max(im.shape[:2])
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return im


def image_stats(bgr):
    """Exposure, contrast, saturation, sharpness, clipping and colour in Lab."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    return {
        "luma": float(gray.mean()),                                   # 0-255
        "contrast": float(gray.std()),
        "saturation": float(hsv[..., 1].mean()),                      # 0-255
        "sharpness": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        "clip_white": float((gray >= 250).mean() * 100),              # % of pixels
        "clip_black": float((gray <= 5).mean() * 100),
        "lab_mean": [float(x) for x in lab.reshape(-1, 3).mean(0)],
        "lab_std": [float(x) for x in lab.reshape(-1, 3).std(0)],
    }


def colorfulness(bgr):
    """Hasler & Suesstrunk colourfulness (0 grey ... 100+ very colourful)."""
    b, g, r = [c.astype(np.float32) for c in cv2.split(bgr)]
    rg, yb = r - g, 0.5 * (r + g) - b
    return float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))


def video_frames(path, step=1, max_side=360):
    """Yield (index, bgr) frames from a video, every `step`-th frame, downscaled for speed."""
    cap = cv2.VideoCapture(str(path))
    i = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % step == 0:
            if max_side and max(fr.shape[:2]) > max_side:
                s = max_side / max(fr.shape[:2])
                fr = cv2.resize(fr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            yield i, fr
        i += 1
    cap.release()


def video_info(path):
    cap = cv2.VideoCapture(str(path))
    info = {"frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), "fps": float(cap.get(cv2.CAP_PROP_FPS)),
            "w": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "h": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}
    cap.release()
    return info


def scan_video(path, step=1, max_side=360, skip_ends=0.4):
    """Black frames, frozen frames, flicker and hard cuts across a whole video.
    skip_ends: seconds at start/end ignored for black-frame checks (fade in/out is intended)."""
    info = video_info(path)
    fps = info["fps"] or 30
    lum, diffs, black, frozen_runs, cuts = [], [], [], 0, []
    prev = None
    run = 0
    n = info["frames"]
    for i, fr in video_frames(path, step, max_side):
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).astype(np.float32)
        m = float(g.mean())
        lum.append(m)
        t = i / fps
        if m < 8 and skip_ends < t < (n / fps - skip_ends):
            black.append(round(t, 2))
        if prev is not None:
            d = float(np.abs(g - prev).mean())
            diffs.append(d)
            if d < 0.15:
                run += 1
            else:
                if run * step >= fps * 1.5:          # > 1.5 s without any change (freeze-frame FX is shorter)
                    frozen_runs += 1
                run = 0
            if d > 40:
                cuts.append(round(t, 2))
        prev = g
    if run * step >= fps * 1.5:
        frozen_runs += 1
    lum = np.array(lum)
    flicker = 0.0
    if len(lum) > 4:
        hp = lum[1:-1] - 0.5 * (lum[:-2] + lum[2:])     # luminance jitter after removing slow changes
        flicker = float(np.percentile(np.abs(hp), 95))
    return {"frames_checked": len(lum), "black_seconds": black, "frozen_runs": frozen_runs, "flicker": round(flicker, 3),
            "hard_cuts": cuts, "mean_motion": round(float(np.mean(diffs)) if diffs else 0.0, 3), "info": info}


def frame_folder_stats(folder, samples=6, max_side=480):
    files = sorted(Path(folder).glob("f_*.png"))
    if not files:
        return None
    pick = [files[int(k * (len(files) - 1) / max(1, samples - 1))] for k in range(min(samples, len(files)))]
    stats = [image_stats(load(p, max_side)) for p in pick]
    agg = {k: float(np.mean([s[k] for s in stats])) for k in ("luma", "contrast", "saturation", "sharpness", "clip_white", "clip_black")}
    agg["lab_mean"] = [float(x) for x in np.mean([s["lab_mean"] for s in stats], 0)]
    agg["lab_std"] = [float(x) for x in np.mean([s["lab_std"] for s in stats], 0)]
    agg["files"] = [str(p) for p in pick]
    return agg


def delta_e(lab1, lab2):
    """CIE76 distance between two OpenCV Lab means (OpenCV scales L to 0-255)."""
    a, b = np.array(lab1, np.float32), np.array(lab2, np.float32)
    a[0] *= 100 / 255
    b[0] *= 100 / 255
    return float(np.linalg.norm(a - b))


def hist_similarity(bgr1, bgr2):
    """HSV histogram correlation (1 = same colours): used for character-consistency checks."""
    h = []
    for im in (bgr1, bgr2):
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        hh = cv2.calcHist([hsv], [0, 1], None, [30, 32], [0, 180, 0, 256])
        cv2.normalize(hh, hh)
        h.append(hh)
    return float(cv2.compareHist(h[0], h[1], cv2.HISTCMP_CORREL))


def text_safe_area(bgr_with_text, bgr_without, margin=0.06):
    """How much of the changed (text) area lies outside the platform safe area (fraction 0-1)."""
    d = cv2.absdiff(bgr_with_text, bgr_without).max(2) > 30
    if not d.any():
        return 0.0
    H, W = d.shape
    m = np.zeros_like(d)
    m[int(H * margin): int(H * (1 - margin)), int(W * margin): int(W * (1 - margin))] = True
    return float((d & ~m).sum() / d.sum())
