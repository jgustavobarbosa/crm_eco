"""Validação de entrada, catálogo por projeto, filtros, auditoria e CSV."""


def test_create_with_project_modules(world, login):
    e = login("editor@ecoia.com.br")
    hemo = world["hemo"].id
    r = e.post("/api/opportunities", json={
        "project_id": hemo, "state": "TO", "name": "Hemocentro teste", "amount": "1000000.50",
        "duration_months": 24, "modules": ["M1", "M3", "M1"], "contract_paths": ["a validar"],
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["modules"] == ["M1", "M3"]
    assert body["amount"] == "1000000.50"
    assert body["validation_status"] == "a validar"
    # módulo de outro projeto é recusado
    r = e.post("/api/opportunities", json={"project_id": hemo, "state": "TO", "name": "x x", "modules": ["X1"]})
    assert r.status_code == 422 and "X1" in r.json()["detail"]
    r = e.post("/api/opportunities", json={"project_id": hemo, "state": "TO", "name": "x x", "modules": ["M9"]})
    assert r.status_code == 422


def test_patch_rejects_wrong_types(world, login):
    e = login("editor@ecoia.com.br")
    oid = e.get("/api/opportunities").json()[0]["id"]
    bad = [
        {"amount": "abc"}, {"amount": -5}, {"duration_months": "muito"}, {"duration_months": 0},
        {"next_action_at": "amanhã"}, {"stage": "Inventada"}, {"validation_status": "ok"},
        {"modules": "M1"}, {"contact_email": "nao-e-email"}, {"probability": 150},
        {"campo_inexistente": 1}, {"tenant_id": 999}, {"name": None}, {"stage": None},
    ]
    for payload in bad:
        r = e.patch(f"/api/opportunities/{oid}", json=payload)
        assert r.status_code == 422, (payload, r.status_code, r.text)
    r = e.patch(f"/api/opportunities/{oid}", json={
        "amount": 123.45, "next_action_at": "2027-01-10T10:00:00-03:00", "stage": "Negociação",
        "contact_email": "", "probability": None,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["amount"] == "123.45"
    assert body["next_action_at"].startswith("2027-01-10T13:00:00")
    assert body["contact_email"] is None


def test_milestone_and_charge_validation(world, login):
    e = login("editor@ecoia.com.br")
    opps = e.get("/api/opportunities").json()
    oid, other = opps[0]["id"], opps[1]["id"]
    assert e.post("/api/milestones", json={"opportunity_id": oid, "title": "x x", "due_at": "ontem"}).status_code == 422
    assert e.post("/api/milestones", json={"opportunity_id": oid, "title": "x x", "status": "feito"}).status_code == 422
    ms = e.post("/api/milestones", json={"opportunity_id": oid, "title": "Aceite", "due_at": "2027-03-01"}).json()
    assert ms["due_at"].startswith("2027-03-01")
    assert e.patch(f"/api/milestones/{ms['id']}", json={"due_at": "não"}).status_code == 422
    assert e.patch(f"/api/milestones/{ms['id']}", json={"opportunity_id": other}).status_code == 422
    assert e.post("/api/charges", json={"opportunity_id": oid, "description": "Ativação", "amount": "dez"}).status_code == 422
    # marco de aceite precisa ser da mesma oportunidade
    ms_other = e.post("/api/milestones", json={"opportunity_id": other, "title": "Outro"}).json()
    assert e.post("/api/charges", json={"opportunity_id": oid, "description": "Ativação", "milestone_id": ms_other["id"]}).status_code == 422
    ch = e.post("/api/charges", json={"opportunity_id": oid, "description": "Ativação", "kind": "implantação/ativação",
                                      "amount": "5000", "milestone_id": ms["id"]})
    assert ch.status_code == 201, ch.text
    cid = ch.json()["id"]
    assert e.patch(f"/api/charges/{cid}", json={"milestone_id": ms_other["id"]}).status_code == 422
    assert e.patch(f"/api/charges/{cid}", json={"status": "pago", "amount": "5500.00"}).json()["amount"] == "5500.00"
    # excluídos somem da lista
    assert e.delete(f"/api/milestones/{ms_other['id']}").status_code == 200
    assert e.patch(f"/api/milestones/{ms_other['id']}", json={"title": "volta"}).status_code == 404
    assert [m["id"] for m in e.get(f"/api/milestones?opportunity_id={other}").json()] == []


def test_filters(world, login):
    v = login("viewer@ecoia.com.br")
    assert {o["state"] for o in v.get("/api/opportunities?state=GO").json()} == {"GO"}
    assert [o["state"] for o in v.get("/api/opportunities?stage=Proposta").json()] == ["PA"]
    assert len(v.get("/api/opportunities?q=prodepa").json()) == 1
    assert len(v.get(f"/api/opportunities?project_id={world['hemo'].id}").json()) == 4
    assert len(v.get("/api/opportunities?validation_status=validado").json()) == 0


def test_project_change_revalidates_modules(world, login):
    a = login("admin@ecoia.com.br")
    oid = a.get("/api/opportunities?state=GO").json()[0]["id"]
    assert a.patch(f"/api/opportunities/{oid}", json={"modules": ["M1"]}).status_code == 200
    pid = a.post("/api/projects", json={"name": "Projeto sem M1"}).json()["id"]
    assert a.patch(f"/api/opportunities/{oid}", json={"project_id": pid}).status_code == 422
    assert a.patch(f"/api/opportunities/{oid}", json={"project_id": pid, "modules": []}).status_code == 200


def test_audit_trail_records_before_after(world, login):
    a = login("admin@ecoia.com.br")
    oid = a.get("/api/opportunities?state=DF").json()[0]["id"]
    a.patch(f"/api/opportunities/{oid}", json={"amount": "21000000", "next_action_at": "2027-02-01T00:00:00Z"})
    a.delete(f"/api/opportunities/{oid}")
    logs = a.get(f"/api/audit?entity=opportunity&entity_id={oid}").json()
    actions = [l["action"] for l in logs]
    assert actions == ["soft_delete", "update"]
    upd = logs[1]["details"]
    assert upd["before"]["amount"] == "22000000.00"
    assert upd["after"]["amount"] == "21000000"
    assert logs[1]["user_name"] == "Admin A"
    assert a.get(f"/api/opportunities/{oid}").status_code == 404


def test_csv_export(world, login):
    v = login("viewer@ecoia.com.br")
    r = v.get("/api/opportunities/export.csv?state=PA")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    text = r.text.lstrip("﻿")
    lines = text.strip().splitlines()
    assert lines[0].startswith("ID;Projeto;UF/Estado")
    assert len(lines) == 2 and "Prodepa" in lines[1] and "HemoDigital" in lines[1]


def test_csv_formula_injection_neutralized(world, login):
    e = login("editor@ecoia.com.br")
    e.post("/api/opportunities", json={"project_id": world["hemo"].id, "state": "RJ", "name": "=HYPERLINK(1)"})
    text = e.get("/api/opportunities/export.csv?state=RJ").text
    assert ";'=HYPERLINK(1);" in text


def test_dashboard(world, login):
    v = login("viewer@ecoia.com.br")
    d = v.get("/api/dashboard").json()
    assert d["opportunities"] == 4
    assert d["pipeline_value_informed"] == "136000000.00"
    assert d["value_by_state"] == {"AM": "38000000.00", "DF": "22000000.00", "GO": "38000000.00", "PA": "38000000.00"}
    assert d["by_stage"]["Proposta"] == 1
    assert d["by_validation"] == {"a validar": 4}
