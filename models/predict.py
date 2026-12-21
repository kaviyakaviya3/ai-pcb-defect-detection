"""Prediction pipeline: image -> category, confidence, severity, result."""
import numpy as np

from config import CLASS_LABELS, CLASSES, SEVERITY_BY_CLASS
from .ml_model import ModelNotAvailable, extract_features, load_model


class PCBPredictor:
    def __init__(self, model_path, confidence_threshold=0.50):
        self.model_path = model_path
        self.threshold = confidence_threshold
        self.bundle = None
        self.error = None
        self.reload()

    def reload(self):
        try:
            self.bundle = load_model(self.model_path)
            self.error = None
        except ModelNotAvailable as exc:
            self.bundle, self.error = None, str(exc)

    @property
    def available(self):
        return self.bundle is not None

    @property
    def info(self):
        if not self.available:
            return {"available": False, "error": self.error, "is_demo": True}
        m = self.bundle["meta"]
        return {
            "available": True,
            "version": m.get("version", "unknown"),
            "is_demo": bool(m.get("is_demo", True)),
            "dataset_name": m.get("dataset_name"),
            "dataset_kind": m.get("dataset_kind"),
            "trained_at": m.get("saved_at"),
            "metrics": m.get("metrics", {}),
            "n_train": m.get("n_train"),
            "n_test": m.get("n_test"),
        }

    def predict(self, bgr):
        if not self.available:
            raise ModelNotAvailable(self.error)
        pipe = self.bundle["pipeline"]
        proba = pipe.predict_proba(extract_features(bgr).reshape(1, -1))[0]
        classes = list(pipe.classes_)
        probs = {c: float(p) for c, p in zip(classes, proba)}
        label = classes[int(np.argmax(proba))]
        conf = float(max(proba))
        return {
            "label": label,
            "label_display": CLASS_LABELS.get(label, label),
            "confidence": conf,
            "probabilities": probs,
            **decide(label, conf, self.threshold),
            "model_info": self.info,
        }


def decide(label, confidence, threshold=0.50):
    """Rule-based result and severity (documented in docs/architecture.md)."""
    if confidence < threshold:
        return {"result": "REVIEW", "severity": "Unknown"}
    if label == "no_defect":
        return {"result": "PASS", "severity": "None"}
    return {"result": "FAIL", "severity": SEVERITY_BY_CLASS.get(label, "Unknown")}
