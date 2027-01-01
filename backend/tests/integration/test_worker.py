from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.config import get_settings
from app.db.models import Job, Report
from app.db.session import session_factory
from app.providers.llm import FakeLLM
from app.providers.storage import LocalStorage
from app.services.reports import INTAKE_JOB
from app.worker.intake import make_intake_handler
from app.worker.queue import claim_next, run_one

from .test_reports import people, submit  # noqa: F401  fixture reuse


def handle_intake(db, claim):
    settings = get_settings()
    make_intake_handler(FakeLLM(), LocalStorage(settings.storage_dir), settings)(db, claim)


HANDLERS = {INTAKE_JOB: handle_intake}


def run(handlers=HANDLERS):
    return run_one(session_factory(), handlers, get_settings())


def state(db):
    db.expire_all()
    job = db.scalar(select(Job))
    return job.status, job.attempts, db.scalar(select(Report.status))


def make_due(db):
    db.execute(update(Job).values(run_after=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()


def broken(db, claim):
    handle_intake(db, claim)  # the unfinished work must be rolled back
    raise TimeoutError("report text must not be stored: bridge")


@pytest.fixture
def queued(people, db):  # noqa: F811
    assert submit(people["vera"]).status_code == 201
    return db


def test_intake_sends_the_report_to_review(queued):
    assert run() is True
    assert state(queued) == ("succeeded", 1, "needs_review")
    assert run() is False


def test_running_the_job_again_changes_nothing(queued):
    run()
    queued.execute(update(Job).values(status="queued"))
    make_due(queued)
    assert run() is True
    assert state(queued) == ("succeeded", 2, "needs_review")


def test_failure_is_retried_later_then_given_up(queued):
    handlers = {INTAKE_JOB: broken}
    run(handlers)
    assert state(queued) == ("queued", 1, "processing")
    assert run(handlers) is False  # waiting for the backoff
    for _ in range(2):
        make_due(queued)
        run(handlers)
    assert state(queued) == ("failed", 3, "failed")
    assert queued.scalar(select(Job.last_error)) == "TimeoutError"


def test_crashed_worker_lease_is_recovered(queued):
    with session_factory()() as db:
        assert claim_next(db, get_settings()).attempt == 1  # then the process "dies"
    assert run() is False
    make_due(queued)
    assert run() is True
    assert state(queued) == ("succeeded", 2, "needs_review")


def test_job_that_keeps_crashing_the_worker_is_given_up(queued):
    queued.execute(update(Job).values(status="running", attempts=3))
    make_due(queued)
    assert run() is False
    assert state(queued) == ("failed", 3, "failed")


def test_a_worker_that_lost_its_lease_cannot_overwrite_the_result(queued):
    def slow(db, claim):
        # Meanwhile the lease runs out and another worker takes the job.
        with session_factory()() as other:
            other.execute(update(Job).values(attempts=claim.attempt + 1))
            other.commit()
        handle_intake(db, claim)

    run({INTAKE_JOB: slow})
    assert state(queued) == ("running", 2, "processing")


def test_two_workers_cannot_claim_the_same_job(queued):
    with session_factory()() as first, session_factory()() as second:
        first.scalar(select(Job).with_for_update())
        assert claim_next(second, get_settings()) is None
