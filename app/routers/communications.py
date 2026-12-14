"""Biblioteca de respostas, comunicações (e-mail) e cobranças de retorno."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brand import get_brand
from app.communication import PLACEHOLDERS, context_for, deliver, fmt_date, render
from app.db import get_db, utcnow
from app.email import EmailChannel
from app.models import Communication, FollowUp, MessageTemplate, Opportunity, User
from app.schemas import (
    CommunicationCreate, FollowUpCreate, FollowUpResponse, FollowUpUpdate, TemplateCreate,
    TemplateUpdate,
)
from app.security import csrf_check, current_user, require_editor
from app.services import (
    apply_update, audit, check_user_in_tenant, get_opportunity, get_owned, row_dict,
)

router = APIRouter(prefix="/api", tags=["comunicação"])


def email_channel() -> EmailChannel:
    """Dependência separada para os testes trocarem o envio real por um falso."""
    return EmailChannel()


# ---------- Biblioteca de respostas ----------
@router.get("/templates")
def list_templates(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MessageTemplate).where(
        MessageTemplate.tenant_id == user.tenant_id, MessageTemplate.deleted_at.is_(None),
    ).order_by(MessageTemplate.audience, MessageTemplate.name)).all()
    return [row_dict(x) for x in rows]


@router.get("/templates/placeholders")
def placeholders(user: User = Depends(current_user)):
    return PLACEHOLDERS


@router.post("/templates", dependencies=[Depends(csrf_check)], status_code=201)
def create_template(data: TemplateCreate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = MessageTemplate(tenant_id=user.tenant_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user, "create", "template", row.id, {"name": row.name})
    db.commit()
    return row_dict(row)


@router.patch("/templates/{record_id}", dependencies=[Depends(csrf_check)])
def update_template(record_id: int, data: TemplateUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, MessageTemplate, record_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"name", "audience", "subject", "body", "active"})
    audit(db, user, "update", "template", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row)


@router.delete("/templates/{record_id}", dependencies=[Depends(csrf_check)])
def delete_template(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, MessageTemplate, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "template", row.id, {"name": row.name})
    db.commit()
    return {"status": "deleted"}


@router.get("/templates/{record_id}/render")
def render_template(record_id: int, opportunity_id: int | None = None,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = get_owned(db, MessageTemplate, record_id, user.tenant_id)
    opp = get_opportunity(db, opportunity_id, user.tenant_id) if opportunity_id else None
    ctx = context_for(db, opp, user)
    return {
        "subject": render(row.subject, ctx), "body": render(row.body, ctx),
        "audience": row.audience, "contact_email": opp.contact_email if opp else None,
        "owner_id": opp.owner_id if opp else None,
    }


# ---------- Comunicações ----------
@router.get("/communications")
def list_communications(opportunity_id: int | None = None, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    stmt = select(Communication).where(Communication.tenant_id == user.tenant_id)
    if opportunity_id:
        stmt = stmt.where(Communication.opportunity_id == opportunity_id)
    rows = db.scalars(stmt.order_by(Communication.created_at.desc(), Communication.id.desc()).limit(300)).all()
    return [row_dict(x) for x in rows]


@router.post("/communications", dependencies=[Depends(csrf_check)], status_code=201)
def create_communication(data: CommunicationCreate, user: User = Depends(require_editor),
                         db: Session = Depends(get_db), channel: EmailChannel = Depends(email_channel)):
    opp = get_opportunity(db, data.opportunity_id, user.tenant_id) if data.opportunity_id else None
    if data.template_id:
        get_owned(db, MessageTemplate, data.template_id, user.tenant_id)
    recipients: list[str] = []
    for uid in dict.fromkeys(data.recipient_user_ids):
        check_user_in_tenant(db, uid, user.tenant_id)
        member = db.get(User, uid)
        if member.active:
            recipients.append(member.email)
    if data.include_contact:
        if not opp or not opp.contact_email:
            raise HTTPException(422, "A oportunidade não tem e-mail de contato do cliente cadastrado.")
        recipients.append(opp.contact_email)
    recipients += [str(e) for e in data.extra_emails]
    recipients = list(dict.fromkeys(r.lower() for r in recipients))
    if not recipients:
        raise HTTPException(422, "Escolha ao menos um destinatário.")
    if data.mode == "agendar" and (not data.send_at or data.send_at <= utcnow()):
        raise HTTPException(422, "Informe uma data futura para o agendamento.")
    if data.mode == "agora" and not channel.enabled:
        raise HTTPException(409, "Envio de e-mail ainda não configurado no servidor (SMTP). Salve como rascunho ou agende.")
    ctx = context_for(db, opp, user)
    row = Communication(
        tenant_id=user.tenant_id, opportunity_id=opp.id if opp else None,
        template_id=data.template_id, audience=data.audience, recipients=recipients,
        subject=render(data.subject, ctx), body=render(data.body, ctx), created_by=user.id,
        status={"agora": "agendado", "agendar": "agendado", "rascunho": "rascunho"}[data.mode],
        send_at=data.send_at if data.mode == "agendar" else None,
    )
    db.add(row)
    db.flush()
    if data.mode == "agora":
        deliver(db, row, channel)
    audit(db, user, "create", "communication", row.id, {
        "audience": row.audience, "recipients": len(recipients), "status": row.status,
        "opportunity_id": row.opportunity_id,
    })
    db.commit()
    return row_dict(row)


@router.post("/communications/{record_id}/cancel", dependencies=[Depends(csrf_check)])
def cancel_communication(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, Communication, record_id, user.tenant_id)
    if row.status not in {"agendado", "rascunho"}:
        raise HTTPException(409, "Só é possível cancelar rascunhos ou envios agendados.")
    row.status = "cancelado"
    audit(db, user, "cancel", "communication", row.id)
    db.commit()
    return row_dict(row)


@router.post("/communications/{record_id}/send", dependencies=[Depends(csrf_check)])
def send_communication(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db),
                       channel: EmailChannel = Depends(email_channel)):
    row = get_owned(db, Communication, record_id, user.tenant_id)
    if row.status not in {"agendado", "rascunho", "falhou"}:
        raise HTTPException(409, "Esta mensagem já foi enviada ou cancelada.")
    if not channel.enabled:
        raise HTTPException(409, "Envio de e-mail ainda não configurado no servidor (SMTP).")
    deliver(db, row, channel)
    audit(db, user, "send", "communication", row.id, {"status": row.status})
    db.commit()
    return row_dict(row)


# ---------- Cobrança de retorno ----------
def _followup_dict(row: FollowUp, names: dict[int, str], opps: dict[int, Opportunity], now) -> dict:
    d = row_dict(row, exclude={"deleted_at"})
    d["assignee_name"] = names.get(row.assignee_id)
    d["requested_by_name"] = names.get(row.requested_by)
    opp = opps.get(row.opportunity_id)
    d["opportunity_label"] = f"{opp.state} / {opp.name}" if opp else None
    d["overdue"] = row.status == "pendente" and row.due_at is not None and row.due_at < now
    return d


def _send_followup_email(db: Session, row: FollowUp, user: User, channel: EmailChannel, reminder: bool = False) -> str | None:
    assignee = db.get(User, row.assignee_id)
    if not channel.enabled or not assignee or not assignee.active:
        return None
    opp = db.get(Opportunity, row.opportunity_id) if row.opportunity_id else None
    prefix = "Lembrete: retorno pendente" if reminder else "Pedido de retorno"
    about = f" ({opp.state} / {opp.name})" if opp else ""
    body = (
        f"Olá, {assignee.full_name}.\n\n"
        f"{user.full_name if user else 'A equipe'} pediu um retorno{about}:\n\n{row.request}\n\n"
        f"Prazo: {fmt_date(row.due_at)}\n"
        "Responda pelo CRM, em Retornos."
    ) + channel.footer()
    return channel.send([assignee.email], f"[{get_brand().product}] {prefix}{about}", body,
                        reply_to=user.email if user else None)


@router.get("/followups")
def list_followups(mine: bool = False, status: str | None = None, opportunity_id: int | None = None,
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(FollowUp).where(FollowUp.tenant_id == user.tenant_id, FollowUp.deleted_at.is_(None))
    if mine:
        stmt = stmt.where(FollowUp.assignee_id == user.id)
    if status:
        stmt = stmt.where(FollowUp.status == status)
    if opportunity_id:
        stmt = stmt.where(FollowUp.opportunity_id == opportunity_id)
    rows = db.scalars(stmt.order_by(FollowUp.status.desc(), FollowUp.due_at, FollowUp.id)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.tenant_id == user.tenant_id))}
    opps = {o.id: o for o in db.scalars(select(Opportunity).where(Opportunity.tenant_id == user.tenant_id))}
    now = utcnow()
    return [_followup_dict(r, names, opps, now) for r in rows]


@router.post("/followups", dependencies=[Depends(csrf_check)], status_code=201)
def create_followup(data: FollowUpCreate, user: User = Depends(require_editor), db: Session = Depends(get_db),
                    channel: EmailChannel = Depends(email_channel)):
    check_user_in_tenant(db, data.assignee_id, user.tenant_id)
    if data.opportunity_id:
        get_opportunity(db, data.opportunity_id, user.tenant_id)
    row = FollowUp(
        tenant_id=user.tenant_id, assignee_id=data.assignee_id, opportunity_id=data.opportunity_id,
        request=data.request, due_at=data.due_at, requested_by=user.id,
    )
    db.add(row)
    db.flush()
    email_error = _send_followup_email(db, row, user, channel) if data.notify else None
    audit(db, user, "create", "followup", row.id, {"assignee_id": row.assignee_id, "due_at": row.due_at})
    db.commit()
    d = row_dict(row, exclude={"deleted_at"})
    d["email_sent"] = bool(data.notify and channel.enabled and not email_error)
    return d


@router.patch("/followups/{record_id}", dependencies=[Depends(csrf_check)])
def update_followup(record_id: int, data: FollowUpUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, FollowUp, record_id, user.tenant_id)
    if "assignee_id" in data.model_fields_set:
        check_user_in_tenant(db, data.assignee_id, user.tenant_id)
    before, changes = apply_update(row, data, required={"request", "due_at", "status", "assignee_id"})
    audit(db, user, "update", "followup", row.id, {"before": before, "after": changes})
    db.commit()
    return row_dict(row, exclude={"deleted_at"})


@router.post("/followups/{record_id}/respond", dependencies=[Depends(csrf_check)])
def respond_followup(record_id: int, data: FollowUpResponse, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = get_owned(db, FollowUp, record_id, user.tenant_id)
    if row.assignee_id != user.id and user.role not in {"admin", "editor"}:
        raise HTTPException(403, "Só a pessoa cobrada (ou um editor) pode responder.")
    if row.status == "cancelado":
        raise HTTPException(409, "Esta cobrança foi cancelada.")
    row.response = data.response
    row.status = "respondido"
    row.responded_at = utcnow()
    audit(db, user, "respond", "followup", row.id)
    db.commit()
    return row_dict(row, exclude={"deleted_at"})


@router.post("/followups/{record_id}/remind", dependencies=[Depends(csrf_check)])
def remind_followup(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db),
                    channel: EmailChannel = Depends(email_channel)):
    row = get_owned(db, FollowUp, record_id, user.tenant_id)
    if row.status != "pendente":
        raise HTTPException(409, "Só cobranças pendentes recebem lembrete.")
    if not channel.enabled:
        raise HTTPException(409, "Envio de e-mail ainda não configurado no servidor (SMTP).")
    error = _send_followup_email(db, row, user, channel, reminder=True)
    if error:
        raise HTTPException(502, f"Falha no envio: {error[:300]}")
    audit(db, user, "remind", "followup", row.id)
    db.commit()
    return {"status": "enviado"}


@router.delete("/followups/{record_id}", dependencies=[Depends(csrf_check)])
def delete_followup(record_id: int, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    row = get_owned(db, FollowUp, record_id, user.tenant_id)
    row.deleted_at = utcnow()
    audit(db, user, "soft_delete", "followup", row.id)
    db.commit()
    return {"status": "deleted"}
