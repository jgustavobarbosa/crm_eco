"""Ficha da oportunidade, links do Drive, prestação de contas e execução."""
from datetime import datetime, timezone

DRIVE = "https://drive.google.com/drive/folders/abc123"


def _go(api):
    return next(o for o in api.get("/api/opportunities").json() if o["state"] == "GO")


def test_sheet_fields_and_drive_links(world, login):
    e = login("editor@ecoia.com.br")
    go = _go(e)
    r = e.patch(f"/api/opportunities/{go['id']}", json={
        "description": "Implantação dos módulos M1 e M3.", "prospecting": "Contato em evento; a validar.",
        "drive_url": DRIVE, "progress": 10,
    })
    assert r.status_code == 200, r.text
    assert e.patch(f"/api/opportunities/{go['id']}", json={"drive_url": "javascript:alert(1)"}).status_code == 422
    assert e.patch(f"/api/opportunities/{go['id']}", json={"drive_url": "http://inseguro.com"}).status_code == 422
    assert e.patch(f"/api/opportunities/{go['id']}", json={"progress": 101}).status_code == 422
    d = e.post("/api/documents", json={"opportunity_id": go["id"], "title": "Proposta v1", "url": DRIVE + "/p", "category": "proposta"})
    assert d.status_code == 201, d.text
    a = login("admin@ecoia.com.br")
    assert a.patch(f"/api/projects/{world['hemo'].id}", json={"drive_url": DRIVE}).status_code == 200
    pd = e.post("/api/documents", json={"project_id": world["hemo"].id, "title": "Apresentação", "url": DRIVE + "/a"})
    assert pd.status_code == 201
    assert e.post("/api/documents", json={"title": "Solto", "url": DRIVE}).status_code == 422
    sheet = e.get(f"/api/opportunities/{go['id']}/sheet").json()
    o = sheet["opportunity"]
    assert o["description"].startswith("Implantação") and o["prospecting"].startswith("Contato")
    assert o["project_drive_url"] == DRIVE and o["project_name"] == "HemoDigital"
    assert {(x["title"], x["scope"]) for x in sheet["documents"]} == {("Proposta v1", "oportunidade"), ("Apresentação", "projeto")}
    v = login("viewer@ecoia.com.br")
    assert v.post("/api/documents", json={"opportunity_id": go["id"], "title": "x x", "url": DRIVE}).status_code == 403
    assert v.delete(f"/api/documents/{d.json()['id']}").status_code == 403
    assert e.delete(f"/api/documents/{d.json()['id']}").status_code == 200
    assert len(e.get(f"/api/opportunities/{go['id']}/sheet").json()["documents"]) == 1


def test_sheet_and_documents_are_tenant_isolated(world, login):
    a = login("admin@ecoia.com.br")
    go = _go(a)
    doc = a.post("/api/documents", json={"opportunity_id": go["id"], "title": "Contrato", "url": DRIVE}).json()
    acc = a.post("/api/accounts", json={"opportunity_id": go["id"], "description": "Viagem", "amount": "100",
                                        "entry_date": datetime.now(timezone.utc).isoformat()}).json()
    b = login("admin@outra.com.br")
    assert b.get(f"/api/opportunities/{go['id']}/sheet").status_code == 404
    assert b.get("/api/documents").json() == []
    assert b.delete(f"/api/documents/{doc['id']}").status_code == 404
    assert b.get("/api/accounts").json()["entries"] == []
    assert b.patch(f"/api/accounts/{acc['id']}", json={"status": "aprovado"}).status_code == 404
    assert b.post("/api/accounts", json={"opportunity_id": go["id"], "description": "x x", "amount": "1",
                                         "entry_date": datetime.now(timezone.utc).isoformat()}).status_code == 404
    assert b.post("/api/documents", json={"project_id": world["hemo"].id, "title": "x x", "url": DRIVE}).status_code == 404


def test_accounts_totals_and_execution_overview(world, login):
    e = login("editor@ecoia.com.br")
    go = _go(e)
    now = datetime.now(timezone.utc).isoformat()
    assert e.get("/api/execution").json() == []
    e.patch(f"/api/opportunities/{go['id']}", json={"stage": "Contratada", "progress": 40})
    e.post("/api/milestones", json={"opportunity_id": go["id"], "title": "Entrega 1", "status": "concluido"})
    e.post("/api/milestones", json={"opportunity_id": go["id"], "title": "Entrega 2", "due_at": "2030-01-01T00:00:00Z"})
    base = {"opportunity_id": go["id"], "entry_date": now}
    assert e.post("/api/accounts", json=base | {"description": "Parcela 1", "amount": "1000", "kind": "receita", "status": "aprovado"}).status_code == 201
    r = e.post("/api/accounts", json=base | {"description": "Viagem", "amount": "250.50", "document_url": DRIVE + "/nf"})
    assert r.status_code == 201
    g = e.post("/api/accounts", json=base | {"description": "Item glosado", "amount": "50"}).json()
    assert e.patch(f"/api/accounts/{g['id']}", json={"status": "glosado"}).json()["status"] == "glosado"
    assert e.post("/api/accounts", json=base | {"description": "Negativo", "amount": "-1"}).status_code == 422
    assert e.post("/api/accounts", json=base | {"description": "Link ruim", "amount": "1", "document_url": "ftp://x"}).status_code == 422
    totals = e.get(f"/api/accounts?opportunity_id={go['id']}").json()["totals"]
    assert totals == {"despesas": "250.50", "receitas": "1000.00", "saldo": "749.50", "glosado": "50.00", "pendentes_aprovacao": 1}
    ex = e.get("/api/execution").json()
    assert len(ex) == 1
    item = ex[0]
    assert (item["milestones_done"], item["milestones_total"], item["progress"]) == (1, 2, 40)
    assert item["next_delivery"]["title"] == "Entrega 2" and item["next_delivery"]["late"] is False
    sheet = e.get(f"/api/opportunities/{go['id']}/sheet").json()
    assert sheet["execution"]["milestone_progress"] == 50
    v = login("viewer@ecoia.com.br")
    assert v.post("/api/accounts", json=base | {"description": "x x", "amount": "1"}).status_code == 403
    assert v.get("/api/execution").status_code == 200


def test_map_tooltip_data(world, login):
    a = login("admin@ecoia.com.br")
    go = _go(a)
    a.patch(f"/api/opportunities/{go['id']}", json={"description": "Resumo do trabalho"})
    st = a.get("/api/map").json()["states"]["GO"]
    assert st["stages"] == {"Descoberta": 1}
    assert st["opportunities"][0]["summary"] == "Resumo do trabalho"
