from datetime import UTC, datetime

import pytest

from trips.models_core import Checkpoint, Weather
from trips.risk import LABELS, Risk, aggregate, classify, recommend


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (24.99, 0),
        (25, 1),
        (34.99, 1),
        (35, 2),
        (44.99, 2),
        (45, 3),
        (54.99, 3),
        (55, 4),
        (60, 4),
    ],
)
def test_wind(value, expected):
    assert classify(Weather(50, value, 0, 0), 30_000).wind == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (0.099, 0),
        (0.10, 1),
        (0.249, 1),
        (0.25, 2),
        (0.499, 2),
        (0.50, 3),
        (0.999, 3),
        (1.00, 3),
        (1.001, 4),
    ],
)
def test_rain(value, expected):
    assert classify(Weather(50, 0, value, 0), 0).rain == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (0.499, 0),
        (0.5, 1),
        (0.999, 1),
        (1.0, 2),
        (1.999, 2),
        (2.0, 3),
        (2.999, 3),
        (3.0, 3),
        (3.001, 4),
    ],
)
def test_snow(value, expected):
    assert classify(Weather(25, 0, 0, value), 0).snow == expected


@pytest.mark.parametrize(
    ("wind", "load", "risk", "escalation"),
    [
        (35, 40_000, 2, False),
        (35, 40_001, 3, True),
        (44.99, 40_001, 3, True),
        (45, 30_000, 3, False),
        (45, 30_001, 4, True),
        (54.99, 30_001, 4, True),
        (55, 0, 4, False),
        (55, 200_000, 4, False),
    ],
)
def test_load_rules(wind, load, risk, escalation):
    result = classify(Weather(25, wind, 0, 0), load)
    assert result.combined == risk
    assert bool(result.escalation) is escalation
    assert result.known_no_travel == (risk == 4)


def test_combined_uses_higher_hazard_and_tracks_missing():
    assert classify(Weather(31, 25, 0.3, 3.2), 0).combined is Risk.NO_TRAVEL
    result = classify(Weather(30, 61, None, 0), 0)
    assert result.combined is None
    assert result.known_no_travel
    assert "Rain forecast unavailable." in result.reasons
    assert classify(Weather(None, 10, 0, 0), 0).combined is None


def test_aggregation_conserves_mileage_and_excludes_unknown_from_average():
    points = [
        Checkpoint(i, (i, 0), mile, datetime.now(UTC)) for i, mile in enumerate([0, 10, 20, 30, 34])
    ]
    risks = [classify(Weather(30, wind, 0, 0), 20_000) for wind in [15, 35, 15, 15, None]]
    metrics, segments = aggregate(points, risks)
    assert segments == [Risk.HIGH, Risk.HIGH, Risk.LOW, None]
    assert sum(metrics["mileage"].values()) == 34
    assert metrics["mileage"]["Unknown"] == 4
    assert metrics["coverage"] == pytest.approx(30 / 34)
    assert metrics["average"] == pytest.approx(40 / 30)


def test_known_no_travel_survives_missing_forecast():
    points = [Checkpoint(i, (i, 0), i * 10, datetime.now(UTC)) for i in range(2)]
    a = classify(Weather(30, 58, None, 0), 0)
    b = classify(Weather(30, 22, 0, 0), 0)
    stats, _ = aggregate(points, [a, b])
    assert stats["mileage"]["No Travel"] == 10
    assert stats["coverage"] == 0
    assert stats["complete"] is False


def route(id, severe=0, high=0, avg=0, seconds=100, blocked=0, complete=True):
    return {
        "id": id,
        "duration_s": seconds,
        "risk": {
            "mileage": {
                **dict.fromkeys(LABELS, 0),
                "Severe": severe,
                "High": high,
                "No Travel": blocked,
            },
            "average": avg,
            "complete": complete,
        },
    }


@pytest.mark.parametrize(
    ("other", "reason"),
    [
        (route("2", severe=2, high=0, avg=0, seconds=50), "Fewest Severe miles"),
        (route("2", severe=1, high=3, avg=0, seconds=50), "Fewest High miles"),
        (route("2", severe=1, high=2, avg=0.4, seconds=50), "Lowest average risk"),
        (route("2", severe=1, high=2, avg=0.2, seconds=150), "Shortest travel time"),
        (route("2", severe=1, high=2, avg=0.2, seconds=100), "Tied"),
    ],
)
def test_recommendation_lexicographic_and_ties(other, reason):
    result = recommend([other, route("1", severe=1, high=2, avg=0.2)])
    assert result["route_id"] == "1"
    assert result["explanation"].startswith(reason)


def test_safety_eligibility_and_versus_fastest():
    result = recommend(
        [route("1", blocked=5, seconds=30), route("2", complete=False), route("3", avg=3)]
    )
    assert result["route_id"] == "3"
    assert result["fastest_id"] == "1"
    assert result["versus_fastest"]["extra_seconds"] == 70
    assert set(result["excluded"]) == {"1", "2"}


@pytest.mark.parametrize(
    ("routes", "summary"),
    [
        ([route("1", blocked=3), route("2", blocked=5)], "Every option contains No Travel"),
        ([route("1", complete=False), route("2", complete=False)], "No route can be recommended"),
    ],
)
def test_no_recommendation(routes, summary):
    result = recommend(routes)
    assert result["route_id"] is None
    assert result["explanation"].startswith(summary)
