"""Pydantic I/O schemas — flat module to keep things simple."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import (
    ContractStatus,
    DecisionStatus,
    Frequency,
    InvitationStatus,
    Language,
    SourceSystem,
    UserRole,
)


# ──────────────── Auth ────────────────


class LoginBody(BaseModel):
    email: EmailStr
    password: str


class RefreshBody(BaseModel):
    refresh_token: str | None = None


class UserPublic(BaseModel):
    id: str
    email: str
    full_name: str
    role: UserRole
    department_code: str | None = None
    is_active: bool
    last_login: datetime | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserPublic
    access_token: str | None = None
    refresh_token: str | None = None


# ──────────────── User mgmt ────────────────


class UserCreateBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    full_name: str
    role: UserRole
    department_code: str | None = None


class UserUpdateBody(BaseModel):
    full_name: str | None = None
    role: UserRole | None = None
    department_code: str | None = None
    is_active: bool | None = None


# ──────────────── Departments ────────────────


class DepartmentPublic(BaseModel):
    id: str
    code: str
    label: str
    active: bool


class DepartmentCreateBody(BaseModel):
    code: str
    label: str


# ──────────────── Clients ────────────────


class ClientPublic(BaseModel):
    id: str
    name: str
    name_normalized: str
    account_manager: str | None = None
    source_systems: list[str]
    active: bool
    created_at: datetime


class ClientDetail(ClientPublic):
    contracts_count: int = 0
    contacts_count: int = 0


# ──────────────── Contacts ────────────────


class ContactPublic(BaseModel):
    id: str
    client_id: str
    full_name: str | None = None
    email: str
    email_normalized: str
    phone: str | None = None
    language: Language
    unsubscribed: bool
    hard_bounced: bool


class ContactUpdateBody(BaseModel):
    full_name: str | None = None
    language: Language | None = None
    unsubscribed: bool | None = None


# ──────────────── Contracts ────────────────


class ContractPublic(BaseModel):
    id: str
    client_id: str
    external_ref: str
    contract_type: str
    contract_type_norm: str
    department_code: str | None = None
    status: ContractStatus
    start_date: date | None = None
    expiration_date: date | None = None
    source_system: SourceSystem
    raw_label: str | None = None
    active: bool


# ──────────────── Templates ────────────────


class TemplateCreateBody(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    label: str = Field(min_length=2)
    description: str | None = None
    language: Language
    department_code: str | None = None
    google_form_id: str
    google_form_url: str
    token_entry_id: str = Field(description="entry.NNNN — the token field id")
    question_map: list[dict[str, Any]] = Field(default_factory=list)


class TemplateUpdateBody(BaseModel):
    label: str | None = None
    description: str | None = None
    department_code: str | None = None
    active: bool | None = None
    question_map: list[dict[str, Any]] | None = None


class TemplatePublic(BaseModel):
    id: str
    code: str
    label: str
    description: str | None = None
    language: Language
    department_code: str | None = None
    google_form_id: str
    google_form_url: str
    token_entry_id: str
    active: bool
    created_at: datetime


class TemplateWithSecret(TemplatePublic):
    """Returned only at creation/secret rotation — secret is NEVER re-exposed afterwards."""

    webhook_secret: str
    webhook_url: str
    apps_script_template: str


# ──────────────── Decisions / cycles / invitations ────────────────


class DecisionPublic(BaseModel):
    id: str
    contract_id: str
    template_id: str
    frequency: Frequency
    rrule: str | None = None
    next_send_at: datetime | None = None
    status: DecisionStatus
    reason_code: str | None = None
    last_send_at: datetime | None = None
    created_at: datetime


class DecisionUpdateBody(BaseModel):
    next_send_at: datetime | None = None
    frequency: Frequency | None = None
    status: DecisionStatus | None = None
    rrule: str | None = None


class CyclePublic(BaseModel):
    id: str
    decision_id: str
    cycle_label: str
    started_at: datetime
    closed_at: datetime | None = None
    total_invited: int
    total_opened: int
    total_responded: int


class InvitationPublic(BaseModel):
    id: str
    cycle_id: str
    contact_id: str
    template_id: str
    contract_id: str | None = None
    status: InvitationStatus
    sent_at: datetime | None = None
    opened_at: datetime | None = None
    open_count: int
    responded_at: datetime | None = None
    reminder_sent_at: datetime | None = None
    expired_at: datetime | None = None


class CycleKPIs(BaseModel):
    total_invited: int
    total_sent: int
    total_opened: int
    total_responded: int
    open_rate: float = 0.0
    response_rate: float = 0.0
    avg_score: float | None = None


# ──────────────── Ingestion ────────────────


class IngestionRunPublic(BaseModel):
    id: str
    source_label: str
    file_name: str
    file_sha256: str
    rows_total: int
    rows_new: int
    rows_updated: int
    errors: list[str]
    summary: dict
    started_at: datetime
    finished_at: datetime | None = None


class IngestionResponse(BaseModel):
    success: bool
    rows_total: int
    rows_new: int
    clients_created: int
    contacts_created: int
    contracts_created: int
    contacts_linked: int
    errors: list[str]
