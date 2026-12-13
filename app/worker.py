"""Worker de alertas internos.

Cria alertas para marcos, cobranças e próximas ações que vencem em até ALERT_HORIZON_DAYS
ou que já estão atrasados. Cada evento gera um único alerta (chave única), então rodar o
worker várias vezes não duplica nada. Envio por WhatsApp só acontece se configurado.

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
from app.models import Alert, Charge, Milestone, Opportunity, User
from app.notifications import WhatsAppChannel

log = logging.getLogger("crm.worker")


def _fmt(dt: datetime) -> str:
    return dt.strftime("%d/%m/%Y %H:%M UTC")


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


LABELS = {
    "milestone": ("Marco", "prazo"),
    "charge": ("Cobrança", "vencimento"),
    "next_action": ("Próxima ação", "data"),
}


def process_alerts(db: Session, now: datetime | None = None, horizon_days: int | None = None,
                   channel: WhatsAppChannel | None = None) -> list[Alert]:
    now = now or utcnow()
    horizon_days = get_alert_settings().horizon_days if horizon_days is None else horizon_days
    horizon = now + timedelta(days=horizon_days)
    channel = channel or WhatsAppChannel()
    created: list[Alert] = []

    for kind, row, opp, due_at, label, recipient_id in list(_candidates(db, now, horizon)):
        severity = "atrasado" if due_at < now else "proximo"
        key = f"{kind}:{row.id}:{severity}:{due_at.isoformat()}"
        if db.scalar(select(Alert.id).where(Alert.event_key == key)):
            continue
        noun, when = LABELS[kind]
        title = f"{noun} {'atrasado(a)' if severity == 'atrasado' else 'próximo(a)'}"
        alert = Alert(
            tenant_id=row.tenant_id, event_key=key, kind=kind, severity=severity,
            opportunity_id=opp.id, entity=kind, entity_id=row.id, recipient_id=recipient_id,
            title=title, body=f"{label} — {opp.state} / {opp.name}; {when}: {_fmt(due_at)}",
        )
        try:
            with db.begin_nested():
                db.add(alert)
                db.flush()
        except IntegrityError:
            # outro processo criou o mesmo alerta ao mesmo tempo
            continue
        created.append(alert)
        if recipient_id and channel.enabled:
            recipient = db.get(User, recipient_id)
            if recipient and recipient.tenant_id == alert.tenant_id:
                channel.send(db, alert, recipient)

    db.commit()
    return created


def run_once() -> int:
    with new_session() as db:
        created = process_alerts(db)
    if created:
        log.info("%d alerta(s) criados", len(created))
    return len(created)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="roda uma vez e sai")
    args = parser.parse_args()
    if not WhatsAppChannel().enabled:
        log.info("WhatsApp desligado (sem configuração). Apenas alertas internos serão criados.")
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
