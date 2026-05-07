"""Compute a normalised 0-10 score from a Google Form response payload.

Heuristic : pour chaque réponse numérique d'échelle (1-5 ou 1-10), prendre la
valeur ; pour les NPS (recommandation), garder de côté ; calculer la moyenne
des notes et la rapporter sur 10. Le NPS reste calculable séparément.

Cette logique est volontairement simple — elle peut être enrichie par template
en regardant template.question_map (type='scale_1_5' | 'nps' | 'free_text').
"""
from __future__ import annotations

import re

_NUMBER_RE = re.compile(r"^-?\d+(\.\d+)?$")


def _coerce_score(value: object) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if not _NUMBER_RE.match(s):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def compute_score(answers: dict[str, object]) -> float | None:
    """Average of numeric answers, normalised to 0-10.

    - Si toutes les valeurs sont entre 0 et 5 → multiplier par 2 (échelle 1-5 → 0-10)
    - Si toutes les valeurs sont entre 0 et 10 → tel quel
    - Si mix → on prend tel quel et on tronque à 10
    """
    numeric = [s for s in (_coerce_score(v) for v in answers.values()) if s is not None]
    if not numeric:
        return None
    avg = sum(numeric) / len(numeric)
    if max(numeric) <= 5:
        return min(avg * 2.0, 10.0)
    return min(avg, 10.0)


def compute_nps(answers: dict[str, object], nps_entry_ids: list[str]) -> float | None:
    """NPS = %(promoters ≥ 9) − %(detractors ≤ 6) — only if scale 0-10."""
    scores = [s for s in (_coerce_score(answers.get(e)) for e in nps_entry_ids) if s is not None]
    if not scores:
        return None
    promoters = sum(1 for s in scores if s >= 9)
    detractors = sum(1 for s in scores if s <= 6)
    n = len(scores)
    return round(((promoters - detractors) / n) * 100, 1)
