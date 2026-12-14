from tests.conftest import PASSWORD


def test_healthz_checks_database(anon):
    r = anon.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_static_index_served_with_csp(anon):
    r = anon.get("/")
    assert r.status_code == 200
    assert "/brand.js" in r.text and "data-brand-logo" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert anon.get("/app.js").status_code == 200


def test_login_sets_httponly_cookie_and_me(world, anon):
    r = anon.post("/api/auth/login", json={"email": "ADMIN@ecoia.com.br", "password": PASSWORD})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    assert r.json()["tenant"] == "ECOIA"
    set_cookie = r.headers.get_list("set-cookie")
    access = next(c for c in set_cookie if c.startswith("access_token="))
    assert "HttpOnly" in access and "SameSite=lax" in access
    assert anon.get("/api/auth/me").json()["email"] == "admin@ecoia.com.br"


def test_wrong_password_and_unknown_user(world, anon):
    assert anon.post("/api/auth/login", json={"email": "admin@ecoia.com.br", "password": "errada"}).status_code == 401
    assert anon.post("/api/auth/login", json={"email": "ninguem@ecoia.com.br", "password": "errada"}).status_code == 401


def test_inactive_user_cannot_login_and_session_dies(world, login, db):
    api = login("editor@ecoia.com.br")
    u = world["users"]["editor"]
    db.get(type(u), u.id).active = False
    db.commit()
    assert api.get("/api/opportunities").status_code == 401


def test_unauthenticated_is_401(anon):
    for path in ["/api/opportunities", "/api/projects", "/api/users", "/api/alerts", "/api/dashboard"]:
        assert anon.get(path).status_code == 401, path


def test_tampered_token_rejected(world, anon):
    anon.cookies.set("access_token", "abc.def.ghi")
    assert anon.get("/api/auth/me").status_code == 401


def test_csrf_required_on_writes(world, login, db):
    api = login("editor@ecoia.com.br")
    body = {"project_id": world["hemo"].id, "state": "GO", "name": "Teste CSRF"}
    assert api.post("/api/opportunities", json=body, csrf=False).status_code == 403
    assert api.post("/api/opportunities", json=body, headers={"X-CSRF-Token": "errado"}).status_code == 403
    assert api.post("/api/opportunities", json=body).status_code == 201


def test_login_rate_limit(world, anon):
    for _ in range(5):
        assert anon.post("/api/auth/login", json={"email": "admin@ecoia.com.br", "password": "x"}).status_code == 401
    r = anon.post("/api/auth/login", json={"email": "admin@ecoia.com.br", "password": PASSWORD})
    assert r.status_code == 429


def test_change_password_and_profile_opt_in(world, login, anon):
    api = login("editor@ecoia.com.br")
    assert api.post("/api/auth/password", json={"current_password": "errada", "new_password": "NovaSenha12345"}).status_code == 400
    assert api.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "curta"}).status_code == 422
    assert api.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "NovaSenha12345"}).status_code == 200
    assert anon.post("/api/auth/login", json={"email": "editor@ecoia.com.br", "password": "NovaSenha12345"}).status_code == 200
    # opt-in exige telefone
    assert api.patch("/api/auth/me", json={"whatsapp_opt_in": True}).status_code == 422
    r = api.patch("/api/auth/me", json={"whatsapp_phone": "+55 62 99999-0000", "whatsapp_opt_in": True})
    assert r.status_code == 200 and r.json()["whatsapp_opt_in"] is True
    r = api.patch("/api/auth/me", json={"whatsapp_opt_in": False})
    assert r.json()["whatsapp_opt_in"] is False


def test_logout_clears_session(world, login):
    api = login("viewer@ecoia.com.br")
    assert api.post("/api/auth/logout").status_code == 200
    api.c.cookies.clear()
    assert api.get("/api/auth/me").status_code == 401
