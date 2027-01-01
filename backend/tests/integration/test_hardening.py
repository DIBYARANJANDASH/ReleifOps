
import httpx
import pytest

from app.config import get_settings
from app.db.models import Membership
from app.domain.enums import Role
from app.main import create_app
from app.providers.routing import Osrm, RoutingError
from app.providers.storage import build_storage
from app.schemas.common import GeoPoint
from app.schemas.logistics import RouteRequest

from .conftest import PASSWORD, client, signed_in
from .test_allocations import add_need, add_stock, incident_for
from .test_reports import people, submit  # noqa: F401
from .test_review import team  # noqa: F401

ID = "00000000-0000-0000-0000-000000000000"
HERE = {"latitude": 20.30, "longitude": 85.82}


def api_operations():
    for path, operations in create_app().openapi()["paths"].items():
        if path.startswith("/api/") and path != "/api/v1/auth/login":
            for method in operations:
                url = path
                while "{" in url:
                    url = url[: url.index("{")] + ID + url[url.index("}") + 1 :]
                yield method.upper(), url


def test_every_api_operation_refuses_anonymous_callers():
    api = client()
    checked = list(api_operations())
    assert len(checked) > 30
    for method, url in checked:
        assert api.request(method, url).status_code == 401, (method, url)


def test_every_change_needs_the_csrf_token(alpha):
    api = signed_in("admin@alpha.org")
    del api.headers["X-CSRF-Token"]
    for method, url in api_operations():
        if method != "GET":
            assert api.request(method, url).status_code == 403, (method, url)


def test_security_headers(alpha):
    response = client().get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "max-age" in response.headers["strict-transport-security"]


def test_api_docs_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("RELIEFOPS_API_DOCS", "false")
    get_settings.cache_clear()
    api = client()
    assert api.get("/docs").status_code == api.get("/openapi.json").status_code == 404


def test_login_attempts_are_limited(alpha, monkeypatch):
    monkeypatch.setattr(get_settings(), "logins_per_minute", 2)
    api = client()
    body = {"email": "nobody@alpha.org", "password": "x"}
    codes = [api.post("/api/v1/auth/login", json=body).status_code for _ in range(3)]
    assert codes == [401, 401, 429]
    assert int(api.post("/api/v1/auth/login", json=body).headers["retry-after"]) > 0


def test_report_submissions_are_limited_per_user(people, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "submissions_per_hour", 2)
    codes = [submit(people["vera"]).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    assert submit(people["vik"]).status_code == 201


def change(api, current, new):
    return api.post(
        "/api/v1/auth/password", json={"current_password": current, "new_password": new}
    )


def test_changing_a_password_signs_out_other_sessions(alpha):
    mine, other = signed_in("admin@alpha.org"), signed_in("admin@alpha.org")
    new = "a much better secret"
    assert change(mine, "wrong-password", new).status_code == 403
    assert change(mine, PASSWORD, "short").status_code == 422
    assert change(mine, PASSWORD, new).status_code == 204
    assert mine.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
    signed_in("admin@alpha.org", new)


def test_admin_reset_but_not_for_accounts_shared_with_another_organization(alpha, beta, db):
    api = signed_in("admin@alpha.org")
    person = api.post(
        "/api/v1/admin/users",
        json={"email": "p@alpha.org", "display_name": "p", "password": PASSWORD,
              "roles": [Role.VOLUNTEER], "reason": "joined"},
    ).json()
    session = signed_in("p@alpha.org")
    url = f"/api/v1/admin/users/{person['id']}"
    body = {"password": "temporary password 1", "reason": "forgot it"}
    assert api.patch(url, json=body).status_code == 200
    assert session.get("/api/v1/auth/me").status_code == 401
    signed_in("p@alpha.org", "temporary password 1")

    db.add(Membership(organization_id=beta[0].id, user_id=person["id"], roles=["volunteer"]))
    db.commit()
    assert api.patch(url, json=body).status_code == 409
    assert "temporary" not in api.get("/api/v1/admin/audit-events").text


def test_overview(team):  # noqa: F811
    incident_id = incident_for(team)
    add_stock(team["rm"], available=5)
    add_need(team["cara"], incident_id, quantity=30)
    seen = team["cara"].get("/api/v1/overview").json()
    assert seen["incidents_by_status"] == {"verified": 1}
    assert seen["priority_incidents"][0]["id"] == incident_id
    assert seen["shortages"] == [{"resource_type": "food", "needed": 30, "available": 5}]
    assert any(a["action"] == "incident.verification" for a in seen["recent_activity"])
    assert team["vera"].get("/api/v1/overview").status_code == 403
    assert team["outsider"].get("/api/v1/overview").json()["incidents_by_status"] == {}


def test_priority_is_calculated_when_an_incident_is_created(team):  # noqa: F811
    incident_id = incident_for(team, verified=False)
    incident = team["cara"].get(f"/api/v1/incidents/{incident_id}").json()
    assert incident["latest_risk"]["band"] == "high"
    assert incident["status"] == "unverified"


def test_routes_are_estimates_without_a_provider(team):  # noqa: F811
    incident_id = incident_for(team)
    located = add_stock(team["rm"], location=HERE).json()
    nowhere = add_stock(team["rm"], depot="Nowhere").json()

    def route(api, resource_id):
        return api.post(
            "/api/v1/logistics/routes",
            json={"resource_id": resource_id, "incident_id": incident_id},
        )

    result = route(team["cara"], located["id"]).json()
    assert result["estimated"] and result["routes"][0]["duration_s"] is None
    assert "does not guarantee" in result["disclaimer"]
    assert route(team["cara"], nowhere["id"]).status_code == 409
    assert route(team["vera"], located["id"]).status_code == 403
    assert route(team["outsider"], located["id"]).status_code == 404


def test_osrm_adapter():
    request = RouteRequest(
        origin=GeoPoint(latitude=1, longitude=2), destination=GeoPoint(latitude=3, longitude=4)
    )

    def answer(sent):
        assert "/route/v1/driving/2.0,1.0;4.0,3.0" in str(sent.url)
        return httpx.Response(200, json={"routes": [{"distance": 1200, "duration": 90}]})

    result = Osrm("http://osrm.test", transport=httpx.MockTransport(answer)).route(request)
    assert (result.routes[0].distance_m, result.estimated) == (1200, False)
    for bad in (httpx.Response(500), httpx.Response(200, json={"routes": []})):
        broken = Osrm("http://osrm.test", transport=httpx.MockTransport(lambda _, r=bad: r))
        with pytest.raises(RoutingError):
            broken.route(request)


def test_metrics_need_a_token(alpha, monkeypatch):
    assert client().get("/metrics").status_code == 404
    monkeypatch.setenv("RELIEFOPS_METRICS_TOKEN", "scrape-secret")
    get_settings.cache_clear()
    api = client()
    assert api.get("/metrics").status_code == 401
    api.get("/health")
    body = api.get("/metrics", headers={"Authorization": "Bearer scrape-secret"}).text
    assert 'reliefops_http_requests_total{method="GET",route="/health",status="200"}' in body
    assert 'reliefops_queue_jobs{status="queued"} 0' in body


def test_the_api_can_serve_the_built_web_app(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "index.html").write_text("<title>web app</title>")
    (tmp_path.parent / "secret.txt").write_text("outside")
    monkeypatch.setenv("RELIEFOPS_STATIC_DIR", str(tmp_path))
    get_settings.cache_clear()
    api = client()
    for path in ("/", "/incidents/123", "/..%2fsecret.txt"):
        assert "web app" in api.get(path).text
    assert api.get("/assets/app.js").text == "console.log(1)"
    assert api.get("/assets/..%2f..%2fsecret.txt").status_code == 404
    assert api.get("/api/v1/nothing").status_code == 404
    assert api.get("/health").json() == {"status": "ok"}


def test_cloud_storage_never_overwrites(monkeypatch):
    calls = []

    class Blob:
        def upload_from_string(self, data, **kwargs):
            calls.append((data, kwargs["if_generation_match"]))

    class Bucket:
        def blob(self, key):
            return Blob()

    class Client:
        def bucket(self, name):
            return Bucket()

    from app.providers.storage import GcsStorage

    GcsStorage("private", Client()).put("a/b", b"data")
    assert calls == [(b"data", 0)]
    monkeypatch.setattr(get_settings(), "storage_backend", "gcs")
    with pytest.raises(ValueError, match="GCS_BUCKET"):
        build_storage(get_settings())
