"""Ficha da oportunidade, documentos (links do Drive), execução e prestação de contas."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.models import (
    AccountEntry, Charge, Communication, DocumentLink, FollowUp, Milestone, Opportunity, Project,
    User,
)
from app.routers.insights import opportunity_sla
from app.schemas import AccountCreate, AccountUpdate, DocumentCreate
from app.security import csrf_check, current_user, require_editor
from app.services import apply_update, audit, get_opportunity, get_owned, get_project, row_dict

router = APIRouter(prefix="/api", tags=["execução e documentos"])

EXECUTION_STAGES = ("Contratada",)


def _names(db: Session, tenant_id: int) -> dict[int, str]:
    return {u.id: u.full_name for u in db.scalars(select(User).where(User.tenant_id == tenant_id))}


def _account_totals(entries) -> dict:
    out = {"despesa": Decimal("0"), "receita": Decimal("0"), "glosado": Decimal("0"), "pendente": 0}
    for e in entries:
        if e.status == "glosado":
            out["glosado"] += e.amount
            continue
        out[e.kind] += e.amount
        if e.status in ("lançado", "enviado"):
            out["pendente"] += 1
    return {
        "despesas": str(out["despesa"]), "receitas": str(out["receita"]),
        "saldo": str(out["receita"] - out["despesa"]), "glosado": str(out["glosado"]),
        "pendentes_aprovacao": out["pendente"],
    }


# ---------- Ficha completa da oportunidade ----------
@router.get("/opportunities/{opportunity_id}/sheet")
def opportunity_sheet(opportunity_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    opp = get_opportunity(db, opportunity_id, user.tenant_id)
    names = _names(db, user.tenant_id)
    project = db.get(Project, opp.project_id)

    def alive(model):
        return db.scalars(select(model).where(
            model.opportunity_id == opp.id, model.tenant_id == user.tenant_id, model.deleted_at.is_(None),
        ).order_by(model.id)).all()

    milestones = alive(Milestone)
    accounts = alive(AccountEntry)
    followups = alive(FollowUp)
    docs = db.scalars(select(DocumentLink).where(
        DocumentLink.tenant_id == user.tenant_id, DocumentLink.deleted_at.is_(None),
        (DocumentLink.opportunity_id == opp.id)
        | ((DocumentLink.project_id == opp.project_id) & DocumentLink.opportunity_id.is_(None)),
    ).order_by(DocumentLink.created_at.desc())).all()
    comms = db.scalars(select(Communication).where(
        Communication.opportunity_id == opp.id, Communication.tenant_id == user.tenant_id,
    ).order_by(Communication.created_at.desc()).limit(50)).all()
    done = sum(1 for m in milestones if m.status == "concluido")
    active = [m for m in milestones if m.status != "cancelado"]
    data = row_dict(opp, exclude={"deleted_at"})
    data.update(
        project_name=project.name if project else None,
        project_drive_url=project.drive_url if project else None,
        owner_name=names.get(opp.owner_id),
        sla=opportunity_sla(db, [opp], utcnow())[opp.id],
    )
    return {
        "opportunity": data,
        "milestones": [row_dict(m) | {"owner_name": names.get(m.owner_id)} for m in milestones],
        "charges": [row_dict(c) for c in alive(Charge)],
        "followups": [row_dict(f, exclude={"deleted_at"}) | {"assignee_name": names.get(f.assignee_id)} for f in followups],
        "communications": [row_dict(c) for c in comms],
        "documents": [row_dict(d, exclude={"deleted_at"}) | {"scope": "oportunidade" if d.opportunity_id else "projeto"} for d in docs],
        "accounts": [row_dict(a, exclude={"deleted_at"}) for a in accounts],
        "account_totals": _account_totals(accounts),
        "execution": {
            "milestones_done": done, "milestones_total": len(active),
            "milestone_progress": round(done * 100 / len(active)) if active else None,
            "progress": opp.progress,
        },
    }


# ---------- Documentos (links do Drive) ----------
@router.get("/documents")
def list_documents(project_id: int | None = None, opportunity_id: int | None = None,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(DocumentLink).where(DocumentLink.tenant_id == user.tenant_id, DocumentLink.deleted_at.is_(None))
    if project_id:
        stmt = stmt.where(DocumentLink.project_id == project_id)
    if opportunity_id:
        stmt = stmt.where(DocumentLink.opportunity_id == opportunity_id)
    return [row_dict(d, exclude={"deleted_at"}) for d in db.scalars(stmt.order_by(DocumentLink.created_at.desc()))]


@router.post("/documents", dependencies=[Depends(csrf_check)], status_code=201)
def create_document(data: DocumentCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    if not data.project_id and not data.opportunity_id:
        raise HTTPException(422, "Informe o projeto ou a oportunidade do documento.")
    project_id = data.project_id
    if data.opportunity_id:
        opp = get_opportunity(db, data.opportunity_id, user.tenant_id)
        project_id = opp.project_id
    else:
        get_project(db, data.project_id, user.tenant_id)
    row = DocumentLink(tenant_id=user.tenant_id, project_id=project_id, opportunity_id=data.opportunity_id,
                       title=data.title, url=data.url, category=data.category, created_by=user.id)
    db.add(row)
    db.flush()
    audit(db, user, "create", "document", row.id, {"title": row.title, "opportunity_id": row.opportunity_id})
    db.commit()
    return row_dict(row, exclude={"deleted_at"})


@router.delete("/documents/{record_id}", dependencies=[Depends(csrf_check)])
def delete_document(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, DocumentLink, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "document", row.id, {"title": row.title})
    db.commit()
    return {"status": "deleted"}


# ---------- Prestação de contas ----------
@router.get("/accounts")
def list_accounts(opportunity_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(AccountEntry).where(AccountEntry.tenant_id == user.tenant_id, AccountEntry.deleted_at.is_(None))
    if opportunity_id:
        stmt = stmt.where(AccountEntry.opportunity_id == opportunity_id)
    rows = db.scalars(stmt.order_by(AccountEntry.entry_date.desc(), AccountEntry.id.desc())).all()
    return {"entries": [row_dict(a, exclude={"deleted_at"}) for a in rows], "totals": _account_totals(rows)}


@router.post("/accounts", dependencies=[Depends(csrf_check)], status_code=201)
def create_account(data: AccountCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    get_opportunity(db, data.opportunity_id, user.tenant_id)
    row = AccountEntry(tenant_id=user.tenant_id, created_by=user.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "account_entry", row.id, {"opportunity_id": row.opportunity_id, "amount": row.amount, "kind": row.kind})
    db.commit()
    return row_dict(row, exclude={"deleted_at"})


@router.patch("/accounts/{record_id}", dependencies=[Depends(csrf_check)])
def update_account(record_id: int, data: AccountUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, AccountEntry, record_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"kind", "description", "amount", "entry_date", "status"})
    audit(db, user, "update", "account_entry", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row, exclude={"deleted_at"})


@router.delete("/accounts/{record_id}", dependencies=[Depends(csrf_check)])
def delete_account(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, AccountEntry, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "account_entry", row.id, {"description": row.description})
    db.commit()
    return {"status": "deleted"}


# ---------- Execução: oportunidades contratadas ----------
@router.get("/execution")
def execution_overview(project_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Opportunity).where(
        Opportunity.tenant_id == user.tenant_id, Opportunity.deleted_at.is_(None),
        Opportunity.stage.in_(EXECUTION_STAGES),
    )
    if project_id:
        stmt = stmt.where(Opportunity.project_id == project_id)
    opps = db.scalars(stmt.order_by(Opportunity.state, Opportunity.name)).all()
    names = _names(db, user.tenant_id)
    projects = {p.id: p.name for p in db.scalars(select(Project).where(Project.tenant_id == user.tenant_id))}
    sla = opportunity_sla(db, opps, utcnow())
    now = utcnow()
    out = []
    for o in opps:
        ms = db.scalars(select(Milestone).where(Milestone.opportunity_id == o.id, Milestone.deleted_at.is_(None))).all()
        active = [m for m in ms if m.status != "cancelado"]
        done = sum(1 for m in active if m.status == "concluido")
        upcoming = sorted((m for m in active if m.status != "concluido" and m.due_at), key=lambda m: m.due_at)
        accounts = db.scalars(select(AccountEntry).where(AccountEntry.opportunity_id == o.id, AccountEntry.deleted_at.is_(None))).all()
        out.append({
            "id": o.id, "state": o.state, "city": o.city, "name": o.name,
            "project": projects.get(o.project_id), "owner": names.get(o.owner_id),
            "amount": str(o.amount) if o.amount is not None else None, "progress": o.progress,
            "milestones_done": done, "milestones_total": len(active),
            "next_delivery": {"title": upcoming[0].title, "due_at": upcoming[0].due_at.isoformat(),
                              "late": upcoming[0].due_at < now} if upcoming else None,
            "sla": sla[o.id], "accounts": _account_totals(accounts), "drive_url": o.drive_url,
        })
    return out
