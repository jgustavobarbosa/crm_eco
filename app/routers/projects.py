from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.models import Opportunity, Project, ProjectModule, User
from app.schemas import ModuleCreate, ModuleUpdate, ProjectCreate, ProjectUpdate
from app.security import csrf_check, current_user, require_admin
from app.services import apply_update, audit, get_owned, get_project, row_dict

router = APIRouter(prefix="/api/projects", tags=["projetos"])


@router.get("")
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Project).where(
        Project.tenant_id == user.tenant_id, Project.deleted_at.is_(None),
    ).order_by(Project.name)).all()
    return [row_dict(p) for p in rows]


@router.post("", dependencies=[Depends(csrf_check)], status_code=201)
def create_project(data: ProjectCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Project.id).where(Project.tenant_id == user.tenant_id, Project.name == data.name)):
        raise HTTPException(409, "Já existe um projeto com esse nome.")
    row = Project(tenant_id=user.tenant_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "project", row.id, {"name": row.name})
    db.commit()
    return row_dict(row)


@router.get("/{project_id}")
def get_one(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return row_dict(get_project(db, project_id, user.tenant_id))


@router.patch("/{project_id}", dependencies=[Depends(csrf_check)])
def update_project(project_id: int, data: ProjectUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = get_project(db, project_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"name", "active"})
    audit(db, user, "update", "project", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)


@router.delete("/{project_id}", dependencies=[Depends(csrf_check)])
def delete_project(project_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = get_project(db, project_id, user.tenant_id)
    in_use = db.scalar(select(Opportunity.id).where(
        Opportunity.project_id == row.id, Opportunity.deleted_at.is_(None),
    ).limit(1))
    if in_use:
        raise HTTPException(409, "Projeto tem oportunidades ativas. Desative-o em vez de excluir.")
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "project", row.id, {"name": row.name})
    db.commit()
    return {"status": "deleted"}


@router.get("/{project_id}/modules")
def list_modules(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_project(db, project_id, user.tenant_id)
    rows = db.scalars(select(ProjectModule).where(
        ProjectModule.project_id == project_id,
        ProjectModule.tenant_id == user.tenant_id,
    ).order_by(ProjectModule.position, ProjectModule.code)).all()
    return [row_dict(m) for m in rows]


@router.post("/{project_id}/modules", dependencies=[Depends(csrf_check)], status_code=201)
def create_module(project_id: int, data: ModuleCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    get_project(db, project_id, user.tenant_id)
    if db.scalar(select(ProjectModule.id).where(
        ProjectModule.project_id == project_id, ProjectModule.code == data.code,
    )):
        raise HTTPException(409, "Código de módulo já existe neste projeto.")
    row = ProjectModule(tenant_id=user.tenant_id, project_id=project_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "module", row.id, {"project_id": project_id, "code": row.code})
    db.commit()
    return row_dict(row)


@router.patch("/{project_id}/modules/{module_id}", dependencies=[Depends(csrf_check)])
def update_module(project_id: int, module_id: int, data: ModuleUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = get_owned(db, ProjectModule, module_id, user.tenant_id)
    if row.project_id != project_id:
        raise HTTPException(404, "Registro não encontrado.")
    before, changes = apply_update(row, data, required={"name", "position", "active"})
    audit(db, user, "update", "module", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)
