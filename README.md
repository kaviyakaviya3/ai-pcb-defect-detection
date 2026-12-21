# AI-Based PCB Defect Detection & Quality Inspection System
 
A software-only Flask web application that takes a PCB image, runs an OpenCV preprocessing
pipeline and a scikit-learn classifier, and records the inspection with reports and analytics.

> **Read this first.** The bundled model is a **demo** trained on *synthetic* images drawn by this
> project. It is not validated on real PCBs. The app labels this everywhere. To get meaningful
> results you must train on a properly licensed, labelled real dataset (see
> [Model training](#model-training) and `docs/dataset.md`).

![Results page](screenshots/05_results.png)

## Overview

Manual PCB inspection is slow and inconsistent. This project demonstrates an inspection workflow
end to end: upload, validate, preprocess, classify, store, review, report. It is built for a
portfolio, with the emphasis on separating what is measured from what is guessed.

## Problem statement

Visual inspection of boards misses defects and varies between inspectors. A tool is needed that
records each inspection consistently, shows how an image was processed, reports a model's prediction
with its probability, and makes limitations explicit instead of presenting a guess as a fact.

## Objectives

* Accept JPG/PNG board images safely and reject invalid ones.
* Show preprocessing stages and compare them side by side.
* Classify each image into one of six categories with a probability.
* Keep three things separate: classical image processing, ML prediction, validated detections.
* Persist inspections per user; search, filter, delete, export (PDF/CSV), chart.
* Prevent train/test leakage and report precision, recall, F1 and a confusion matrix.

## Features

* Registration, login, logout, hashed passwords, sessions, CSRF protection, input validation
* Upload with preview, size/type/content checks, corrupt-file rejection, re-encoding before storage
* OpenCV: resize, grayscale, denoise, CLAHE enhancement, Canny edges, Otsu threshold, difference view
* Classifier: HOG + colour/edge statistics, calibrated random forest; PASS / FAIL / REVIEW with rule-based severity
* Image comparison: side by side, or a slide-to-compare wipe between any two views
* Dashboard cards, defect distribution, recent inspections; analytics page with four Chart.js charts
* History with search, filters, pagination and delete-with-confirmation
* PDF report (summary, probabilities, candidates, images) and CSV (single or all inspections)
* Pytest suite (49 tests)

| | |
|---|---|
| ![Dashboard](screenshots/03_dashboard.png) | ![Analytics](screenshots/09_analytics.png) |
| ![Upload](screenshots/04_upload_preview.png) | ![History](screenshots/07_history.png) |

## Architecture

```mermaid
flowchart LR
    U[Browser] --> API[Flask app.py]
    API --> V[Validation] --> P[OpenCV pipeline]
    P --> C[Candidate regions - unvalidated]
    P --> M[Calibrated RandomForest classifier]
    M --> D[Rule-based result and severity]
    C --> S[(SQLite + uploads)]
    D --> S --> R[Results, history, analytics, PDF/CSV]
```

Details: `docs/architecture.md`.

## Technology stack

Python 3.12, Flask, SQLite, OpenCV, NumPy, Pandas, scikit-learn, Pillow, ReportLab, Matplotlib,
HTML/CSS/JavaScript, Bootstrap 5.3.3 and Chart.js 4.4.3 (both vendored under `static/vendor`, MIT
licensed, no CDN needed), Pytest, Gunicorn.
TensorFlow/PyTorch are not used: whole-image classification with hand-crafted features does not
need them. They would be needed for a box-level object detector.

## Project structure

```
PCB_Defect_Detection/
  app.py  wsgi.py  config.py  report_generator.py  requirements.txt  render.yaml  Procfile
  database/            schema.sql, db.py
  image_processing/    preprocessing.py, enhancement.py, defect_detection.py
  models/              ml_model.py, train_model.py, predict.py, synthetic_data.py, artifacts/
  dataset/             README.md, sample_images/ (synthetic)
  templates/  static/  css, js, vendor
  tests/               test_app.py, test_upload.py, test_database.py, test_prediction.py
  docs/                architecture.md, testing.md, dataset.md, test_results.txt, seed + screenshot scripts
  uploads/  reports/  screenshots/
```

## Installation (Windows)

Requires Python 3.10 or newer.

```bat
cd PCB_Defect_Detection
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

The shipped model was saved with a specific scikit-learn version. If the app reports that the
model cannot be loaded, retrain it (about 15 s):

```bat
python -m models.train_model --synthetic
```

## Running (Windows)

```bat
set SECRET_KEY=change-this-to-a-long-random-string
python app.py
```

Open http://127.0.0.1:5000, create an account, then use **New inspection**. The database
(`pcb_inspection.db`) is created automatically; `flask --app wsgi init-db` also creates it.
Try the images in `dataset/sample_images/`. For demo data with charts, run `python docs/seed_demo_data.py`
and sign in as `demo` / `DemoPass123`.

## Dataset and licensing

The bundled sample images and the demo model's training data are synthetic and generated by this
project (no third-party content). No real dataset is included. See `docs/dataset.md` for how to use
a real one and what to check about licences first.

## Model training

```bat
python -m models.train_model --synthetic
python -m models.train_model --data dataset\train_data --name "My dataset"
```

Real data layout is `dataset\train_data\<class>\<board_id>__<name>.png`. The split is per board.
Augmentation applies to training images only. Outputs are saved in `models/artifacts/`:
`pcb_model.joblib`, `metrics.json`, `confusion_matrix.png`.

Shipped demo model, evaluated on 15 held-out **synthetic** boards (90 images):

| Metric | Value |
|---|---|
| Accuracy | 0.744 |
| Precision (macro) | 0.778 |
| Recall (macro) | 0.744 |
| F1 (macro) | 0.745 |

These numbers describe synthetic drawings only. Per-class values and the confusion matrix are in
`models/artifacts/metrics.json` and `confusion_matrix.png`.

## Testing

```bat
python -m pytest -v
```

Last run: 49 passed, 0 failed (`docs/test_results.txt`, `docs/testing.md`).

## Deployment (Render)

1. Push to GitHub, then create a Render **Blueprint** from the repo (`render.yaml`).
2. The build installs requirements and trains the demo model; the start command is
   `gunicorn wsgi:app`. `SECRET_KEY` is generated automatically.
3. On the free plan the disk is ephemeral: the SQLite database and uploads reset on each deploy or
   restart. Use a persistent disk or a hosted database for anything beyond a demo. Not yet deployed
   or tested on Render from here.

## Limitations

* The demo model learned synthetic drawings. Do not use it for real quality decisions.
* One label per image: no localisation and no multiple defects per image. There are no ML bounding boxes.
* Yellow candidate boxes are classical anomalies and include normal features such as component edges.
* Severity is a fixed lookup by category, not measured.
* Probabilities are calibrated on training data only; treat them as a rough indication.
* The REVIEW threshold (0.50) is a default, not tuned for any real dataset.
* Login lockout is in memory and per process; SQLite suits a single small instance.
* Public datasets rarely cover all five required categories; see `docs/dataset.md`.

## Future enhancements

* Train and evaluate on a licensed real dataset; tune the REVIEW threshold on validation data
* Box-annotated dataset with a YOLO or Faster R-CNN detector (PyTorch) for true localisation
* Multi-label output, per-defect severity from size and position
* Persistent storage (PostgreSQL, object storage), role-based access, audit log
* Batch upload and a REST API with tokens
