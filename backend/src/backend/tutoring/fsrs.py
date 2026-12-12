"""FSRS spaced-repetition scheduler — ported from OpenTutor (MIT License).

Ported from:
  zijinz456/OpenTutor @ 27ddd7de89595fee0cc4a242dac2a1ae4f3fd94f
  apps/api/services/spaced_repetition/fsrs.py (FSRS-5/6, 21 parameters)

The port keeps the FSRS formulas and card lifecycle identical:
initial/difficulty/stability/retrievability, same-day review handling,
hard penalty / easy bonus, forgetting-cost and review scheduling.
`libs.datetime_utils.as_utc` is replaced by a local helper (no such module
in EduMind); persistence maps onto `skill_scores` rows per concept.

License: MIT — © 2026 Zijin Zhang (OpenTutor), itself derived from
open-spaced-repetition FSRS-4.5/5/6. Notice preserved in
docs/OPEN_SOURCE_ATTRIBUTIONS.md.
"""
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


# FSRS-5/6 default parameters (21 params)
DEFAULT_W = [
    0.4, 0.6, 2.4, 5.8,         # w0-w3: initial stability for each rating
    4.93, 0.94, 0.86, 0.01,     # w4-w7: difficulty parameters
    1.49, 0.14, 0.94,           # w8-w10: stability parameters
    2.18, 0.05, 0.34, 1.26,     # w11-w14: retrievability parameters
    0.29, 2.61,                  # w15-w16: hard penalty / easy bonus
    0.0, 0.0, 0.0,              # w17-w19: same-day review parameters (FSRS-5)
    1.0,                         # w20: forgetting curve decay
]


@dataclass
class FSRSCard:
    """A card in the FSRS system (per learning concept)."""

    difficulty: float = 5.0  # 1-10
    stability: float = 0.0  # days
    reps: int = 0
    lapses: int = 0
    last_review: Optional[datetime] = None
    due: Optional[datetime] = None
    state: str = "new"  # new, learning, review, relearning


@dataclass
class ReviewLog:
    rating: int  # 1-4
    scheduled_days: int
    elapsed_days: int
    state: str
    review_time: datetime


def _initial_stability(rating: int, w: list = DEFAULT_W) -> float:
    return max(w[rating - 1], 0.1)


def _initial_difficulty(rating: int, w: list = DEFAULT_W) -> float:
    """FSRS-5/6: D0 = w4 - exp(w5 * (G - 1)) + 1."""
    d = w[4] - math.exp(w[5] * (rating - 1)) + 1
    return min(max(d, 1.0), 10.0)


def _next_difficulty(d: float, rating: int, w: list = DEFAULT_W) -> float:
    """FSRS-5/6: linear damping then mean reversion toward D0(4)."""
    delta_d = -w[6] * (rating - 3)
    d_new = d + delta_d * (10 - d) / 9
    d_new = w[7] * _initial_difficulty(4, w) + (1 - w[7]) * d_new
    return min(max(d_new, 1.0), 10.0)


def _next_stability(d: float, s: float, r: float, rating: int, w: list = DEFAULT_W) -> float:
    if rating == 1:  # Again — lapse
        return max(
            w[11] * pow(d, -w[12]) * (pow(s + 1, w[13]) - 1) * math.exp((1 - r) * w[14]),
            0.1,
        )
    hard_penalty = w[15] if rating == 2 else 1.0
    easy_bonus = w[16] if rating == 4 else 1.0
    new_s = s * (
        1 + math.exp(w[8])
        * (11 - d)
        * pow(s, -w[9])
        * (math.exp((1 - r) * w[10]) - 1)
        * hard_penalty
        * easy_bonus
    )
    return max(new_s, 0.1)


def _same_day_stability(s: float, rating: int, w: list = DEFAULT_W) -> float:
    """FSRS-5: S' = S * exp(w17 * (G - 3 + w18)) * S^(-w19)."""
    if len(w) <= 19 or (w[17] == 0 and w[18] == 0 and w[19] == 0):
        return s
    new_s = s * math.exp(w[17] * (rating - 3 + w[18])) * pow(s, -w[19])
    return max(new_s, 0.1)


def _retrievability(elapsed_days: float, stability: float, w: list = DEFAULT_W) -> float:
    """FSRS-5/6: R(t) = (1 + factor * t / S)^(-decay)."""
    if stability <= 0:
        return 0.0
    decay = w[20] if len(w) > 20 else 1.0
    factor = 9 * decay
    return pow(1 + elapsed_days / (factor * stability), -decay)


def estimate_forgetting_cost(cards: List[FSRSCard], now: Optional[datetime] = None) -> float:
    """Sum of (1 - retrievability) over started cards — knowledge at risk."""
    now = _as_utc(now or datetime.now(timezone.utc))
    cost = 0.0
    for card in cards:
        if card.state == "new" or card.last_review is None:
            continue
        elapsed = (now - _as_utc(card.last_review)).total_seconds() / 86400
        cost += 1 - _retrievability(elapsed, card.stability)
    return round(cost, 3)


def estimate_session_urgency(cards: List[FSRSCard], now: Optional[datetime] = None) -> dict:
    """Session recommendation from forgetting cost + due counts."""
    now = _as_utc(now or datetime.now(timezone.utc))
    due_cards = [c for c in cards if c.due and _as_utc(c.due) <= now]
    cost = estimate_forgetting_cost(cards, now)

    if cost >= 5.0:
        urgency, recommendation = "critical", (
            "Révision immédiate conseillée — risque de perte de connaissances."
        )
    elif cost >= 2.0:
        urgency, recommendation = "high", (
            "Réviser bientôt — plusieurs notions risquent d'être oubliées."
        )
    elif len(due_cards) >= 10:
        urgency, recommendation = "normal", (
            "Bon moment pour une révision — assez de notions pour une séance complète."
        )
    elif len(due_cards) >= 3:
        urgency, recommendation = "low", (
            "Quelques notions à revoir — une révision rapide suffit."
        )
    else:
        urgency, recommendation = "none", "Aucune révision nécessaire pour le moment."

    return {
        "forgetting_cost": cost,
        "urgency": urgency,
        "due_count": len(due_cards),
        "total_cards": len(cards),
        "recommendation": recommendation,
    }


def review_card(
    card: FSRSCard,
    rating: int,
    now: Optional[datetime] = None,
) -> "tuple[FSRSCard, ReviewLog]":
    """Process a review and return updated card + log (OpenTutor port).

    Rating: 1=Again, 2=Hard, 3=Good, 4=Easy.
    """
    if rating not in (1, 2, 3, 4):
        raise ValueError(f"FSRS rating must be 1-4, got {rating!r}")

    now = _as_utc(now or datetime.now(timezone.utc))

    if card.last_review:
        elapsed_days = max((now - _as_utc(card.last_review)).total_seconds() / 86400, 0)
    else:
        elapsed_days = 0

    old_state = card.state

    if card.state == "new" or card.reps == 0:
        # First review
        card.difficulty = _initial_difficulty(rating)
        card.stability = _initial_stability(rating)
        card.state = "learning" if rating < 3 else "review"
    else:
        # Subsequent reviews — compute new values from OLD state before mutating
        r = _retrievability(elapsed_days, card.stability)
        new_d = _next_difficulty(card.difficulty, rating)
        if elapsed_days < 1.0 and card.reps > 0:
            new_s = _same_day_stability(card.stability, rating)
        else:
            new_s = _next_stability(card.difficulty, card.stability, r, rating)
        card.difficulty = new_d
        card.stability = new_s

        if rating == 1:
            card.lapses += 1
            card.state = "relearning"
        else:
            card.state = "review"

    card.reps += 1
    card.last_review = now

    if rating == 1:
        scheduled_days = 1
    elif card.state == "learning":
        scheduled_days = 1
    else:
        scheduled_days = max(1, round(card.stability))

    card.due = now + timedelta(days=scheduled_days)

    log = ReviewLog(
        rating=rating,
        scheduled_days=scheduled_days,
        elapsed_days=round(elapsed_days),
        state=old_state,
        review_time=now,
    )
    return card, log
