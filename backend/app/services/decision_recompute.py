"""Recompute survey_decisions from current contracts.

Called after each ingestion (or manually). Creates / updates / closes the
decision rows according to the matcher logic.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.contract import Contract
from app.models.enums import DecisionStatus
from app.models.survey import SurveyDecision, SurveyTemplate
from app.services.matcher import MatchInput, match_contract

logger = logging.getLogger(__name__)


async def recompute_decisions(db: AsyncSession) -> dict[str, int]:
    """Iterate over all active contracts and rebuild survey_decisions."""
    stats = {"created": 0, "updated": 0, "unmatched": 0, "closed": 0}

    contracts_res = await db.execute(select(Contract).where(Contract.active.is_(True)))
    contracts = list(contracts_res.scalars())

    # Index existing templates by code
    tmpl_res = await db.execute(select(SurveyTemplate).where(SurveyTemplate.active.is_(True)))
    templates_by_code = {t.code: t for t in tmpl_res.scalars()}

    for contract in contracts:
        match_input = MatchInput(
            external_ref=contract.external_ref,
            contract_type=contract.contract_type or "",
            status=contract.status,
            source_system=contract.source_system,
            expiration_date=contract.expiration_date,
        )
        result = match_contract(match_input)

        if not result.template_code:
            stats["unmatched"] += 1
            continue

        template = templates_by_code.get(result.template_code)
        if not template:
            logger.info(
                "skip contract %s — template %s not configured",
                contract.external_ref, result.template_code,
            )
            stats["unmatched"] += 1
            continue

        # Update or create decision
        existing_res = await db.execute(
            select(SurveyDecision).where(
                SurveyDecision.contract_id == contract.id,
                SurveyDecision.template_id == template.id,
            )
        )
        decision = existing_res.scalar_one_or_none()

        if decision is None:
            decision = SurveyDecision(
                contract_id=contract.id,
                template_id=template.id,
                frequency=result.frequency,
                next_send_at=result.next_send_at,
                status=DecisionStatus.PENDING,
                reason_code=result.reason,
            )
            db.add(decision)
            stats["created"] += 1
        else:
            decision.frequency = result.frequency
            if decision.status not in (DecisionStatus.DONE, DecisionStatus.PAUSED):
                decision.next_send_at = result.next_send_at
            decision.reason_code = result.reason
            stats["updated"] += 1

        if contract.department_code != result.department_code:
            contract.department_code = result.department_code

    return stats
