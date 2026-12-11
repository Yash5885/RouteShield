from datetime import UTC, datetime, timedelta

import pytest

from trips.geometry import LinearRoute, corridor_samples, haversine, interpolate
from trips.models_core import MILE_METERS, Leg, Route
from trips.serializers import AnalyzeInput

DEPARTURE = datetime(2026, 10, 5, 14, tzinfo=UTC)


def route(miles, legs=()):
    return Route(
        "1", "Corner", [(0, 0), (0.5, 0), (0.5, 0.5)], miles * MILE_METERS, 3600, legs, "test"
    )


@pytest.mark.parametrize(
    ("length", "interval", "expected"),
    [
        (9, 10, [0, 9]),
        (20, 10, [0, 10, 20]),
        (27, 10, [0, 10, 20, 27]),
        (76, 25, [0, 25, 50, 75, 76]),
        (100, 50, [0, 50, 100]),
    ],
)
def test_regular_checkpoints_and_final_interval(length, interval, expected):
    line = LinearRoute.build(route(length))
    points = line.checkpoints(interval, DEPARTURE)
    assert [point.miles for point in points] == pytest.approx(expected)
    assert points[0].coordinate == (0, 0)
    assert points[-1].coordinate == (0.5, 0.5)
    assert points[0].eta == DEPARTURE
    assert points[-1].eta == DEPARTURE + timedelta(hours=1)
    assert all(
        point.coordinate[0] == pytest.approx(0.5) or point.coordinate[1] == 0 for point in points
    )


def test_provider_segment_timing_and_segment_geometry():
    line = LinearRoute.build(
        route(50, (Leg(0, 1, 20 * MILE_METERS, 2700), Leg(1, 2, 30 * MILE_METERS, 900)))
    )
    origin, middle, destination = line.checkpoints(25, DEPARTURE)
    assert middle.eta == DEPARTURE + timedelta(seconds=2850)
    assert line.method == "provider_segments"
    assert (0.5, 0) in line.slice(origin, middle)
    assert line.slice(middle, destination)[-1] == destination.coordinate
    assert len(corridor_samples([line])) >= 9


def test_proportional_timing_when_provider_segments_have_gaps():
    line = LinearRoute.build(route(50, (Leg(1, 2, 800, 800),)))
    _, middle, _ = line.checkpoints(25, DEPARTURE)
    assert line.method == "distance_proportional"
    assert middle.eta == DEPARTURE + timedelta(minutes=30)


def test_antimeridian_interpolation():
    a, b = (179.9, 51), (-179.9, 51)
    assert haversine(a, b) < 15_000
    assert abs(interpolate(a, b, 0.5)[0]) == pytest.approx(180)


def test_offset_normalizes_to_utc_and_naive_fails():
    departure = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    source = departure.astimezone(__import__("datetime").timezone(timedelta(hours=-6))).isoformat()
    first = AnalyzeInput(data={"mode": "demo", "departure_time": source})
    assert first.is_valid(), first.errors
    assert first.validated_data["departure_time"] == departure
    bad = AnalyzeInput(data={"mode": "demo", "departure_time": source[:-6]})
    assert not bad.is_valid()
    assert "departure_time" in bad.errors
