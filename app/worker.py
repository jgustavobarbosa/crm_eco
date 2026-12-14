"""Worker de alertas internos.

Cria alertas para marcos, cobranças, próximas ações e cobranças de retorno que vencem em até
ALERT_HORIZON_DAYS ou que já estão atrasados, e alertas "sem prazo" (repetidos uma vez por
semana) quando falta a data. Cada evento gera um único alerta (chave única), então rodar o
worker várias vezes não duplica nada. Também envia as comunicações agendadas.
E-mail e WhatsApp só são usados se configurados.

Uso: python -m app.worker          (loop contínuo)
     python -m app.worker --once   (uma passada, útil para Cron Job)
"""
import argparse
import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_alert_settings
from app.db import session as new_session
from app.db import utcnow
from app.communication import deliver, fmt_date
from app.email import EmailChannel
from app.models import Alert, Charge, Communication, FollowUp, Milestone, Opportunity, User
from app.notifications import WhatsAppChannel

log = logging.getLogger("crm.worker")


def _fmt(dt: datetime) -> str:
    return f"{fmt_date(dt)} (Brasília)"

DONE_MILESTONE = ("concluido", "cancelado")
CLOSED_CHARGE = ("pago", "cancelado")
CLOSED_STAGES = ("Contratada", "Perdida")


def _candidates(db: Session, now: datetime, horizon: datetime):
    """Gera (kind, row, opportunity, due_at, title, body, recipient_id)."""
    q = (
        select(Milestone, Opportunity)
        .join(Opportunity, Opportunity.id == Milestone.opportunity_id)
        .where(
            Milestone.deleted_at.is_(None), Opportunity.deleted_at.is_(None),
            Milestone.status.notin_(["concluido", "cancelado"]),
            Milestone.due_at.is_not(None), Milestone.due_at <= horizon,
        )
    )
    for m, opp in db.execute(q):
        yield ("milestone", m, opp, m.due_at, m.title, m.owner_id or opp.owner_id)

    q = (
        select(Charge, Opportunity)
        .join(Opportunity, Opportunity.id == Charge.opportunity_id)
        .where(
            Charge.deleted_at.is_(None), Opportunity.deleted_at.is_(None),
            Charge.status.notin_(["pago", "cancelado"]),
            Charge.due_at.is_not(None), Charge.due_at <= horizon,
        )
    )
    for c, opp in db.execute(q):
        yield ("charge", c, opp, c.due_at, c.description, opp.owner_id)

    q = select(Opportunity).where(
        Opportunity.deleted_at.is_(None),
        Opportunity.stage.notin_(["Contratada", "Perdida"]),
        Opportunity.next_action_at.is_not(None), Opportunity.next_action_at <= horizon,
    )
    for opp in db.scalars(q):
        yield ("next_action", opp, opp, opp.next_action_at, opp.next_action or "Próxima ação", opp.owner_id)

    q = (
        select(FollowUp, Opportunity)
        .outerjoin(Opportunity, Opportunity.id == FollowUp.opportunity_id)
        .where(
            FollowUp.deleted_at.is_(None), FollowUp.status == "pendente",
            FollowUp.due_at.is_not(None), FollowUp.due_at <= horizon,
        )
    )
    for f, opp in db.execute(q):
        yield ("followup", f, opp, f.due_at, f.request[:120], f.assignee_id)


def _missing(db: Session):
    """Itens em aberto sem data: (kind, row, opportunity, label, recipient_id)."""
    q = (
        select(Milestone, Opportunity)
        .join(Opportunity, Opportunity.id == Milestone.opportunity_id)
        .where(
            Milestone.deleted_at.is_(None), Opportunity.deleted_at.is_(None),
            Milestone.status.notin_(DONE_MILESTONE), Milestone.due_at.is_(None),
            Opportunity.stage.notin_(CLOSED_STAGES),
        )
    )
    for m, opp in db.execute(q):
        yield ("milestone", m, opp, m.title, m.owner_id or opp.owner_id)
    q = (
        select(Charge, Opportunity)
        .join(Opportunity, Opportunity.id == Charge.opportunity_id)
        .where(
            Charge.deleted_at.is_(None), Opportunity.deleted_at.is_(None),
            Charge.status.notin_(CLOSED_CHARGE), Charge.due_at.is_(None),
        )
    )
    for c, opp in db.execute(q):
        yield ("charge", c, opp, c.description, opp.owner_id)
    q = select(Opportunity).where(
        Opportunity.deleted_at.is_(None), Opportunity.stage.notin_(CLOSED_STAGES),
        Opportunity.next_action_at.is_(None),
    )
    for opp in db.scalars(q):
        yield ("next_action", opp, opp, opp.next_action or "Próxima ação não definida", opp.owner_id)


LABELS = {
    "milestone": ("Marco", "prazo"),
    "charge": ("Cobrança", "vencimento"),
    "next_action": ("Próxima ação", "data"),
    "followup": ("Retorno", "prazo"),
}
MISSING_TITLES = {
    "milestone": "Marco sem prazo definido",
    "charge": "Cobrança sem vencimento definido",
    "next_action": "Oportunidade sem data da próxima ação",
}


def _insert(db: Session, alert: Alert) -> bool:
    try:
        with db.begin_nested():
            db.add(alert)
            db.flush()
    except IntegrityError:
        # outro processo criou o mesmo alerta ao mesmo tempo
        return False
    return True


def _recipients(db: Session, alert: Alert) -> list[User]:
    if alert.recipient_id:
        r = db.get(User, alert.recipient_id)
        if r and r.tenant_id == alert.tenant_id and r.active:
            return [r]
    # sem responsável: avisa os administradores
    return list(db.scalars(select(User).where(
        User.tenant_id == alert.tenant_id, User.role == "admin", User.active.is_(True),
    )))


def _notify(db: Session, alerts: list[Alert], whatsapp: WhatsAppChannel, email: EmailChannel) -> None:
    """Um e-mail por pessoa com todos os alertas novos (resumo), e WhatsApp por alerta."""
    per_user: dict[int, tuple[User, list[Alert]]] = {}
    for alert in alerts:
        for r in _recipients(db, alert):
            per_user.setdefault(r.id, (r, []))[1].append(alert)
            if whatsapp.enabled:
                whatsapp.send(db, alert, r)
    if email.enabled:
        for user, items in per_user.values():
            email.send_digest(db, user, items)


def process_alerts(db: Session, now: datetime | None = None, horizon_days: int | None = None,
                   channel: WhatsAppChannel | None = None, email: EmailChannel | None = None) -> list[Alert]:
    now = now or utcnow()
    horizon_days = get_alert_settings().horizon_days if horizon_days is None else horizon_days
    horizon = now + timedelta(days=horizon_days)
    channel = channel or WhatsAppChannel()
    email = email or EmailChannel()
    created: list[Alert] = []

    for kind, row, opp, due_at, label, recipient_id in list(_candidates(db, now, horizon)):
        severity = "atrasado" if due_at < now else "proximo"
        key = f"{kind}:{row.id}:{severity}:{due_at.isoformat()}"
        if kind == "followup" and severity == "atrasado":
            # retorno atrasado: cobra de novo uma vez por dia até ser respondido
            key += f":{now.date().isoformat()}"
        if db.scalar(select(Alert.id).where(Alert.event_key == key)):
            continue
        noun, when = LABELS[kind]
        title = f"{noun} {'atrasado(a)' if severity == 'atrasado' else 'próximo(a)'}"
        where = f"{opp.state} / {opp.name}" if opp else "sem oportunidade"
        alert = Alert(
            tenant_id=row.tenant_id, event_key=key, kind=kind, severity=severity,
            opportunity_id=opp.id if opp else None, entity=kind, entity_id=row.id,
            recipient_id=recipient_id, title=title,
            body=f"{label} — {where}; {when}: {_fmt(due_at)}",
        )
        if _insert(db, alert):
            created.append(alert)

    # Prazos não informados: um lembrete por semana enquanto a data continuar vazia.
    year, week, _ = now.isocalendar()
    for kind, row, opp, label, recipient_id in list(_missing(db)):
        key = f"{kind}:{row.id}:sem_prazo:{year}-W{week:02d}"
        if db.scalar(select(Alert.id).where(Alert.event_key == key)):
            continue
        alert = Alert(
            tenant_id=row.tenant_id, event_key=key, kind=kind, severity="sem_prazo",
            opportunity_id=opp.id, entity=kind, entity_id=row.id, recipient_id=recipient_id,
            title=MISSING_TITLES[kind],
            body=f"{label} — {opp.state} / {opp.name}. Informe a data no CRM (ou registre \"a validar\").",
        )
        if _insert(db, alert):
            created.append(alert)

    _notify(db, created, channel, email)
    db.commit()
    return created


def process_communications(db: Session, now: datetime | None = None, email: EmailChannel | None = None) -> int:
    """Envia as comunicações agendadas cujo horário chegou."""
    now = now or utcnow()
    email = email or EmailChannel()
    if not email.enabled:
        return 0
    due = db.scalars(select(Communication).where(
        Communication.status == "agendado", Communication.send_at.is_not(None),
        Communication.send_at <= now,
    ).limit(100)).all()
    for comm in due:
        deliver(db, comm, email)
    db.commit()
    return len(due)


def run_once() -> int:
    with new_session() as db:
        created = process_alerts(db)
        sent = process_communications(db)
    if created:
        log.info("%d alerta(s) criados", len(created))
    if sent:
        log.info("%d comunicação(ões) agendada(s) processada(s)", sent)
    return len(created)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="roda uma vez e sai")
    args = parser.parse_args()
    if not EmailChannel().enabled:
        log.info("E-mail desligado (SMTP não configurado). Alertas ficam só no sistema.")
    if not WhatsAppChannel().enabled:
        log.info("WhatsApp desligado (sem configuração).")
    if args.once:
        run_once()
        return
    interval = get_alert_settings().interval_seconds
    log.info("Worker de alertas iniciado; intervalo de %ss", interval)
    while True:
        try:
            run_once()
        except Exception:  # noqa: BLE001
            log.exception("Falha ao processar alertas; nova tentativa no próximo ciclo")
        time.sleep(interval)


if __name__ == "__main__":
    main()
