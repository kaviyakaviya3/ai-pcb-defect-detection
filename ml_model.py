"""Feature extraction, model construction and model persistence.

The classifier is a classical scikit-learn pipeline (HOG + colour/edge
statistics -> StandardScaler -> RandomForest). It classifies the WHOLE image
into one category; it does not localise defects.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import cv2
import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from config import CLASSES

FEATURE_SIZE = 128
_HOG = cv2.HOGDescriptor((FEATURE_SIZE, FEATURE_SIZE), (32, 32), (16, 16), (16, 16), 9)


class ModelNotAvailable(RuntimeError):
    pass


def extract_features(bgr):
    img = cv2.resize(bgr, (FEATURE_SIZE, FEATURE_SIZE), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hog = _HOG.compute(gray).ravel()
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hist = np.concatenate([
        cv2.calcHist([hsv], [c], None, [16], [0, 180 if c == 0 else 256]).ravel()
        for c in range(3)
    ])
    hist /= hist.sum() + 1e-6
    edges = cv2.Canny(gray, 60, 160).astype(np.float32) / 255.0
    g = 4
    step = FEATURE_SIZE // g
    grid_edge = [edges[i*step:(i+1)*step, j*step:(j+1)*step].mean() for i in range(g) for j in range(g)]
    grid_mean = [gray[i*step:(i+1)*step, j*step:(j+1)*step].mean() / 255 for i in range(g) for j in range(g)]
    grid_std = [gray[i*step:(i+1)*step, j*step:(j+1)*step].std() / 255 for i in range(g) for j in range(g)]
    return np.concatenate([hog, hist, grid_edge, grid_mean, grid_std]).astype(np.float32)


def build_pipeline(X, y, groups, seed=42):
    """Scaler -> RandomForest with sigmoid probability calibration.

    Raw random-forest votes are systematically under-confident, so probabilities
    are calibrated with group-aware cross-validation (images of one board never
    sit on both sides of a calibration fold). Calibration uses training boards
    only; the held-out test boards stay untouched.
    """
    groups = np.asarray(groups)
    n_splits = max(2, min(4, len(set(groups))))
    cv = list(GroupKFold(n_splits).split(X, y, groups))
    forest = RandomForestClassifier(
        n_estimators=150, min_samples_leaf=2, class_weight="balanced", random_state=seed, n_jobs=-1)
    pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", CalibratedClassifierCV(forest, method="sigmoid", cv=cv)),
    ])
    return pipe.fit(X, y)


def save_model(pipeline, meta, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = dict(meta)
    meta.setdefault("classes", CLASSES)
    meta["sklearn_version"] = sklearn.__version__
    meta["saved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    joblib.dump({"pipeline": pipeline, "meta": meta}, path, compress=3)
    return meta


def load_model(path):
    path = Path(path)
    if not path.exists():
        raise ModelNotAvailable(
            f"Model file not found at {path}. Train one with: python -m models.train_model --synthetic")
    try:
        bundle = joblib.load(path)
        _ = bundle["pipeline"], bundle["meta"]
    except Exception as exc:
        raise ModelNotAvailable(
            f"Model file could not be loaded ({exc.__class__.__name__}). "
            "Retrain it with: python -m models.train_model --synthetic") from exc
    return bundle
