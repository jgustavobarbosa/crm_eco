import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models import User

password_hash = PasswordHash.recommended()
ACCESS_COOKIE = "access_token"
CSRF_COOKIE = "csrf_token"


def create_token(user: User) -> str:
    settings = get_settings()
    payload = {
        "sub": str(user.id),
        "tid": user.tenant_id,
        "exp": utcnow() + timedelta(hours=settings.session_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(401, "Autenticação necessária.")
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        user_id = int(payload["sub"])
        tenant_id = int(payload["tid"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(401, "Sessão inválida.")
    user = db.get(User, user_id)
    if not user or not user.active or user.tenant_id != tenant_id:
        raise HTTPException(401, "Usuário inativo ou inexistente.")
    return user


def csrf_check(request: Request) -> None:
    cookie = request.cookies.get(CSRF_COOKIE, "")
    header = request.headers.get("X-CSRF-Token", "")
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(403, "Validação CSRF falhou. Recarregue a página e tente novamente.")


def require_editor(user: User = Depends(current_user)) -> User:
    if user.role not in {"admin", "editor"}:
        raise HTTPException(403, "Seu perfil é somente leitura.")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Ação restrita ao administrador.")
    return user


class LoginRateLimiter:
    """Limita tentativas de login falhas por e-mail e por IP.

    Fica em memória do processo: com mais de uma instância web, cada uma conta separado.
    """

    def __init__(self) -> None:
        self._failures: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, window: int, now: float) -> deque:
        q = self._failures[key]
        while q and now - q[0] > window:
            q.popleft()
        return q

    def blocked(self, keys: list[str]) -> bool:
        s = get_settings()
        now = time.monotonic()
        with self._lock:
            return any(len(self._prune(k, s.login_window_seconds, now)) >= s.login_max_attempts for k in keys)

    def fail(self, keys: list[str]) -> None:
        now = time.monotonic()
        with self._lock:
            for k in keys:
                self._failures[k].append(now)

    def reset(self, keys: list[str] | None = None) -> None:
        with self._lock:
            if keys is None:
                self._failures.clear()
            else:
                for k in keys:
                    self._failures.pop(k, None)


login_limiter = LoginRateLimiter()
