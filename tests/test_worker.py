from datetime import datetime, timedelta, timezone

import httpx

from app.config import WhatsAppSettings
from app.models import Alert, Charge, Milestone, NotificationAttempt, Opportunity, User
from app.notifications import WhatsAppChannel
from app.worker import process_alerts

NOW = datetime(2027, 5, 10, 12, 0, tzinfo=timezone.utc)


def dated(alerts):
    """Ignora os alertas de "sem prazo" (testados à parte)."""
    return [a for a in alerts if a.severity != "sem_prazo"]


def _opp(db, world):
    return db.query(Opportunity).filter_by(tenant_id=world["a"].id, state="GO").one()


def test_creates_upcoming_and_overdue_alerts_once(world, db):
    opp = _opp(db, world)
    t = world["a"].id
    db.add_all([
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Atrasado", due_at=NOW - timedelta(days=1)),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Próximo", due_at=NOW + timedelta(days=2)),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Longe", due_at=NOW + timedelta(days=30)),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Feito", due_at=NOW - timedelta(days=1), status="concluido"),
        Charge(tenant_id=t, opportunity_id=opp.id, description="Ativação", due_at=NOW + timedelta(hours=5)),
        Charge(tenant_id=t, opportunity_id=opp.id, description="Paga", due_at=NOW, status="pago"),
    ])
    opp.next_action_at = NOW + timedelta(days=1)
    db.commit()

    created = dated(process_alerts(db, now=NOW, horizon_days=3))
    got = sorted((a.kind, a.severity) for a in created)
    assert got == [("charge", "proximo"), ("milestone", "atrasado"), ("milestone", "proximo"), ("next_action", "proximo")]
    assert all(a.tenant_id == t for a in created)
    # idempotente
    assert process_alerts(db, now=NOW, horizon_days=3) == []
    # o próximo vira atrasado depois do prazo: novo alerta
    later = process_alerts(db, now=NOW + timedelta(days=3), horizon_days=3)
    assert ("milestone", "atrasado") in {(a.kind, a.severity) for a in later}


def test_naive_datetimes_do_not_break(world, db):
    """Corrige o bug original: due_at sem fuso (SQLite) não pode quebrar a comparação."""
    opp = _opp(db, world)
    db.add(Milestone(tenant_id=world["a"].id, opportunity_id=opp.id, title="Sem fuso",
                     due_at=datetime(2027, 5, 9, 12, 0)))
    db.commit()
    created = dated(process_alerts(db, now=NOW, horizon_days=3))
    assert [a.severity for a in created] == ["atrasado"]


def test_deleted_items_ignored(world, db):
    opp = _opp(db, world)
    db.add(Milestone(tenant_id=world["a"].id, opportunity_id=opp.id, title="Apagado",
                     due_at=NOW, deleted_at=NOW))
    db.commit()
    assert dated(process_alerts(db, now=NOW, horizon_days=3)) == []


def test_whatsapp_disabled_by_default_sends_nothing(world, db):
    opp = _opp(db, world)
    editor = db.get(User, world["users"]["editor"].id)
    editor.whatsapp_phone, editor.whatsapp_opt_in_at = "+55 62 99999-0000", NOW
    db.add(Milestone(tenant_id=world["a"].id, opportunity_id=opp.id, title="M", due_at=NOW, owner_id=editor.id))
    db.commit()
    channel = WhatsAppChannel()
    assert channel.enabled is False
    process_alerts(db, now=NOW, horizon_days=3, channel=channel)
    assert db.query(NotificationAttempt).count() == 0


def _channel(calls, status=200):
    def handler(request: httpx.Request):
        calls.append(request)
        if status >= 400:
            return httpx.Response(status, json={"error": {"message": "falhou"}})
        return httpx.Response(200, json={"messages": [{"id": "wamid.TESTE"}]})
    settings = WhatsAppSettings(enabled=True, token="tkn", phone_number_id="123", template_name="alerta_crm",
                                template_language="pt_BR", api_version="v21.0")
    return WhatsAppChannel(settings, httpx.Client(transport=httpx.MockTransport(handler)))


def test_whatsapp_only_to_opted_in_owner(world, db):
    opp = _opp(db, world)
    t = world["a"].id
    editor = db.get(User, world["users"]["editor"].id)
    viewer = db.get(User, world["users"]["viewer"].id)
    editor.whatsapp_phone, editor.whatsapp_opt_in_at = "+55 (62) 99999-0000", NOW
    viewer.whatsapp_phone = "+55 62 98888-0000"  # sem consentimento
    db.add_all([
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Com opt-in", due_at=NOW, owner_id=editor.id),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Sem opt-in", due_at=NOW, owner_id=viewer.id),
        Milestone(tenant_id=t, opportunity_id=opp.id, title="Sem dono", due_at=NOW),
    ])
    db.commit()
    calls = []
    process_alerts(db, now=NOW, horizon_days=3, channel=_channel(calls))
    assert len(calls) == 1
    assert calls[0].url.path == "/v21.0/123/messages"
    assert calls[0].headers["authorization"] == "Bearer tkn"
    import json
    body = json.loads(calls[0].content)
    assert body["to"] == "5562999990000" and body["template"]["name"] == "alerta_crm"
    attempts = db.query(NotificationAttempt).all()
    assert [(a.status, a.provider_message_id, a.user_id) for a in attempts] == [("enviado", "wamid.TESTE", editor.id)]


def test_whatsapp_failure_is_recorded(world, db):
    opp = _opp(db, world)
    editor = db.get(User, world["users"]["editor"].id)
    editor.whatsapp_phone, editor.whatsapp_opt_in_at = "+5562999990000", NOW
    db.add(Milestone(tenant_id=world["a"].id, opportunity_id=opp.id, title="M", due_at=NOW, owner_id=editor.id))
    db.commit()
    calls = []
    created = process_alerts(db, now=NOW, horizon_days=3, channel=_channel(calls, status=401))
    assert len(dated(created)) == 1  # alerta interno criado mesmo com falha externa
    a = db.query(NotificationAttempt).one()
    assert a.status == "falhou" and "falhou" in a.error
    assert db.query(Alert).filter(Alert.severity != "sem_prazo").count() == 1


def test_alerts_can_run_inside_web_process(monkeypatch):
    """RUN_ALERTS_IN_WEB=true (opção econômica sem worker separado) dispara o processamento."""
    import threading

    from fastapi.testclient import TestClient

    import app.worker as worker
    from app import config
    from app.main import app

    called = threading.Event()
    monkeypatch.setattr(worker, "run_once", lambda: called.set() or 0)
    monkeypatch.setenv("RUN_ALERTS_IN_WEB", "true")
    config.get_settings.cache_clear()
    try:
        with TestClient(app):
            assert called.wait(5)
    finally:
        config.get_settings.cache_clear()
