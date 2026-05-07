"""Tests for the response_upload service — pure parsing logic, no DB required."""
from app.services.response_upload import (
    _normalize_email,
    _norm_col,
    _parse_timestamp,
    _EMAIL_COLS,
    _CLIENT_ID_COLS,
)
from datetime import datetime, timezone


def test_normalize_email_strips_and_lowers():
    assert _normalize_email(" Foo@Bar.COM ") == "foo@bar.com"
    assert _normalize_email("not-an-email") is None
    assert _normalize_email(None) is None


def test_norm_col_lowercases_and_strips():
    assert _norm_col("  Adresse e-mail  ") == "adresse e-mail"
    assert _norm_col("Email Address") == "email address"


def test_email_cols_recognized():
    # Headers from the rar files
    headers = {
        "Adresse e-mail": True,        # TPL_PROJ_FR / TPL_HOST / TPL_DIGI
        "Adresse e-mail 2": True,      # TPL_HOST
        "Email address": True,         # TPL_PROJ_EN
    }
    for h in headers:
        assert _norm_col(h) in _EMAIL_COLS, f"missed: {h}"


def test_client_id_recognized_for_run_template():
    assert "client_id" in _CLIENT_ID_COLS


def test_parse_timestamp_handles_strings():
    ts = _parse_timestamp("2025-03-15 14:30:00")
    assert ts.year == 2025 and ts.month == 3 and ts.tzinfo is not None


def test_parse_timestamp_falls_back_on_invalid():
    ts = _parse_timestamp("not a date")
    assert ts.tzinfo is not None
    assert abs((ts - datetime.now(timezone.utc)).total_seconds()) < 5
