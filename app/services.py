"""Funções compartilhadas pelas rotas: escopo por tenant, auditoria e serialização."""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Milestone, Opportunity, Project, ProjectModule, User


def jsonable(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def row_dict(row, exclude: set[str] = frozenset()) -> dict:
    return {
        c.name: jsonable(getattr(row, c.name))
        for c in row.__table__.columns
        if c.name not in exclude
    }


def audit(db: Session, user: User, action: str, entity: str, entity_id: int, details=None) -> None:
    db.add(AuditLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        action=action,
        entity=entity,
        entity_id=entity_id,
        details=jsonable(details or {}),
    ))


def get_owned(db: Session, model, record_id: int, tenant_id: int):
    """Busca um registro do tenant; responde 404 (e não 403) para não revelar que existe."""
    row = db.get(model, record_id)
    if row is None or row.tenant_id != tenant_id or getattr(row, "deleted_at", None):
        raise HTTPException(404, "Registro não encontrado.")
    return row


def check_user_in_tenant(db: Session, user_id: int | None, tenant_id: int) -> None:
    if user_id is None:
        return
    row = db.get(User, user_id)
    if row is None or row.tenant_id != tenant_id:
        raise HTTPException(422, "Responsável não pertence à sua equipe.")


def check_modules(db: Session, project_id: int, codes: list[str]) -> list[str]:
    if not codes:
        return []
    allowed = set(db.scalars(select(ProjectModule.code).where(
        ProjectModule.project_id == project_id, ProjectModule.active.is_(True),
    )).all())
    unknown = [c for c in codes if c not in allowed]
    if unknown:
        raise HTTPException(
            422,
            f"Módulo(s) fora do catálogo deste projeto: {', '.join(unknown)}. "
            f"Disponíveis: {', '.join(sorted(allowed)) or 'nenhum'}.",
        )
    # remove duplicados mantendo a ordem
    return list(dict.fromkeys(codes))


def get_project(db: Session, project_id: int, tenant_id: int) -> Project:
    return get_owned(db, Project, project_id, tenant_id)


def get_opportunity(db: Session, opportunity_id: int, tenant_id: int) -> Opportunity:
    return get_owned(db, Opportunity, opportunity_id, tenant_id)


def check_milestone(db: Session, milestone_id: int | None, opportunity_id: int, tenant_id: int) -> None:
    if milestone_id is None:
        return
    row = db.get(Milestone, milestone_id)
    if row is None or row.tenant_id != tenant_id or row.deleted_at or row.opportunity_id != opportunity_id:
        raise HTTPException(422, "Marco de aceite inválido para esta oportunidade.")


def apply_update(row, data: BaseModel, required: set[str]) -> tuple[dict, dict]:
    """Aplica só os campos enviados. Recusa nulo em campo obrigatório."""
    changes = data.model_dump(exclude_unset=True)
    nulls = [k for k in required if k in changes and changes[k] is None]
    if nulls:
        raise HTTPException(422, f"Campo obrigatório não pode ficar vazio: {', '.join(nulls)}.")
    before = {k: getattr(row, k) for k in changes}
    for key, value in changes.items():
        setattr(row, key, value)
    return before, changes
