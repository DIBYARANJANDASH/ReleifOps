from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.db.models import Incident, IncidentReportLink, Report
from app.db.scope import get_scoped
from app.db.session import session_factory
from app.services.errors import NotFound


def report(org, user, **extra):
    return Report(
        organization_id=org.id,
        reporter_id=user.id,
        text="Water rising near the bridge",
        idempotency_key=extra.pop("key", "key-1"),
        **extra,
    )


def incident(org, **extra):
    return Incident(organization_id=org.id, description="Flooding", **extra)


def test_records_are_invisible_to_other_organizations(alpha, beta, db):
    row = incident(alpha[0])
    db.add(row)
    db.commit()
    assert get_scoped(db, Incident, alpha[0].id, row.id).id == row.id
    with pytest.raises(NotFound):
        get_scoped(db, Incident, beta[0].id, row.id)


def test_database_refuses_a_cross_organization_link(alpha, beta, db):
    theirs, mine = report(*beta), incident(alpha[0])
    db.add_all([theirs, mine])
    db.commit()
    db.add(
        IncidentReportLink(
            organization_id=alpha[0].id, incident_id=mine.id, report_id=theirs.id
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_database_refuses_a_reporter_from_another_organization(alpha, beta, db):
    db.add(report(alpha[0], beta[1]))
    with pytest.raises(IntegrityError):
        db.commit()


def test_idempotency_key_is_unique_per_organization(alpha, beta, db):
    db.add_all([report(*alpha), report(*beta)])
    db.commit()
    db.add(report(*alpha))
    with pytest.raises(IntegrityError):
        db.commit()


@pytest.mark.parametrize("bad", [{"status": "dispatched"}, {"people_affected": -1}])
def test_database_refuses_invalid_values(alpha, db, bad):
    db.add(incident(alpha[0], **bad))
    with pytest.raises(IntegrityError):
        db.commit()


def test_spatial_search_uses_metres(alpha, db):
    db.add_all(
        [
            report(*alpha, location="SRID=4326;POINT(85.824 20.296)", key="near"),
            report(*alpha, location="SRID=4326;POINT(85.824 20.396)", key="far"),
        ]
    )
    db.commit()
    here = func.ST_GeogFromText("SRID=4326;POINT(85.824 20.300)")
    found = db.scalars(
        select(Report.idempotency_key).where(func.ST_DWithin(Report.location, here, 5_000))
    ).all()
    assert found == ["near"]


def test_concurrent_incident_edits_are_detected(alpha, db):
    row = incident(alpha[0], observed_at=datetime.now(UTC))
    db.add(row)
    db.commit()
    with session_factory()() as other:
        other.get_one(Incident, row.id).description = "Changed elsewhere"
        other.commit()
    row.description = "My stale edit"
    with pytest.raises(StaleDataError):
        db.commit()


def test_migrations_match_the_models_and_reverse_cleanly(alembic_config):
    command.check(alembic_config)  # raises if the models have unmigrated changes
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)
