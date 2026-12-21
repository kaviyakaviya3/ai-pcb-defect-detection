"""AI-Based PCB Defect Detection & Quality Inspection System (Flask app)."""
import json
import re
import secrets
import shutil
import threading
import time
import uuid
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

import cv2
from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, send_file, session, url_for)
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import CLASS_LABELS, CLASSES, Config
from database import db as dbm
from image_processing import defect_detection as dd
from image_processing import preprocessing as prep
from models.ml_model import ModelNotAvailable
from models.predict import PCBPredictor
import report_generator as rg

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
MEDIA_NAMES = {"original", "gray", "denoised", "enhanced", "edges", "threshold",
               "difference", "candidates"}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    for key in ("UPLOAD_FOLDER", "REPORT_FOLDER"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)
    dbm.init_db(app.config["DATABASE"])
    app.teardown_appcontext(dbm.close_db)
    predictor = PCBPredictor(app.config["MODEL_PATH"], app.config["CONFIDENCE_THRESHOLD"])
    app.extensions["predictor"] = predictor
    failures, lock = {}, threading.Lock()

    @app.cli.command("init-db")
    def init_db_command():
        dbm.init_db(app.config["DATABASE"])
        print("Database initialised.")

    # ------------------------------------------------------------ helpers
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return session["csrf_token"]

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if session.get("user_id"):
            g.user = dbm.get_user(session["user_id"])
            if g.user is None:
                session.clear()
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and app.config["CSRF_ENABLED"]:
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRFToken", "")
            expected = session.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent, expected):
                if request.path.startswith("/api/"):
                    return jsonify(error="Invalid or missing CSRF token. Reload the page."), 400
                abort(400, "Invalid or missing CSRF token. Reload the page and try again.")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self'; frame-ancestors 'none'")
        return resp

    @app.context_processor
    def inject_globals():
        return {"csrf_token": csrf_token, "model_info": predictor.info,
                "CLASS_LABELS": CLASS_LABELS, "CLASSES": CLASSES,
                "current_user": g.get("user")}

    def login_required(view):
        @wraps(view)
        def wrapped(*a, **kw):
            if g.user is None:
                if request.path.startswith("/api/"):
                    return jsonify(error="Authentication required."), 401
                return redirect(url_for("login", next=request.path))
            return view(*a, **kw)
        return wrapped

    def safe_next(target):
        if not target:
            return None
        p = urlparse(target)
        return target if not p.netloc and not p.scheme and target.startswith("/") and not target.startswith("//") else None

    def insp_dir(row):
        base = Path(app.config["UPLOAD_FOLDER"]).resolve()
        d = (base / row["folder"]).resolve()
        if base not in d.parents:
            abort(404)
        return d

    @app.template_filter("pct")
    def pct(v):
        return f"{float(v) * 100:.1f}%"

    # --------------------------------------------------------------- auth
    @app.route("/")
    def index():
        return redirect(url_for("dashboard" if g.user else "login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            pw, pw2 = request.form.get("password", ""), request.form.get("confirm", "")
            errors = []
            if not USERNAME_RE.match(username):
                errors.append("Username must be 3-30 characters: letters, digits or underscore.")
            if not EMAIL_RE.match(email):
                errors.append("Enter a valid email address.")
            if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw) or len(pw) > 128:
                errors.append("Password must be 8-128 characters and include a letter and a digit.")
            if pw != pw2:
                errors.append("Passwords do not match.")
            if not errors and dbm.get_user_by_username(username):
                errors.append("That username is already taken.")
            if not errors and dbm.get_user_by_email(email):
                errors.append("That email is already registered.")
            if errors:
                for e in errors:
                    flash(e, "danger")
                return render_template("register.html", form=request.form), 400
            dbm.create_user(username, email, generate_password_hash(pw))
            flash("Account created. Please sign in.", "success")
            return redirect(url_for("login"))
        return render_template("register.html", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            key = (request.remote_addr, username.lower())
            now = time.time()
            with lock:
                n, first = failures.get(key, (0, now))
                if now - first > app.config["LOGIN_LOCK_SECONDS"]:
                    n, first = 0, now
                locked = n >= app.config["LOGIN_MAX_FAILURES"]
            if locked:
                flash("Too many failed attempts. Try again in a few minutes.", "danger")
                return render_template("login.html"), 429
            user = dbm.get_user_by_username(username)
            if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
                with lock:
                    failures.pop(key, None)
                session.clear()
                session["user_id"] = user["id"]
                session["csrf_token"] = secrets.token_hex(16)
                session.permanent = True
                return redirect(safe_next(request.args.get("next")) or url_for("dashboard"))
            with lock:
                failures[key] = (n + 1, first)
            flash("Invalid username or password.", "danger")
            return render_template("login.html"), 401
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("login"))

    # ------------------------------------------------------------- pages
    @app.route("/dashboard")
    @login_required
    def dashboard():
        stats = dbm.get_stats(g.user["id"])
        recent, _ = dbm.list_inspections(g.user["id"], per_page=6)
        return render_template("dashboard.html", stats=stats, recent=recent)

    @app.route("/upload")
    @login_required
    def upload():
        return render_template("upload.html", max_mb=app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024))

    @app.route("/results/<int:inspection_id>")
    @login_required
    def results(inspection_id):
        row = dbm.get_inspection(inspection_id, g.user["id"]) or abort(404)
        return render_template("results.html", r=row, probs=json.loads(row["probabilities"]),
                               candidates=json.loads(row["candidates"]))

    @app.route("/history")
    @login_required
    def history():
        f = {k: request.args.get(k, "").strip() for k in ("q", "result", "label", "severity")}
        page = request.args.get("page", "1")
        page = int(page) if page.isdigit() else 1
        rows, total = dbm.list_inspections(g.user["id"], page=page, per_page=10, **f)
        pages = max(1, -(-total // 10))
        return render_template("history.html", rows=rows, total=total, page=page, pages=pages, f=f)

    @app.route("/analytics")
    @login_required
    def analytics():
        return render_template("analytics.html")

    # --------------------------------------------------------------- API
    def _error(msg, code=400):
        return jsonify(error=msg), code

    @app.route("/api/inspect", methods=["POST"])
    @login_required
    def api_inspect():
        if not predictor.available:
            return _error(predictor.error or "Model is not available.", 503)
        file = request.files.get("image")
        if file is None or not file.filename:
            return _error("No image was uploaded.")
        name = secure_filename(file.filename)
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in app.config["ALLOWED_EXTENSIONS"]:
            return _error("Only JPG, JPEG and PNG files are allowed.")
        data = file.read(app.config["MAX_CONTENT_LENGTH"] + 1)
        if len(data) > app.config["MAX_CONTENT_LENGTH"]:
            return _error("File is too large.", 413)
        try:
            bgr = prep.decode_image_bytes(data, ext)
            stages = prep.run_pipeline(bgr)
            candidates = dd.find_candidate_regions(stages["enhanced"])
            stages["candidates"] = dd.draw_candidates(stages["original"], candidates)
            pred = predictor.predict(stages["original"])
        except prep.InvalidImageError as exc:
            return _error(str(exc))
        except ModelNotAvailable as exc:
            return _error(str(exc), 503)
        rel = f"{g.user['id']}/{uuid.uuid4().hex}"
        folder = Path(app.config["UPLOAD_FOLDER"]) / rel
        folder.mkdir(parents=True)
        for key, img in stages.items():
            cv2.imwrite(str(folder / f"{key}.png"), img)  # re-encoded: strips metadata
        h, w = stages["original"].shape[:2]
        iid = dbm.create_inspection(g.user["id"], (name or "upload")[:100], rel, pred, candidates, w, h)
        return jsonify(id=iid, redirect=url_for("results", inspection_id=iid)), 201

    @app.route("/api/stats")
    @login_required
    def api_stats():
        days = request.args.get("days", "30")
        days = min(int(days), 365) if days.isdigit() and int(days) > 0 else 30
        return jsonify(dbm.get_stats(g.user["id"], days))

    @app.route("/media/<int:inspection_id>/<name>")
    @login_required
    def media(inspection_id, name):
        if name not in MEDIA_NAMES:
            abort(404)
        row = dbm.get_inspection(inspection_id, g.user["id"]) or abort(404)
        path = insp_dir(row) / f"{name}.png"
        if not path.exists():
            abort(404)
        resp = send_file(path, mimetype="image/png", max_age=0)
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.route("/inspections/<int:inspection_id>/delete", methods=["POST"])
    @login_required
    def delete_inspection(inspection_id):
        row = dbm.get_inspection(inspection_id, g.user["id"]) or abort(404)
        shutil.rmtree(insp_dir(row), ignore_errors=True)
        for ext in ("pdf", "csv"):
            (Path(app.config["REPORT_FOLDER"]) / f"inspection_{inspection_id}.{ext}").unlink(missing_ok=True)
        dbm.delete_inspection(inspection_id, g.user["id"])
        flash(f"Inspection #{inspection_id} deleted.", "success")
        return redirect(url_for("history"))

    # ----------------------------------------------------------- reports
    def _report_path(iid, ext):
        return Path(app.config["REPORT_FOLDER"]) / f"inspection_{iid}.{ext}"

    @app.route("/reports/<int:inspection_id>.pdf")
    @login_required
    def report_pdf(inspection_id):
        row = dbm.get_inspection(inspection_id, g.user["id"]) or abort(404)
        path = _report_path(inspection_id, "pdf")
        path.write_bytes(rg.build_pdf(row, insp_dir(row), predictor.info))
        return send_file(path, mimetype="application/pdf", as_attachment=True,
                         download_name=f"pcb_inspection_{inspection_id}.pdf")

    @app.route("/reports/<int:inspection_id>.csv")
    @login_required
    def report_csv(inspection_id):
        row = dbm.get_inspection(inspection_id, g.user["id"]) or abort(404)
        path = _report_path(inspection_id, "csv")
        path.write_bytes(rg.build_csv([row]))
        return send_file(path, mimetype="text/csv", as_attachment=True,
                         download_name=f"pcb_inspection_{inspection_id}.csv")

    @app.route("/reports/export.csv")
    @login_required
    def report_export():
        data = rg.build_csv(dbm.all_inspections(g.user["id"]))
        return Response(data, mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=pcb_inspections.csv"})

    # ------------------------------------------------------------ errors
    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_e):
        msg = f"File is too large (limit {app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)} MB)."
        if request.path.startswith("/api/"):
            return jsonify(error=msg), 413
        return render_template("error.html", code=413, message=msg), 413

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(500)
    def http_error(e):
        code = getattr(e, "code", 500)
        msg = {404: "Page not found.", 405: "Method not allowed.", 500: "Something went wrong on our side."}.get(
            code, getattr(e, "description", "Bad request."))
        if request.path.startswith("/api/"):
            return jsonify(error=msg), code
        return render_template("error.html", code=code, message=msg), code

    return app


if __name__ == "__main__":
    create_app().run(debug=False, host="127.0.0.1", port=5000)
