import re
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from models.synthetic_data import Board, render, generate_dataset  # noqa: E402
from models.train_model import train  # noqa: E402


@pytest.fixture(scope="session")
def model_path(tmp_path_factory):
    """A small, fast model trained on synthetic data, independent of the shipped one."""
    d = tmp_path_factory.mktemp("model")
    items = generate_dataset(n_boards=16, seed=7)
    train(items, "pytest synthetic", "synthetic-demo", True, augment_copies=0,
          out_dir=d, model_path=d / "m.joblib")
    return str(d / "m.joblib")


def make_app(tmp_path, model_path, **extra):
    cfg = {"TESTING": True, "DATABASE": str(tmp_path / "t.db"),
           "UPLOAD_FOLDER": str(tmp_path / "uploads"), "REPORT_FOLDER": str(tmp_path / "reports"),
           "MODEL_PATH": model_path, "SECRET_KEY": "test"}
    cfg.update(extra)
    return create_app(cfg)


@pytest.fixture()
def app(tmp_path, model_path):
    return make_app(tmp_path, model_path)


@pytest.fixture()
def client(app):
    return app.test_client()


def get_csrf(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" content="([0-9a-f]+)"', html).group(1)


def register(client, username="alice", email="alice@example.com", password="Passw0rdX"):
    return client.post("/register", data={
        "username": username, "email": email, "password": password, "confirm": password,
        "csrf_token": get_csrf(client, "/register")})


def login(client, username="alice", password="Passw0rdX"):
    return client.post("/login", data={"username": username, "password": password,
                                       "csrf_token": get_csrf(client)})


@pytest.fixture()
def auth(client):
    register(client)
    assert login(client).status_code == 302
    return client


def sample_image(kind="png", defect="no_defect", seed=1, size=320):
    rng = np.random.default_rng(seed)
    img = render(Board(rng, size), defect, rng)
    ok, buf = cv2.imencode("." + ("png" if kind == "png" else "jpg"), img)
    assert ok
    return buf.tobytes()


def upload(client, data, filename="board.png", mimetype="image/png"):
    import io
    return client.post("/api/inspect", data={"image": (io.BytesIO(data), filename, mimetype)},
                       headers={"X-CSRFToken": get_csrf(client, "/upload")},
                       content_type="multipart/form-data")
