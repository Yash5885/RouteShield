from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import httpx

from . import ndfd
from .demo import DESTINATION, ORIGIN, demo_reading, demo_routes
from .errors import ServiceError
from .geometry import LinearRoute, corridor_samples
from .models_core import MILE_METERS, Coord, Weather
from .providers import (
    FORECAST_HOURS,
    OPEN_METEO,
    Series,
    get_forecasts,
    hourly_reference,
    lookup,
    match_weather,
    truck_routes,
    weather_key,
)
from .risk import LABELS, aggregate, classify, recommend

STAGES = (
    "Resolving locations",
    "Generating alternative routes",
    "Calculating checkpoint ETAs",
    "Retrieving weather forecasts",
    "Evaluating route risks",
    "Ranking route alternatives",
)


def analyze_trip(request: dict, progress, now: datetime | None = None) -> tuple[dict, dict]:
    now = now or datetime.now(UTC)
    reference = hourly_reference(now)
    demo = request["mode"] == "demo"
    departure = request.get("departure_time", reference)
    zone = request.get("timezone", "America/Denver")
    load = request["load_weight_lbs"]
    interval = request["checkpoint_interval_miles"]
    warnings = []

    def resolve_location(value: str | dict) -> dict:
        if isinstance(value, dict):
            return value
        matches = lookup(value, client)
        if not matches:
            raise ServiceError(
                "location_not_found", f"No match for {value}. Choose a location from search.", 422
            )
        return matches[0]

    with httpx.Client(
        timeout=httpx.Timeout(7, connect=3.5), limits=httpx.Limits(max_connections=6)
    ) as client:
        progress(STAGES[0])
        origin, destination = (
            (ORIGIN, DESTINATION)
            if demo
            else (resolve_location(request["origin"]), resolve_location(request["destination"]))
        )
        start, end = ((p["longitude"], p["latitude"]) for p in (origin, destination))
        if start == end:
            raise ServiceError(
                "same_location", "Origin and destination must be different locations.", 400
            )
        progress(STAGES[1])
        routes = demo_routes() if demo else truck_routes(start, end, client)
        if len(routes) < 3:
            warnings.append(
                f"The provider returned {len(routes)} distinct route{'s' if len(routes) != 1 else ''} for this trip."
            )
        progress(STAGES[2])
        linear_routes = [LinearRoute.build(route) for route in routes]
        checkpoints = [route.checkpoints(interval, departure) for route in linear_routes]
        if any(route.method == "distance_proportional" for route in linear_routes):
            warnings.append("Some checkpoint ETAs use distance-proportional estimates.")
        if not demo and any(
            points[-1].eta >= reference + timedelta(hours=FORECAST_HOURS - 1)
            for points in checkpoints
        ):
            warnings.append("One or more arrivals extend beyond the available forecast horizon.")
        samples = corridor_samples(linear_routes)
        progress(STAGES[3])
        points = samples + [p.coordinate for route in checkpoints for p in route]
        forecasts = {} if demo else get_forecasts(points, reference, client)

    weather_sources = sorted({entry.source for entry in forecasts.values()})
    if ndfd.SOURCE in weather_sources:
        warnings.append(
            "NOAA/NWS supplies fallback forecasts. Precipitation rates are six-hour averages, and mixed rain amounts may be unavailable."
        )

    def get_reading(point: Coord, at: datetime) -> tuple[Weather, datetime | None, Series | None]:
        if demo:
            return demo_reading(point, at, reference), hourly_reference(at), None
        series = forecasts.get(weather_key(point))
        reading, stamp = match_weather(series, at)
        return reading, stamp, series

    progress(STAGES[4])
    output = []
    for route, linear, points in zip(routes, linear_routes, checkpoints, strict=True):
        readings = [get_reading(point.coordinate, point.eta) for point in points]
        risks = [classify(reading, load) for reading, _, _ in readings]
        metrics, levels = aggregate(points, risks)
        segments = [
            {"risk": LABELS[level if level is not None else 5], "coordinates": linear.slice(a, b)}
            for (a, b), level in zip(pairwise(points), levels, strict=True)
        ]
        output.append(
            {
                "id": route.id,
                "name": route.name,
                "distance_miles": route.distance_m / MILE_METERS,
                "duration_s": route.duration_s,
                "arrival": points[-1].eta,
                "eta_method": linear.method,
                "profile": route.profile,
                "geometry": route.coordinates,
                "risk": metrics,
                "segments": segments,
                "checkpoints": [
                    {
                        **asdict(point),
                        "weather": asdict(reading),
                        "forecast_at": stamp,
                        "retrieved_at": series.retrieved_at if series else None,
                        "forecast_provider": series.source if series else None,
                        "risk": LABELS[risk.combined if risk.combined is not None else 5],
                        "risk_score": risk.combined,
                        "individual": {
                            name: LABELS[level if level is not None else 5]
                            for name, level in (
                                ("wind", risk.wind),
                                ("rain", risk.rain),
                                ("snow", risk.snow),
                            )
                        },
                        "escalation": risk.escalation,
                        "known_no_travel": risk.known_no_travel,
                        "reasons": risk.reasons,
                    }
                    for point, (reading, stamp, series), risk in zip(
                        points, readings, risks, strict=True
                    )
                ],
            }
        )
    if not demo and not weather_sources:
        warnings.append(
            "Live forecasts are unavailable. Try again later. Routes remain unclassified."
        )
    elif not demo and any(not route["risk"]["complete"] for route in output):
        warnings.append(
            "Forecast gaps leave some intervals Unknown. Those routes are ineligible for recommendation."
        )

    timeline = []
    samples_available = False
    for point in samples:
        readings = []
        for hour in range(49):
            reading, _, _ = get_reading(point, reference + timedelta(hours=hour))
            assessment = classify(reading, load)
            values = [
                reading.temperature_f,
                reading.wind_mph,
                reading.rain_in,
                reading.snow_in,
                assessment.combined,
            ]
            if any(value is not None for value in values):
                samples_available = True
            readings.append(values)
        provider = forecasts.get(weather_key(point))
        timeline.append(
            {
                "coordinate": point,
                "hours": readings,
                "provider": provider.source if provider else None,
            }
        )
    if not samples_available and weather_sources:
        warnings.append("The corridor forecast is unavailable right now.")
    progress(STAGES[5])
    return (
        {
            "mode": request["mode"],
            "origin": origin,
            "destination": destination,
            "departure": departure,
            "timezone": zone,
            "load_weight_lbs": load,
            "checkpoint_interval_miles": interval,
            "routes": output,
            "recommendation": recommend(output),
            "warnings": warnings,
            "forecast_reference": reference,
            "forecast_retrieved_at": min(
                (item.retrieved_at for item in forecasts.values()), default=None
            ),
            "providers": {
                "routing": "OSRM route fixtures"
                if demo
                else "OpenRouteService · Heavy goods vehicle",
                "weather": "Synthetic demonstration"
                if demo
                else " + ".join(sorted(weather_sources, key=lambda source: source != OPEN_METEO))
                or "Forecast unavailable",
            },
        },
        {"reference": reference, "samples": timeline},
    )
