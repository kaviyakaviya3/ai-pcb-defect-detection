"""Train, evaluate and save the PCB classifier.

Usage
  python -m models.train_model --synthetic               # demo model (synthetic data)
  python -m models.train_model --data dataset/train_data --name "MyDataset"

Real data layout:  <data>/<class_name>/<board_id>__<anything>.png
Images that come from the same physical board MUST share the <board_id> prefix:
the split is done per board (GroupShuffleSplit) so near-duplicates never end
up on both sides of the split. Augmentation is applied to training images only,
after the split.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import matplotlib
import numpy as np
from sklearn.metrics import (accuracy_score, classification_report,
                             confusion_matrix, precision_recall_fscore_support)
from sklearn.model_selection import GroupShuffleSplit

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import BASE_DIR, CLASSES  # noqa: E402
from models.ml_model import build_pipeline, extract_features, save_model  # noqa: E402
from models.synthetic_data import generate_dataset  # noqa: E402

ARTIFACTS = BASE_DIR / "models" / "artifacts"
EXTS = {".jpg", ".jpeg", ".png"}


def load_folder_dataset(root):
    root = Path(root)
    items, ungrouped = [], False
    for cls in CLASSES:
        for p in sorted((root / cls).glob("*")) if (root / cls).is_dir() else []:
            if p.suffix.lower() not in EXTS:
                continue
            img = cv2.imread(str(p))
            if img is None:
                print(f"skip unreadable: {p}")
                continue
            if "__" in p.stem:
                group = p.stem.split("__")[0]
            else:
                group, ungrouped = p.stem, True
            items.append((img, cls, group))
    if not items:
        sys.exit(f"No images found under {root}/<class_name>/")
    if ungrouped:
        print("WARNING: some filenames have no '<board_id>__' prefix; each image is "
              "treated as its own group, so near-duplicate leakage cannot be excluded.")
    return items


def augment(img, rng):
    out = img.copy()
    if rng.random() < 0.5:
        out = cv2.flip(out, 1)
    if rng.random() < 0.5:
        out = cv2.flip(out, 0)
    out = np.clip(out.astype(np.float32) * rng.uniform(0.85, 1.15) + rng.uniform(-12, 12), 0, 255)
    out = np.clip(out + rng.normal(0, 3, out.shape), 0, 255).astype(np.uint8)
    return out


def split_by_group(items, test_size=0.25, seed=42):
    groups = np.array([g for _, _, g in items])
    y = np.array([c for _, c, _ in items])
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    tr, te = next(gss.split(np.zeros(len(y)), y, groups))
    assert not set(groups[tr]) & set(groups[te]), "group leakage between train and test"
    return tr, te


def train(items, dataset_name, dataset_kind, is_demo, augment_copies=2, seed=42,
          out_dir=ARTIFACTS, model_path=None):
    rng = np.random.default_rng(seed)
    tr, te = split_by_group(items, seed=seed)
    X_tr, y_tr, g_tr = [], [], []
    for i in tr:
        img, cls, grp = items[i]
        X_tr.append(extract_features(img)); y_tr.append(cls); g_tr.append(grp)
        for _ in range(augment_copies):
            X_tr.append(extract_features(augment(img, rng))); y_tr.append(cls); g_tr.append(grp)
    X_te = np.array([extract_features(items[i][0]) for i in te])
    y_te = np.array([items[i][1] for i in te])
    pipe = build_pipeline(np.array(X_tr), np.array(y_tr), g_tr, seed)
    pred = pipe.predict(X_te)
    labels = [c for c in CLASSES if c in set(pipe.classes_)]
    prec, rec, f1, _ = precision_recall_fscore_support(y_te, pred, average="macro", zero_division=0)
    cm = confusion_matrix(y_te, pred, labels=labels)
    metrics = {
        "accuracy": round(float(accuracy_score(y_te, pred)), 4),
        "precision_macro": round(float(prec), 4),
        "recall_macro": round(float(rec), 4),
        "f1_macro": round(float(f1), 4),
        "per_class": classification_report(y_te, pred, labels=labels, output_dict=True, zero_division=0),
        "confusion_matrix": {"labels": labels, "matrix": cm.tolist()},
        "n_test_images": int(len(te)),
        "n_test_boards": int(len({items[i][2] for i in te})),
    }
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels))); ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=40, ha="right"); ax.set_yticklabels(labels)
    for (i, j), v in np.ndenumerate(cm):
        ax.text(j, i, int(v), ha="center", va="center", color="white" if v > cm.max() / 2 else "black")
    ax.set_xlabel("Predicted"); ax.set_ylabel("True")
    ax.set_title(f"Confusion matrix (held-out boards) - {dataset_kind}")
    fig.tight_layout(); fig.savefig(out_dir / "confusion_matrix.png", dpi=120); plt.close(fig)
    meta = {
        "version": "demo-1" if is_demo else "1",
        "is_demo": is_demo,
        "dataset_name": dataset_name,
        "dataset_kind": dataset_kind,
        "n_train": int(len(tr)), "n_test": int(len(te)),
        "augmented_train_samples": int(len(X_tr)),
        "calibration": "sigmoid, group-aware CV on training boards",
        "metrics": {k: metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro")},
    }
    save_model(pipe, meta, model_path or out_dir / "pcb_model.joblib")
    return metrics, meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--synthetic", action="store_true", help="train the DEMO model on generated images")
    ap.add_argument("--boards", type=int, default=60, help="synthetic boards (6 images each)")
    ap.add_argument("--data", help="folder dataset: <data>/<class>/<board_id>__name.png")
    ap.add_argument("--name", default="custom dataset")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-augment", action="store_true")
    a = ap.parse_args(argv)
    if a.synthetic == bool(a.data):
        ap.error("choose exactly one of --synthetic or --data")
    if a.synthetic:
        items = generate_dataset(a.boards, a.seed)
        name, kind, demo = f"synthetic generated boards ({a.boards})", "synthetic-demo", True
    else:
        items = load_folder_dataset(a.data)
        name, kind, demo = a.name, "real", False
    metrics, meta = train(items, name, kind, demo, 0 if a.no_augment else 2, a.seed)
    print(json.dumps({k: metrics[k] for k in ("accuracy", "precision_macro", "recall_macro", "f1_macro",
                                              "n_test_images", "n_test_boards")}, indent=2))
    if demo:
        print("NOTE: demo model trained on synthetic images. Metrics do NOT reflect real PCB performance.")


if __name__ == "__main__":
    main()
