import uuid

import pytest
from sqlalchemy import func, select

from app.db.models import AuditEvent, EvidenceAsset, Job, Report
from app.domain.enums import Role

from .conftest import PASSWORD, client, signed_in

REPORTS = "/api/v1/reports"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture
def people(alpha, beta):
    admin = signed_in("admin@alpha.org")
    for name, role in [
        ("vera", Role.VOLUNTEER),
        ("vik", Role.VOLUNTEER),
        ("cara", Role.COORDINATOR),
    ]:
        response = admin.post(
            "/api/v1/admin/users",
            json={
                "email": f"{name}@alpha.org",
                "display_name": name,
                "password": PASSWORD,
                "roles": [role],
                "reason": "test setup",
            },
        )
        assert response.status_code == 201
    names = {n: signed_in(f"{n}@alpha.org") for n in ("vera", "vik", "cara")}
    return {**names, "outsider": signed_in("admin@beta.org")}


def submit(api, key=None, **body):
    return api.post(
        REPORTS,
        json={"text": "Water is rising near the bridge", **body},
        headers={"Idempotency-Key": key or uuid.uuid4().hex},
    )


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def upload(api, report_id, data=PNG, name="photo.png"):
    return api.post(f"{REPORTS}/{report_id}/evidence", files={"file": (name, data)})


def test_submission_is_stored_as_reported_with_a_job(people, db):
    response = submit(
        people["vera"],
        location={"latitude": 20.296, "longitude": 85.824},
        observed_at="2027-01-01T08:00:00+05:30",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "received"
    assert body["location"] == {"latitude": 20.296, "longitude": 85.824}
    assert count(db, Job) == 1
    assert db.scalar(select(AuditEvent.action).where(AuditEvent.target_type == "report"))


def test_missing_location_stays_unknown(people):
    assert submit(people["vera"]).json()["location"] is None


def test_repeated_submission_creates_one_report(people, db):
    first = submit(people["vera"], key="same-key-1", observed_at="2027-01-01T08:00:00+05:30")
    again = submit(people["vera"], key="same-key-1", observed_at="2027-01-01T02:30:00Z")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert count(db, Report) == count(db, Job) == 1


def test_reused_key_for_other_content_or_person_is_refused(people):
    submit(people["vera"], key="same-key-1")
    assert submit(people["vera"], key="same-key-1", text="Different").status_code == 409
    response = submit(people["vik"], key="same-key-1")
    assert response.status_code == 409
    assert "bridge" not in response.text


@pytest.mark.parametrize(
    "body",
    [
        {"text": ""},
        {"text": "x" * 10_001},
        {"location": {"latitude": 200, "longitude": 0}},
        {"organization_id": str(uuid.uuid4())},
        {"status": "linked"},
    ],
)
def test_malformed_report_is_refused(people, db, body):
    assert submit(people["vera"], **body).status_code == 422
    assert count(db, Report) == 0


def test_idempotency_key_is_required(people):
    assert people["vera"].post(REPORTS, json={"text": "flood"}).status_code == 422
    assert submit(people["vera"], key="bad key!").status_code == 422


def test_oversized_request_is_refused_even_without_a_length_header(people):
    def stream():
        for _ in range(40):
            yield b"x" * 8192

    assert submit(people["vera"], text="x" * 200_000).status_code == 413
    response = people["vera"].post(REPORTS, content=stream())
    assert response.status_code == 413


def test_long_report_in_a_non_latin_script_fits(people):
    assert submit(people["vera"], text="ବ" * 10_000).status_code == 201


def test_anonymous_and_missing_csrf_are_refused(people):
    assert submit(client()).status_code == 401
    del people["vera"].headers["X-CSRF-Token"]
    assert submit(people["vera"]).status_code == 403


def test_report_visibility(people):
    report_id = submit(people["vera"]).json()["id"]
    for name, status in [("vera", 200), ("cara", 200), ("vik", 404), ("outsider", 404)]:
        assert people[name].get(f"{REPORTS}/{report_id}").status_code == status, name
    assert len(people["cara"].get(REPORTS).json()) == 1
    assert people["vik"].get(REPORTS).json() == []
    assert people["outsider"].get(REPORTS).json() == []
    assert people["cara"].get(REPORTS, params={"status": "rejected"}).json() == []


def test_evidence_upload_and_download(people, db, evidence_dir):
    report_id = submit(people["vera"]).json()["id"]
    response = upload(people["vera"], report_id, name="../../evil.exe")
    assert response.status_code == 201, response.text
    asset = response.json()
    assert asset["content_type"] == "image/png"
    [stored] = [p for p in evidence_dir.rglob("*") if p.is_file()]
    assert stored.suffix == ".png" and "evil" not in str(stored)

    download = people["cara"].get(f"/api/v1/evidence/{asset['id']}")
    assert download.content == PNG
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["x-content-type-options"] == "nosniff"
    for name in ("vik", "outsider"):
        assert people[name].get(f"/api/v1/evidence/{asset['id']}").status_code == 404
    assert people["vera"].get(f"{REPORTS}/{report_id}").json()["evidence"] == [asset]


def test_only_the_reporter_or_a_reviewer_may_add_evidence(people):
    report_id = submit(people["vera"]).json()["id"]
    assert upload(people["vik"], report_id).status_code == 404
    assert upload(people["outsider"], report_id).status_code == 404
    assert upload(people["cara"], report_id).status_code == 201


def test_repeated_upload_is_stored_once(people, db):
    report_id = submit(people["vera"]).json()["id"]
    first, again = upload(people["vera"], report_id), upload(people["vera"], report_id)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]
    assert count(db, EvidenceAsset) == 1


@pytest.mark.parametrize(
    "data",
    [b"", b"MZ\x90\x00\x03", b"<html><script>alert(1)</script>", b"GIF89a\x01\x00"],
)
def test_disallowed_file_types_are_refused(people, data):
    report_id = submit(people["vera"]).json()["id"]
    assert upload(people["vera"], report_id, data, "photo.png").status_code == 415


def test_file_size_and_count_limits(people, monkeypatch):
    from app.config import get_settings

    report_id = submit(people["vera"]).json()["id"]
    monkeypatch.setattr(get_settings(), "max_evidence_bytes", 100)
    monkeypatch.setattr(get_settings(), "max_evidence_per_report", 1)
    assert upload(people["vera"], report_id, PNG + b"0" * 100).status_code == 413
    assert upload(people["vera"], report_id).status_code == 201
    assert upload(people["vera"], report_id, b"a second file").status_code == 409
    big = b"x" * (11 * 1024 * 1024)
    assert upload(people["vera"], report_id, big).status_code == 413
