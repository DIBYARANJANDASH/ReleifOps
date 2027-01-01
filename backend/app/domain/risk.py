"""Deterministic incident priority."""

from app.domain import risk_rules_v1 as rules
from app.domain.enums import PriorityBand, Urgency
from app.schemas.risk import FactorContribution, RiskAssessmentResult, RiskFactors

_RANK = [PriorityBand.LOW, PriorityBand.MEDIUM, PriorityBand.HIGH, PriorityBand.CRITICAL]


def _people_points(count: int) -> int:
    return next(points for minimum, points in rules.PEOPLE_AFFECTED_POINTS if count >= minimum)


def assess_risk(factors: RiskFactors) -> RiskAssessmentResult:
    scored: list[tuple[str, object, int | None]] = [
        (
            "people_affected",
            factors.people_affected,
            None if factors.people_affected is None else _people_points(factors.people_affected),
        ),
        (
            "urgency",
            factors.urgency,
            None if factors.urgency is None else rules.URGENCY_POINTS[factors.urgency],
        ),
        (
            "infrastructure_damage",
            factors.damage,
            None if factors.damage is None else rules.DAMAGE_POINTS[factors.damage],
        ),
        (
            "access_constraint",
            factors.access,
            None if factors.access is None else rules.ACCESS_POINTS[factors.access],
        ),
    ]
    contributions = [
        FactorContribution(factor=name, value=str(value), points=points)
        for name, value, points in scored
        if points is not None
    ]
    missing = [name for name, _, points in scored if points is None]
    score = sum(c.points for c in contributions)
    floor_applied = False

    if not contributions:
        band = PriorityBand.UNASSESSED
    else:
        band = next(band for minimum, band in rules.BANDS if score >= minimum)
        floor = rules.LIFE_THREATENING_FLOOR
        if factors.urgency is Urgency.LIFE_THREATENING and _RANK.index(band) < _RANK.index(floor):
            band, floor_applied = floor, True

    # Verification status is reported next to the band and deliberately does not change it.
    return RiskAssessmentResult(
        score=score,
        band=band,
        contributions=contributions,
        missing_information=missing,
        life_threatening_floor_applied=floor_applied,
        incident_status=factors.incident_status,
        ruleset_version=rules.VERSION,
    )
