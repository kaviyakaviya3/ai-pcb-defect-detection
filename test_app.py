from conftest import get_csrf, login, make_app, register, sample_image, upload


def test_protected_routes_redirect_when_logged_out(client):
    for path in ("/dashboard", "/upload", "/history", "/analytics", "/results/1"):
        r = client.get(path)
        assert r.status_code == 302 and "/login" in r.headers["Location"], path
    assert client.get("/api/stats").status_code == 401


def test_register_and_password_is_hashed(client, app):
    r = register(client)
    assert r.status_code == 302
    import sqlite3
    row = sqlite3.connect(app.config["DATABASE"]).execute("SELECT password_hash FROM users").fetchone()
    assert row[0] != "Passw0rdX" and row[0].startswith(("scrypt:", "pbkdf2:"))


def test_register_validation(client):
    assert register(client, username="a!").status_code == 400
    assert register(client, email="not-an-email").status_code == 400
    assert register(client, password="short1").status_code == 400
    assert register(client, password="alllettersnodigit").status_code == 400
    assert register(client, username="bob", email="bob@example.com").status_code == 302
    assert register(client, username="BOB", email="other@example.com").status_code == 400  # duplicate (case-insens.)
    assert register(client, username="carol", email="bob@example.com").status_code == 400  # duplicate email


def test_register_password_mismatch(client):
    r = client.post("/register", data={"username": "dave", "email": "d@example.com", "password": "Passw0rdX",
                                       "confirm": "Different1", "csrf_token": get_csrf(client, "/register")})
    assert r.status_code == 400


def test_login_logout_flow(client):
    register(client)
    assert login(client, password="wrong-pass1").status_code == 401
    assert login(client).status_code == 302
    assert client.get("/dashboard").status_code == 200
    r = client.post("/logout", data={"csrf_token": get_csrf(client, "/dashboard")})
    assert r.status_code == 302
    assert client.get("/dashboard").status_code == 302


def test_csrf_required_on_post(client):
    register(client)
    r = client.post("/login", data={"username": "alice", "password": "Passw0rdX"})
    assert r.status_code == 400


def test_login_open_redirect_blocked(client):
    register(client)
    r = client.post("/login?next=//evil.example.com", data={
        "username": "alice", "password": "Passw0rdX", "csrf_token": get_csrf(client)})
    assert r.headers["Location"].endswith("/dashboard")


def test_login_lockout(tmp_path, model_path):
    c = make_app(tmp_path, model_path, LOGIN_MAX_FAILURES=3).test_client()
    register(c)
    for _ in range(3):
        assert login(c, password="bad-pass-1").status_code == 401
    assert login(c).status_code == 429


def test_pages_render_when_logged_in(auth):
    for path in ("/dashboard", "/upload", "/history", "/analytics"):
        assert auth.get(path).status_code == 200, path
    assert auth.get("/nope").status_code == 404
    stats = auth.get("/api/stats").get_json()
    assert stats["total"] == 0 and stats["by_label"] == {}


def test_security_headers(client):
    r = client.get("/login")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "blob:" in csp  # blob: needed for the upload preview


def test_reports_download(auth):
    r = upload(auth, sample_image(defect="open_track"))
    iid = r.get_json()["id"]
    pdf = auth.get(f"/reports/{iid}.pdf")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF") and "attachment" in pdf.headers["Content-Disposition"]
    csv_ = auth.get(f"/reports/{iid}.csv")
    assert csv_.status_code == 200 and csv_.data.decode().startswith("id,timestamp_utc,original_name")
    export = auth.get("/reports/export.csv")
    assert export.status_code == 200 and len(export.data.decode().strip().splitlines()) == 2


def test_csv_formula_injection_neutralised():
    from report_generator import _safe_cell
    assert _safe_cell("=1+1").startswith("'") and _safe_cell("@x").startswith("'")
    assert _safe_cell("board.png") == "board.png"


def test_users_cannot_access_each_others_inspections(app):
    a, b = app.test_client(), app.test_client()
    register(a); login(a)
    iid = upload(a, sample_image()).get_json()["id"]
    register(b, "bob", "bob@example.com"); login(b, "bob")
    for path in (f"/results/{iid}", f"/media/{iid}/original", f"/reports/{iid}.pdf", f"/reports/{iid}.csv"):
        assert b.get(path).status_code == 404, path
    r = b.post(f"/inspections/{iid}/delete", data={"csrf_token": get_csrf(b, "/history")})
    assert r.status_code == 404
    assert a.get(f"/results/{iid}").status_code == 200


def test_media_rejects_unknown_names(auth):
    iid = upload(auth, sample_image()).get_json()["id"]
    assert auth.get(f"/media/{iid}/original").status_code == 200
    for bad in ("..%2F..%2Fconfig", "passwd", "original.png"):
        assert auth.get(f"/media/{iid}/{bad}").status_code == 404


def test_sql_injection_in_search_is_harmless(auth):
    upload(auth, sample_image())
    r = auth.get("/history", query_string={"q": "' OR 1=1; DROP TABLE inspections;--"})
    assert r.status_code == 200
    assert auth.get("/history").status_code == 200
    assert auth.get("/api/stats").get_json()["total"] == 1
