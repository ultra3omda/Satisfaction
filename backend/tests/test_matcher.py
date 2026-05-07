"""Tests for the auto-matching engine — the core deterministic logic.

These tests cover the 5 priority rules described in the conception doc, and
validate normalization of the raw Odoo contract types observed in BD_Client.xlsx.
"""
from datetime import date, datetime, timezone

import pytest

from app.models.enums import ContractStatus, Frequency, SourceSystem
from app.services.matcher import (
    DEFAULT_ANNUAL_ANCHORS,
    MatchInput,
    annual_next_send,
    match_contract,
    match_oneshot_delivery,
    normalize_contract_type,
)


class TestNormalize:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("***Webmastering",         "webmastering"),
            ("***Community Management", "community management"),
            ("***Maintenance",          "maintenance"),
            ("***Référencement",        "referencement"),
            ("Contrat cadre",           "contrat cadre"),
            ("webanalytics",            "webanalytics"),
            ("  ***  Webmastering  ",   "webmastering"),
            ("",                        ""),
            (None,                      ""),
        ],
    )
    def test_normalize(self, raw, expected):
        assert normalize_contract_type(raw) == expected


class TestAnnualAnchor:
    def test_anchor_future_in_year(self):
        # On 1 Jan, the 15 Jan anchor is later this same year
        result = annual_next_send("TPL_HOST", date(2026, 1, 1))
        assert result == datetime(2026, 1, 15, tzinfo=timezone.utc)

    def test_anchor_past_in_year_rolls_to_next_year(self):
        # On 16 Jan, the 15 Jan anchor has passed → next year
        result = annual_next_send("TPL_HOST", date(2026, 1, 16))
        assert result == datetime(2027, 1, 15, tzinfo=timezone.utc)

    def test_anchor_run_is_first_of_february(self):
        m, d = DEFAULT_ANNUAL_ANCHORS["TPL_RUN"]
        assert (m, d) == (2, 1)

    def test_anchor_unknown_template_uses_default(self):
        # Should default to (1, 15) — keep system safe for not-yet-configured templates
        result = annual_next_send("TPL_UNKNOWN", date(2026, 6, 1))
        assert result == datetime(2027, 1, 15, tzinfo=timezone.utc)


class TestMatcherRules:
    """The five priority rules of the matcher."""

    def test_rule1_run_services_always_matches_TPL_RUN(self):
        contract = MatchInput(
            external_ref="P3333",
            contract_type="Site web",
            status=ContractStatus.IN_PROGRESS,
            source_system=SourceSystem.RUN_SERVICES,
        )
        result = match_contract(contract, today=date(2026, 5, 7))
        assert result.template_code == "TPL_RUN"
        assert result.frequency == Frequency.YEARLY
        assert result.department_code == "hosting"
        assert result.reason == "matched_run"

    def test_rule2_webmastering_active_routes_to_TPL_HOST(self):
        contract = MatchInput(
            external_ref="P1691",
            contract_type="***Webmastering",
            status=ContractStatus.IN_PROGRESS,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract, today=date(2026, 5, 7))
        assert result.template_code == "TPL_HOST"
        assert result.frequency == Frequency.YEARLY
        assert result.department_code == "hosting"

    def test_rule2_maintenance_active_routes_to_TPL_HOST(self):
        contract = MatchInput(
            external_ref="P3333",
            contract_type="***Maintenance",
            status=ContractStatus.NEW,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == "TPL_HOST"
        assert result.department_code == "hosting"

    def test_rule2_community_management_routes_to_TPL_DIGI(self):
        contract = MatchInput(
            external_ref="P3019",
            contract_type="***Community Management",
            status=ContractStatus.IN_PROGRESS,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == "TPL_DIGI"
        assert result.department_code == "marketing"

    def test_rule2_accompagnement_digital_routes_to_TPL_DIGI(self):
        contract = MatchInput(
            external_ref="P4500",
            contract_type="***Accompagnement digital",
            status=ContractStatus.NEW,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == "TPL_DIGI"
        assert result.department_code == "marketing"

    def test_rule3_contrat_cadre_alone_is_unmatched(self):
        contract = MatchInput(
            external_ref="P9000",
            contract_type="Contrat cadre",
            status=ContractStatus.NEW,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == ""
        assert result.next_send_at is None
        assert result.reason == "unmatched_contrat_cadre"

    def test_rule4_closed_known_type_marked_unmatched_closed(self):
        contract = MatchInput(
            external_ref="P210",
            contract_type="***Référencement",
            status=ContractStatus.CLOSED,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == ""
        assert result.reason == "unmatched_closed"
        assert result.department_code == "marketing"

    def test_rule5_unknown_type_unmatched(self):
        contract = MatchInput(
            external_ref="PXXX",
            contract_type="Unknown weird type",
            status=ContractStatus.IN_PROGRESS,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == ""
        assert result.reason == "unmatched_unknown_type"

    def test_to_renew_status_is_active_for_matching(self):
        contract = MatchInput(
            external_ref="P5000",
            contract_type="***Webmastering",
            status=ContractStatus.TO_RENEW,
            source_system=SourceSystem.BD_CLIENT,
        )
        result = match_contract(contract)
        assert result.template_code == "TPL_HOST"

    def test_run_priority_overrides_contract_type(self):
        # If somehow source=RUN with a Marketing-looking contract type,
        # RUN takes priority (rule 1 first)
        contract = MatchInput(
            external_ref="P9999",
            contract_type="***Community Management",
            status=ContractStatus.IN_PROGRESS,
            source_system=SourceSystem.RUN_SERVICES,
        )
        result = match_contract(contract)
        assert result.template_code == "TPL_RUN"


class TestOneshot:
    def test_oneshot_default_french_template(self):
        result = match_oneshot_delivery(
            project_ref="P3784", delivered_at=date(2026, 3, 10), language_fr=True
        )
        assert result.template_code == "TPL_PROJ_FR"
        assert result.frequency == Frequency.ONESHOT
        # delivered_at + 7 days
        assert result.next_send_at.date() == date(2026, 3, 17)

    def test_oneshot_english_template_when_lang_en(self):
        result = match_oneshot_delivery(
            project_ref="PXXX", delivered_at=date(2026, 3, 10), language_fr=False
        )
        assert result.template_code == "TPL_PROJ_EN"
