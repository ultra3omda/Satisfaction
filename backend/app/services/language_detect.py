"""Heuristic language detection — used to assign FR/EN at contact creation."""
from __future__ import annotations


_FR_TLDS = {".tn", ".fr", ".ma", ".dz", ".sn", ".ci", ".be", ".lu", ".ch"}


def detect_language_from_email(email: str | None) -> str:
    """Return 'fr' if the e-mail TLD looks Francophone, else 'en'.

    This is a low-precision filter — chefs de département must be able to
    override the language manually from the contact page.
    """
    if not email:
        return "fr"
    e = email.lower().strip()
    for tld in _FR_TLDS:
        if e.endswith(tld):
            return "fr"
        if tld + "." in e:  # 'foo.com.tn' style
            return "fr"
    # Fallback : .com / .org / .net / .io → assume English
    return "en"
