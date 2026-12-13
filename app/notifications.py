"""Canal de WhatsApp Business (Cloud API), preparado mas desligado por padrão.

Só envia quando WHATSAPP_ENABLED=true E token, ID do número e template estão configurados.
Só envia para usuários internos que registraram telefone e consentimento (opt-in) no perfil.
Cada tentativa fica registrada em notification_attempts.

Antes de ligar em produção: conta WhatsApp Business verificada na Meta, template aprovado
com um parâmetro de corpo ({{1}}), e política de consentimento/opt-out definida.
"""
import logging

import httpx

from app.config import WhatsAppSettings, get_whatsapp_settings
from app.models import Alert, NotificationAttempt, User

log = logging.getLogger("crm.notifications")


class WhatsAppChannel:
    def __init__(self, settings: WhatsAppSettings | None = None, client: httpx.Client | None = None):
        self.settings = settings or get_whatsapp_settings()
        self._client = client

    @property
    def enabled(self) -> bool:
        return self.settings.configured

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=15)
        return self._client

    def send(self, db, alert: Alert, recipient: User) -> NotificationAttempt | None:
        if not self.enabled:
            return None
        if not recipient.active or not recipient.whatsapp_phone or not recipient.whatsapp_opt_in_at:
            return None
        s = self.settings
        phone = "".join(ch for ch in recipient.whatsapp_phone if ch.isdigit())
        url = f"https://graph.facebook.com/{s.api_version}/{s.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "template",
            "template": {
                "name": s.template_name,
                "language": {"code": s.template_language},
                "components": [{
                    "type": "body",
                    "parameters": [{"type": "text", "text": f"{alert.title}: {alert.body}"[:1000]}],
                }],
            },
        }
        attempt = NotificationAttempt(
            tenant_id=alert.tenant_id, alert_id=alert.id, user_id=recipient.id,
            channel="whatsapp", status="pendente",
        )
        try:
            resp = self._http().post(url, json=payload, headers={"Authorization": f"Bearer {s.token}"})
            if resp.status_code >= 400:
                attempt.status = "falhou"
                attempt.error = resp.text[:2000]
            else:
                attempt.status = "enviado"
                messages = resp.json().get("messages") or [{}]
                attempt.provider_message_id = messages[0].get("id")
        except httpx.HTTPError as exc:
            attempt.status = "falhou"
            attempt.error = str(exc)[:2000]
        db.add(attempt)
        log.info("WhatsApp alerta=%s usuario=%s status=%s", alert.id, recipient.id, attempt.status)
        return attempt
