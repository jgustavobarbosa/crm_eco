"""Painel, alertas, auditoria e metadados para a interface."""
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from datetime import timedelta

from app.communication import PLACEHOLDERS
from app.config import get_email_settings, get_whatsapp_settings
from app.db import get_db, utcnow
from app.models import (
    CHARGE_KINDS, CHARGE_STATUSES, MILESTONE_STATUSES, ROLES, STAGES, VALIDATION_STATUSES,
    AUDIENCES, COMMUNICATION_STATUSES, FOLLOWUP_STATUSES, Alert, AuditLog, Charge, FollowUp,
    Milestone, Opportunity, Project, User,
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
        "email_configured": get_email_settings().configured,
        "audiences": AUDIENCES,
        "communication_statuses": COMMUNICATION_STATUSES,
        "followup_statuses": FOLLOWUP_STATUSES,
        "placeholders": PLACEHOLDERS,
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
    soon = now + timedelta(days=30)
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.tenant_id == user.tenant_id))}
    projects = {p.id: p.name for p in db.scalars(select(Project).where(Project.tenant_id == user.tenant_id))}
    opp_by_id = {r.id: r for r in rows}

    value_by_stage: dict[str, Decimal] = {}
    value_by_project: dict[str, Decimal] = {}
    by_owner: dict[str, int] = {}
    for r in rows:
        if r.amount is not None:
            value_by_stage[r.stage] = value_by_stage.get(r.stage, Decimal("0")) + r.amount
            pname = projects.get(r.project_id, "?")
            value_by_project[pname] = value_by_project.get(pname, Decimal("0")) + r.amount
        owner = names.get(r.owner_id, "Sem responsável")
        by_owner[owner] = by_owner.get(owner, 0) + 1

    deadlines: list[dict] = []

    def add_deadline(kind: str, label: str, due, opp: Opportunity | None, owner_id, record_id: int):
        if due is None:
            status = "sem prazo"
        elif due < now:
            status = "atrasado"
        elif due <= soon:
            status = "próximos 30 dias"
        else:
            return
        deadlines.append({
            "kind": kind, "id": record_id, "title": label, "due_at": due.isoformat() if due else None,
            "status": status, "opportunity_id": opp.id if opp else None,
            "opportunity": f"{opp.state} / {opp.name}" if opp else None,
            "owner": names.get(owner_id) if owner_id else None,
        })

    closed = ("Contratada", "Perdida")
    for r in rows:
        if r.stage not in closed:
            add_deadline("Próxima ação", r.next_action or "Próxima ação", r.next_action_at, r, r.owner_id, r.id)

    overdue_milestones = 0
    open_charges = 0
    milestones_by_status = {s: 0 for s in MILESTONE_STATUSES}
    charges_by_status = {s: 0 for s in CHARGE_STATUSES}
    charges_open_value = Decimal("0")
    if ids:
        for m in db.scalars(select(Milestone).where(
            Milestone.opportunity_id.in_(ids), Milestone.deleted_at.is_(None),
        )):
            milestones_by_status[m.status] = milestones_by_status.get(m.status, 0) + 1
            if m.status in ("concluido", "cancelado"):
                continue
            if m.due_at is not None and m.due_at < now:
                overdue_milestones += 1
            add_deadline("Marco", m.title, m.due_at, opp_by_id.get(m.opportunity_id), m.owner_id, m.id)
        for c in db.scalars(select(Charge).where(Charge.opportunity_id.in_(ids), Charge.deleted_at.is_(None))):
            charges_by_status[c.status] = charges_by_status.get(c.status, 0) + 1
            if c.status in ("pago", "cancelado"):
                continue
            open_charges += 1
            charges_open_value += c.amount or 0
            opp = opp_by_id.get(c.opportunity_id)
            add_deadline("Cobrança", c.description, c.due_at, opp, opp.owner_id if opp else None, c.id)

    fstmt = select(FollowUp).where(
        FollowUp.tenant_id == user.tenant_id, FollowUp.deleted_at.is_(None),
    )
    if project_id:
        fstmt = fstmt.where(FollowUp.opportunity_id.in_(ids or [-1]))
    followups_by_assignee: dict[str, dict[str, int]] = {}
    for f in db.scalars(fstmt):
        name = names.get(f.assignee_id, "?")
        bucket = followups_by_assignee.setdefault(name, {"pendente": 0, "atrasado": 0, "respondido": 0})
        if f.status == "respondido":
            bucket["respondido"] += 1
        elif f.status == "pendente":
            bucket["pendente"] += 1
            if f.due_at is not None and f.due_at < now:
                bucket["atrasado"] += 1
            opp = opp_by_id.get(f.opportunity_id)
            add_deadline("Retorno", f.request[:120], f.due_at, opp, f.assignee_id, f.id)

    order = {"atrasado": 0, "próximos 30 dias": 1, "sem prazo": 2}
    deadlines.sort(key=lambda d: (order[d["status"]], d["due_at"] or ""))
    unread_alerts = len(db.scalars(select(Alert.id).where(
        Alert.tenant_id == user.tenant_id, Alert.read_at.is_(None),
    )).all())
    counts = {k: sum(1 for d in deadlines if d["status"] == k) for k in order}
    return {
        "opportunities": len(rows),
        "pipeline_value_informed": str(total),
        "opportunities_without_amount": without_amount,
        "by_stage": by_stage,
        "by_validation": by_validation,
        "value_by_state": {k: str(v) for k, v in sorted(value_by_state.items())},
        "value_by_stage": {s: str(value_by_stage[s]) for s in STAGES if s in value_by_stage},
        "value_by_project": {k: str(v) for k, v in sorted(value_by_project.items())},
        "by_owner": dict(sorted(by_owner.items())),
        "module_demand": dict(sorted(module_demand.items())),
        "milestones_by_status": milestones_by_status,
        "charges_by_status": charges_by_status,
        "charges_open_value": str(charges_open_value),
        "followups_by_assignee": dict(sorted(followups_by_assignee.items())),
        "deadlines": deadlines[:100],
        "deadline_counts": counts,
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
