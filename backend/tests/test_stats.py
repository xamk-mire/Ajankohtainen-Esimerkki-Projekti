import uuid
from decimal import Decimal

from fastapi.testclient import TestClient

from app.models.activity_type import ActivityType
from app.models.activity_type_unit_type import ActivityTypeUnitType
from app.models.unit_type import UnitType


def _auth_header(client: TestClient, email: str) -> dict[str, str]:
    created = client.post(
        "/auth/register",
        json={"email": email, "password": "demo-pass-1", "display_name": "Stats"},
    )
    assert created.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "demo-pass-1"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _session(
    client: TestClient,
    headers: dict[str, str],
    *,
    name: str,
    session_at: str | None,
    intensity: int | None,
    activity_id: str,
    measurements: list[dict[str, str | None]],
) -> None:
    created = client.post(
        "/sessions",
        headers=headers,
        json={
            "name": name,
            "session_at": session_at,
            "intensity": intensity,
            "items": [
                {
                    "activity_type_id": activity_id,
                    "sort_order": 0,
                    "measurements": measurements,
                }
            ],
        },
    )
    assert created.status_code == 201


def test_summary_is_auth_scoped_and_dated(client: TestClient) -> None:
    assert client.get("/stats/summary").status_code == 401

    spec = client.get("/openapi.json").json()
    parameters = {
        parameter["name"]
        for parameter in spec["paths"]["/stats/summary"]["get"]["parameters"]
    }
    assert parameters == {"from", "to"}
    properties = spec["components"]["schemas"]["StatsSummaryRead"]["properties"]
    assert {
        "session_count",
        "total_duration_min",
        "total_distance_km",
        "average_intensity",
        "by_activity_type",
    } <= set(properties)

    owner = _auth_header(client, f"s406-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s406-b-{uuid.uuid4().hex[:8]}@example.com")

    db = client.app.state.testing_sessionmaker()
    activity = ActivityType(name="Running", slug=f"running-{uuid.uuid4().hex[:6]}", is_system=True)
    duration = UnitType(name="Duration", slug="duration_min", unit_label="min", is_system=True)
    distance = UnitType(name="Distance", slug="distance_km", unit_label="km", is_system=True)
    db.add_all([activity, duration, distance])
    db.flush()
    db.add_all(
        [
            ActivityTypeUnitType(
                activity_type_id=activity.id,
                unit_type_id=duration.id,
                sort_order=0,
                is_required=False,
                per_set=False,
            ),
            ActivityTypeUnitType(
                activity_type_id=activity.id,
                unit_type_id=distance.id,
                sort_order=1,
                is_required=False,
                per_set=False,
            ),
        ]
    )
    db.commit()
    activity_id = str(activity.id)
    duration_id = str(duration.id)
    distance_id = str(distance.id)
    db.close()

    _session(
        client,
        owner,
        name="Easy run",
        session_at="2026-03-02T09:00:00Z",
        intensity=6,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": duration_id, "planned_value": "40", "actual_value": "30"},
            {"unit_type_id": distance_id, "planned_value": "6", "actual_value": "5"},
        ],
    )
    _session(
        client,
        owner,
        name="Unscheduled",
        session_at=None,
        intensity=9,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": duration_id, "planned_value": None, "actual_value": "99"},
        ],
    )
    _session(
        client,
        owner,
        name="January",
        session_at="2026-01-15T09:00:00Z",
        intensity=None,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "8"},
        ],
    )
    _session(
        client,
        other,
        name="Other run",
        session_at="2026-03-02T09:00:00Z",
        intensity=10,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
        ],
    )

    reversed_range = client.get(
        "/stats/summary",
        headers=owner,
        params={"from": "2026-03-31T00:00:00Z", "to": "2026-03-01T00:00:00Z"},
    )
    assert reversed_range.status_code == 400
    assert reversed_range.json()["detail"] == "from must not be after to"

    march = client.get(
        "/stats/summary",
        headers=owner,
        params={"from": "2026-03-01T00:00:00Z", "to": "2026-03-31T23:59:59Z"},
    )
    assert march.status_code == 200
    body = march.json()
    assert body["session_count"] == 1
    assert Decimal(body["total_duration_min"]) == Decimal("30")
    assert Decimal(body["total_distance_km"]) == Decimal("5")
    assert Decimal(body["average_intensity"]) == Decimal("6")
    assert len(body["by_activity_type"]) == 1
    assert body["by_activity_type"][0]["activity_name"] == "Running"
    assert body["by_activity_type"][0]["session_count"] == 1
    assert Decimal(body["by_activity_type"][0]["distance_km"]) == Decimal("5")

    whole = client.get("/stats/summary", headers=owner)
    assert whole.status_code == 200
    assert whole.json()["session_count"] == 2
    assert Decimal(whole.json()["total_distance_km"]) == Decimal("13")

    other_summary = client.get("/stats/summary", headers=other)
    assert other_summary.status_code == 200
    assert other_summary.json()["session_count"] == 1
    assert Decimal(other_summary.json()["total_distance_km"]) == Decimal("100")
