"""Validação de entrada. Todo PATCH usa um modelo tipado com extra='forbid'."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.models import (
    ACCOUNT_KINDS, ACCOUNT_STATUSES, AUDIENCES, CHARGE_KINDS, DOCUMENT_CATEGORIES, CHARGE_STATUSES, MILESTONE_STATUSES, ROLES, STAGES, VALIDATION_STATUSES,
)

Role = Literal[ROLES]  # type: ignore[valid-type]
Stage = Literal[STAGES]  # type: ignore[valid-type]
Validation = Literal[VALIDATION_STATUSES]  # type: ignore[valid-type]
MilestoneStatus = Literal[MILESTONE_STATUSES]  # type: ignore[valid-type]
ChargeStatus = Literal[CHARGE_STATUSES]  # type: ignore[valid-type]
ChargeKind = Literal[CHARGE_KINDS]  # type: ignore[valid-type]
Audience = Literal[AUDIENCES]  # type: ignore[valid-type]
DocCategory = Literal[DOCUMENT_CATEGORIES]  # type: ignore[valid-type]
AccountKind = Literal[ACCOUNT_KINDS]  # type: ignore[valid-type]
AccountStatus = Literal[ACCOUNT_STATUSES]  # type: ignore[valid-type]
# Só links https (Google Drive, OneDrive, SharePoint etc.); bloqueia javascript: e afins.
Link = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^https://[^\s<>\"']+$")]

Money = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ()\-]{8,20}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _blank_to_none(value):
    if isinstance(value, str) and value.strip() == "":
        return None
    return value


class LoginInput(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class PasswordChange(Strict):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=12, max_length=200)


class ProfileUpdate(Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    whatsapp_phone: Phone | None = None
    whatsapp_opt_in: bool | None = None
    email_alerts: bool | None = None

    _blank = field_validator("whatsapp_phone", mode="before")(_blank_to_none)


class UserCreate(Strict):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=200)
    role: Role = "editor"


class UserUpdate(Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: Role | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=200)


class ProjectCreate(Strict):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    reference_value: Money | None = None
    reference_note: str | None = Field(default=None, max_length=2000)
    drive_url: Link | None = None

    _blank = field_validator("drive_url", mode="before")(_blank_to_none)


class ProjectUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    reference_value: Money | None = None
    reference_note: str | None = Field(default=None, max_length=2000)
    drive_url: Link | None = None
    active: bool | None = None

    _blank = field_validator("drive_url", mode="before")(_blank_to_none)


class ModuleCreate(Strict):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_\-]+$")
    name: str = Field(min_length=2, max_length=200)
    summary: str | None = Field(default=None, max_length=2000)
    prerequisite: str | None = Field(default=None, max_length=2000)
    position: int = Field(default=0, ge=0, le=1000)


class ModuleUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    summary: str | None = Field(default=None, max_length=2000)
    prerequisite: str | None = Field(default=None, max_length=2000)
    position: int | None = Field(default=None, ge=0, le=1000)
    active: bool | None = None


class _OpportunityFields(Strict):
    stage: Stage | None = None
    validation_status: Validation | None = None
    amount: Money | None = None
    duration_months: int | None = Field(default=None, ge=1, le=240)
    probability: int | None = Field(default=None, ge=0, le=100)
    contract_paths: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] | None = Field(default=None, max_length=20)
    modules: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]] | None = Field(default=None, max_length=50)
    owner_id: int | None = None
    city: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=20000)
    prospecting: str | None = Field(default=None, max_length=20000)
    drive_url: Link | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    contact_name: str | None = Field(default=None, max_length=160)
    contact_email: EmailStr | None = None
    contact_phone: Phone | None = None
    next_action: ShortText | None = None
    next_action_at: datetime | None = None
    source: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=10000)

    _blank = field_validator(
        "contact_email", "contact_phone", "next_action_at", "city", "drive_url", "progress", "amount", "duration_months",
        "probability", "owner_id", mode="before",
    )(_blank_to_none)


class OpportunityCreate(_OpportunityFields):
    project_id: int
    state: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    stage: Stage = "Descoberta"
    validation_status: Validation = "a validar"
    contract_paths: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] = Field(default_factory=list, max_length=20)
    modules: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]] = Field(default_factory=list, max_length=50)


class OpportunityUpdate(_OpportunityFields):
    project_id: int | None = None
    state: str | None = Field(default=None, min_length=2, max_length=80)
    name: str | None = Field(default=None, min_length=2, max_length=200)


class MilestoneCreate(Strict):
    opportunity_id: int
    title: str = Field(min_length=2, max_length=200)
    due_at: datetime | None = None
    status: MilestoneStatus = "rascunho"
    owner_id: int | None = None
    evidence: str | None = Field(default=None, max_length=5000)

    _blank = field_validator("due_at", "owner_id", mode="before")(_blank_to_none)


class MilestoneUpdate(Strict):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    due_at: datetime | None = None
    status: MilestoneStatus | None = None
    owner_id: int | None = None
    evidence: str | None = Field(default=None, max_length=5000)

    _blank = field_validator("due_at", "owner_id", mode="before")(_blank_to_none)


class ChargeCreate(Strict):
    opportunity_id: int
    description: str = Field(min_length=2, max_length=200)
    kind: ChargeKind = "outro"
    amount: Money | None = None
    due_at: datetime | None = None
    status: ChargeStatus = "rascunho"
    milestone_id: int | None = None

    _blank = field_validator("due_at", "amount", "milestone_id", mode="before")(_blank_to_none)


class ChargeUpdate(Strict):
    description: str | None = Field(default=None, min_length=2, max_length=200)
    kind: ChargeKind | None = None
    amount: Money | None = None
    due_at: datetime | None = None
    status: ChargeStatus | None = None
    milestone_id: int | None = None

    _blank = field_validator("due_at", "amount", "milestone_id", mode="before")(_blank_to_none)


class TemplateCreate(Strict):
    name: str = Field(min_length=2, max_length=160)
    audience: Audience = "colaborador"
    subject: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=20000)
    active: bool = True


class TemplateUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    audience: Audience | None = None
    subject: str | None = Field(default=None, min_length=2, max_length=200)
    body: str | None = Field(default=None, min_length=2, max_length=20000)
    active: bool | None = None


class CommunicationCreate(Strict):
    opportunity_id: int | None = None
    template_id: int | None = None
    audience: Audience = "colaborador"
    recipient_user_ids: list[int] = Field(default_factory=list, max_length=100)
    include_contact: bool = False
    extra_emails: list[EmailStr] = Field(default_factory=list, max_length=50)
    subject: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=20000)
    mode: Literal["agora", "agendar", "rascunho"] = "agora"
    send_at: datetime | None = None

    _blank = field_validator("opportunity_id", "template_id", "send_at", mode="before")(_blank_to_none)


class FollowUpCreate(Strict):
    assignee_id: int
    opportunity_id: int | None = None
    request: str = Field(min_length=2, max_length=5000)
    due_at: datetime
    notify: bool = True

    _blank = field_validator("opportunity_id", mode="before")(_blank_to_none)


class FollowUpUpdate(Strict):
    request: str | None = Field(default=None, min_length=2, max_length=5000)
    due_at: datetime | None = None
    status: Literal["pendente", "cancelado"] | None = None
    assignee_id: int | None = None


class FollowUpResponse(Strict):
    response: str = Field(min_length=1, max_length=5000)


class DocumentCreate(Strict):
    project_id: int | None = None
    opportunity_id: int | None = None
    title: str = Field(min_length=2, max_length=200)
    url: Link
    category: DocCategory = "outro"

    _blank = field_validator("project_id", "opportunity_id", mode="before")(_blank_to_none)


class AccountCreate(Strict):
    opportunity_id: int
    kind: AccountKind = "despesa"
    category: str | None = Field(default=None, max_length=80)
    description: str = Field(min_length=2, max_length=300)
    amount: Money
    entry_date: datetime
    document_url: Link | None = None
    status: AccountStatus = "lançado"
    notes: str | None = Field(default=None, max_length=5000)

    _blank = field_validator("document_url", "category", mode="before")(_blank_to_none)


class AccountUpdate(Strict):
    kind: AccountKind | None = None
    category: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, min_length=2, max_length=300)
    amount: Money | None = None
    entry_date: datetime | None = None
    document_url: Link | None = None
    status: AccountStatus | None = None
    notes: str | None = Field(default=None, max_length=5000)

    _blank = field_validator("document_url", "category", mode="before")(_blank_to_none)
