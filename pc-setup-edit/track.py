"""Track the camera push-in of the opening shot around the CPU cooler (Lucas-Kanade + similarity per frame).
Writes track.json: for every frame a 2x3 matrix that maps frame-0 coordinates to that frame."""
import json, sys
import cv2, numpy as np

SRC = sys.argv[1]
ROI = (640, 120, 1300, 640)          # x0, y0, x1, y1 in frame 0: the case interior around the cooler


def main():
    cap = cv2.VideoCapture(SRC)
    ok, f0 = cap.read()
    g0 = cv2.cvtColor(f0, cv2.COLOR_BGR2GRAY)
    M = np.eye(3)
    mats = [M[:2].tolist()]
    roi_pts = np.float32([[ROI[0], ROI[1]], [ROI[2], ROI[1]], [ROI[2], ROI[3]], [ROI[0], ROI[3]]])
    prev = g0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        # features inside the cooler region as it is now (frame 0 ROI carried by the track)
        cur = cv2.transform(roi_pts[None], M[:2])[0]
        mask = np.zeros_like(prev)
        cv2.fillConvexPoly(mask, cur.astype(np.int32), 255)
        p0 = cv2.goodFeaturesToTrack(prev, 400, 0.01, 8, mask=mask)
        p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, p0, None, winSize=(31, 31), maxLevel=4)
        back, st2, _ = cv2.calcOpticalFlowPyrLK(g, prev, p1, None, winSize=(31, 31), maxLevel=4)
        good = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((back - p0).reshape(-1, 2), axis=1) < 1.0)
        A, inl = cv2.estimateAffinePartial2D(p0[good], p1[good], method=cv2.RANSAC, ransacReprojThreshold=2.0)
        M = np.vstack([A, [0, 0, 1]]) @ M
        mats.append(M[:2].tolist())
        prev = g
    json.dump(mats, open("track.json", "w"))
    s = [np.hypot(m[0][0], m[1][0]) for m in mats]
    print(len(mats), "frames; scale at 0/1.3/2.5/3.6 s:", [round(s[min(i, len(s) - 1)], 2) for i in (0, 39, 75, 108)])


if __name__ == "__main__":
    main()
