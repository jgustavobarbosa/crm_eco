"""Um espaço de trabalho nunca enxerga nem altera dados de outro."""


def _setup_a(world, login):
    a = login("admin@ecoia.com.br")
    opp = a.get("/api/opportunities").json()[0]
    ms = a.post("/api/milestones", json={"opportunity_id": opp["id"], "title": "Marco A",
                                          "due_at": "2020-01-01T00:00:00Z"}).json()
    ch = a.post("/api/charges", json={"opportunity_id": opp["id"], "description": "Cobrança A",
                                       "due_at": "2020-01-01T00:00:00Z"}).json()
    return a, opp, ms, ch


def test_lists_are_scoped(world, login):
    a, opp, ms, ch = _setup_a(world, login)
    b = login("admin@outra.com.br")
    assert b.get("/api/opportunities").json() == []
    assert b.get("/api/milestones").json() == []
    assert b.get("/api/charges").json() == []
    assert [p["name"] for p in b.get("/api/projects").json()] == ["Projeto B"]
    assert [u["email"] for u in b.get("/api/users").json()] == ["admin@outra.com.br"]
    assert b.get("/api/dashboard").json()["opportunities"] == 0
    assert all(r["tenant_id"] == world["b"].id for r in b.get("/api/audit").json())
    assert len(a.get("/api/opportunities").json()) == 4
    csv_b = b.get("/api/opportunities/export.csv").text
    assert "Goiás" not in csv_b


def test_cannot_read_or_change_other_tenant_records(world, login):
    a, opp, ms, ch = _setup_a(world, login)
    b = login("admin@outra.com.br")
    oid = opp["id"]
    assert b.get(f"/api/opportunities/{oid}").status_code == 404
    assert b.patch(f"/api/opportunities/{oid}", json={"name": "hack"}).status_code == 404
    assert b.delete(f"/api/opportunities/{oid}").status_code == 404
    assert b.patch(f"/api/milestones/{ms['id']}", json={"title": "hack"}).status_code == 404
    assert b.delete(f"/api/milestones/{ms['id']}").status_code == 404
    assert b.patch(f"/api/charges/{ch['id']}", json={"description": "hack"}).status_code == 404
    assert b.delete(f"/api/charges/{ch['id']}").status_code == 404
    hemo = world["hemo"].id
    assert b.get(f"/api/projects/{hemo}").status_code == 404
    assert b.get(f"/api/projects/{hemo}/modules").status_code == 404
    assert b.patch(f"/api/projects/{hemo}", json={"name": "hack"}).status_code == 404
    assert b.post(f"/api/projects/{hemo}/modules", json={"code": "Z", "name": "hack"}).status_code == 404
    assert b.patch(f"/api/users/{world['users']['editor'].id}", json={"role": "viewer"}).status_code == 404
    # nada mudou em A
    assert a.get(f"/api/opportunities/{oid}").json()["name"] == opp["name"]


def test_cannot_link_to_other_tenant_objects(world, login):
    a, opp, ms, ch = _setup_a(world, login)
    b = login("admin@outra.com.br")
    # B não cria marco/cobrança na oportunidade de A
    assert b.post("/api/milestones", json={"opportunity_id": opp["id"], "title": "x x"}).status_code == 404
    assert b.post("/api/charges", json={"opportunity_id": opp["id"], "description": "xx"}).status_code == 404
    # B não cria oportunidade no projeto de A
    assert b.post("/api/opportunities", json={"project_id": world["hemo"].id, "state": "GO", "name": "x x"}).status_code == 404
    # A não atribui responsável de B
    owner_b = world["users"]["admin_b"].id
    assert a.patch(f"/api/opportunities/{opp['id']}", json={"owner_id": owner_b}).status_code == 422
    assert a.post("/api/milestones", json={"opportunity_id": opp["id"], "title": "x x", "owner_id": owner_b}).status_code == 422
    # A não move oportunidade para projeto de B
    assert a.patch(f"/api/opportunities/{opp['id']}", json={"project_id": world["other"].id}).status_code == 404


def test_tenant_id_in_body_is_ignored(world, login):
    b = login("admin@outra.com.br")
    r = b.post("/api/opportunities", json={"project_id": world["other"].id, "state": "SP", "name": "Teste",
                                           "tenant_id": world["a"].id})
    assert r.status_code == 422  # campo desconhecido é recusado
    r = b.post("/api/opportunities", json={"project_id": world["other"].id, "state": "SP", "name": "Teste"})
    assert r.status_code == 201 and r.json()["tenant_id"] == world["b"].id


def test_alerts_scoped(world, login, db):
    from app.worker import process_alerts
    a, opp, ms, ch = _setup_a(world, login)
    process_alerts(db)
    b = login("admin@outra.com.br")
    assert b.get("/api/alerts").json() == []
    alert_id = a.get("/api/alerts").json()[0]["id"]
    assert b.post(f"/api/alerts/{alert_id}/read").status_code == 404
    assert a.post(f"/api/alerts/{alert_id}/read").status_code == 200
