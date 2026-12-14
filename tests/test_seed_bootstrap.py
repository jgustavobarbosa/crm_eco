from decimal import Decimal

from sqlalchemy import select

from app import bootstrap
from app.models import Opportunity, Project, ProjectModule, Tenant, User
from app.seed import seed_hemodigital


def test_seed_matches_informed_data_and_is_idempotent(db):
    t = Tenant(name="ECOIA")
    db.add(t)
    db.flush()
    seed_hemodigital(db, t.id)
    seed_hemodigital(db, t.id)
    db.commit()
    project = db.scalar(select(Project))
    assert project.name == "HemoDigital"
    assert project.reference_value == Decimal("23226473.95")
    mods = db.scalars(select(ProjectModule).order_by(ProjectModule.position)).all()
    assert [m.code for m in mods] == [f"M{i}" for i in range(1, 9)]
    opps = {o.state: o for o in db.scalars(select(Opportunity))}
    assert set(opps) == {"GO", "DF", "AM", "PA"}
    assert {k: (o.amount, o.duration_months) for k, o in opps.items()} == {
        "GO": (Decimal("38000000.00"), 48), "DF": (Decimal("22000000.00"), 24),
        "AM": (Decimal("38000000.00"), 48), "PA": (Decimal("38000000.00"), 48),
    }
    for o in opps.values():
        assert o.validation_status == "a validar"
        assert o.owner_id is None and o.contact_name is None and o.contact_email is None
        assert o.contact_phone is None and o.next_action_at is None and o.probability is None
        assert all("a validar" in p for p in o.contract_paths)


def test_bootstrap_creates_admin_and_seed(db, monkeypatch, anon, capsys):
    monkeypatch.setenv("BOOTSTRAP_EMAIL", "Gestor@Ecoia.com.br")
    monkeypatch.setenv("BOOTSTRAP_PASSWORD", "UmaSenhaBemForte1")
    monkeypatch.setenv("BOOTSTRAP_NAME", "Gestor")
    monkeypatch.delenv("TENANT_NAME", raising=False)
    assert bootstrap.main() == 0
    assert bootstrap.main() == 0  # rodar de novo não duplica
    db.expire_all()
    assert db.scalar(select(Tenant)).name == "ECOIA"
    u = db.scalar(select(User))
    assert u.email == "gestor@ecoia.com.br" and u.role == "admin"
    assert len(db.scalars(select(Opportunity)).all()) == 4
    r = anon.post("/api/auth/login", json={"email": "gestor@ecoia.com.br", "password": "UmaSenhaBemForte1"})
    assert r.status_code == 200


def test_bootstrap_rejects_short_password(db, monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_EMAIL", "a@ecoia.com.br")
    monkeypatch.setenv("BOOTSTRAP_PASSWORD", "curta")
    assert bootstrap.main() == 2
    assert db.scalar(select(User)) is None


def test_bootstrap_without_seed(db, monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_EMAIL", "a@ecoia.com.br")
    monkeypatch.setenv("BOOTSTRAP_PASSWORD", "UmaSenhaBemForte1")
    monkeypatch.setenv("BOOTSTRAP_SEED", "false")
    assert bootstrap.main() == 0
    assert db.scalar(select(Project)) is None
