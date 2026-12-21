# Architecture

```mermaid
flowchart LR
    U[Browser: Bootstrap + Chart.js] -->|multipart upload + CSRF token| API[Flask app.py]
    API --> V[Validation: extension, size, real format, decode, dimensions]
    V --> P[OpenCV pipeline: resize, gray, denoise, CLAHE, Canny, Otsu]
    P --> C[Candidate regions: classical, unvalidated]
    P --> M[Classifier: HOG + stats -> RandomForest, calibrated]
    M --> D[Rule-based result and severity]
    C --> S[(SQLite + uploads folder)]
    D --> S
    S --> R[Results, history, analytics, PDF/CSV reports]
    R --> U
```

## Modules

| Module | Responsibility |
|---|---|
| `app.py` | Routes, sessions, CSRF, auth, upload API, media serving, reports, error handling |
| `config.py` | Settings, class list, severity lookup |
| `database/` | `schema.sql`, SQLite helpers (parameterised queries only) |
| `image_processing/preprocessing.py` | Safe decoding and the preprocessing stages |
| `image_processing/enhancement.py` | CLAHE and unsharp mask |
| `image_processing/defect_detection.py` | Classical candidate regions (not ML, not validated) |
| `models/ml_model.py` | Feature extraction, calibrated pipeline, save/load |
| `models/train_model.py` | Dataset loading, group split, augmentation, metrics, confusion matrix |
| `models/synthetic_data.py` | Generates the synthetic demo dataset |
| `models/predict.py` | Prediction wrapper and result/severity rules |
| `report_generator.py` | PDF (ReportLab) and CSV reports |

## Three kinds of output, kept separate

1. **Traditional image processing**: preprocessing views and candidate regions. Not a defect decision.
2. **Machine-learning prediction**: one category for the whole image with a probability. No location.
3. **Validated detections**: always "none". Nothing is compared with ground truth at inspection time.

## Result and severity rules (`models/predict.py::decide`)

| Condition | Result | Severity |
|---|---|---|
| top probability < 0.50 | REVIEW | Unknown |
| predicted `no_defect` | PASS | None |
| missing component, open track | FAIL | High |
| soldering defect, misalignment | FAIL | Medium |
| surface scratch | FAIL | Low |

Severity is a fixed lookup by category. It is not learned and not measured from the image.
The 0.50 threshold is configurable (`CONFIDENCE_THRESHOLD`).

## Database

`users(id, username, email, password_hash, created_at)` and
`inspections(id, user_id, original_name, folder, predicted_label, confidence, probabilities,
severity, result, candidates, model_version, model_is_demo, image_width, image_height, created_at)`.
Inspections cascade-delete with their user. Images live in `uploads/<user_id>/<uuid>/`.

## Security measures

* Passwords hashed with Werkzeug (scrypt); sessions are HttpOnly, SameSite=Lax, 2 h lifetime.
* CSRF token on every POST (forms and `X-CSRFToken` header for the API).
* Login lockout after 5 failures per IP and username for 5 minutes (in memory; per process).
* Uploads: extension whitelist, 8 MB limit, real-format check (Pillow), full decode, minimum
  and maximum size, then re-encoded to PNG under a random server-side name.
* Per-user access control on every inspection, image and report (404 for other users' IDs).
* Media route only serves a fixed set of image names.
* CSV export neutralises spreadsheet formulas. PDF text is XML-escaped. Jinja autoescape is on.
* Security headers, including a CSP that blocks inline scripts.
