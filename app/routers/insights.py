"""Painel, alertas, auditoria e metadados para a interface."""
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_whatsapp_settings
from app.db import get_db, utcnow
from app.models import (
    CHARGE_KINDS, CHARGE_STATUSES, MILESTONE_STATUSES, ROLES, STAGES, VALIDATION_STATUSES,
    Alert, AuditLog, Charge, Milestone, Opportunity, User,
)
from app.security import csrf_check, current_user, require_admin
from app.services import get_owned, row_dict

router = APIRouter(prefix="/api", tags=["painel"])


@router.get("/meta")
def meta(user: User = Depends(current_user)):
    return {
        "stages": STAGES,
        "validation_statuses": VALIDATION_STATUSES,
        "milestone_statuses": MILESTONE_STATUSES,
        "charge_statuses": CHARGE_STATUSES,
        "charge_kinds": CHARGE_KINDS,
        "roles": ROLES,
        "whatsapp_configured": get_whatsapp_settings().configured,
    }


@router.get("/dashboard")
def dashboard(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Opportunity).where(
        Opportunity.tenant_id == user.tenant_id, Opportunity.deleted_at.is_(None),
    )
    if project_id:
        stmt = stmt.where(Opportunity.project_id == project_id)
    rows = db.scalars(stmt).all()
    ids = [r.id for r in rows]
    by_stage = {s: 0 for s in STAGES}
    value_by_state: dict[str, Decimal] = {}
    by_validation: dict[str, int] = {}
    module_demand: dict[str, int] = {}
    total = Decimal("0")
    without_amount = 0
    for r in rows:
        by_stage[r.stage] = by_stage.get(r.stage, 0) + 1
        by_validation[r.validation_status] = by_validation.get(r.validation_status, 0) + 1
        if r.amount is None:
            without_amount += 1
        else:
            total += r.amount
            value_by_state[r.state] = value_by_state.get(r.state, Decimal("0")) + r.amount
        for m in r.modules or []:
            module_demand[m] = module_demand.get(m, 0) + 1

    now = utcnow()
    overdue_milestones = 0
    open_charges = 0
    if ids:
        for m in db.scalars(select(Milestone).where(
            Milestone.opportunity_id.in_(ids), Milestone.deleted_at.is_(None),
            Milestone.status.notin_(["concluido", "cancelado"]), Milestone.due_at.is_not(None),
        )):
            if m.due_at < now:
                overdue_milestones += 1
        open_charges = len(db.scalars(select(Charge.id).where(
            Charge.opportunity_id.in_(ids), Charge.deleted_at.is_(None),
            Charge.status.notin_(["pago", "cancelado"]),
        )).all())
    unread_alerts = len(db.scalars(select(Alert.id).where(
        Alert.tenant_id == user.tenant_id, Alert.read_at.is_(None),
    )).all())
    return {
        "opportunities": len(rows),
        "pipeline_value_informed": str(total),
        "opportunities_without_amount": without_amount,
        "by_stage": by_stage,
        "by_validation": by_validation,
        "value_by_state": {k: str(v) for k, v in sorted(value_by_state.items())},
        "module_demand": dict(sorted(module_demand.items())),
        "overdue_milestones": overdue_milestones,
        "open_charges": open_charges,
        "unread_alerts": unread_alerts,
    }


@router.get("/alerts")
def list_alerts(unread: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Alert).where(Alert.tenant_id == user.tenant_id)
    if unread:
        stmt = stmt.where(Alert.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(200)).all()
    return [row_dict(x) for x in rows]


@router.post("/alerts/{alert_id}/read", dependencies=[Depends(csrf_check)])
def mark_alert_read(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = get_owned(db, Alert, alert_id, user.tenant_id)
    row.read_at = row.read_at or utcnow()
    db.commit()
    return {"status": "read"}


@router.get("/audit")
def list_audit(
    entity: str | None = None,
    entity_id: int | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog).where(AuditLog.tenant_id == user.tenant_id)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.tenant_id == user.tenant_id))}
    out = []
    for r in rows:
        d = row_dict(r)
        d["user_name"] = names.get(r.user_id)
        out.append(d)
    return out
