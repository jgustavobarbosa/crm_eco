import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import Tenant, User
from app.schemas import LoginInput, PasswordChange, ProfileUpdate
from app.security import (
    ACCESS_COOKIE, CSRF_COOKIE, create_token, csrf_check, current_user, login_limiter,
    password_hash,
)
from app.services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Hash fixo para gastar o mesmo tempo quando o e-mail não existe.
_DUMMY_HASH = password_hash.hash("senha-inexistente-para-tempo-constante")


def me_payload(db: Session, user: User) -> dict:
    tenant = db.get(Tenant, user.tenant_id)
    return {
        "id": user.id,
        "email": user.email,
        "name": user.full_name,
        "role": user.role,
        "tenant": tenant.name if tenant else None,
        "whatsapp_phone": user.whatsapp_phone,
        "whatsapp_opt_in": user.whatsapp_opt_in_at is not None,
        "email_alerts": user.email_alerts,
    }


@router.post("/login")
def login(data: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    email = str(data.email).lower()
    ip = request.client.host if request.client else "desconhecido"
    keys = [f"email:{email}", f"ip:{ip}"]
    if login_limiter.blocked(keys):
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos e tente de novo.")
    user = db.scalar(select(User).where(User.email == email))
    valid = password_hash.verify(data.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not valid or not user.active:
        login_limiter.fail(keys)
        raise HTTPException(401, "Credenciais inválidas.")
    login_limiter.reset([f"email:{email}"])
    settings = get_settings()
    max_age = settings.session_hours * 3600
    response.set_cookie(
        ACCESS_COOKIE, create_token(user), httponly=True, secure=settings.cookie_secure,
        samesite="lax", max_age=max_age, path="/",
    )
    response.set_cookie(
        CSRF_COOKIE, secrets.token_urlsafe(32), httponly=False, secure=settings.cookie_secure,
        samesite="lax", max_age=max_age, path="/",
    )
    return me_payload(db, user)


@router.post("/logout", dependencies=[Depends(csrf_check)])
def logout(response: Response):
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return {"status": "ok"}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_payload(db, user)


@router.patch("/me", dependencies=[Depends(csrf_check)])
def update_me(data: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    changes = data.model_dump(exclude_unset=True)
    if changes.get("full_name") is None and "full_name" in changes:
        raise HTTPException(422, "Nome não pode ficar vazio.")
    if "full_name" in changes:
        user.full_name = changes["full_name"]
    if "whatsapp_phone" in changes:
        user.whatsapp_phone = changes["whatsapp_phone"]
        if not user.whatsapp_phone:
            user.whatsapp_opt_in_at = None
    if "whatsapp_opt_in" in changes:
        if changes["whatsapp_opt_in"]:
            if not user.whatsapp_phone:
                raise HTTPException(422, "Informe um telefone antes de autorizar o WhatsApp.")
            user.whatsapp_opt_in_at = user.whatsapp_opt_in_at or utcnow()
        else:
            user.whatsapp_opt_in_at = None
    if "email_alerts" in changes:
        if changes["email_alerts"] is None:
            raise HTTPException(422, "Informe sim ou não para alertas por e-mail.")
        user.email_alerts = changes["email_alerts"]
    audit(db, user, "update", "profile", user.id, {
        k: v for k, v in changes.items() if k != "whatsapp_phone"
    } | ({"whatsapp_phone": "alterado"} if "whatsapp_phone" in changes else {}))
    db.commit()
    return me_payload(db, user)


@router.post("/password", dependencies=[Depends(csrf_check)])
def change_password(data: PasswordChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not password_hash.verify(data.current_password, user.password_hash):
        raise HTTPException(400, "Senha atual incorreta.")
    user.password_hash = password_hash.hash(data.new_password)
    audit(db, user, "password_change", "user", user.id)
    db.commit()
    return {"status": "ok"}
