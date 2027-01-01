"""Risk ruleset v1.

PLACEHOLDER WEIGHTS: not reviewed by a disaster-response specialist.
Never edit a released ruleset in place; add a new version so old assessments stay explainable.
"""

from app.domain.enums import AccessConstraint, DamageLevel, PriorityBand, Urgency

VERSION = "v1"

# (minimum people affected, points), highest first
PEOPLE_AFFECTED_POINTS = ((1000, 4), (100, 3), (10, 2), (1, 1), (0, 0))

URGENCY_POINTS = {
    Urgency.LOW: 0,
    Urgency.MODERATE: 1,
    Urgency.HIGH: 2,
    Urgency.LIFE_THREATENING: 4,
}

DAMAGE_POINTS = {
    DamageLevel.NONE: 0,
    DamageLevel.MINOR: 1,
    DamageLevel.MAJOR: 2,
    DamageLevel.DESTROYED: 3,
}

ACCESS_POINTS = {
    AccessConstraint.NONE: 0,
    AccessConstraint.LIMITED: 1,
    AccessConstraint.CUT_OFF: 2,
}

# (minimum score, band), highest first
BANDS = ((8, PriorityBand.CRITICAL), (5, PriorityBand.HIGH), (3, PriorityBand.MEDIUM),
         (0, PriorityBand.LOW))

# A life-threatening report is never ranked below this band, whatever else is unknown.
LIFE_THREATENING_FLOOR = PriorityBand.HIGH
