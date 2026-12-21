import io
import os

import cv2
import numpy as np

from conftest import get_csrf, make_app, register, login, sample_image, upload


def test_valid_png_and_jpg(auth):
    r = upload(auth, sample_image("png"))
    assert r.status_code == 201 and r.get_json()["redirect"].startswith("/results/")
    r2 = upload(auth, sample_image("jpg"), "board.jpg", "image/jpeg")
    assert r2.status_code == 201
    page = auth.get(r.get_json()["redirect"])
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "Machine-learning prediction" in html and "Traditional image processing" in html
    assert "Validated defect detections" in html and "Demo model" in html


def test_all_preprocessing_views_are_served(auth):
    iid = upload(auth, sample_image()).get_json()["id"]
    for name in ("original", "gray", "denoised", "enhanced", "edges", "threshold", "difference", "candidates"):
        r = auth.get(f"/media/{iid}/{name}")
        assert r.status_code == 200 and r.data.startswith(b"\x89PNG"), name


def test_rejects_bad_extension(auth):
    assert upload(auth, b"hello", "notes.txt", "text/plain").status_code == 400
    assert upload(auth, sample_image(), "board.gif", "image/gif").status_code == 400
    assert upload(auth, sample_image(), "noextension", "image/png").status_code == 400


def test_rejects_non_image_content_with_image_extension(auth):
    assert upload(auth, b"MZ\x90\x00 not an image", "evil.png").status_code == 400
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    assert upload(auth, svg, "x.png").status_code == 400


def test_rejects_extension_content_mismatch(auth):
    r = upload(auth, sample_image("png"), "board.jpg", "image/jpeg")
    assert r.status_code == 400 and "does not match" in r.get_json()["error"]


def test_rejects_corrupted_and_truncated_images(auth):
    data = sample_image("png")
    assert upload(auth, data[: len(data) // 2], "cut.png").status_code == 400
    corrupted = bytearray(data)
    corrupted[len(corrupted) // 2: len(corrupted) // 2 + 200] = os.urandom(200)
    assert upload(auth, bytes(corrupted), "bad.png").status_code == 400
    assert upload(auth, b"", "empty.png").status_code == 400
    assert upload(auth, data[:8], "sig.png").status_code == 400


def test_rejects_tiny_image(auth):
    ok, buf = cv2.imencode(".png", np.zeros((10, 10, 3), np.uint8))
    r = upload(auth, buf.tobytes(), "tiny.png")
    assert r.status_code == 400 and "too small" in r.get_json()["error"]


def test_missing_file_and_csrf(auth):
    r = auth.post("/api/inspect", data={}, headers={"X-CSRFToken": get_csrf(auth, "/upload")},
                  content_type="multipart/form-data")
    assert r.status_code == 400
    r = auth.post("/api/inspect", data={"image": (io.BytesIO(sample_image()), "a.png")},
                  content_type="multipart/form-data")
    assert r.status_code == 400 and "CSRF" in r.get_json()["error"]


def test_upload_requires_login(client):
    assert client.post("/api/inspect", data={}).status_code in (400, 401)


def test_oversized_upload_rejected(tmp_path, model_path):
    c = make_app(tmp_path, model_path, MAX_CONTENT_LENGTH=30_000).test_client()
    register(c); login(c)
    noise = np.random.default_rng(0).integers(0, 255, (300, 300, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".png", noise)
    assert len(buf) > 30_000
    assert upload(c, buf.tobytes()).status_code == 413


def test_stored_file_is_reencoded_and_name_not_used_on_disk(auth, app):
    hostile = "../../evil name<script>.png"
    r = upload(auth, sample_image(), hostile)
    assert r.status_code == 201
    names = [p.name for p in __import__("pathlib").Path(app.config["UPLOAD_FOLDER"]).rglob("*") if p.is_file()]
    assert all("evil" not in n and "<" not in n for n in names)
    html = auth.get(r.get_json()["redirect"]).get_data(as_text=True)
    assert "<script>" not in html.split("<body>")[1].split("</main>")[0].replace("<script src", "")


def test_delete_with_csrf_removes_files_and_row(auth, app):
    from pathlib import Path
    iid = upload(auth, sample_image()).get_json()["id"]
    folder = Path(app.config["UPLOAD_FOLDER"])
    assert any(folder.rglob("original.png"))
    assert auth.post(f"/inspections/{iid}/delete", data={}).status_code == 400  # no token
    r = auth.post(f"/inspections/{iid}/delete", data={"csrf_token": get_csrf(auth, "/history")})
    assert r.status_code == 302
    assert not any(folder.rglob("original.png"))
    assert auth.get(f"/results/{iid}").status_code == 404


def test_history_search_and_filters(auth):
    upload(auth, sample_image(defect="no_defect"), "first_board.png")
    upload(auth, sample_image(defect="open_track", seed=2), "second_board.png")
    assert "second_board.png" in auth.get("/history?q=second").get_data(as_text=True)
    assert "first_board.png" not in auth.get("/history?q=second").get_data(as_text=True)
    assert auth.get("/history?result=BOGUS").status_code == 200
