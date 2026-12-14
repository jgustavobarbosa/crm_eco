"""Perfis: admin gerencia tudo; editor altera dados comerciais; viewer só lê."""
import pytest


@pytest.fixture
def opp(world, login):
    a = login("admin@ecoia.com.br")
    o = a.get("/api/opportunities").json()[0]
    ms = a.post("/api/milestones", json={"opportunity_id": o["id"], "title": "Marco"}).json()
    ch = a.post("/api/charges", json={"opportunity_id": o["id"], "description": "Cobrança"}).json()
    return {"opp": o, "ms": ms, "ch": ch}


def test_viewer_is_read_only(world, login, opp):
    v = login("viewer@ecoia.com.br")
    oid = opp["opp"]["id"]
    assert v.get("/api/opportunities").status_code == 200
    assert v.get("/api/milestones").status_code == 200
    assert v.get("/api/charges").status_code == 200
    assert v.post("/api/opportunities", json={"project_id": world["hemo"].id, "state": "GO", "name": "x x"}).status_code == 403
    assert v.patch(f"/api/opportunities/{oid}", json={"stage": "Proposta"}).status_code == 403
    assert v.delete(f"/api/opportunities/{oid}").status_code == 403
    assert v.post("/api/milestones", json={"opportunity_id": oid, "title": "x x"}).status_code == 403
    assert v.patch(f"/api/milestones/{opp['ms']['id']}", json={"status": "concluido"}).status_code == 403
    assert v.delete(f"/api/milestones/{opp['ms']['id']}").status_code == 403
    assert v.post("/api/charges", json={"opportunity_id": oid, "description": "x x"}).status_code == 403
    assert v.patch(f"/api/charges/{opp['ch']['id']}", json={"status": "pago"}).status_code == 403
    assert v.delete(f"/api/charges/{opp['ch']['id']}").status_code == 403
    assert v.get("/api/audit").status_code == 403
    assert v.post("/api/users", json={"email": "n@ecoia.com.br", "full_name": "Novo", "password": "x" * 12}).status_code == 403
    # registros continuam lá
    a = login("admin@ecoia.com.br")
    assert len(a.get(f"/api/milestones?opportunity_id={oid}").json()) == 1
    assert len(a.get(f"/api/charges?opportunity_id={oid}").json()) == 1


def test_editor_can_edit_commercial_data_but_not_admin_areas(world, login, opp):
    e = login("editor@ecoia.com.br")
    oid = opp["opp"]["id"]
    assert e.patch(f"/api/opportunities/{oid}", json={"stage": "Proposta"}).status_code == 200
    assert e.patch(f"/api/milestones/{opp['ms']['id']}", json={"status": "concluido"}).status_code == 200
    assert e.delete(f"/api/charges/{opp['ch']['id']}").status_code == 200
    assert e.delete(f"/api/milestones/{opp['ms']['id']}").status_code == 200
    assert e.get("/api/audit").status_code == 403
    assert e.post("/api/projects", json={"name": "Novo projeto"}).status_code == 403
    assert e.patch(f"/api/projects/{world['hemo'].id}", json={"name": "x x"}).status_code == 403
    assert e.post(f"/api/projects/{world['hemo'].id}/modules", json={"code": "M9", "name": "Nove"}).status_code == 403
    assert e.post("/api/users", json={"email": "n@ecoia.com.br", "full_name": "Novo", "password": "x" * 12}).status_code == 403
    assert e.patch(f"/api/users/{world['users']['viewer'].id}", json={"role": "admin"}).status_code == 403


def test_admin_manages_team(world, login, anon):
    a = login("admin@ecoia.com.br")
    r = a.post("/api/users", json={"email": "Nova@Ecoia.com.br", "full_name": "Nova Pessoa", "password": "SenhaInicial123", "role": "viewer"})
    assert r.status_code == 201 and r.json()["email"] == "nova@ecoia.com.br"
    assert a.post("/api/users", json={"email": "nova@ecoia.com.br", "full_name": "Dup", "password": "SenhaInicial123"}).status_code == 409
    assert a.post("/api/users", json={"email": "x@ecoia.com.br", "full_name": "X", "password": "SenhaInicial123", "role": "dono"}).status_code == 422
    uid = r.json()["id"]
    assert a.patch(f"/api/users/{uid}", json={"role": "editor"}).json()["role"] == "editor"
    assert a.patch(f"/api/users/{uid}", json={"email": "trocar@x.com"}).status_code == 422
    assert a.patch(f"/api/users/{uid}", json={"active": False}).status_code == 200
    assert anon.post("/api/auth/login", json={"email": "nova@ecoia.com.br", "password": "SenhaInicial123"}).status_code == 401


def test_last_admin_cannot_be_demoted(world, login):
    a = login("admin@ecoia.com.br")
    me = world["users"]["admin"].id
    assert a.patch(f"/api/users/{me}", json={"role": "editor"}).status_code == 422
    assert a.patch(f"/api/users/{me}", json={"active": False}).status_code == 422


def test_admin_manages_projects_and_catalog(world, login):
    a = login("admin@ecoia.com.br")
    r = a.post("/api/projects", json={"name": "Outro produto ECOIA", "description": "Teste"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert a.post("/api/projects", json={"name": "Outro produto ECOIA"}).status_code == 409
    assert a.post(f"/api/projects/{pid}/modules", json={"code": "P1", "name": "Primeiro"}).status_code == 201
    assert a.post(f"/api/projects/{pid}/modules", json={"code": "P1", "name": "Dup"}).status_code == 409
    codes = [m["code"] for m in a.get(f"/api/projects/{pid}/modules").json()]
    assert codes == ["P1"]
    hemo_codes = [m["code"] for m in a.get(f"/api/projects/{world['hemo'].id}/modules").json()]
    assert hemo_codes == [f"M{i}" for i in range(1, 9)]
    # projeto com oportunidades não pode ser excluído
    assert a.delete(f"/api/projects/{world['hemo'].id}").status_code == 409
    assert a.delete(f"/api/projects/{pid}").status_code == 200
