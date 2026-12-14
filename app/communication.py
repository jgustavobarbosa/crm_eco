"""Biblioteca de respostas: preenchimento de modelos e envio de comunicações."""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.brand import get_brand
from app.db import utcnow
from app.email import EmailChannel
from app.models import Communication, Opportunity, Project, User

PLACEHOLDERS = {
    "orgao": "Nome do órgão/oportunidade",
    "estado": "UF/estado da oportunidade",
    "projeto": "Nome do projeto",
    "etapa": "Etapa do funil",
    "responsavel": "Responsável interno",
    "contato": "Contato no cliente",
    "proxima_acao": "Próxima ação",
    "data_proxima_acao": "Data da próxima ação",
    "remetente": "Quem está enviando",
    "empresa": "Nome da empresa",
}
_PATTERN = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
BR_TZ = ZoneInfo("America/Sao_Paulo")


def fmt_date(dt: datetime | None) -> str:
    if dt is None:
        return "a definir"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BR_TZ).strftime("%d/%m/%Y %H:%M")


def context_for(db: Session, opp: Opportunity | None, sender: User | None) -> dict[str, str]:
    ctx = {k: "" for k in PLACEHOLDERS}
    ctx["empresa"] = get_brand().company
    ctx["remetente"] = sender.full_name if sender else f"Equipe {get_brand().company}"
    ctx["contato"] = "equipe"
    if opp is None:
        return ctx
    project = db.get(Project, opp.project_id)
    owner = db.get(User, opp.owner_id) if opp.owner_id else None
    ctx.update(
        orgao=opp.name, estado=opp.state, projeto=project.name if project else "",
        etapa=opp.stage, responsavel=owner.full_name if owner else "equipe",
        contato=opp.contact_name or "equipe", proxima_acao=opp.next_action or "a definir",
        data_proxima_acao=fmt_date(opp.next_action_at),
    )
    return ctx


def render(text: str, ctx: dict[str, str]) -> str:
    """Troca {{campo}} pelo valor; campos desconhecidos ficam como estão."""
    return _PATTERN.sub(lambda m: ctx.get(m.group(1), m.group(0)), text)


def deliver(db: Session, comm: Communication, channel: EmailChannel | None = None) -> None:
    channel = channel or EmailChannel()
    sender = db.get(User, comm.created_by) if comm.created_by else None
    error = channel.send(
        list(comm.recipients or []), comm.subject, comm.body + channel.footer(),
        reply_to=sender.email if sender else None,
    )
    if error:
        comm.status = "falhou"
        comm.error = error
    else:
        comm.status = "enviado"
        comm.sent_at = utcnow()
        comm.error = None
