"""Mastery scoring — ported from DeepTutor (Apache-2.0).

Ported from:
  HKUDS/DeepTutor @ 9fb92e0e84b9c5bebf684438964a3750c2a4ec5d
  deeptutor/learning/mastery.py

The original computes a recency-weighted accuracy with a low-confidence
cap so a single lucky answer cannot "master" a knowledge point. The port
keeps the weights, the cap and the semantics byte-for-byte; callers map
EduMind's `skill_scores` / mock-attempt feedback onto the correctness list.

License: Apache License 2.0 — © DeepTutor Authors (HKUDS). Notice preserved
in docs/OPEN_SOURCE_ATTRIBUTIONS.md.
"""

# Recency weights for the most recent attempts (oldest -> newest). Newer
# attempts count more, so recovery after early mistakes is rewarded.
_RECENCY_WEIGHTS: tuple[float, ...] = (0.5, 0.7, 0.85, 0.95, 1.0)

# Mastery cannot exceed this until enough attempts accumulate, so one or two
# correct answers cannot declare a point "mastered".
_CONFIDENCE_CAP: dict[int, float] = {1: 0.5, 2: 0.8}


def compute_mastery(correctness: list) -> float:
    """Return a 0..1 mastery score from a knowledge point's attempt outcomes.

    Args:
        correctness: per-attempt correctness or bounded partial credit, chronologically.
    """
    if not correctness:
        return 0.0
    recent = correctness[-len(_RECENCY_WEIGHTS):]
    weights = _RECENCY_WEIGHTS[-len(recent):]
    score = sum(
        w * max(0.0, min(1.0, float(c))) for c, w in zip(recent, weights, strict=True)
    ) / sum(weights)
    return min(score, _CONFIDENCE_CAP.get(len(recent), 1.0))


__all__ = ["compute_mastery"]
