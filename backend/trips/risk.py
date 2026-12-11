from dataclasses import dataclass
from enum import IntEnum
from itertools import pairwise

from .models_core import Checkpoint, Weather


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


LABELS = ("Low", "Moderate", "High", "Severe", "No Travel", "Unknown")


@dataclass(frozen=True)
class Assessment:
    wind: Risk | None
    rain: Risk | None
    snow: Risk | None
    combined: Risk | None
    known_no_travel: bool
    escalation: str | None
    reasons: list[str]


def threshold(
    value: float | None,
    lower: float,
    high: float,
    severe: float,
    maximum: float,
    *,
    inclusive_maximum: bool = False,
) -> Risk | None:
    if value is None:
        return None
    if value < lower:
        return Risk.LOW
    if value < high:
        return Risk.MODERATE
    if value < severe:
        return Risk.HIGH
    if value < maximum or (inclusive_maximum and value == maximum):
        return Risk.SEVERE
    return Risk.NO_TRAVEL


def classify(weather: Weather, load_lbs: int) -> Assessment:
    wind = threshold(weather.wind_mph, 25, 35, 45, 55)
    rain = threshold(weather.rain_in, 0.10, 0.25, 0.50, 1.00, inclusive_maximum=True)
    snow = threshold(weather.snow_in, 0.5, 1.0, 2.0, 3.0, inclusive_maximum=True)
    escalation, load_risk = None, Risk.LOW
    speed = weather.wind_mph
    if speed is not None and 45 <= speed < 55 and load_lbs > 30_000:
        load_risk = Risk.NO_TRAVEL
        escalation = f"{speed:g} mph wind with a {load_lbs:,} lb load triggers No Travel (45–<55 mph and >30,000 lb)."
    elif speed is not None and 35 <= speed < 45 and load_lbs > 40_000:
        load_risk = Risk.SEVERE
        escalation = f"{speed:g} mph wind with a {load_lbs:,} lb load triggers Severe (35–<45 mph and >40,000 lb)."

    readings = (
        ("Wind", speed, "mph", wind),
        ("Rain", weather.rain_in, "in/h", rain),
        ("Snow", weather.snow_in, "in/h", snow),
    )
    reasons = [
        f"{name}: {number:.6g} {unit} → {LABELS[level]}."
        if level is not None
        else f"{name} forecast unavailable."
        for name, number, unit, level in readings
    ]
    if weather.temperature_f is None:
        reasons.append("Temperature forecast unavailable.")
    if wind is Risk.NO_TRAVEL:
        reasons.append("Wind of 55 mph or more triggers No Travel at any load.")
    if escalation:
        reasons.append(escalation)
    known = max((load_risk, *(risk for risk in (wind, rain, snow) if risk is not None)))
    complete = None not in (wind, rain, snow, weather.temperature_f)
    return Assessment(
        wind, rain, snow, known if complete else None, known == Risk.NO_TRAVEL, escalation, reasons
    )


def aggregate(checkpoints: list[Checkpoint], risks: list[Assessment]) -> tuple[dict, list]:
    mileage = dict.fromkeys(LABELS, 0.0)
    weighted = complete_miles = 0.0
    levels = []
    for (start, a), (end, b) in pairwise(zip(checkpoints, risks, strict=True)):
        length = end.miles - start.miles
        complete = a.combined is not None and b.combined is not None
        if complete:
            complete_miles += length
        if a.known_no_travel or b.known_no_travel:
            risk = Risk.NO_TRAVEL
        elif complete:
            risk = max(a.combined, b.combined)
        else:
            risk = None
        levels.append(risk)
        mileage[LABELS[risk if risk is not None else 5]] += length
        if risk is not None:
            weighted += length * risk
    total = checkpoints[-1].miles
    classified = total - mileage["Unknown"]
    return {
        "mileage": mileage,
        "average": weighted / classified if classified > 1e-9 else None,
        "coverage": min(1, complete_miles / total),
        "complete": all(risk.combined is not None for risk in risks),
    }, levels


CRITERIA = ("Severe miles", "High miles", "Average risk", "Travel time")


def ranking_key(route: dict) -> tuple:
    metrics = route["risk"]
    return (
        metrics["mileage"]["Severe"],
        metrics["mileage"]["High"],
        metrics["average"],
        route["duration_s"],
    )


def recommend(routes: list[dict]) -> dict:
    fastest = min(routes, key=lambda route: (route["duration_s"], route["id"]))
    eligible = []
    exclusions = {}
    for route in routes:
        metrics = route["risk"]
        if metrics["mileage"]["No Travel"] > 0:
            exclusions[route["id"]] = "No Travel conditions along the route"
        elif not metrics["complete"]:
            exclusions[route["id"]] = "Incomplete weather coverage"
        else:
            eligible.append(route)
    eligible.sort(key=lambda route: (*ranking_key(route), route["id"]))
    preferred = eligible[0] if eligible else None
    if preferred is None:
        explanation = (
            "Every option contains No Travel conditions."
            if all(route["risk"]["mileage"]["No Travel"] > 0 for route in routes)
            else "No route can be recommended with the available forecast coverage."
        )
    elif len(eligible) == 1:
        explanation = "The only route with complete weather coverage and zero No Travel miles."
    else:
        leader, runner = ranking_key(preferred), ranking_key(eligible[1])
        criterion = next(
            (name for name, a, b in zip(CRITERIA, leader, runner, strict=True) if a != b), None
        )
        explanation = {
            "Severe miles": "Fewest Severe miles among eligible routes.",
            "High miles": "Fewest High miles among routes tied on Severe miles.",
            "Average risk": "Lowest average risk among routes tied on Severe and High miles.",
            "Travel time": "Shortest travel time among routes tied on all three risk criteria.",
            None: "Tied on all four criteria. Route order breaks the tie.",
        }[criterion]
    comparison = None
    if preferred:
        comparison = {"extra_seconds": preferred["duration_s"] - fastest["duration_s"]}
        for level in ("High", "Severe"):
            comparison[f"{level.lower()}_miles_delta"] = (
                preferred["risk"]["mileage"][level] - fastest["risk"]["mileage"][level]
            )
    return {
        "route_id": preferred["id"] if preferred else None,
        "fastest_id": fastest["id"],
        "ranked_ids": [route["id"] for route in eligible] + list(exclusions),
        "excluded": exclusions,
        "criteria": CRITERIA,
        "explanation": explanation,
        "versus_fastest": comparison,
    }
