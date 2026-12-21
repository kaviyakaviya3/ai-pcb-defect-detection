import json

import numpy as np
import pytest

from config import CLASSES
from image_processing import defect_detection as dd
from image_processing import preprocessing as prep
from models.ml_model import ModelNotAvailable, extract_features, load_model
from models.predict import PCBPredictor, decide
from models.synthetic_data import generate_dataset
from models.train_model import load_folder_dataset, split_by_group, train
from conftest import sample_image

import cv2


def bgr(defect="no_defect", seed=1):
    return cv2.imdecode(np.frombuffer(sample_image(defect=defect, seed=seed), np.uint8), cv2.IMREAD_COLOR)


# ---------------------------------------------------- preprocessing
def test_pipeline_stages():
    big = cv2.resize(bgr(), (1200, 900))
    s = prep.run_pipeline(big)
    assert max(s["original"].shape[:2]) == prep.WORK_MAX_SIDE
    for k in ("gray", "denoised", "enhanced", "edges", "threshold", "difference"):
        assert s[k].ndim == 2 and s[k].dtype == np.uint8 and s[k].shape == s["gray"].shape, k
    assert set(np.unique(s["threshold"])) <= {0, 255}
    assert set(np.unique(s["edges"])) <= {0, 255}


def test_small_image_is_not_upscaled():
    assert prep.resize_max_side(bgr()).shape[:2] == (320, 320)


def test_decode_errors():
    good = sample_image()
    assert prep.decode_image_bytes(good, "png").shape[2] == 3
    with pytest.raises(prep.InvalidImageError):
        prep.decode_image_bytes(good, "gif")
    with pytest.raises(prep.InvalidImageError):
        prep.decode_image_bytes(good[:100], "png")
    with pytest.raises(prep.InvalidImageError):
        prep.decode_image_bytes(good, "jpg")


def test_candidate_regions_structure():
    s = prep.run_pipeline(bgr("surface_scratch"))
    regions = dd.find_candidate_regions(s["enhanced"])
    assert isinstance(regions, list) and len(regions) <= 12
    h, w = s["enhanced"].shape
    for r in regions:
        assert 0 <= r["x"] < w and 0 <= r["y"] < h and r["w"] > 0 and r["h"] > 0
    out = dd.draw_candidates(s["original"], regions)
    assert out.shape == s["original"].shape


# ------------------------------------------------------------- model
def test_model_loading(model_path):
    b = load_model(model_path)
    assert set(b["pipeline"].classes_) == set(CLASSES)
    assert b["meta"]["is_demo"] is True and b["meta"]["dataset_kind"] == "synthetic-demo"


def test_shipped_model_loads():
    from config import Config
    p = PCBPredictor(Config.MODEL_PATH)
    assert p.available, p.error


def test_missing_and_corrupt_model(tmp_path):
    with pytest.raises(ModelNotAvailable):
        load_model(tmp_path / "nope.joblib")
    bad = tmp_path / "bad.joblib"; bad.write_bytes(b"not a model")
    with pytest.raises(ModelNotAvailable):
        load_model(bad)
    p = PCBPredictor(str(bad))
    assert not p.available and p.info["available"] is False
    with pytest.raises(ModelNotAvailable):
        p.predict(bgr())


def test_feature_vector_is_stable():
    a, b = extract_features(bgr()), extract_features(bgr())
    assert a.shape == b.shape and np.allclose(a, b) and np.isfinite(a).all()
    assert extract_features(cv2.resize(bgr(), (700, 500))).shape == a.shape


def test_prediction_output(model_path):
    p = PCBPredictor(model_path)
    out = p.predict(bgr("open_track"))
    assert out["label"] in CLASSES
    assert 0 <= out["confidence"] <= 1
    assert sum(out["probabilities"].values()) == pytest.approx(1.0, abs=1e-6)
    assert out["confidence"] == pytest.approx(max(out["probabilities"].values()))
    assert out["result"] in ("PASS", "FAIL", "REVIEW")
    assert out["model_info"]["is_demo"] is True
    assert "bbox" not in out and "location" not in out  # no invented defect locations


def test_decision_rules():
    assert decide("no_defect", 0.9) == {"result": "PASS", "severity": "None"}
    assert decide("open_track", 0.9) == {"result": "FAIL", "severity": "High"}
    assert decide("soldering_defect", 0.6) == {"result": "FAIL", "severity": "Medium"}
    assert decide("surface_scratch", 0.6) == {"result": "FAIL", "severity": "Low"}
    assert decide("open_track", 0.3) == {"result": "REVIEW", "severity": "Unknown"}
    assert decide("no_defect", 0.49)["result"] == "REVIEW"


# ---------------------------------------------------------- training
def test_group_split_has_no_leakage():
    items = generate_dataset(n_boards=12, seed=3, size=128)
    tr, te = split_by_group(items)
    g_tr, g_te = {items[i][2] for i in tr}, {items[i][2] for i in te}
    assert g_tr and g_te and not (g_tr & g_te)
    assert len(tr) + len(te) == len(items)


def test_training_writes_metrics_and_model(tmp_path):
    items = generate_dataset(n_boards=12, seed=5, size=160)
    metrics, meta = train(items, "unit", "synthetic-demo", True, augment_copies=1,
                          out_dir=tmp_path, model_path=tmp_path / "m.joblib")
    for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro"):
        assert 0 <= metrics[k] <= 1
    cm = np.array(metrics["confusion_matrix"]["matrix"])
    assert cm.sum() == metrics["n_test_images"]
    assert (tmp_path / "metrics.json").exists() and (tmp_path / "confusion_matrix.png").exists()
    assert json.loads((tmp_path / "metrics.json").read_text())["accuracy"] == metrics["accuracy"]
    assert meta["n_train"] + meta["n_test"] == len(items)


def test_folder_dataset_loader_groups(tmp_path):
    for cls in ("no_defect", "open_track"):
        (tmp_path / cls).mkdir()
        for i in range(2):
            cv2.imwrite(str(tmp_path / cls / f"boardA{i}__{cls}.png"), bgr())
    (tmp_path / "open_track" / "corrupt.png").write_bytes(b"junk")
    items = load_folder_dataset(tmp_path)
    assert len(items) == 4 and {g for _, _, g in items} == {"boardA0", "boardA1"}


def test_synthetic_dataset_has_every_class():
    items = generate_dataset(n_boards=2, seed=1, size=128)
    assert {c for _, c, _ in items} == set(CLASSES) and len(items) == 12
