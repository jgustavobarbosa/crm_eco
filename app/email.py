"""Envio de e-mail por SMTP (alertas, comunicações e cobranças de retorno).

Desligado enquanto SMTP_HOST e SMTP_FROM não estiverem definidos. Funciona com qualquer
provedor SMTP: Gmail/Google Workspace (senha de app), Microsoft 365, Hostinger, Brevo,
Amazon SES etc. Veja o README.
"""
import logging
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app.brand import get_brand
from app.config import EmailSettings, get_email_settings
from app.models import Alert, NotificationAttempt, User

log = logging.getLogger("crm.email")

Sender = Callable[[EmailMessage, EmailSettings], None]


def smtp_send(msg: EmailMessage, s: EmailSettings) -> None:
    context = ssl.create_default_context()
    if s.security == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(s.host, s.port, timeout=20, context=context)
    else:
        server = smtplib.SMTP(s.host, s.port, timeout=20)
    with server:
        if s.security == "starttls":
            server.starttls(context=context)
        if s.user:
            server.login(s.user, s.password)
        server.send_message(msg)


class EmailChannel:
    def __init__(self, settings: EmailSettings | None = None, sender: Sender | None = None):
        self.settings = settings or get_email_settings()
        self._sender = sender or smtp_send

    @property
    def enabled(self) -> bool:
        return self.settings.configured

    def footer(self) -> str:
        url = self.settings.app_url
        return f"\n\n--\n{get_brand().product}{f' · {url}' if url else ''}\nMensagem automática."

    def send(self, to: list[str], subject: str, body: str, reply_to: str | None = None) -> str | None:
        """Envia e devolve None se deu certo, ou a mensagem de erro."""
        if not self.enabled:
            return "E-mail não configurado (SMTP_HOST/SMTP_FROM)."
        to = [t for t in dict.fromkeys(x.strip() for x in to) if t]
        if not to:
            return "Nenhum destinatário com e-mail."
        msg = EmailMessage()
        msg["From"] = self.settings.sender if "<" in self.settings.sender else formataddr((get_brand().product, self.settings.sender))
        msg["To"] = ", ".join(to)
        msg["Subject"] = subject.replace("\n", " ").strip()[:200]
        msg["Message-ID"] = make_msgid(domain="crm.ecoia")
        if reply_to:
            msg["Reply-To"] = reply_to
        msg.set_content(body)
        try:
            self._sender(msg, self.settings)
        except (smtplib.SMTPException, OSError) as exc:
            log.warning("Falha no envio de e-mail: %s", exc)
            return str(exc)[:2000] or exc.__class__.__name__
        return None

    def send_digest(self, db, recipient: User, alerts: list[Alert]) -> list[NotificationAttempt]:
        """Envia um resumo com vários alertas para uma pessoa e registra uma tentativa por alerta."""
        if not self.enabled or not alerts or not recipient.active or not recipient.email_alerts:
            return []
        order = {"atrasado": 0, "proximo": 1, "sem_prazo": 2}
        alerts = sorted(alerts, key=lambda a: order.get(a.severity, 9))
        heads = {"atrasado": "ATRASADOS", "proximo": "PRÓXIMOS DO PRAZO", "sem_prazo": "SEM PRAZO INFORMADO"}
        lines, current = [], None
        for a in alerts:
            if a.severity != current:
                current = a.severity
                lines.append(f"\n{heads.get(current, current.upper())}")
            lines.append(f"- {a.title}: {a.body}")
        n = len(alerts)
        tag = f"[{get_brand().product}]"
        subject = f"{tag} {n} alerta{'s' if n > 1 else ''} de prazo" if n > 1 else f"{tag} {alerts[0].title}"
        body = f"Olá, {recipient.full_name}.\n" + "\n".join(lines) + self.footer()
        error = self.send([recipient.email], subject, body)
        attempts = []
        for a in alerts:
            attempt = NotificationAttempt(
                tenant_id=a.tenant_id, alert_id=a.id, user_id=recipient.id,
                channel="email", status="falhou" if error else "enviado", error=error,
            )
            db.add(attempt)
            attempts.append(attempt)
        return attempts
