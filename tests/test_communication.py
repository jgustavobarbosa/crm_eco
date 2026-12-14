"""Biblioteca de respostas, comunicações por e-mail, cobrança de retorno e alertas por e-mail."""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import EmailSettings
from app.email import EmailChannel
from app.main import app
from app.models import Alert, Communication, MessageTemplate, Milestone, NotificationAttempt, Opportunity, User
from app.routers.communications import email_channel
from app.seed import DEFAULT_TEMPLATES, seed_templates
from app.worker import process_alerts, process_communications

SMTP = EmailSettings(host="smtp.exemplo.com.br", port=587, user="u", password="p",
                     sender="crm@ecoia.com.br", security="starttls", app_url="https://crm.exemplo.com.br")
NOW = datetime(2027, 5, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def outbox():
    sent = []
    channel = EmailChannel(SMTP, sender=lambda msg, s: sent.append(msg))
    app.dependency_overrides[email_channel] = lambda: channel
    yield sent
    app.dependency_overrides.pop(email_channel, None)


@pytest.fixture
def no_smtp():
    channel = EmailChannel(EmailSettings("", 587, "", "", "", "starttls", ""))
    app.dependency_overrides[email_channel] = lambda: channel
    yield
    app.dependency_overrides.pop(email_channel, None)


def _go(api):
    return next(o for o in api.get("/api/opportunities").json() if o["state"] == "GO")


def test_template_crud_and_render(world, login):
    e = login("editor@ecoia.com.br")
    r = e.post("/api/templates", json={
        "name": "Pedido", "audience": "colaborador", "subject": "{{estado}}: {{orgao}}",
        "body": "Olá {{responsavel}}, etapa {{etapa}}, data {{data_proxima_acao}}, {{desconhecido}}. {{remetente}}",
    })
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    opp = _go(e)
    out = e.get(f"/api/templates/{tid}/render?opportunity_id={opp['id']}").json()
    assert out["subject"] == f"GO: {opp['name']}"
    assert "etapa Descoberta" in out["body"] and "data a definir" in out["body"]
    assert "{{desconhecido}}" in out["body"] and out["body"].endswith("Editor A")
    assert e.patch(f"/api/templates/{tid}", json={"active": False}).json()["active"] is False
    assert e.patch(f"/api/templates/{tid}", json={"name": None}).status_code == 422
    v = login("viewer@ecoia.com.br")
    assert len(v.get("/api/templates").json()) == 1
    assert v.post("/api/templates", json={"name": "x x", "subject": "x x", "body": "x x"}).status_code == 403
    assert v.delete(f"/api/templates/{tid}").status_code == 403
    assert e.delete(f"/api/templates/{tid}").status_code == 200
    assert e.get("/api/templates").json() == []


def test_templates_isolated_between_tenants(world, login):
    a = login("admin@ecoia.com.br")
    tid = a.post("/api/templates", json={"name": "Só A", "subject": "x x", "body": "x x"}).json()["id"]
    b = login("admin@outra.com.br")
    assert b.get("/api/templates").json() == []
    assert b.get(f"/api/templates/{tid}/render").status_code == 404
    assert b.patch(f"/api/templates/{tid}", json={"name": "roubado"}).status_code == 404
    opp = _go(a)
    assert b.post("/api/communications", json={
        "opportunity_id": opp["id"], "extra_emails": ["x@ecoia.com.br"], "subject": "x x", "body": "x x",
    }).status_code == 404
    assert b.post("/api/followups", json={
        "assignee_id": world["users"]["editor"].id, "request": "x x", "due_at": NOW.isoformat(),
    }).status_code == 422


def test_send_communication_to_team_and_client(world, login, outbox, db):
    e = login("editor@ecoia.com.br")
    opp = _go(e)
    assert e.patch(f"/api/opportunities/{opp['id']}", json={
        "contact_name": "Fulana", "contact_email": "contato@cliente.gov.br",
    }).status_code == 200
    r = e.post("/api/communications", json={
        "opportunity_id": opp["id"], "audience": "cliente", "include_contact": True,
        "recipient_user_ids": [world["users"]["admin"].id],
        "subject": "{{projeto}}: retorno", "body": "Prezada {{contato}}, seguimos à disposição.",
    })
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["status"] == "enviado" and c["sent_at"]
    assert c["recipients"] == ["admin@ecoia.com.br", "contato@cliente.gov.br"]
    assert c["subject"] == "HemoDigital: retorno" and "Prezada Fulana" in c["body"]
    assert len(outbox) == 1
    msg = outbox[0]
    assert msg["To"] == "admin@ecoia.com.br, contato@cliente.gov.br"
    assert msg["Reply-To"] == "editor@ecoia.com.br"
    assert "crm.exemplo.com.br" in msg.get_content()
    hist = e.get(f"/api/communications?opportunity_id={opp['id']}").json()
    assert [h["id"] for h in hist] == [c["id"]]
    # usuário de outra empresa não pode ser destinatário
    assert e.post("/api/communications", json={
        "recipient_user_ids": [world["users"]["admin_b"].id], "subject": "x x", "body": "x x",
    }).status_code == 422


def test_client_contact_required_and_recipients_required(world, login, outbox):
    e = login("editor@ecoia.com.br")
    opp = _go(e)
    assert e.post("/api/communications", json={
        "opportunity_id": opp["id"], "include_contact": True, "subject": "x x", "body": "x x",
    }).status_code == 422
    assert e.post("/api/communications", json={"subject": "x x", "body": "x x"}).status_code == 422
    assert outbox == []


def test_without_smtp_send_now_is_refused_but_draft_and_schedule_work(world, login, no_smtp):
    e = login("editor@ecoia.com.br")
    base = {"extra_emails": ["pessoa@ecoia.com.br"], "subject": "x x", "body": "x x"}
    assert e.post("/api/communications", json=base).status_code == 409
    d = e.post("/api/communications", json=base | {"mode": "rascunho"}).json()
    assert d["status"] == "rascunho"
    assert e.post("/api/communications", json=base | {"mode": "agendar"}).status_code == 422
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    s = e.post("/api/communications", json=base | {"mode": "agendar", "send_at": future}).json()
    assert s["status"] == "agendado"
    assert e.post(f"/api/communications/{s['id']}/cancel").json()["status"] == "cancelado"
    assert e.post(f"/api/communications/{s['id']}/cancel").status_code == 409
    v = login("viewer@ecoia.com.br")
    assert v.post("/api/communications", json=base | {"mode": "rascunho"}).status_code == 403


def test_worker_sends_due_scheduled_communications(world, db):
    t = world["a"].id
    sent = []
    channel = EmailChannel(SMTP, sender=lambda msg, s: sent.append(msg))
    db.add_all([
        Communication(tenant_id=t, audience="colaborador", recipients=["a@ecoia.com.br"], subject="Agora",
                      body="b", status="agendado", send_at=NOW - timedelta(minutes=1)),
        Communication(tenant_id=t, audience="colaborador", recipients=["a@ecoia.com.br"], subject="Depois",
                      body="b", status="agendado", send_at=NOW + timedelta(days=1)),
        Communication(tenant_id=t, audience="colaborador", recipients=["a@ecoia.com.br"], subject="Cancelada",
                      body="b", status="cancelado", send_at=NOW - timedelta(days=1)),
    ])
    db.commit()
    assert process_communications(db, now=NOW, email=channel) == 1
    assert [m["Subject"] for m in sent] == ["Agora"]
    assert db.query(Communication).filter_by(subject="Agora").one().status == "enviado"
    assert process_communications(db, now=NOW, email=channel) == 0
    # sem SMTP o worker não mexe em nada
    off = EmailChannel(EmailSettings("", 587, "", "", "", "starttls", ""))
    assert process_communications(db, now=NOW + timedelta(days=2), email=off) == 0


def test_smtp_failure_marks_communication_failed(world, login):
    def boom(msg, s):
        raise OSError("conexão recusada")
    channel = EmailChannel(SMTP, sender=boom)
    app.dependency_overrides[email_channel] = lambda: channel
    try:
        e = login("editor@ecoia.com.br")
        c = e.post("/api/communications", json={"extra_emails": ["p@ecoia.com.br"], "subject": "x x", "body": "x x"}).json()
        assert c["status"] == "falhou" and "recusada" in c["error"]
    finally:
        app.dependency_overrides.pop(email_channel, None)


def test_followup_flow(world, login, outbox):
    e = login("editor@ecoia.com.br")
    opp = _go(e)
    viewer_id = world["users"]["viewer"].id
    due = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    r = e.post("/api/followups", json={
        "assignee_id": viewer_id, "opportunity_id": opp["id"], "request": "Enviar ata da reunião", "due_at": due,
    })
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert r.json()["email_sent"] is True
    assert outbox[0]["To"] == "viewer@ecoia.com.br" and "Enviar ata" in outbox[0].get_content()
    v = login("viewer@ecoia.com.br")
    mine = v.get("/api/followups?mine=true").json()
    assert [(f["id"], f["overdue"], f["assignee_name"]) for f in mine] == [(fid, True, "Viewer A")]
    assert mine[0]["opportunity_label"].startswith("GO / ")
    # lembrete manual
    assert e.post(f"/api/followups/{fid}/remind").json()["status"] == "enviado"
    assert "Lembrete" in outbox[1]["Subject"]
    # viewer não cria nem edita, mas responde o que é dele
    assert v.post("/api/followups", json={"assignee_id": viewer_id, "request": "x x", "due_at": due}).status_code == 403
    assert v.patch(f"/api/followups/{fid}", json={"status": "cancelado"}).status_code == 403
    r = v.post(f"/api/followups/{fid}/respond", json={"response": "Ata enviada por e-mail."})
    assert r.status_code == 200 and r.json()["status"] == "respondido"
    assert e.post(f"/api/followups/{fid}/remind").status_code == 409
    dash = e.get("/api/dashboard").json()
    assert dash["followups_by_assignee"]["Viewer A"] == {"pendente": 0, "atrasado": 0, "respondido": 1}


def test_only_assignee_or_editor_can_respond(world, login, db):
    a = login("admin@ecoia.com.br")
    fid = a.post("/api/followups", json={
        "assignee_id": world["users"]["editor"].id, "request": "Atualizar proposta",
        "due_at": NOW.isoformat(), "notify": False,
    }).json()["id"]
    # cria um segundo viewer que não é o cobrado
    from tests.conftest import make_user
    make_user(db, world["a"], "outro@ecoia.com.br", "viewer")
    db.commit()
    o = login("outro@ecoia.com.br")
    assert o.post(f"/api/followups/{fid}/respond", json={"response": "x"}).status_code == 403
    assert a.delete(f"/api/followups/{fid}").status_code == 200
    assert a.get("/api/followups").json() == []


def test_missing_deadline_alerts_weekly(world, db):
    t = world["a"].id
    opp = db.query(Opportunity).filter_by(tenant_id=t, state="GO").one()
    m = Milestone(tenant_id=t, opportunity_id=opp.id, title="Sem data")
    db.add(m)
    db.commit()
    created = [a for a in process_alerts(db, now=NOW) if a.severity == "sem_prazo"]
    kinds = sorted((a.kind, a.entity_id) for a in created)
    # 4 oportunidades do seed sem data da próxima ação + o marco sem data
    assert ("milestone", m.id) in kinds
    assert sum(1 for k, _ in kinds if k == "next_action") == 4
    assert all(a.tenant_id == t for a in created)
    # mesma semana: nada novo; semana seguinte: lembra de novo
    assert [a for a in process_alerts(db, now=NOW + timedelta(days=1)) if a.severity == "sem_prazo"] == []
    again = [a for a in process_alerts(db, now=NOW + timedelta(days=7)) if a.severity == "sem_prazo"]
    assert len(again) == len(created)
    # informou a data: para de lembrar
    m.due_at = NOW + timedelta(days=60)
    db.commit()
    later = process_alerts(db, now=NOW + timedelta(days=14))
    assert ("milestone", m.id) not in {(a.kind, a.entity_id) for a in later}


def test_alert_emails_are_one_digest_per_person_and_respect_opt_out(world, db):
    t = world["a"].id
    editor = db.get(User, world["users"]["editor"].id)
    viewer = db.get(User, world["users"]["viewer"].id)
    viewer.email_alerts = False
    opp = db.query(Opportunity).filter_by(tenant_id=t, state="GO").one()
    for o in db.query(Opportunity).filter_by(tenant_id=t):
        o.next_action_at = NOW + timedelta(days=90)  # só os marcos abaixo geram alerta
    db.add_all([
        Milestone(tenant_id=t, opportunity_id=opp.id, title="M1", due_at=NOW - timedelta(days=1), owner_id=editor.id),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="M2", due_at=NOW + timedelta(days=1), owner_id=editor.id),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="M3", due_at=NOW, owner_id=viewer.id),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Sem dono", due_at=NOW + timedelta(days=1)),
    ])
    db.commit()
    sent = []
    channel = EmailChannel(SMTP, sender=lambda msg, s: sent.append(msg))
    created = process_alerts(db, now=NOW, horizon_days=3, email=channel)
    assert len(created) == 4
    by_to = {m["To"]: m for m in sent}
    assert set(by_to) == {"editor@ecoia.com.br", "admin@ecoia.com.br"}  # viewer desligou; sem dono vai p/ admin
    body = by_to["editor@ecoia.com.br"].get_content()
    assert "ATRASADOS" in body and "PRÓXIMOS DO PRAZO" in body and "M1" in body and "M2" in body
    assert "2 alertas" in by_to["editor@ecoia.com.br"]["Subject"]
    attempts = db.query(NotificationAttempt).filter_by(channel="email").all()
    assert len(attempts) == 3 and {a.status for a in attempts} == {"enviado"}
    assert db.query(Alert).count() == 4


def test_profile_email_alerts_toggle_and_meta(world, login):
    v = login("viewer@ecoia.com.br")
    assert v.get("/api/auth/me").json()["email_alerts"] is True
    assert v.patch("/api/auth/me", json={"email_alerts": False}).json()["email_alerts"] is False
    meta = v.get("/api/meta").json()
    assert meta["email_configured"] is False and "orgao" in meta["placeholders"]


def test_dashboard_deadlines_and_charts(world, login):
    a = login("admin@ecoia.com.br")
    opp = _go(a)
    past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    a.post("/api/milestones", json={"opportunity_id": opp["id"], "title": "Atrasado", "due_at": past})
    a.post("/api/milestones", json={"opportunity_id": opp["id"], "title": "Sem data"})
    d = a.get("/api/dashboard").json()
    statuses = {(x["kind"], x["title"]): x["status"] for x in d["deadlines"]}
    assert statuses[("Marco", "Atrasado")] == "atrasado"
    assert statuses[("Marco", "Sem data")] == "sem prazo"
    assert d["deadlines"][0]["status"] == "atrasado"
    assert d["deadline_counts"]["sem prazo"] >= 5  # 4 oportunidades + 1 marco
    assert d["milestones_by_status"]["rascunho"] == 2
    assert d["value_by_project"] == {"HemoDigital": "136000000.00"}
    assert sum(d["by_owner"].values()) == 4


def test_seed_templates_idempotent(world, db):
    seed_templates(db, world["a"].id)
    seed_templates(db, world["a"].id)
    db.commit()
    names = [t.name for t in db.query(MessageTemplate).filter_by(tenant_id=world["a"].id)]
    assert sorted(names) == sorted(t["name"] for t in DEFAULT_TEMPLATES)
    for t in DEFAULT_TEMPLATES:
        assert t["audience"] in ("colaborador", "cliente")


def test_overdue_followup_reminds_daily_until_answered(world, db):
    from app.models import FollowUp
    t = world["a"].id
    editor = world["users"]["editor"]
    f = FollowUp(tenant_id=t, assignee_id=editor.id, request="Enviar ata", due_at=NOW - timedelta(days=1))
    db.add(f)
    db.commit()
    sent = []
    channel = EmailChannel(SMTP, sender=lambda msg, s: sent.append(msg))
    first = [a for a in process_alerts(db, now=NOW, email=channel) if a.kind == "followup"]
    assert [(a.severity, a.recipient_id) for a in first] == [("atrasado", editor.id)]
    assert any(m["To"] == "editor@ecoia.com.br" for m in sent)
    assert [a for a in process_alerts(db, now=NOW + timedelta(hours=2)) if a.kind == "followup"] == []
    assert len([a for a in process_alerts(db, now=NOW + timedelta(days=1)) if a.kind == "followup"]) == 1
    f.status = "respondido"
    db.commit()
    assert [a for a in process_alerts(db, now=NOW + timedelta(days=2)) if a.kind == "followup"] == []


def test_brazil_map_by_state_city_and_sla(world, login):
    a = login("admin@ecoia.com.br")
    go = _go(a)
    assert a.patch(f"/api/opportunities/{go['id']}", json={"city": "Goiânia"}).status_code == 200
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    a.post("/api/milestones", json={"opportunity_id": go["id"], "title": "Atrasado", "due_at": past})
    a.post("/api/opportunities", json={"project_id": world["hemo"].id, "state": "Goiás", "city": "Anápolis",
                                       "name": "Hospital X", "amount": "1000",
                                       "next_action_at": (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()})
    a.post("/api/opportunities", json={"project_id": world["hemo"].id, "state": "Atlantida", "name": "Sem UF"})
    m = a.get("/api/map").json()
    gost = m["states"]["GO"]
    assert gost["count"] == 2 and gost["sla"] == "atrasado"
    assert gost["cities"] == {"Goiânia": 1, "Anápolis": 1}
    assert gost["projects"]["HemoDigital"]["count"] == 2
    assert set(m["states"]) == {"GO", "DF", "AM", "PA"}
    assert [u["name"] for u in m["unmapped"]] == ["Sem UF"]
    assert m["summary"]["states"] == 4 and m["summary"]["cities"] == 2
    assert m["states"]["DF"]["sla"] == "sem prazo"
    # isolamento: outra empresa não vê nada
    b = login("admin@outra.com.br")
    assert b.get("/api/map").json()["states"] == {}
    # filtro por projeto
    assert a.get(f"/api/map?project_id={world['other'].id}").json()["states"] == {}
