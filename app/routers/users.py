from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.security import csrf_check, current_user, password_hash, require_admin
from app.services import audit, get_owned

router = APIRouter(prefix="/api/users", tags=["equipe"])


def user_out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.full_name, "role": u.role, "active": u.active,
        "whatsapp_opt_in": u.whatsapp_opt_in_at is not None,
    }


@router.get("")
def list_users(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(User).where(User.tenant_id == user.tenant_id).order_by(User.full_name)
    ).all()
    return [user_out(x) for x in rows]


@router.post("", dependencies=[Depends(csrf_check)], status_code=201)
def create_user(data: UserCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = str(data.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "E-mail já cadastrado.")
    row = User(
        tenant_id=user.tenant_id, email=email, full_name=data.full_name,
        password_hash=password_hash.hash(data.password), role=data.role,
    )
    db.add(row)
    db.flush()
    audit(db, user, "create", "user", row.id, {"email": row.email, "role": row.role})
    db.commit()
    return user_out(row)


@router.patch("/{user_id}", dependencies=[Depends(csrf_check)])
def update_user(user_id: int, data: UserUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = get_owned(db, User, user_id, user.tenant_id)
    changes = data.model_dump(exclude_unset=True)
    for key in ("full_name", "role", "active"):
        if key in changes and changes[key] is None:
            raise HTTPException(422, f"Campo obrigatório não pode ficar vazio: {key}.")
    demoting = changes.get("role", row.role) != "admin" or changes.get("active", row.active) is False
    if row.role == "admin" and row.active and demoting:
        admins = db.scalar(select(func.count()).select_from(User).where(
            User.tenant_id == user.tenant_id, User.role == "admin", User.active.is_(True),
        ))
        if admins <= 1:
            raise HTTPException(422, "A equipe precisa de pelo menos um administrador ativo.")
    before = {k: getattr(row, k) for k in changes if k != "password"}
    for key, value in changes.items():
        if key == "password":
            if value:
                row.password_hash = password_hash.hash(value)
        else:
            setattr(row, key, value)
    after = {k: v for k, v in changes.items() if k != "password"}
    if "password" in changes:
        after["password"] = "redefinida"
    audit(db, user, "update", "user", row.id, {"before": before, "after": after})
    db.commit()
    return user_out(row)
