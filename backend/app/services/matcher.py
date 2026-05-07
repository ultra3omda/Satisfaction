"""Moteur d'auto-matching client ↔ enquête.

Pour chaque contrat (BD_Client) ou projet RUN (Base_Clients_RUN_SERVICES),
détermine le template d'enquête à utiliser, la fréquence et la prochaine
date d'envoi. C'est de la logique pure et déterministe — facile à tester.

Référentiel par défaut : le mapping est aussi stocké en base
(contract_type_mappings) et peut être édité dans l'UI admin.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timezone

from app.models.enums import ContractStatus, Frequency, SourceSystem

# ──────────────────────────────────────────────────────────────────────
# Référentiel par défaut — observé sur les exports Odoo MEDIANET
# (BD_Client.xlsx + Base_Clients_RUN_SERVICES.xlsx)
# ──────────────────────────────────────────────────────────────────────

# Map normalized contract type → department code
DEFAULT_CONTRACT_TYPE_TO_DEPT: dict[str, str | None] = {
    "webmastering":           "hosting",
    "maintenance":            "hosting",
    "community management":   "marketing",
    "accompagnement digital": "marketing",
    "referencement":          "marketing",
    "webanalytics":           "marketing",
    "contrat cadre":          None,  # cas mixte — laissé aux contrats fils
}

# Map department → default template code (FR)
DEFAULT_DEPT_TO_TEMPLATE_FR: dict[str, str] = {
    "hosting":       "TPL_HOST",
    "marketing":     "TPL_DIGI",
    "developpement": "TPL_PROJ_FR",
}

# Annual anchor (month, day) per template — when to send each year
DEFAULT_ANNUAL_ANCHORS: dict[str, tuple[int, int]] = {
    "TPL_HOST": (1, 15),  # 15 janvier
    "TPL_DIGI": (1, 15),
    "TPL_RUN":  (2, 1),   # 1er février
}

# Active statuses — only these contracts are eligible for periodic surveys
ACTIVE_STATUSES = {ContractStatus.NEW, ContractStatus.IN_PROGRESS, ContractStatus.TO_RENEW}


# ──────────────────────────────────────────────────────────────────────
# Types
# ──────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MatchInput:
    """Minimal data needed by the matcher — built from a Contract."""

    external_ref: str
    contract_type: str
    status: ContractStatus
    source_system: SourceSystem
    expiration_date: date | None = None


@dataclass(frozen=True)
class MatchResult:
    template_code: str
    frequency: Frequency
    next_send_at: datetime | None
    department_code: str | None
    reason: str  # 'matched_run' | 'matched_dept' | 'oneshot_delivery' | 'unmatched_*'


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────


def normalize_contract_type(raw: str | None) -> str:
    """Strip leading asterisks (Odoo prefixes) + fold accents + lower + trim.

    '***Webmastering   ' → 'webmastering'
    '***Référencement' → 'referencement'
    'Community Management' → 'community management'
    """
    if not raw:
        return ""
    s = str(raw)
    while s and not s[0].isalnum():
        s = s[1:]
    # Unicode-fold accents : é→e, à→a, ç→c …
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.strip().lower()


def annual_next_send(template_code: str, today: date) -> datetime:
    """Compute the next annual anchor date for a given template, in UTC."""
    m, d = DEFAULT_ANNUAL_ANCHORS.get(template_code, (1, 15))
    candidate = date(today.year, m, d)
    if candidate <= today:
        candidate = date(today.year + 1, m, d)
    return datetime.combine(candidate, time.min, tzinfo=timezone.utc)


# ──────────────────────────────────────────────────────────────────────
# Main matcher
# ──────────────────────────────────────────────────────────────────────


def match_contract(
    contract: MatchInput,
    today: date | None = None,
    contract_type_to_dept: dict[str, str | None] | None = None,
    dept_to_template_fr: dict[str, str] | None = None,
) -> MatchResult:
    """Apply the matching rules in priority order.

    Rule 1 — RUN_SERVICES source → TPL_RUN (annual)
    Rule 2 — Active contract + known type → department template (annual)
    Rule 3 — 'Contrat cadre' alone → no decision (handled by child contracts)
    Rule 4 — Closed contract (no contract type matched) → unmatched_closed
    Rule 5 — Anything else → unmatched
    """
    today = today or date.today()
    type_map = contract_type_to_dept or DEFAULT_CONTRACT_TYPE_TO_DEPT
    tmpl_map = dept_to_template_fr or DEFAULT_DEPT_TO_TEMPLATE_FR

    # --- Rule 1 : RUN ---
    if contract.source_system == SourceSystem.RUN_SERVICES:
        return MatchResult(
            template_code="TPL_RUN",
            frequency=Frequency.YEARLY,
            next_send_at=annual_next_send("TPL_RUN", today),
            department_code="hosting",
            reason="matched_run",
        )

    # --- Rule 2 : type → department → template ---
    norm = normalize_contract_type(contract.contract_type)
    dept = type_map.get(norm) if norm else None

    if dept and contract.status in ACTIVE_STATUSES:
        tmpl = tmpl_map.get(dept)
        if tmpl:
            return MatchResult(
                template_code=tmpl,
                frequency=Frequency.YEARLY,
                next_send_at=annual_next_send(tmpl, today),
                department_code=dept,
                reason="matched_dept",
            )

    # --- Rule 3 : Contrat cadre seul → pas de décision ---
    if norm == "contrat cadre":
        return MatchResult("", Frequency.ONESHOT, None, None, "unmatched_contrat_cadre")

    # --- Rule 4 : type connu mais contrat fermé ---
    if dept is not None and contract.status == ContractStatus.CLOSED:
        return MatchResult("", Frequency.ONESHOT, None, dept, "unmatched_closed")

    # --- Rule 5 : aucun match ---
    return MatchResult("", Frequency.ONESHOT, None, None, "unmatched_unknown_type")


def match_oneshot_delivery(
    project_ref: str,
    delivered_at: date,
    language_fr: bool = True,
    courtesy_delay_days: int = 7,
) -> MatchResult:
    """Build a one-shot decision for a project that's just been delivered.

    Triggered when a developer/admin clicks 'Lancer enquête' on a project page
    or when an Odoo project transitions to stage='done' (mode C ingestion).
    """
    from datetime import timedelta

    next_send = datetime.combine(
        delivered_at + timedelta(days=courtesy_delay_days),
        time.min,
        tzinfo=timezone.utc,
    )
    return MatchResult(
        template_code="TPL_PROJ_FR" if language_fr else "TPL_PROJ_EN",
        frequency=Frequency.ONESHOT,
        next_send_at=next_send,
        department_code="developpement",
        reason="oneshot_delivery",
    )
