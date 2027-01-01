from app.domain.enums import (
    AccessConstraint,
    DamageLevel,
    IncidentStatus,
    PriorityBand,
    Urgency,
)
from app.domain.risk import assess_risk
from app.schemas.risk import RiskFactors


def factors(**kwargs):
    return RiskFactors(**{"incident_status": IncidentStatus.UNVERIFIED, **kwargs})


def test_contributions_add_up_and_are_versioned():
    result = assess_risk(
        factors(
            people_affected=150,
            urgency=Urgency.HIGH,
            damage=DamageLevel.DESTROYED,
            access=AccessConstraint.CUT_OFF,
        )
    )
    assert result.score == 10 == sum(c.points for c in result.contributions)
    assert result.band is PriorityBand.CRITICAL
    assert result.missing_information == []
    assert result.ruleset_version == "v1"


def test_nothing_known_is_unassessed_not_low():
    result = assess_risk(factors())
    assert result.band is PriorityBand.UNASSESSED
    assert len(result.missing_information) == 4


def test_zero_is_a_known_value():
    result = assess_risk(factors(people_affected=0))
    assert result.band is PriorityBand.LOW
    assert "people_affected" not in result.missing_information


def test_life_threatening_floor():
    result = assess_risk(factors(urgency=Urgency.LIFE_THREATENING))
    assert result.band is PriorityBand.HIGH
    assert result.life_threatening_floor_applied


def test_verification_status_does_not_change_the_band():
    bands = {
        assess_risk(factors(incident_status=status, urgency=Urgency.HIGH, people_affected=20)).band
        for status in IncidentStatus
    }
    assert len(bands) == 1
