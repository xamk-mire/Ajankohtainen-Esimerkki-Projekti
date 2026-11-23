import uuid
import csv
import io
from datetime import date, datetime, timedelta, timezone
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


def test_progress_buckets_are_auth_scoped(client: TestClient) -> None:
    assert client.get("/stats/progress").status_code == 401

    spec = client.get("/openapi.json").json()
    parameters = spec["paths"]["/stats/progress"]["get"]["parameters"]
    names = {parameter["name"] for parameter in parameters}
    assert names == {"metric", "granularity", "activity_type_id", "from", "to"}
    metric = next(parameter for parameter in parameters if parameter["name"] == "metric")
    granularity = next(parameter for parameter in parameters if parameter["name"] == "granularity")
    assert set(metric["schema"]["enum"]) == {"sessions", "duration_min", "distance_km"}
    assert set(granularity["schema"]["enum"]) == {"week", "month"}
    point = spec["components"]["schemas"]["SeriesPointRead"]["properties"]
    assert {"period_label", "value"} <= set(point)

    owner = _auth_header(client, f"s407-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s407-b-{uuid.uuid4().hex[:8]}@example.com")
    bad_metric = client.get(
        "/stats/progress",
        headers=owner,
        params={"metric": "reps", "granularity": "week"},
    )
    assert bad_metric.status_code == 422
    bad_granularity = client.get(
        "/stats/progress",
        headers=owner,
        params={"metric": "sessions", "granularity": "day"},
    )
    assert bad_granularity.status_code == 422

    db = client.app.state.testing_sessionmaker()
    running = ActivityType(name="Running", slug=f"running-{uuid.uuid4().hex[:6]}", is_system=True)
    bench = ActivityType(name="Bench press", slug=f"bench-{uuid.uuid4().hex[:6]}", is_system=True)
    duration = UnitType(name="Duration", slug="duration_min", unit_label="min", is_system=True)
    distance = UnitType(name="Distance", slug="distance_km", unit_label="km", is_system=True)
    db.add_all([running, bench, duration, distance])
    db.flush()
    db.add_all(
        [
            ActivityTypeUnitType(
                activity_type_id=running.id,
                unit_type_id=duration.id,
                sort_order=0,
                is_required=False,
                per_set=False,
            ),
            ActivityTypeUnitType(
                activity_type_id=running.id,
                unit_type_id=distance.id,
                sort_order=1,
                is_required=False,
                per_set=False,
            ),
        ]
    )
    db.commit()
    running_id = str(running.id)
    bench_id = str(bench.id)
    duration_id = str(duration.id)
    distance_id = str(distance.id)
    db.close()

    _session(
        client,
        owner,
        name="Sunday",
        session_at="2026-03-01T09:00:00Z",
        intensity=4,
        activity_id=running_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": "9", "actual_value": "3"},
        ],
    )
    _session(
        client,
        owner,
        name="Monday",
        session_at="2026-03-02T09:00:00Z",
        intensity=6,
        activity_id=running_id,
        measurements=[
            {"unit_type_id": duration_id, "planned_value": "40", "actual_value": "30"},
            {"unit_type_id": distance_id, "planned_value": "6", "actual_value": "5"},
        ],
    )
    _session(
        client,
        owner,
        name="Bench",
        session_at="2026-03-02T18:00:00Z",
        intensity=None,
        activity_id=bench_id,
        measurements=[],
    )
    _session(
        client,
        owner,
        name="Unscheduled",
        session_at=None,
        intensity=9,
        activity_id=running_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "99"},
        ],
    )
    _session(
        client,
        other,
        name="Other",
        session_at="2026-03-02T09:00:00Z",
        intensity=10,
        activity_id=running_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
        ],
    )

    march = {"from": "2026-03-01T00:00:00Z", "to": "2026-03-31T23:59:59Z"}
    distance_weeks = client.get(
        "/stats/progress",
        headers=owner,
        params={**march, "metric": "distance_km", "granularity": "week"},
    )
    assert distance_weeks.status_code == 200
    assert [(row["period_label"], Decimal(row["value"])) for row in distance_weeks.json()] == [
        ("2026-W09", Decimal("3")),
        ("2026-W10", Decimal("5")),
    ]

    duration_weeks = client.get(
        "/stats/progress",
        headers=owner,
        params={**march, "metric": "duration_min", "granularity": "week"},
    )
    assert duration_weeks.status_code == 200
    assert [(row["period_label"], Decimal(row["value"])) for row in duration_weeks.json()] == [
        ("2026-W09", Decimal("0")),
        ("2026-W10", Decimal("30")),
    ]

    bench_weeks = client.get(
        "/stats/progress",
        headers=owner,
        params={**march, "metric": "sessions", "granularity": "week", "activity_type_id": bench_id},
    )
    assert bench_weeks.status_code == 200
    assert [(row["period_label"], Decimal(row["value"])) for row in bench_weeks.json()] == [
        ("2026-W10", Decimal("1")),
    ]

    empty = client.get(
        "/stats/progress",
        headers=owner,
        params={
            "from": "2026-04-01T00:00:00Z",
            "to": "2026-04-30T00:00:00Z",
            "metric": "sessions",
            "granularity": "month",
        },
    )
    assert empty.status_code == 200
    assert empty.json() == []

    reversed_range = client.get(
        "/stats/progress",
        headers=owner,
        params={
            "from": "2026-03-31T00:00:00Z",
            "to": "2026-03-01T00:00:00Z",
            "metric": "sessions",
            "granularity": "week",
        },
    )
    assert reversed_range.status_code == 400
    assert reversed_range.json()["detail"] == "from must not be after to"


def _noon(day: date) -> str:
    return datetime(day.year, day.month, day.day, 12, 0, tzinfo=timezone.utc).isoformat()


def test_streaks_use_the_callers_dated_history(client: TestClient) -> None:
    assert client.get("/stats/streaks").status_code == 401

    spec = client.get("/openapi.json").json()
    operation = spec["paths"]["/stats/streaks"]["get"]
    assert operation.get("parameters", []) == []
    assert "all-history" in operation["description"].lower()
    properties = spec["components"]["schemas"]["StreaksRead"]["properties"]
    assert {"current", "longest"} <= set(properties)
    assert "from/to" in spec["components"]["schemas"]["StreaksRead"]["description"]

    owner = _auth_header(client, f"s408-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s408-b-{uuid.uuid4().hex[:8]}@example.com")
    empty = client.get("/stats/streaks", headers=owner)
    assert empty.status_code == 200
    assert empty.json() == {"current": 0, "longest": 0}

    db = client.app.state.testing_sessionmaker()
    activity = ActivityType(name="Running", slug=f"running-{uuid.uuid4().hex[:6]}", is_system=True)
    db.add(activity)
    db.commit()
    activity_id = str(activity.id)
    db.close()

    today = datetime.now(timezone.utc).date()
    for offset in (1, 2):
        _session(
            client,
            owner,
            name=f"Recent {offset}",
            session_at=_noon(today - timedelta(days=offset)),
            intensity=5,
            activity_id=activity_id,
            measurements=[],
        )
    _session(
        client,
        owner,
        name="Same day",
        session_at=_noon(today - timedelta(days=1)),
        intensity=5,
        activity_id=activity_id,
        measurements=[],
    )
    _session(
        client,
        owner,
        name="Unscheduled",
        session_at=None,
        intensity=5,
        activity_id=activity_id,
        measurements=[],
    )
    for offset in range(8):
        _session(
            client,
            other,
            name=f"Other {offset}",
            session_at=_noon(today - timedelta(days=offset)),
            intensity=5,
            activity_id=activity_id,
            measurements=[],
        )

    streaks = client.get("/stats/streaks", headers=owner)
    assert streaks.status_code == 200
    assert streaks.json() == {"current": 2, "longest": 2}
    other_streaks = client.get("/stats/streaks", headers=other)
    assert other_streaks.status_code == 200
    assert other_streaks.json() == {"current": 8, "longest": 8}


def test_stats_ignore_the_other_user_even_if_user_id_is_sent(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    for path, methods in spec["paths"].items():
        if not path.startswith("/stats/"):
            continue
        for operation in methods.values():
            names = {parameter["name"] for parameter in operation.get("parameters", [])}
            assert "user_id" not in names

    def login(email: str) -> tuple[dict[str, str], str]:
        created = client.post(
            "/auth/register",
            json={"email": email, "password": "demo-pass-1", "display_name": "Stats"},
        )
        assert created.status_code == 201
        user_id = created.json()["id"]
        signed_in = client.post(
            "/auth/login",
            json={"email": email, "password": "demo-pass-1"},
        )
        assert signed_in.status_code == 200
        return {"Authorization": f"Bearer {signed_in.json()['access_token']}"}, user_id

    owner, _owner_id = login(f"s409-a-{uuid.uuid4().hex[:8]}@example.com")
    other, other_id = login(f"s409-b-{uuid.uuid4().hex[:8]}@example.com")

    db = client.app.state.testing_sessionmaker()
    activity = ActivityType(name="Running", slug=f"running-{uuid.uuid4().hex[:6]}", is_system=True)
    distance = UnitType(name="Distance", slug="distance_km", unit_label="km", is_system=True)
    db.add_all([activity, distance])
    db.flush()
    db.add(
        ActivityTypeUnitType(
            activity_type_id=activity.id,
            unit_type_id=distance.id,
            sort_order=0,
            is_required=False,
            per_set=False,
        )
    )
    db.commit()
    activity_id = str(activity.id)
    distance_id = str(distance.id)
    db.close()

    today = datetime.now(timezone.utc).date()
    _session(
        client,
        owner,
        name="Owner",
        session_at=_noon(today - timedelta(days=1)),
        intensity=5,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": "9", "actual_value": "5"},
        ],
    )
    for offset in (0, 1):
        _session(
            client,
            other,
            name=f"Other {offset}",
            session_at=_noon(today - timedelta(days=offset)),
            intensity=9,
            activity_id=activity_id,
            measurements=[
                {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
            ],
        )

    summary = client.get("/stats/summary", headers=owner, params={"user_id": other_id})
    assert summary.status_code == 200
    assert summary.json()["session_count"] == 1
    assert Decimal(summary.json()["total_distance_km"]) == Decimal("5")

    progress = client.get(
        "/stats/progress",
        headers=owner,
        params={"metric": "distance_km", "granularity": "month", "user_id": other_id},
    )
    assert progress.status_code == 200
    assert sum(Decimal(row["value"]) for row in progress.json()) == Decimal("5")

    streaks = client.get("/stats/streaks", headers=owner, params={"user_id": other_id})
    assert streaks.status_code == 200
    assert streaks.json() == {"current": 1, "longest": 1}

    other_summary = client.get("/stats/summary", headers=other)
    assert other_summary.status_code == 200
    assert other_summary.json()["session_count"] == 2
    assert Decimal(other_summary.json()["total_distance_km"]) == Decimal("200")


def test_goal_progress_uses_active_goals_for_the_caller(client: TestClient) -> None:
    assert client.get("/stats/goal-progress").status_code == 401

    owner = _auth_header(client, f"s4s1-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s4s1-b-{uuid.uuid4().hex[:8]}@example.com")

    db = client.app.state.testing_sessionmaker()
    activity = ActivityType(name="Running", slug=f"running-{uuid.uuid4().hex[:6]}", is_system=True)
    distance = UnitType(name="Distance", slug="distance_km", unit_label="km", is_system=True)
    db.add_all([activity, distance])
    db.flush()
    db.add(
        ActivityTypeUnitType(
            activity_type_id=activity.id,
            unit_type_id=distance.id,
            sort_order=0,
            is_required=False,
            per_set=False,
        )
    )
    db.commit()
    activity_id = str(activity.id)
    distance_id = str(distance.id)
    db.close()

    today = datetime.now(timezone.utc).date()
    _session(
        client,
        owner,
        name="Owner",
        session_at=_noon(today),
        intensity=5,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": "9", "actual_value": "5"},
        ],
    )
    _session(
        client,
        other,
        name="Other",
        session_at=_noon(today),
        intensity=9,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
        ],
    )

    active = client.post(
        "/goals",
        headers=owner,
        json={
            "unit_type_id": distance_id,
            "target_value": "20",
            "period": "week",
            "active": True,
        },
    )
    assert active.status_code == 201
    inactive = client.post(
        "/goals",
        headers=owner,
        json={
            "unit_type_id": distance_id,
            "target_value": "1",
            "period": "month",
            "active": False,
        },
    )
    assert inactive.status_code == 201
    foreign = client.post(
        "/goals",
        headers=other,
        json={
            "unit_type_id": distance_id,
            "target_value": "10",
            "period": "week",
        },
    )
    assert foreign.status_code == 201

    progress = client.get(
        "/stats/goal-progress",
        headers=owner,
        params={"user_id": foreign.json()["user_id"]},
    )
    assert progress.status_code == 200
    rows = progress.json()
    assert len(rows) == 1
    assert rows[0]["goal_id"] == active.json()["id"]
    assert rows[0]["unit_slug"] == "distance_km"
    assert Decimal(rows[0]["actual_total"]) == Decimal("5")
    assert Decimal(rows[0]["completion_percent"]) == Decimal("25")


def test_compare_uses_the_previous_window_for_the_caller(client: TestClient) -> None:
    assert client.get("/stats/compare").status_code == 401

    spec = client.get("/openapi.json").json()
    parameters = spec["paths"]["/stats/compare"]["get"]["parameters"]
    assert {parameter["name"] for parameter in parameters} == {"from", "to"}
    assert all(parameter["required"] for parameter in parameters)

    owner = _auth_header(client, f"s4s2-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s4s2-b-{uuid.uuid4().hex[:8]}@example.com")
    assert client.get("/stats/compare", headers=owner).status_code == 422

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

    current_from = datetime(2026, 3, 9, 0, 0, tzinfo=timezone.utc)
    current_to = datetime(2026, 3, 15, 23, 59, 59, 999999, tzinfo=timezone.utc)
    _session(
        client,
        owner,
        name="Current",
        session_at=current_from.isoformat(),
        intensity=6,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": "20", "actual_value": "12"},
            {"unit_type_id": duration_id, "planned_value": None, "actual_value": "30"},
        ],
    )
    _session(
        client,
        owner,
        name="Previous",
        session_at=datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=4,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "5"},
            {"unit_type_id": duration_id, "planned_value": None, "actual_value": "10"},
        ],
    )
    _session(
        client,
        owner,
        name="Older",
        session_at=datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=9,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "50"},
        ],
    )
    _session(
        client,
        owner,
        name="Unscheduled",
        session_at=None,
        intensity=8,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "99"},
        ],
    )
    _session(
        client,
        other,
        name="Other",
        session_at=datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=9,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
        ],
    )

    compared = client.get(
        "/stats/compare",
        headers=owner,
        params={
            "from": current_from.isoformat(),
            "to": current_to.isoformat(),
            "user_id": "00000000-0000-4000-8000-000000000099",
        },
    )
    assert compared.status_code == 200
    body = compared.json()
    assert datetime.fromisoformat(body["previous_to"]) < datetime.fromisoformat(body["current_from"])
    previous_span = datetime.fromisoformat(body["previous_to"]) - datetime.fromisoformat(body["previous_from"])
    current_span = datetime.fromisoformat(body["current_to"]) - datetime.fromisoformat(body["current_from"])
    assert previous_span == current_span
    assert body["current"]["session_count"] == 1
    assert body["previous"]["session_count"] == 1
    assert Decimal(body["current"]["total_distance_km"]) == Decimal("12")
    assert Decimal(body["previous"]["total_distance_km"]) == Decimal("5")
    assert Decimal(body["delta_distance_km"]) == Decimal("7")
    assert Decimal(body["delta_duration_min"]) == Decimal("20")
    assert body["delta_session_count"] == 0
    assert Decimal(body["delta_average_intensity"]) == Decimal("2")

    reversed_range = client.get(
        "/stats/compare",
        headers=owner,
        params={"from": current_to.isoformat(), "to": current_from.isoformat()},
    )
    assert reversed_range.status_code == 400
    assert reversed_range.json()["detail"] == "from must not be after to"


def test_export_csv_is_the_callers_dated_period(client: TestClient) -> None:
    assert client.get("/stats/export").status_code == 401

    spec = client.get("/openapi.json").json()
    parameters = {
        parameter["name"]
        for parameter in spec["paths"]["/stats/export"]["get"]["parameters"]
    }
    assert parameters == {"from", "to"}

    owner = _auth_header(client, f"s4s3-a-{uuid.uuid4().hex[:8]}@example.com")
    other = _auth_header(client, f"s4s3-b-{uuid.uuid4().hex[:8]}@example.com")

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

    window_from = datetime(2026, 3, 9, 0, 0, tzinfo=timezone.utc)
    window_to = datetime(2026, 3, 15, 23, 59, 59, tzinfo=timezone.utc)
    _session(
        client,
        owner,
        name="Easy, run",
        session_at=datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=6,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": "20", "actual_value": "12"},
            {"unit_type_id": duration_id, "planned_value": None, "actual_value": "30"},
        ],
    )
    _session(
        client,
        owner,
        name="Older",
        session_at=datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=3,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "50"},
        ],
    )
    _session(
        client,
        owner,
        name="Unscheduled",
        session_at=None,
        intensity=8,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "99"},
        ],
    )
    _session(
        client,
        other,
        name="Other",
        session_at=datetime(2026, 3, 11, 12, 0, tzinfo=timezone.utc).isoformat(),
        intensity=9,
        activity_id=activity_id,
        measurements=[
            {"unit_type_id": distance_id, "planned_value": None, "actual_value": "100"},
        ],
    )

    exported = client.get(
        "/stats/export",
        headers=owner,
        params={
            "from": window_from.isoformat(),
            "to": window_to.isoformat(),
            "user_id": "00000000-0000-4000-8000-000000000099",
        },
    )
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    disposition = exported.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert 'filename="sessions-2026-03-09-to-2026-03-15.csv"' in disposition

    rows = list(csv.reader(io.StringIO(exported.text)))
    metrics = {row[0]: row[1] for row in rows[1:5]}
    assert metrics["session_count"] == "1"
    assert Decimal(metrics["total_distance_km"]) == Decimal("12")
    assert Decimal(metrics["total_duration_min"]) == Decimal("30")
    assert "100" not in exported.text
    assert "99" not in exported.text
    assert "50" not in exported.text
    assert "Other" not in exported.text
    assert "Unscheduled" not in exported.text
    assert "Older" not in exported.text
    detail = rows[rows.index([]) + 1 :]
    assert detail[0] == [
        "session_at",
        "name",
        "status",
        "intensity",
        "activity_name",
        "unit_slug",
        "set_index",
        "planned_value",
        "actual_value",
    ]
    assert any(
        row[1] == "Easy, run" and row[5] == "distance_km" and Decimal(row[8]) == Decimal("12")
        for row in detail[1:]
    )
    assert any(Decimal(row[7]) == Decimal("20") for row in detail[1:])

    reversed_range = client.get(
        "/stats/export",
        headers=owner,
        params={"from": window_to.isoformat(), "to": window_from.isoformat()},
    )
    assert reversed_range.status_code == 400
    assert reversed_range.json()["detail"] == "from must not be after to"
