import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from django.test import override_settings

from trips.errors import ServiceError
from trips.providers import (
    Series,
    lookup,
    match_weather,
    normalize_row,
    request_json,
    truck_routes,
    weather_batch,
)

REFERENCE = datetime(2026, 12, 13, 13, tzinfo=UTC)


@override_settings(ORS_API_KEY="fixture-key")
def test_pelias_uses_header_and_reuses_cached_results():
    seen = []

    def respond(request):
        seen.append(request)
        assert request.url.host == "api.heigit.org"
        assert request.url.path == "/pelias/v1/autocomplete"
        assert request.headers["Authorization"] == "fixture-key"
        assert "api_key" not in request.url.params
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-87.63, 41.88]},
                        "properties": {"label": "Cache test city"},
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert lookup("Cache test city", client) == lookup("CACHE TEST CITY", client)
    assert len(seen) == 1


def fixture_ors():
    return {
        "features": [
            {
                "geometry": {"coordinates": [[-106, 39], [-106.1, 39.1], [-106.2, 39.1]]},
                "properties": {
                    "summary": {"distance": 25_000, "duration": 1800},
                    "segments": [
                        {
                            "steps": [
                                {
                                    "way_points": [0, 2],
                                    "distance": 25_000,
                                    "duration": 1800,
                                    "name": "US-24",
                                }
                            ]
                        }
                    ],
                },
            }
        ]
    }


def fixture_meteo():
    stamp = int(REFERENCE.timestamp())
    return {
        "hourly_units": {
            "temperature_2m": "°F",
            "wind_speed_10m": "mp/h",
            "rain": "mm",
            "showers": "mm",
            "snowfall": "cm",
        },
        "hourly": {
            "time": [stamp, stamp + 3600],
            "temperature_2m": [40, 38],
            "wind_speed_10m": [35, 45],
            "rain": [0, 5.35],
            "showers": [0, 1.0],
            "snowfall": [0, 5.08],
        },
    }


@override_settings(ORS_API_KEY="fixture-key")
def test_routing_with_legitimate_retries_and_duplicate_suppression():
    requests = []

    def respond(request):
        assert request.url.path.endswith("/driving-hgv/geojson")
        assert request.headers["Authorization"] == "fixture-key"
        requests.append(request.read())
        return httpx.Response(200, json=fixture_ors())

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        routes = truck_routes((-106, 39), (-106.2, 39.1), client)
    assert len(routes) == 1
    assert routes[0].profile == "driving-hgv"
    assert routes[0].legs[0].duration_s == 1800
    assert b'"target_count":3' in requests[0]
    assert b'"preference":"shortest"' in requests[2]
    assert b'"avoid_features":["tollways"]' in requests[3]
    assert b'"avoid_features":["highways"]' in requests[4]


@override_settings(ORS_API_KEY="fixture-key")
def test_invalid_routing_json_is_an_actionable_error():
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={}))
    ) as client:
        with pytest.raises(ServiceError) as error:
            truck_routes((-106, 39), (-106.2, 39.1), client)
    assert error.value.get_codes() == "route_response"


@override_settings(ORS_API_KEY="fixture-key")
def test_long_corridor_tries_real_provider_waypoint_routes_when_needed():
    origin, destination = (-96.80, 32.78), (-95.37, 29.76)
    vias = []

    def respond(request):
        body = json.loads(request.read())
        points = body["coordinates"]
        assert "alternative_routes" not in body
        assert body["options"]["vehicle_type"] == "hgv"
        data = fixture_ors()
        feature = data["features"][0]
        if len(points) == 3:
            vias.append(points[1])
            assert body["radiuses"] == [1000, 3500, 1000]
        else:
            points.insert(1, [-96.0, 31.2])
        feature["geometry"]["coordinates"] = points
        feature["properties"]["summary"] = {"distance": 390_000, "duration": 15_000}
        return httpx.Response(200, json=data)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        routes = truck_routes(origin, destination, client)
    assert len(vias) == 2
    assert len(routes) == 3
    assert routes[1].coordinates[1] != routes[2].coordinates[1]


@pytest.mark.parametrize(
    ("status", "code", "count"),
    [
        (401, "provider_access", 1),
        (429, "provider_quota", 1),
        (503, "provider_unavailable", 2),
    ],
)
def test_http_errors(status, code, count, monkeypatch):
    monkeypatch.setattr("trips.providers.time.sleep", lambda _: None)
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(status, headers={"Retry-After": "30"} if status == 429 else None)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(ServiceError) as error:
            request_json(client, "GET", "https://example.test")
    assert error.value.get_codes() == code
    assert len(requests) == count


def test_timeout_is_retried_once(monkeypatch):
    monkeypatch.setattr("trips.providers.time.sleep", lambda _: None)
    requests = []

    def timeout(request):
        requests.append(request)
        raise httpx.ReadTimeout("provider timeout")

    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        with pytest.raises(ServiceError) as error:
            request_json(client, "GET", "https://example.test")
    assert error.value.get_codes() == "provider_unreachable"
    assert len(requests) == 2


def test_real_provider_shape_batch_and_eta_matching():
    def respond(request):
        assert request.url.params["longitude"] == "-106.0,-105.0"
        assert request.url.params["timeformat"] == "unixtime"
        return httpx.Response(200, json=[fixture_meteo(), {"error": True}])

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        good, missing = weather_batch([(-106.0, 39.0), (-105.0, 39.0)], client)
    assert isinstance(good, Series)
    assert missing is None
    first, stamp = match_weather(good, REFERENCE + timedelta(minutes=14))
    assert stamp == REFERENCE
    assert first.wind_mph == 35
    assert first.rain_in == pytest.approx(0.25)
    assert first.snow_in == 2
    later, stamp = match_weather(good, REFERENCE + timedelta(minutes=30))
    assert later.wind_mph == 45
    assert stamp == REFERENCE + timedelta(hours=1)
    assert match_weather(good, REFERENCE + timedelta(days=9))[0].wind_mph is None


def test_cannot_convert_null_or_negative_accumulation_to_zero():
    reading = normalize_row(33, 12, 0.0, None, -2.0)
    assert reading.rain_in is None
    assert reading.snow_in is None
    assert normalize_row(33, 12, 0, 0, 0).snow_in == 0
