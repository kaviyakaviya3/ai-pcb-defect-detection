"""Procedurally generated PCB-like images for the DEMO model and for tests.

These are cartoon boards drawn with OpenCV. They are NOT real PCB photographs,
so a model trained on them says nothing about real-world accuracy.
Every defect variant of one board shares a group id (the board id), which lets
the trainer split by board and avoid train/test leakage.
"""
import cv2
import numpy as np

from config import CLASSES

DEFECTS = [c for c in CLASSES if c != "no_defect"]


class Board:
    def __init__(self, rng, size=320):
        self.size = size
        self.tint = (int(rng.integers(25, 50)), int(rng.integers(100, 135)), int(rng.integers(25, 50)))
        n = int(rng.integers(3, 5))
        cell = size // (n + 1)
        self.slots, self.traces = [], []
        for i in range(n):
            for j in range(n):
                self.slots.append({
                    "cx": cell * (j + 1) + int(rng.integers(-8, 9)),
                    "cy": cell * (i + 1) + int(rng.integers(-8, 9)),
                    "horiz": bool(rng.integers(0, 2)),
                    "L": int(rng.integers(30, 40)),
                    "W": int(rng.integers(16, 22)),
                })
        for i in range(n):
            for j in range(n):
                a = self.slots[i * n + j]
                if j < n - 1:
                    b = self.slots[i * n + j + 1]
                    self.traces.append(((a["cx"], a["cy"]), (b["cx"], a["cy"])))
                if i < n - 1:
                    b = self.slots[(i + 1) * n + j]
                    self.traces.append(((a["cx"], a["cy"]), (a["cx"], b["cy"])))


def _component(img, cx, cy, L, W, angle):
    body = ((cx, cy), (L - 8, W), angle)
    cv2.fillConvexPoly(img, cv2.boxPoints(body).astype(np.int32), (28, 28, 30))
    ux, uy = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    for s in (-1, 1):
        ccx, ccy = cx + s * (L / 2 - 5) * ux, cy + s * (L / 2 - 5) * uy
        cap = ((ccx, ccy), (7, W), angle)
        cv2.fillConvexPoly(img, cv2.boxPoints(cap).astype(np.int32), (205, 205, 210))


def render(board, defect, rng):
    size = board.size
    img = np.empty((size, size, 3), np.uint8)
    img[:] = board.tint
    for p1, p2 in board.traces:
        cv2.line(img, p1, p2, (70, 160, 70), 5, cv2.LINE_AA)
    pad_centres = []
    for s in board.slots:
        dx, dy = (s["L"] // 2, 0) if s["horiz"] else (0, s["L"] // 2)
        for sgn in (-1, 1):
            c = (s["cx"] + sgn * dx, s["cy"] + sgn * dy)
            pad_centres.append(c)
            cv2.circle(img, c, 9, (70, 180, 215), -1, cv2.LINE_AA)
    targets = set()
    if defect in ("missing_component", "misalignment"):
        k = 2 if rng.random() < 0.4 else 1
        targets = set(rng.choice(len(board.slots), size=k, replace=False).tolist())
    for idx, s in enumerate(board.slots):
        ang = 0 if s["horiz"] else 90
        cx, cy = s["cx"], s["cy"]
        if idx in targets and defect == "missing_component":
            continue
        if idx in targets and defect == "misalignment":
            ang += float(rng.choice([-1, 1]) * rng.integers(20, 40))
            cx += int(rng.integers(-9, 10)); cy += int(rng.integers(-9, 10))
        _component(img, cx, cy, s["L"] + 14, s["W"], ang)
    if defect == "soldering_defect":
        for _ in range(int(rng.integers(1, 4))):
            c = pad_centres[int(rng.integers(0, len(pad_centres)))]
            cv2.ellipse(img, c, (int(rng.integers(14, 22)), int(rng.integers(10, 16))),
                        float(rng.integers(0, 180)), 0, 360, (215, 215, 220), -1, cv2.LINE_AA)
            cv2.circle(img, (c[0] - 3, c[1] - 3), 3, (250, 250, 250), -1, cv2.LINE_AA)
    elif defect == "open_track":
        long_segs = [t for t in board.traces
                     if abs(t[0][0] - t[1][0]) + abs(t[0][1] - t[1][1]) >= 60]
        pool = long_segs or board.traces
        picks = rng.choice(len(pool), size=min(int(rng.integers(1, 3)), len(pool)), replace=False)
        for t in (pool[i] for i in picks):
            mx, my = (t[0][0] + t[1][0]) // 2, (t[0][1] + t[1][1]) // 2
            r = 10
            cv2.rectangle(img, (mx - r, my - r), (mx + r, my + r), board.tint, -1)
    elif defect == "surface_scratch":
        for _ in range(int(rng.integers(2, 5))):
            x, y = int(rng.integers(0, size)), int(rng.integers(0, size))
            ang, ln = np.radians(rng.uniform(0, 180)), int(rng.integers(90, 200))
            cv2.line(img, (x, y), (int(x + ln * np.cos(ang)), int(y + ln * np.sin(ang))),
                     (190, 200, 195), int(rng.integers(1, 3)), cv2.LINE_AA)
    noise = rng.normal(0, 4, img.shape)
    img = np.clip(img.astype(np.float32) * rng.uniform(0.88, 1.12) + noise, 0, 255).astype(np.uint8)
    if rng.random() < 0.3:
        img = cv2.GaussianBlur(img, (3, 3), 0)
    return img


def generate_dataset(n_boards=60, seed=42, size=320):
    """Return a list of (image, class_name, group_id)."""
    rng = np.random.default_rng(seed)
    out = []
    for b in range(n_boards):
        board = Board(rng, size)
        for cls in CLASSES:
            out.append((render(board, cls, rng), cls, f"board{b:03d}"))
    return out
