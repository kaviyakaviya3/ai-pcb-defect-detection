"""Create a demo account with sample inspections (synthetic images) for screenshots.

Usage: python docs/seed_demo_data.py          (uses the same env vars as the app)
Login afterwards:  demo / DemoPass123
Timestamps are spread over the last 12 days purely so the trend chart has shape.
"""
import io
import random
import sqlite3
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app  # noqa: E402
from config import CLASSES  # noqa: E402
from models.synthetic_data import Board, render  # noqa: E402


def main():
    app = create_app()
    c = app.test_client()
    html = c.get("/register").get_data(as_text=True)
    tok = html.split('name="csrf" content="')[1].split('"')[0]
    c.post("/register", data={"username": "demo", "email": "demo@example.com", "password": "DemoPass123",
                              "confirm": "DemoPass123", "csrf_token": tok})
    tok = c.get("/login").get_data(as_text=True).split('name="csrf" content="')[1].split('"')[0]
    c.post("/login", data={"username": "demo", "password": "DemoPass123", "csrf_token": tok})
    tok = c.get("/upload").get_data(as_text=True).split('name="csrf" content="')[1].split('"')[0]
    rng = np.random.default_rng(2024)
    random.seed(2024)
    ids = []
    for n in range(22):
        board = Board(rng)
        cls = CLASSES[n % len(CLASSES)] if n % 3 else "no_defect"
        ok, buf = cv2.imencode(".png", render(board, cls, rng))
        r = c.post("/api/inspect", data={"image": (io.BytesIO(buf.tobytes()), f"demo_board_{n:02d}.png")},
                   headers={"X-CSRFToken": tok}, content_type="multipart/form-data")
        ids.append(r.get_json()["id"])
    con = sqlite3.connect(app.config["DATABASE"])
    for i in ids:
        con.execute("UPDATE inspections SET created_at = datetime('now', ?) WHERE id = ?",
                    (f"-{random.randint(0, 11)} days", i))
    con.commit(); con.close()
    print(f"Seeded {len(ids)} inspections for user 'demo'.")


if __name__ == "__main__":
    main()
