"""Ingestion des exports Odoo (XLSX) — BD_Client + Base_Clients_RUN_SERVICES.

Logique observée sur les vrais fichiers fournis :
  - BD_Client.xlsx : 28 colonnes, ~3400 lignes, forward-fill nécessaire sur
    Client / Référence / Type de Contrat / Status / Account Manager.
  - Base_Clients_RUN_SERVICES.xlsx : 6 colonnes, forward-fill nécessaire sur
    Client / Projet.

Ce module extrait → normalise → upsert (clients, contacts, contracts).
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.models.contact import Contact
from app.models.contract import Contract, contract_contacts
from app.models.enums import ContractStatus, Language, SourceSystem
from app.models.ingestion import IngestionRun
from app.services.language_detect import detect_language_from_email

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────


_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


def normalize_email(raw: str | None) -> str | None:
    if not raw:
        return None
    s = str(raw).strip().lower()
    return s if _EMAIL_RE.match(s) else None


def normalize_name(raw: str | None) -> str:
    return (str(raw or "")).strip()


def normalize_client_name(raw: str) -> str:
    """Lowercase + collapse whitespace — used as dedup key."""
    return re.sub(r"\s+", " ", str(raw or "").strip().lower())


def parse_date(value: Any) -> date | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return pd.to_datetime(value).date()
    except (ValueError, TypeError):
        return None


def parse_status(raw: str | None) -> ContractStatus:
    s = (str(raw or "")).strip()
    for st in ContractStatus:
        if st.value.lower() == s.lower():
            return st
    return ContractStatus.NEW


def file_sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


# ──────────────────────────────────────────────────────────────────────
# Result types
# ──────────────────────────────────────────────────────────────────────


@dataclass
class IngestionResult:
    rows_total: int = 0
    rows_new: int = 0
    rows_updated: int = 0
    clients_created: int = 0
    contacts_created: int = 0
    contracts_created: int = 0
    contacts_linked: int = 0
    errors: list[str] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


# ──────────────────────────────────────────────────────────────────────
# BD_Client.xlsx — 28 colonnes Odoo (contrats)
# ──────────────────────────────────────────────────────────────────────


# Names of columns used (exact match against export headers)
COL_BD = {
    "account_manager": "Account Manager",
    "client": "Client",
    "ref": "Référence",
    "contract_type": "Type de Contrat/Display Name",
    "status": "Status",
    "start_date": "Start Date",
    "expiration_date": "Expiration Date",
    "raw_label": "Nom complet",
    "contact_name": "Client/Contact/Nom complet",
    "contact_email_norm": "Client/Contact/Email normalisé",
    "contact_email_raw": "Client/Contact/Email",
    "contact_phone": "Client/Contact/Téléphone",
}


def _ffill_columns(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    cols_present = [c for c in cols if c in df.columns]
    if cols_present:
        df[cols_present] = df[cols_present].ffill()
    return df


async def ingest_bd_client(
    db: AsyncSession,
    file_bytes: bytes,
    file_name: str,
    triggered_by: str | None = None,
) -> IngestionResult:
    """Parse + upsert BD_Client.xlsx export.

    The Excel file has many duplicated rows (1 per invoice line), so we
    deduplicate aggressively and use Mongo-style upserts on natural keys
    (clients.name_normalized, contacts.email_normalized, contracts.external_ref).
    """
    result = IngestionResult()
    sha = file_sha256(file_bytes)

    # Idempotence — same file already imported
    existing = await db.execute(
        select(IngestionRun).where(IngestionRun.file_sha256 == sha).limit(1)
    )
    if existing.scalar_one_or_none():
        result.errors.append("Ce fichier a déjà été ingéré (même SHA256). Aucun changement.")
        return result

    run = IngestionRun(
        source_label="BD_Client",
        file_name=file_name,
        file_sha256=sha,
        triggered_by=triggered_by,
    )
    db.add(run)
    await db.flush()

    try:
        df = pd.read_excel(BytesIO(file_bytes), sheet_name=0)
    except Exception as exc:
        run.error = f"Lecture XLSX impossible : {exc}"
        run.finished_at = datetime.now(timezone.utc)
        result.errors.append(run.error)
        return result

    # Forward-fill block-style columns (the export only fills the first row of each block)
    ffill_cols = [
        COL_BD["account_manager"], COL_BD["client"], COL_BD["ref"],
        COL_BD["contract_type"], COL_BD["status"], COL_BD["start_date"],
        COL_BD["expiration_date"], COL_BD["raw_label"],
    ]
    df = _ffill_columns(df, ffill_cols)
    result.rows_total = len(df)

    # ── 1. Distinct clients ──
    clients_seen: dict[str, str] = {}  # name_normalized → client.id
    distinct_clients = (
        df[[COL_BD["client"], COL_BD["account_manager"]]]
        .dropna(subset=[COL_BD["client"]])
        .drop_duplicates(subset=[COL_BD["client"]])
    )
    for _, row in distinct_clients.iterrows():
        name = normalize_name(row[COL_BD["client"]])
        if not name:
            continue
        norm = normalize_client_name(name)
        if norm in clients_seen:
            continue
        client = await _upsert_client(
            db,
            name=name,
            name_normalized=norm,
            account_manager=normalize_name(row.get(COL_BD["account_manager"])) or None,
            source_system=SourceSystem.BD_CLIENT,
            created_counter=result,
        )
        clients_seen[norm] = client.id

    # ── 2. Distinct contacts ──
    contact_cols_present = (
        COL_BD["contact_email_norm"] in df.columns
        or COL_BD["contact_email_raw"] in df.columns
    )
    if contact_cols_present:
        contacts_seen: dict[str, str] = {}  # email_normalized → contact.id
        for _, row in df.iterrows():
            email_raw = row.get(COL_BD["contact_email_norm"]) or row.get(COL_BD["contact_email_raw"])
            email = normalize_email(email_raw)
            if not email or email in contacts_seen:
                continue
            client_norm = normalize_client_name(row.get(COL_BD["client"]) or "")
            client_id = clients_seen.get(client_norm)
            if not client_id:
                continue
            full_name = normalize_name(row.get(COL_BD["contact_name"])) or None
            phone = normalize_name(row.get(COL_BD["contact_phone"])) or None
            contact = await _upsert_contact(
                db,
                client_id=client_id,
                email=email_raw if isinstance(email_raw, str) else email,
                email_normalized=email,
                full_name=full_name,
                phone=phone,
                created_counter=result,
            )
            contacts_seen[email] = contact.id
    else:
        contacts_seen = {}

    # ── 3. Distinct contracts ──
    contracts_seen: dict[str, str] = {}  # external_ref → contract.id
    distinct_contracts = (
        df.dropna(subset=[COL_BD["client"], COL_BD["ref"]])
        .drop_duplicates(subset=[COL_BD["ref"]])
    )
    for _, row in distinct_contracts.iterrows():
        ref = normalize_name(row[COL_BD["ref"]])
        if not ref:
            continue
        client_norm = normalize_client_name(row[COL_BD["client"]])
        client_id = clients_seen.get(client_norm)
        if not client_id:
            continue
        ctype = normalize_name(row.get(COL_BD["contract_type"]))
        contract = await _upsert_contract(
            db,
            client_id=client_id,
            external_ref=ref,
            contract_type=ctype,
            contract_type_norm=_normalize_contract_type(ctype),
            status=parse_status(row.get(COL_BD["status"])),
            source_system=SourceSystem.BD_CLIENT,
            start_date=parse_date(row.get(COL_BD["start_date"])),
            expiration_date=parse_date(row.get(COL_BD["expiration_date"])),
            raw_label=normalize_name(row.get(COL_BD["raw_label"])) or None,
            created_counter=result,
        )
        contracts_seen[ref] = contract.id

    # ── 4. Link contacts → contracts (n-n) ──
    # For each row with both email + ref, ensure the link exists.
    if contracts_seen and contacts_seen:
        existing_links = await db.execute(select(contract_contacts.c.contract_id, contract_contacts.c.contact_id))
        existing = {(r[0], r[1]) for r in existing_links}
        for _, row in df.iterrows():
            email_raw = row.get(COL_BD["contact_email_norm"]) or row.get(COL_BD["contact_email_raw"])
            email = normalize_email(email_raw)
            ref = normalize_name(row.get(COL_BD["ref"]))
            if not email or not ref:
                continue
            contact_id = contacts_seen.get(email)
            contract_id = contracts_seen.get(ref)
            if contact_id and contract_id and (contract_id, contact_id) not in existing:
                await db.execute(
                    contract_contacts.insert().values(
                        contract_id=contract_id, contact_id=contact_id
                    )
                )
                existing.add((contract_id, contact_id))
                result.contacts_linked += 1

    # ── Finalize run ──
    run.rows_total = result.rows_total
    run.rows_new = result.rows_new
    run.rows_updated = result.rows_updated
    run.errors = result.errors
    run.summary = {
        "clients_created": result.clients_created,
        "contacts_created": result.contacts_created,
        "contracts_created": result.contracts_created,
        "contacts_linked": result.contacts_linked,
    }
    run.finished_at = datetime.now(timezone.utc)
    result.summary = run.summary
    return result


# ──────────────────────────────────────────────────────────────────────
# Base_Clients_RUN_SERVICES.xlsx — 6 colonnes (services RUN)
# ──────────────────────────────────────────────────────────────────────


COL_RUN = {
    "client": "Client",
    "projet": "Projet",
    "first_name": "Prénom",
    "last_name": "Nom",
    "phone": "Tél",
    "email": "Email",
}

# Match Pxxxx in 'Site web (P3297/P3296)' or 'P3333_Al_Baraka_Bank_Maintenance' or just 'P2333'
_PROJECT_REF_RE = re.compile(r"\bP\d{2,5}\b", re.IGNORECASE)


def extract_project_refs(raw: str | None) -> list[str]:
    """Pull all Pxxxx references from a project label."""
    if not raw:
        return []
    matches = _PROJECT_REF_RE.findall(str(raw))
    return [m.upper() for m in matches]


async def ingest_run_services(
    db: AsyncSession,
    file_bytes: bytes,
    file_name: str,
    triggered_by: str | None = None,
) -> IngestionResult:
    result = IngestionResult()
    sha = file_sha256(file_bytes)

    existing = await db.execute(
        select(IngestionRun).where(IngestionRun.file_sha256 == sha).limit(1)
    )
    if existing.scalar_one_or_none():
        result.errors.append("Ce fichier a déjà été ingéré (même SHA256). Aucun changement.")
        return result

    run = IngestionRun(
        source_label="RUN_SERVICES",
        file_name=file_name,
        file_sha256=sha,
        triggered_by=triggered_by,
    )
    db.add(run)
    await db.flush()

    try:
        df = pd.read_excel(BytesIO(file_bytes), sheet_name=0)
    except Exception as exc:
        run.error = f"Lecture XLSX impossible : {exc}"
        run.finished_at = datetime.now(timezone.utc)
        result.errors.append(run.error)
        return result

    df = _ffill_columns(df, [COL_RUN["client"], COL_RUN["projet"]])
    result.rows_total = len(df)

    # ── 1. Clients + contracts (one synthetic contract per client/Pxxxx pair) ──
    clients_seen: dict[str, str] = {}
    contracts_seen: dict[str, str] = {}
    contacts_seen: dict[str, str] = {}

    for _, row in df.iterrows():
        client_name = normalize_name(row.get(COL_RUN["client"]))
        if not client_name:
            continue
        client_norm = normalize_client_name(client_name)

        # Upsert client
        if client_norm not in clients_seen:
            client = await _upsert_client(
                db,
                name=client_name,
                name_normalized=client_norm,
                account_manager=None,
                source_system=SourceSystem.RUN_SERVICES,
                created_counter=result,
            )
            clients_seen[client_norm] = client.id
        client_id = clients_seen[client_norm]

        # Extract every Pxxxx and upsert one contract per ref
        projet_label = normalize_name(row.get(COL_RUN["projet"]))
        refs = extract_project_refs(projet_label) or [f"RUN_{client_norm[:30]}"]
        for ref in refs:
            if ref in contracts_seen:
                continue
            contract = await _upsert_contract(
                db,
                client_id=client_id,
                external_ref=ref,
                contract_type="RUN Service",
                contract_type_norm="run service",
                status=ContractStatus.IN_PROGRESS,
                source_system=SourceSystem.RUN_SERVICES,
                start_date=None,
                expiration_date=None,
                raw_label=projet_label or None,
                created_counter=result,
            )
            contracts_seen[ref] = contract.id

        # Upsert contact
        email_raw = row.get(COL_RUN["email"])
        email = normalize_email(email_raw)
        if email and email not in contacts_seen:
            first = normalize_name(row.get(COL_RUN["first_name"]))
            last = normalize_name(row.get(COL_RUN["last_name"]))
            full = f"{first} {last}".strip() or None
            phone = normalize_name(row.get(COL_RUN["phone"])) or None
            contact = await _upsert_contact(
                db,
                client_id=client_id,
                email=str(email_raw) if email_raw else email,
                email_normalized=email,
                full_name=full,
                first_name=first or None,
                last_name=last or None,
                phone=phone,
                created_counter=result,
            )
            contacts_seen[email] = contact.id

        # Link contact ↔ each contract
        if email and email in contacts_seen:
            contact_id = contacts_seen[email]
            for ref in refs:
                contract_id = contracts_seen[ref]
                exists = await db.execute(
                    select(contract_contacts).where(
                        contract_contacts.c.contract_id == contract_id,
                        contract_contacts.c.contact_id == contact_id,
                    )
                )
                if not exists.first():
                    await db.execute(
                        contract_contacts.insert().values(
                            contract_id=contract_id, contact_id=contact_id
                        )
                    )
                    result.contacts_linked += 1

    run.rows_total = result.rows_total
    run.rows_new = result.rows_new
    run.errors = result.errors
    run.summary = {
        "clients_created": result.clients_created,
        "contacts_created": result.contacts_created,
        "contracts_created": result.contracts_created,
        "contacts_linked": result.contacts_linked,
    }
    run.finished_at = datetime.now(timezone.utc)
    result.summary = run.summary
    return result


# ──────────────────────────────────────────────────────────────────────
# Internal upsert helpers
# ──────────────────────────────────────────────────────────────────────


async def _upsert_client(
    db: AsyncSession,
    *,
    name: str,
    name_normalized: str,
    account_manager: str | None,
    source_system: SourceSystem,
    created_counter: IngestionResult,
) -> Client:
    res = await db.execute(select(Client).where(Client.name_normalized == name_normalized))
    client = res.scalar_one_or_none()
    if client:
        # Add this source if not yet recorded
        sources = list(client.source_systems or [])
        if source_system.value not in sources:
            sources.append(source_system.value)
            client.source_systems = sources
        if account_manager and not client.account_manager:
            client.account_manager = account_manager
        return client
    client = Client(
        name=name,
        name_normalized=name_normalized,
        account_manager=account_manager,
        source_systems=[source_system.value],
    )
    db.add(client)
    await db.flush()
    created_counter.clients_created += 1
    return client


async def _upsert_contact(
    db: AsyncSession,
    *,
    client_id: str,
    email: str,
    email_normalized: str,
    full_name: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
    phone: str | None = None,
    created_counter: IngestionResult,
) -> Contact:
    res = await db.execute(select(Contact).where(Contact.email_normalized == email_normalized))
    contact = res.scalar_one_or_none()
    if contact:
        if full_name and (not contact.full_name or len(full_name) > len(contact.full_name)):
            contact.full_name = full_name
        if first_name and not contact.first_name:
            contact.first_name = first_name
        if last_name and not contact.last_name:
            contact.last_name = last_name
        if phone and not contact.phone:
            contact.phone = phone
        return contact
    detected_lang = detect_language_from_email(email_normalized)
    contact = Contact(
        client_id=client_id,
        email=email,
        email_normalized=email_normalized,
        full_name=full_name,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        language=Language.FR if detected_lang == "fr" else Language.EN,
        language_source="auto",
    )
    db.add(contact)
    await db.flush()
    created_counter.contacts_created += 1
    return contact


async def _upsert_contract(
    db: AsyncSession,
    *,
    client_id: str,
    external_ref: str,
    contract_type: str,
    contract_type_norm: str,
    status: ContractStatus,
    source_system: SourceSystem,
    start_date: date | None,
    expiration_date: date | None,
    raw_label: str | None,
    created_counter: IngestionResult,
) -> Contract:
    res = await db.execute(select(Contract).where(Contract.external_ref == external_ref))
    contract = res.scalar_one_or_none()
    if contract:
        # Update mutable fields
        contract.status = status
        if expiration_date:
            contract.expiration_date = expiration_date
        if start_date:
            contract.start_date = start_date
        if contract_type and contract.contract_type != contract_type:
            contract.contract_type = contract_type
            contract.contract_type_norm = contract_type_norm
        return contract
    contract = Contract(
        client_id=client_id,
        external_ref=external_ref,
        contract_type=contract_type or "",
        contract_type_norm=contract_type_norm or "",
        status=status,
        source_system=source_system,
        start_date=start_date,
        expiration_date=expiration_date,
        raw_label=raw_label,
    )
    db.add(contract)
    await db.flush()
    created_counter.contracts_created += 1
    return contract


def _normalize_contract_type(raw: str | None) -> str:
    """Same as matcher.normalize_contract_type — see app/services/matcher.py."""
    from app.services.matcher import normalize_contract_type
    return normalize_contract_type(raw)
