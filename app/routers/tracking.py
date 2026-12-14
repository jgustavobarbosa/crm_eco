"""Marcos e cobranças das oportunidades."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.models import Charge, Milestone, Opportunity, User
from app.schemas import ChargeCreate, ChargeUpdate, MilestoneCreate, MilestoneUpdate
from app.security import csrf_check, current_user, require_editor
from app.services import (
    apply_update, audit, check_milestone, check_user_in_tenant, get_opportunity, get_owned,
    row_dict,
)

router = APIRouter(prefix="/api", tags=["marcos e cobranças"])


def _scoped(model, user: User, opportunity_id: int | None, project_id: int | None):
    stmt = (
        select(model)
        .join(Opportunity, Opportunity.id == model.opportunity_id)
        .where(
            model.tenant_id == user.tenant_id,
            model.deleted_at.is_(None),
            Opportunity.deleted_at.is_(None),
        )
    )
    if opportunity_id:
        stmt = stmt.where(model.opportunity_id == opportunity_id)
    if project_id:
        stmt = stmt.where(Opportunity.project_id == project_id)
    return stmt.order_by(model.due_at.is_(None), model.due_at, model.id)


# ---------- Marcos ----------
@router.get("/milestones")
def list_milestones(opportunity_id: int | None = None, project_id: int | None = None,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [row_dict(x) for x in db.scalars(_scoped(Milestone, user, opportunity_id, project_id)).all()]


@router.post("/milestones", dependencies=[Depends(csrf_check)], status_code=201)
def create_milestone(data: MilestoneCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    get_opportunity(db, data.opportunity_id, user.tenant_id)
    check_user_in_tenant(db, data.owner_id, user.tenant_id)
    row = Milestone(tenant_id=user.tenant_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "milestone", row.id, {"title": row.title, "opportunity_id": row.opportunity_id})
    db.commit()
    return row_dict(row)


@router.patch("/milestones/{record_id}", dependencies=[Depends(csrf_check)])
def update_milestone(record_id: int, data: MilestoneUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, Milestone, record_id, user.tenant_id)
    if "owner_id" in data.model_fields_set:
        check_user_in_tenant(db, data.owner_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"title", "status"})
    audit(db, user, "update", "milestone", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)


@router.delete("/milestones/{record_id}", dependencies=[Depends(csrf_check)])
def delete_milestone(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, Milestone, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "milestone", row.id, {"title": row.title})
    db.commit()
    return {"status": "deleted"}


# ---------- Cobranças ----------
@router.get("/charges")
def list_charges(opportunity_id: int | None = None, project_id: int | None = None,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [row_dict(x) for x in db.scalars(_scoped(Charge, user, opportunity_id, project_id)).all()]


@router.post("/charges", dependencies=[Depends(csrf_check)], status_code=201)
def create_charge(data: ChargeCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    get_opportunity(db, data.opportunity_id, user.tenant_id)
    check_milestone(db, data.milestone_id, data.opportunity_id, user.tenant_id)
    row = Charge(tenant_id=user.tenant_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "charge", row.id, {"description": row.description, "opportunity_id": row.opportunity_id})
    db.commit()
    return row_dict(row)


@router.patch("/charges/{record_id}", dependencies=[Depends(csrf_check)])
def update_charge(record_id: int, data: ChargeUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, Charge, record_id, user.tenant_id)
    if "milestone_id" in data.model_fields_set:
        check_milestone(db, data.milestone_id, row.opportunity_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"description", "kind", "status"})
    audit(db, user, "update", "charge", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)


@router.delete("/charges/{record_id}", dependencies=[Depends(csrf_check)])
def delete_charge(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, Charge, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "charge", row.id, {"description": row.description})
    db.commit()
    return {"status": "deleted"}
