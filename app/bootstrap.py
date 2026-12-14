"""Cria o espaço de trabalho, o primeiro administrador e (opcional) os dados do HemoDigital.

Pré-requisito: o banco já migrado com `alembic upgrade head` (o Render faz isso no start).

Variáveis:
  BOOTSTRAP_EMAIL      e-mail do administrador (obrigatório)
  BOOTSTRAP_PASSWORD   senha com 12+ caracteres (obrigatório; remova depois de rodar)
  BOOTSTRAP_NAME       nome do administrador (padrão: Administrador)
  TENANT_NAME          nome do espaço de trabalho (padrão: nome da empresa da marca, BRAND)
  BOOTSTRAP_SEED       true/false: cadastrar HemoDigital, M1–M8 e GO/DF/AM/PA (padrão: true só na marca ecoia)

Uso: python -m app.bootstrap
"""
import os
import sys

from sqlalchemy import inspect, select

from app.brand import get_brand
from app.config import _bool
from app.db import get_engine, session
from app.models import Tenant, User
from app.security import password_hash
from app.seed import seed_hemodigital, seed_templates


def main() -> int:
    if "alembic_version" not in inspect(get_engine()).get_table_names():
        print("Banco ainda não migrado. Rode antes: alembic upgrade head", file=sys.stderr)
        return 2

    email = os.getenv("BOOTSTRAP_EMAIL", "").strip().lower()
    password = os.getenv("BOOTSTRAP_PASSWORD", "")
    name = os.getenv("BOOTSTRAP_NAME", "Administrador").strip() or "Administrador"
    brand = get_brand()
    tenant_name = os.getenv("TENANT_NAME", brand.company).strip() or brand.company
    do_seed = _bool("BOOTSTRAP_SEED", brand.seed_demo)

    if not email or "@" not in email:
        print("Defina BOOTSTRAP_EMAIL.", file=sys.stderr)
        return 2

    with session() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == tenant_name))
        if tenant is None:
            tenant = Tenant(name=tenant_name)
            db.add(tenant)
            db.flush()
            print(f"Espaço de trabalho criado: {tenant_name}")

        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            if len(password) < 12:
                print("BOOTSTRAP_PASSWORD precisa ter pelo menos 12 caracteres.", file=sys.stderr)
                db.rollback()
                return 2
            db.add(User(
                tenant_id=tenant.id, email=email, full_name=name,
                password_hash=password_hash.hash(password), role="admin", active=True,
            ))
            print(f"Administrador criado: {email}")
        elif user.tenant_id != tenant.id:
            print("Esse e-mail já pertence a outro espaço de trabalho.", file=sys.stderr)
            db.rollback()
            return 1
        else:
            print("Administrador já existia; nada alterado nele.")

        seed_templates(db, tenant.id)
        if do_seed:
            seed_hemodigital(db, tenant.id)
            print("Projeto HemoDigital, módulos M1–M8 e oportunidades GO/DF/AM/PA conferidos.")
        db.commit()
    print("Pronto. Remova BOOTSTRAP_PASSWORD das variáveis de ambiente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
