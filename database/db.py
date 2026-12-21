"""SQLite access layer. All queries are parameterised."""
import json
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"])
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(path):
    """Create tables (idempotent). Works without a Flask app context."""
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- users
def create_user(username, email, password_hash):
    db = get_db()
    cur = db.execute(
        "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
        (username, email, password_hash),
    )
    db.commit()
    return cur.lastrowid


def get_user_by_username(username):
    return get_db().execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()


def get_user_by_email(email):
    return get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user(user_id):
    return get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


# ---------------------------------------------------------- inspections
def create_inspection(user_id, original_name, folder, pred, candidates,
                      width, height):
    db = get_db()
    cur = db.execute(
        """INSERT INTO inspections
           (user_id, original_name, folder, predicted_label, confidence,
            probabilities, severity, result, candidates, model_version,
            model_is_demo, image_width, image_height)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            user_id, original_name, folder, pred["label"], pred["confidence"],
            json.dumps(pred["probabilities"]), pred["severity"], pred["result"],
            json.dumps(candidates), pred["model_info"].get("version"),
            1 if pred["model_info"].get("is_demo") else 0, width, height,
        ),
    )
    db.commit()
    return cur.lastrowid


def get_inspection(inspection_id, user_id):
    """Return the row only if it belongs to user_id."""
    return get_db().execute(
        "SELECT * FROM inspections WHERE id = ? AND user_id = ?",
        (inspection_id, user_id),
    ).fetchone()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_inspections(user_id, q="", result="", label="", severity="",
                     page=1, per_page=10):
    where, params = ["user_id = ?"], [user_id]
    if q:
        where.append("(original_name LIKE ? ESCAPE '\\' OR predicted_label LIKE ? ESCAPE '\\')")
        like = f"%{_escape_like(q)}%"
        params += [like, like]
    if result in ("PASS", "FAIL", "REVIEW"):
        where.append("result = ?")
        params.append(result)
    if label:
        where.append("predicted_label = ?")
        params.append(label)
    if severity:
        where.append("severity = ?")
        params.append(severity)
    clause = " AND ".join(where)
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM inspections WHERE {clause}", params).fetchone()[0]
    page = max(1, int(page))
    rows = db.execute(
        f"SELECT * FROM inspections WHERE {clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()
    return rows, total


def all_inspections(user_id):
    return get_db().execute(
        "SELECT * FROM inspections WHERE user_id = ? ORDER BY id DESC", (user_id,)
    ).fetchall()


def delete_inspection(inspection_id, user_id):
    db = get_db()
    cur = db.execute(
        "DELETE FROM inspections WHERE id = ? AND user_id = ?", (inspection_id, user_id)
    )
    db.commit()
    return cur.rowcount > 0


def get_stats(user_id, days=30):
    db = get_db()
    one = lambda sql, *p: db.execute(sql, p).fetchone()[0]
    total = one("SELECT COUNT(*) FROM inspections WHERE user_id = ?", user_id)
    by_result = {r["result"]: r["n"] for r in db.execute(
        "SELECT result, COUNT(*) n FROM inspections WHERE user_id = ? GROUP BY result", (user_id,))}
    by_label = {r["predicted_label"]: r["n"] for r in db.execute(
        "SELECT predicted_label, COUNT(*) n FROM inspections WHERE user_id = ? GROUP BY predicted_label",
        (user_id,))}
    by_severity = {r["severity"]: r["n"] for r in db.execute(
        "SELECT severity, COUNT(*) n FROM inspections WHERE user_id = ? AND result = 'FAIL' GROUP BY severity",
        (user_id,))}
    trend = [dict(r) for r in db.execute(
        """SELECT date(created_at) day,
                  COUNT(*) total,
                  SUM(result = 'PASS') passed,
                  SUM(result = 'FAIL') failed,
                  SUM(result = 'REVIEW') review
           FROM inspections
           WHERE user_id = ? AND created_at >= datetime('now', ?)
           GROUP BY day ORDER BY day""",
        (user_id, f"-{int(days)} days"))]
    avg_conf = db.execute(
        "SELECT AVG(confidence) FROM inspections WHERE user_id = ?", (user_id,)).fetchone()[0]
    return {
        "total": total,
        "passed": by_result.get("PASS", 0),
        "failed": by_result.get("FAIL", 0),
        "review": by_result.get("REVIEW", 0),
        "defects": by_result.get("FAIL", 0),
        "by_label": by_label,
        "by_severity": by_severity,
        "trend": trend,
        "avg_confidence": round(avg_conf, 4) if avg_conf is not None else None,
    }
