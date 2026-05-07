"""Tests for the email body builders — checks the 3 real MEDIANET templates."""
from app.services.email_templates import (
    EmailBuildContext,
    build_contract_email,
    build_email_for_template,
    build_proj_en_email,
    build_proj_fr_email,
)


def _ctx(**over):
    base = dict(
        civility="M.",
        last_name="KHATTECHE",
        first_name="Jaafar",
        project_label="plateformes CILSS ecoagris.cilss.int",
        project_url=None,
        survey_url="https://forms.gle/abc",
        pixel_url="https://api/track/xyz.png",
        unsubscribe_url="https://api/unsubscribe/xyz",
    )
    base.update(over)
    return EmailBuildContext(**base)


def test_proj_fr_uses_correct_greeting():
    s, html, txt = build_proj_fr_email(_ctx(last_name="Dinoke"))
    assert "Bonjour M. Dinoke," in html
    assert "Bonjour M. Dinoke," in txt
    assert "Dans le cadre de l'amélioration des prestations de MEDIANET" in html


def test_proj_fr_includes_project_url_when_provided():
    s, html, _ = build_proj_fr_email(_ctx(project_url="https://example.com"))
    assert "https://example.com" in html


def test_proj_en_uses_english_greeting():
    s, html, txt = build_proj_en_email(_ctx(last_name="KARGBO"))
    assert "Hello Mr. KARGBO," in html
    assert "satisfaction survey" in html.lower()
    assert "Kind regards" in html


def test_contract_fr_uses_continuous_improvement_wording():
    s, html, txt = build_contract_email(_ctx(), lang="fr")
    assert "amélioration continue" in html
    assert "Bonjour M. KHATTECHE," in html


def test_contract_en():
    s, html, _ = build_contract_email(_ctx(last_name="SMITH"), lang="en")
    assert "Hello Mr. SMITH," in html
    assert "continuous improvement" in html


def test_registry_dispatch():
    # TPL_PROJ_FR → French project email
    s, h, _ = build_email_for_template("TPL_PROJ_FR", "fr", _ctx())
    assert "Dans le cadre de l'amélioration des prestations" in h

    # TPL_PROJ_EN → English project email
    s, h, _ = build_email_for_template("TPL_PROJ_EN", "en", _ctx(last_name="JOHNSON"))
    assert "design and development" in h

    # TPL_HOST → contract email
    s, h, _ = build_email_for_template("TPL_HOST", "fr", _ctx())
    assert "amélioration continue" in h

    # TPL_DIGI → contract email
    s, h, _ = build_email_for_template("TPL_DIGI", "fr", _ctx())
    assert "amélioration continue" in h

    # Unknown code falls back to contract style
    s, h, _ = build_email_for_template("TPL_UNKNOWN", "fr", _ctx())
    assert "amélioration continue" in h


def test_no_name_fallback():
    s, h, _ = build_proj_fr_email(_ctx(last_name=None, first_name=None))
    assert "Bonjour," in h
