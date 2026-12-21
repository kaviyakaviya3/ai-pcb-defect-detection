# Testing

Run: `python -m pytest -v` (Flask test client, temporary database and upload folders per test).

## Result of the last run

49 tests, 49 passed, 0 failed (12.6 s). Full output: `docs/test_results.txt`.
Run in the sandbox with Python 3.12.3 on Linux. Re-run on your machine to confirm.

| File | Tests | Covers |
|---|---|---|
| `test_app.py` | 15 | Auth redirects, registration validation, password hashing, login/logout, CSRF, open-redirect block, login lockout, dashboard routes, security headers, PDF/CSV downloads, CSV formula neutralisation, cross-user access, media name whitelist, SQL-injection search |
| `test_upload.py` | 13 | Valid PNG/JPG, all preprocessing views served, bad extensions, non-image content, extension/content mismatch, corrupted and truncated files, tiny image, missing file, missing CSRF, oversize (413), hostile filenames, delete with confirmation token, search/filter |
| `test_database.py` | 7 | Schema, user uniqueness (case-insensitive), ownership checks, filters and LIKE escaping, statistics, cascade delete and CHECK constraint, empty stats |
| `test_prediction.py` | 14 | Pipeline stages, decode errors, candidate regions, model load (shipped, missing, corrupt), feature stability, prediction output (no invented locations), decision rules, leakage-free split, training writes metrics, folder loader, synthetic data |

## What is not tested

* Accuracy on real PCB photographs: no real dataset is included (see `docs/dataset.md`).
* Browser behaviour of the JavaScript (preview, comparison slider, delete modal). These were
  exercised manually through a headless-browser run that produced the screenshots, not by
  automated tests.
* Load, concurrency and multi-process behaviour (the login lockout counter is per process).
