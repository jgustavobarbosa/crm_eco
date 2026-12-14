"""Fixtures de teste.

Por padrão usa PostgreSQL se TEST_DATABASE_URL estiver definida (recomendado, igual à produção);
senão usa SQLite em arquivo temporário. O esquema é criado pelas migrações Alembic reais.
"""
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "teste-" + "x" * 40)
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ["WHATSAPP_ENABLED"] = "false"

_tmp = None
TEST_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_URL:
    _tmp = tempfile.mkdtemp()
    TEST_URL = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["DATABASE_URL"] = TEST_URL

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db as app_db  # noqa: E402
from app.config import normalize_db_url  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Project, ProjectModule, Tenant, User  # noqa: E402
from app.security import login_limiter, password_hash  # noqa: E402
from app.seed import seed_hemodigital  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "SenhaForte123!"
TABLES = [
    "account_entries", "document_links", "followups", "communications", "message_templates", "notification_attempts", "alerts", "audit_logs", "charges", "milestones", "opportunities",
    "project_modules", "projects", "users", "tenants",
]


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["url"] = normalize_db_url(TEST_URL)
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    app_db.configure(normalize_db_url(TEST_URL))
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield
    command.downgrade(cfg, "base")


@pytest.fixture(autouse=True)
def clean_db(migrated_db):
    engine = app_db.get_engine()
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
        else:
            for t in TABLES:
                conn.execute(text(f"DELETE FROM {t}"))
    login_limiter.reset()
    yield


@pytest.fixture
def db():
    with app_db.session() as s:
        yield s


_HASH = password_hash.hash(PASSWORD)


def make_user(db, tenant, email, role="editor", name=None, active=True):
    u = User(tenant_id=tenant.id, email=email, full_name=name or email.split("@")[0],
             password_hash=_HASH, role=role, active=active)
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def world(db):
    """Dois espaços de trabalho isolados: ECOIA (A) e Outra Empresa (B)."""
    a = Tenant(name="ECOIA")
    b = Tenant(name="Outra Empresa")
    db.add_all([a, b])
    db.flush()
    users = {
        "admin": make_user(db, a, "admin@ecoia.com.br", "admin", "Admin A"),
        "editor": make_user(db, a, "editor@ecoia.com.br", "editor", "Editor A"),
        "viewer": make_user(db, a, "viewer@ecoia.com.br", "viewer", "Viewer A"),
        "admin_b": make_user(db, b, "admin@outra.com.br", "admin", "Admin B"),
    }
    hemo = seed_hemodigital(db, a.id)
    other = Project(tenant_id=b.id, name="Projeto B")
    db.add(other)
    db.flush()
    db.add(ProjectModule(tenant_id=b.id, project_id=other.id, code="X1", name="Módulo X1"))
    db.commit()
    return {"a": a, "b": b, "users": users, "hemo": hemo, "other": other}


class Api:
    """Cliente autenticado que envia o token CSRF automaticamente."""

    def __init__(self, client: TestClient):
        self.c = client

    def _h(self, kw):
        h = kw.pop("headers", {}) or {}
        if kw.pop("csrf", True):
            h.setdefault("X-CSRF-Token", self.c.cookies.get("csrf_token") or "")
        return h

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self._h(kw), **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers=self._h(kw), **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self._h(kw), **kw)


@pytest.fixture
def login():
    clients = []

    def _login(email, password=PASSWORD):
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        r = c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return Api(c)

    yield _login
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def anon():
    with TestClient(app) as c:
        yield c
