import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.models import Opportunity, Project, User
from app.schemas import OpportunityCreate, OpportunityUpdate
from app.security import csrf_check, current_user, require_editor
from app.services import (
    apply_update, audit, check_modules, check_user_in_tenant, get_opportunity, get_project,
    row_dict,
)

router = APIRouter(prefix="/api/opportunities", tags=["oportunidades"])

REQUIRED = {"project_id", "state", "name", "stage", "validation_status", "contract_paths", "modules"}


def _filtered(db: Session, user: User, project_id, state, stage, validation_status, owner_id, q):
    stmt = select(Opportunity).where(
        Opportunity.tenant_id == user.tenant_id, Opportunity.deleted_at.is_(None),
    )
    if project_id:
        stmt = stmt.where(Opportunity.project_id == project_id)
    if state:
        stmt = stmt.where(Opportunity.state == state)
    if stage:
        stmt = stmt.where(Opportunity.stage == stage)
    if validation_status:
        stmt = stmt.where(Opportunity.validation_status == validation_status)
    if owner_id:
        stmt = stmt.where(Opportunity.owner_id == owner_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            Opportunity.name.ilike(like), Opportunity.state.ilike(like), Opportunity.city.ilike(like),
            Opportunity.notes.ilike(like), Opportunity.next_action.ilike(like),
            Opportunity.contact_name.ilike(like),
        ))
    return db.scalars(stmt.order_by(Opportunity.updated_at.desc(), Opportunity.id.desc())).all()


@router.get("")
def list_opportunities(
    project_id: int | None = None,
    state: str | None = None,
    stage: str | None = None,
    validation_status: str | None = None,
    owner_id: int | None = None,
    q: str | None = Query(default=None, max_length=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    rows = _filtered(db, user, project_id, state, stage, validation_status, owner_id, q)
    return [row_dict(r) for r in rows]


@router.get("/export.csv")
def export_csv(
    project_id: int | None = None,
    state: str | None = None,
    stage: str | None = None,
    validation_status: str | None = None,
    owner_id: int | None = None,
    q: str | None = Query(default=None, max_length=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    rows = _filtered(db, user, project_id, state, stage, validation_status, owner_id, q)
    projects = {p.id: p.name for p in db.scalars(select(Project).where(Project.tenant_id == user.tenant_id))}
    users = {u.id: u.full_name for u in db.scalars(select(User).where(User.tenant_id == user.tenant_id))}
    buf = io.StringIO()
    buf.write("﻿")  # BOM para o Excel abrir acentos corretamente
    w = csv.writer(buf, delimiter=";")
    w.writerow([
        "ID", "Projeto", "UF/Estado", "Município", "Órgão/cliente", "Etapa", "Validação", "Valor informado (R$)",
        "Duração (meses)", "Probabilidade (%)", "Vias de contratação", "Módulos", "Responsável",
        "Contato", "E-mail", "Telefone", "Próxima ação", "Data próxima ação", "Fonte", "Notas",
    ])

    def safe(v):
        # Evita injeção de fórmula ao abrir o CSV em planilhas.
        s = "" if v is None else str(v)
        return "'" + s if s[:1] in ("=", "+", "-", "@") else s

    for r in rows:
        w.writerow([safe(x) for x in [
            r.id, projects.get(r.project_id), r.state, r.city, r.name, r.stage, r.validation_status,
            r.amount, r.duration_months, r.probability, "; ".join(r.contract_paths or []),
            "; ".join(r.modules or []), users.get(r.owner_id), r.contact_name, r.contact_email,
            r.contact_phone, r.next_action, r.next_action_at.isoformat() if r.next_action_at else None,
            r.source, r.notes,
        ]])
    stamp = utcnow().strftime("%Y%m%d")
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="oportunidades-{stamp}.csv"'},
    )


@router.get("/{record_id}")
def get_one(record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return row_dict(get_opportunity(db, record_id, user.tenant_id))


@router.post("", dependencies=[Depends(csrf_check)], status_code=201)
def create_opportunity(data: OpportunityCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    get_project(db, data.project_id, user.tenant_id)
    check_user_in_tenant(db, data.owner_id, user.tenant_id)
    values = data.model_dump()
    values["modules"] = check_modules(db, data.project_id, data.modules)
    row = Opportunity(tenant_id=user.tenant_id, **values)
    db.add(row)
    db.flush()
    audit(db, user, "create", "opportunity", row.id, {"name": row.name, "project_id": row.project_id})
    db.commit()
    return row_dict(row)


@router.patch("/{record_id}", dependencies=[Depends(csrf_check)])
def update_opportunity(record_id: int, data: OpportunityUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_opportunity(db, record_id, user.tenant_id)
    sent = data.model_dump(exclude_unset=True)
    project_id = sent.get("project_id") or row.project_id
    if "project_id" in sent and sent["project_id"] is not None:
        get_project(db, sent["project_id"], user.tenant_id)
    if "owner_id" in sent:
        check_user_in_tenant(db, sent["owner_id"], user.tenant_id)
    if "modules" in sent and sent["modules"] is not None:
        data.modules = check_modules(db, project_id, sent["modules"])
    elif "project_id" in sent:
        # mudou de projeto: os módulos atuais precisam existir no catálogo novo
        check_modules(db, project_id, row.modules or [])
    before, changes = apply_update(row, data, required=REQUIRED)
    row.updated_at = utcnow()
    audit(db, user, "update", "opportunity", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)


@router.delete("/{record_id}", dependencies=[Depends(csrf_check)])
def delete_opportunity(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_opportunity(db, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "opportunity", row.id, {"name": row.name})
    db.commit()
    return {"status": "deleted"}
