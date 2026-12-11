from datetime import UTC, datetime, timedelta
from time import monotonic, sleep

import pytest
from django.core.cache import caches
from django.test import override_settings

from trips.analysis import STAGES, analyze_trip
from trips.models_core import Leg, Route, Weather
from trips.providers import Series, hourly_reference, weather_key
from trips.views import GeocodeLimit


@pytest.fixture(autouse=True)
def empty_cache():
    for cache in caches.all():
        cache.clear()


def test_public_demo_full_job_api(client):
    response = client.post(
        "/api/v1/trips/analyze/", {"mode": "demo"}, content_type="application/json"
    )
    assert response.status_code == 202
    path = f"/api/v1/trips/{response.json()['id']}/"
    deadline = monotonic() + 6
    while monotonic() < deadline:
        job = client.get(path).json()
        if job["status"] not in ("queued", "running"):
            break
        sleep(0.04)
    assert job["status"] == "complete", job
    trip = job["result"]
    assert trip["mode"] == "demo"
    assert len(trip["routes"]) == 3
    assert trip["recommendation"]["route_id"] == "3"
    assert "2" in trip["recommendation"]["excluded"]
    assert any(point["escalation"] for route in trip["routes"] for point in route["checkpoints"])
    assert all(
        sum(route["risk"]["mileage"].values()) == pytest.approx(route["distance_miles"])
        for route in trip["routes"]
    )
    timeline = client.get(f"{path}weather/").json()
    assert all(len(sample["hours"]) == 49 for sample in timeline["samples"])
    assert any(sample["hours"][0] != sample["hours"][-1] for sample in timeline["samples"])


def test_partial_live_forecast_remains_ineligible(monkeypatch):
    route = Route(
        "1",
        "Access road",
        [(-106, 39), (-106.2, 39.2)],
        25_500,
        2700,
        (Leg(0, 1, 25_500, 2700),),
        "driving-hgv",
    )
    monkeypatch.setattr("trips.analysis.truck_routes", lambda *args: [route])
    reference = hourly_reference(datetime.now(UTC))
    forecast = Series({int(reference.timestamp()): Weather(40, 20, 0, 0)}, reference)
    monkeypatch.setattr(
        "trips.analysis.get_forecasts",
        lambda points, now, client: {weather_key(route.coordinates[0]): forecast},
    )
    phases = []
    result, _ = analyze_trip(
        {
            "mode": "live",
            "timezone": "America/Denver",
            "departure_time": reference,
            "origin": {"name": "Start", "latitude": 39, "longitude": -106},
            "destination": {"name": "Finish", "latitude": 39.2, "longitude": -106.2},
            "load_weight_lbs": 35000,
            "checkpoint_interval_miles": 10,
        },
        phases.append,
        now=reference + timedelta(minutes=2),
    )
    assert phases == list(STAGES)
    assert len(result["routes"]) == 1
    assert result["routes"][0]["checkpoints"][0]["risk"] == "Low"
    assert result["routes"][0]["checkpoints"][-1]["risk"] == "Unknown"
    assert result["routes"][0]["risk"]["coverage"] == 0
    assert result["recommendation"]["route_id"] is None
    assert len(result["warnings"]) >= 2


@override_settings(ORS_API_KEY="")
def test_validation_and_unconfigured_live_are_distinct(client):
    path = "/api/v1/trips/analyze/"
    invalid = client.post(
        path, {"mode": "demo", "load_weight_lbs": -5}, content_type="application/json"
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "invalid_input"
    live = client.post(
        path,
        {
            "mode": "live",
            "load_weight_lbs": 42_000,
            "origin": "Denver",
            "destination": "Moab",
            "timezone": "America/Denver",
            "departure_time": datetime.now(UTC).isoformat(),
        },
        content_type="application/json",
    )
    assert live.status_code == 503
    assert live.json()["error"]["code"] == "live_not_configured"
    assert client.get("/api/v1/schema/").status_code == 200


def test_geocode_throttle_is_per_client_and_returns_retry_after(client, monkeypatch):
    monkeypatch.setattr(GeocodeLimit, "get_rate", lambda _: "2/min")
    monkeypatch.setattr("trips.views.lookup", lambda *args: [])
    path = "/api/v1/geocode/?query=Chicago"
    for _ in range(2):
        assert client.get(path, REMOTE_ADDR="192.0.2.1").status_code == 200
    throttled = client.get(path, REMOTE_ADDR="192.0.2.1")
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) > 0
    assert client.get(path, REMOTE_ADDR="192.0.2.2").status_code == 200
