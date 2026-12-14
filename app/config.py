"""Configuração lida das variáveis de ambiente.

Nenhum segredo tem valor padrão: o serviço web se recusa a subir sem JWT_SECRET.
"""
import os
from dataclasses import dataclass
from functools import lru_cache


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "sim", "on"}


def normalize_db_url(url: str) -> str:
    """Render e Heroku entregam postgres:// ; o SQLAlchemy precisa do driver explícito."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL não definida. Veja .env.example para um exemplo local."
        )
    return normalize_db_url(url)


@dataclass(frozen=True)
class Settings:
    app_env: str
    jwt_secret: str
    cookie_secure: bool
    session_hours: int
    login_max_attempts: int
    login_window_seconds: int
    run_alerts_in_web: bool


@lru_cache
def get_settings() -> Settings:
    app_env = os.getenv("APP_ENV", "production").strip().lower()
    secret = os.getenv("JWT_SECRET", "").strip()
    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET ausente ou curta demais (mínimo 32 caracteres). "
            "Gere uma com: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )
    return Settings(
        app_env=app_env,
        jwt_secret=secret,
        # Em produção o cookie é sempre Secure, salvo se explicitamente desligado.
        cookie_secure=_bool("COOKIE_SECURE", app_env != "development"),
        session_hours=int(os.getenv("SESSION_HOURS", "8")),
        login_max_attempts=int(os.getenv("LOGIN_MAX_ATTEMPTS", "5")),
        login_window_seconds=int(os.getenv("LOGIN_WINDOW_SECONDS", "900")),
        run_alerts_in_web=_bool("RUN_ALERTS_IN_WEB", False),
    )


@dataclass(frozen=True)
class AlertSettings:
    horizon_days: int
    interval_seconds: int


def get_alert_settings() -> AlertSettings:
    return AlertSettings(
        horizon_days=int(os.getenv("ALERT_HORIZON_DAYS", "3")),
        interval_seconds=int(os.getenv("WORKER_INTERVAL_SECONDS", "300")),
    )


@dataclass(frozen=True)
class WhatsAppSettings:
    enabled: bool
    token: str
    phone_number_id: str
    template_name: str
    template_language: str
    api_version: str

    @property
    def configured(self) -> bool:
        return bool(
            self.enabled and self.token and self.phone_number_id and self.template_name
        )


def get_whatsapp_settings() -> WhatsAppSettings:
    return WhatsAppSettings(
        enabled=_bool("WHATSAPP_ENABLED", False),
        token=os.getenv("WHATSAPP_TOKEN", "").strip(),
        phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        template_name=os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip(),
        template_language=os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "pt_BR").strip(),
        api_version=os.getenv("WHATSAPP_API_VERSION", "v21.0").strip(),
    )


@dataclass(frozen=True)
class EmailSettings:
    host: str
    port: int
    user: str
    password: str
    sender: str
    security: str  # starttls | ssl | none
    app_url: str

    @property
    def configured(self) -> bool:
        return bool(self.host and self.sender)


def get_email_settings() -> EmailSettings:
    security = os.getenv("SMTP_SECURITY", "starttls").strip().lower() or "starttls"
    if security not in {"starttls", "ssl", "none"}:
        security = "starttls"
    default_port = "465" if security == "ssl" else "587"
    return EmailSettings(
        host=os.getenv("SMTP_HOST", "").strip(),
        port=int(os.getenv("SMTP_PORT", "").strip() or default_port),
        user=os.getenv("SMTP_USER", "").strip(),
        password=os.getenv("SMTP_PASSWORD", ""),
        sender=os.getenv("SMTP_FROM", "").strip(),
        security=security,
        app_url=os.getenv("APP_URL", "").strip().rstrip("/"),
    )
