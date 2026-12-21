import sqlite3

import pytest

from database import db as dbm

PRED = {"label": "open_track", "confidence": 0.8, "severity": "High", "result": "FAIL",
        "probabilities": {"open_track": 0.8, "no_defect": 0.2},
        "model_info": {"version": "t", "is_demo": True}}


def add(user_id, name="b.png", pred=None):
    return dbm.create_inspection(user_id, name, f"{user_id}/x", pred or PRED, [{"x": 1}], 100, 80)


def test_schema_created(app):
    con = sqlite3.connect(app.config["DATABASE"])
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "inspections"} <= names


def test_user_crud_and_uniqueness(app):
    with app.app_context():
        uid = dbm.create_user("Eve", "eve@example.com", "hash")
        assert dbm.get_user(uid)["username"] == "Eve"
        assert dbm.get_user_by_username("eve")["id"] == uid  # case-insensitive
        assert dbm.get_user_by_email("EVE@example.com")["id"] == uid
        with pytest.raises(sqlite3.IntegrityError):
            dbm.create_user("eve", "other@example.com", "h")


def test_inspection_ownership_and_delete(app):
    with app.app_context():
        u1, u2 = dbm.create_user("u1", "1@x.io", "h"), dbm.create_user("u2", "2@x.io", "h")
        iid = add(u1)
        assert dbm.get_inspection(iid, u1)["predicted_label"] == "open_track"
        assert dbm.get_inspection(iid, u2) is None
        assert dbm.delete_inspection(iid, u2) is False
        assert dbm.delete_inspection(iid, u1) is True
        assert dbm.get_inspection(iid, u1) is None


def test_list_filters_and_like_escaping(app):
    with app.app_context():
        u = dbm.create_user("u", "u@x.io", "h")
        add(u, "alpha_1.png")
        add(u, "beta.png", {**PRED, "label": "no_defect", "result": "PASS", "severity": "None"})
        rows, total = dbm.list_inspections(u)
        assert total == 2
        assert dbm.list_inspections(u, q="alpha")[1] == 1
        assert dbm.list_inspections(u, q="%")[1] == 0      # wildcard is escaped
        assert dbm.list_inspections(u, q="a_1")[1] == 1    # literal underscore matches alpha_1
        assert dbm.list_inspections(u, q="a%1")[1] == 0    # % is not a wildcard
        assert dbm.list_inspections(u, q="alph_1")[1] == 0 # _ is not a single-char wildcard
        assert dbm.list_inspections(u, result="PASS")[1] == 1
        assert dbm.list_inspections(u, label="open_track")[1] == 1
        assert dbm.list_inspections(u, severity="High")[1] == 1
        assert dbm.list_inspections(u, q="'; DROP TABLE users;--")[1] == 0
        assert dbm.list_inspections(u, per_page=1, page=2)[0][0]["original_name"] == "alpha_1.png"


def test_stats(app):
    with app.app_context():
        u = dbm.create_user("u", "u@x.io", "h")
        add(u)
        add(u, pred={**PRED, "label": "no_defect", "result": "PASS", "severity": "None", "confidence": 0.9})
        add(u, pred={**PRED, "result": "REVIEW", "severity": "Unknown", "confidence": 0.3})
        s = dbm.get_stats(u)
        assert (s["total"], s["passed"], s["failed"], s["review"]) == (3, 1, 1, 1)
        assert s["by_label"] == {"open_track": 2, "no_defect": 1}
        assert s["by_severity"] == {"High": 1}
        assert s["trend"][0]["total"] == 3
        assert s["avg_confidence"] == pytest.approx((0.8 + 0.9 + 0.3) / 3, abs=1e-3)


def test_cascade_delete_and_result_constraint(app):
    with app.app_context():
        u = dbm.create_user("u", "u@x.io", "h")
        add(u)
        db = dbm.get_db()
        with pytest.raises(sqlite3.IntegrityError):
            add(u, pred={**PRED, "result": "MAYBE"})
        db.execute("DELETE FROM users WHERE id = ?", (u,)); db.commit()
        assert db.execute("SELECT COUNT(*) FROM inspections").fetchone()[0] == 0


def test_empty_stats(app):
    with app.app_context():
        u = dbm.create_user("u", "u@x.io", "h")
        s = dbm.get_stats(u)
        assert s["total"] == 0 and s["avg_confidence"] is None and s["trend"] == []
