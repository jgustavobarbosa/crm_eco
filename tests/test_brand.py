"""Marca configurável (white-label): mesmo código, instalações e bancos independentes."""
import pytest

from app import brand as brand_mod
from app.config import EmailSettings
from app.email import EmailChannel


@pytest.fixture
def innovaia(monkeypatch):
    monkeypatch.setenv("BRAND", "innovaia")
    brand_mod.get_brand.cache_clear()
    yield
    brand_mod.get_brand.cache_clear()


def test_default_brand_is_ecoia(anon):
    brand_mod.get_brand.cache_clear()
    js = anon.get("/brand.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("application/javascript")
    assert '"product": "CRM ECOIA"' in js.text and "seed_demo" not in js.text
    assert "--brand:#2050F3" in anon.get("/brand.css").text


def test_innovaia_brand_assets_and_email(innovaia, anon):
    js = anon.get("/brand.js").text
    assert '"company": "InnovaIA"' in js and "/brands/innovaia/logo-symbol.png" in js
    assert "#007FAA" in anon.get("/brand.css").text
    for path in ("/brands/innovaia/logo-symbol.png", "/brands/innovaia/favicon.png", "/brands/ecoia/logo-symbol.svg"):
        assert anon.get(path).status_code == 200, path
    sent = []
    ch = EmailChannel(EmailSettings("smtp.x.com", 587, "", "", "crm@innovaia.tech", "starttls", ""), sender=lambda m, s: sent.append(m))
    assert ch.send(["a@innovaia.tech"], "Oi", "Corpo") is None
    assert sent[0]["From"] == "CRM InnovaIA <crm@innovaia.tech>"
    assert "CRM InnovaIA" in ch.footer()


def test_unknown_brand_fails_fast(monkeypatch):
    monkeypatch.setenv("BRAND", "xpto")
    brand_mod.get_brand.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="BRAND desconhecida"):
            brand_mod.get_brand()
    finally:
        brand_mod.get_brand.cache_clear()


def test_brand_overrides(monkeypatch):
    monkeypatch.setenv("BRAND", "innovaia")
    monkeypatch.setenv("BRAND_COMPANY", "InnovaIA Tecnologia")
    brand_mod.get_brand.cache_clear()
    try:
        assert brand_mod.get_brand().company == "InnovaIA Tecnologia"
    finally:
        brand_mod.get_brand.cache_clear()


def test_innovaia_bootstrap_has_no_demo_data(innovaia, monkeypatch, db):
    from app import bootstrap
    from app.models import MessageTemplate, Opportunity, Project, Tenant
    monkeypatch.setenv("BOOTSTRAP_EMAIL", "admin@innovaia.tech")
    monkeypatch.setenv("BOOTSTRAP_PASSWORD", "SenhaInnova12345")
    monkeypatch.delenv("BOOTSTRAP_SEED", raising=False)
    monkeypatch.delenv("TENANT_NAME", raising=False)
    assert bootstrap.main() in (0, None)
    db.expire_all()
    assert [t.name for t in db.query(Tenant)] == ["InnovaIA"]
    assert db.query(Project).count() == 0 and db.query(Opportunity).count() == 0
    tpls = db.query(MessageTemplate).all()
    assert tpls and all("ECOIA" not in (t.subject + t.body) for t in tpls)
