"""Traditional (non-ML) candidate-region finder.

IMPORTANT: these are *local intensity anomalies* found with classical image
processing. They are NOT validated defects and NOT machine-learning output.
Normal board features (silkscreen, pads, component edges) can also appear.
"""
import cv2
import numpy as np


def find_candidate_regions(enhanced_gray, min_area=60, max_regions=12):
    bg = cv2.medianBlur(enhanced_gray, 31)
    diff = cv2.absdiff(enhanced_gray, bg)
    thr = max(35.0, float(diff.mean() + 3.0 * diff.std()))
    mask = (diff > thr).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h, w = enhanced_gray.shape[:2]
    regions = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_area or area > 0.25 * h * w:
            continue
        x, y, bw, bh = cv2.boundingRect(c)
        contrast = float(diff[y:y + bh, x:x + bw].mean())
        regions.append({"x": int(x), "y": int(y), "w": int(bw), "h": int(bh),
                        "area": float(area), "contrast": round(contrast, 1)})
    regions.sort(key=lambda r: r["area"], reverse=True)
    return regions[:max_regions]


def draw_candidates(bgr, regions):
    out = bgr.copy()
    for i, r in enumerate(regions, 1):
        p1, p2 = (r["x"], r["y"]), (r["x"] + r["w"], r["y"] + r["h"])
        cv2.rectangle(out, p1, p2, (0, 200, 255), 2)
        cv2.putText(out, str(i), (r["x"], max(12, r["y"] - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1, cv2.LINE_AA)
    return out
