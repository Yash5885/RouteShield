import hashlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from itertools import batched, groupby
from math import cos, hypot, isfinite, radians
from threading import Lock

import httpx
from django.conf import settings
from django.core.cache import cache, caches

from . import ndfd
from .errors import ServiceError
from .geometry import LinearRoute, haversine
from .models_core import Coord, Leg, Route, Weather

ORS = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
PELIAS = "https://api.heigit.org/pelias/v1/autocomplete"
METEO = "https://api.open-meteo.com/v1/forecast"
WEATHER_FIELDS = ("temperature_2m", "wind_speed_10m", "rain", "showers", "snowfall")
MAX_MILES = 1000
FORECAST_HOURS = 168
WEATHER_LOCK = Lock()
OPEN_METEO = "Open-Meteo"
METEO_COOLDOWN = "meteo:cooldown"
logger = logging.getLogger(__name__)


def retry_delay(value: str | None, default: float) -> float:
    if not value:
        return default
    if value.isdecimal():
        return float(value)
    try:
        return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return default


def request_json(client: httpx.Client, method: str, url: str, **options):
    for attempt in range(2):
        try:
            response = client.request(method, url, **options)
        except httpx.TransportError:
            if attempt == 0:
                time.sleep(0.3)
                continue
            raise ServiceError(
                "provider_unreachable", "The data provider could not be reached. Try again shortly."
            ) from None
        status = response.status_code
        if status in (401, 403):
            raise ServiceError(
                "provider_access",
                "The provider denied access. Verify the API key and provider quota.",
                503,
            )
        if status == 429 or status >= 500:
            wait = retry_delay(response.headers.get("Retry-After"), 1 if status == 429 else 0.5)
            if status == 429 and url == METEO:
                caches["weather"].set(METEO_COOLDOWN, True, max(900, int(wait)))
                raise ServiceError(
                    "provider_quota", "The forecast provider rate limit was reached.", 503
                )
            if attempt == 0 and wait <= 2:
                time.sleep(max(0.25, wait))
                continue
            if status == 429:
                raise ServiceError(
                    "provider_quota", "The provider rate limit was reached. Try again later.", 503
                )
            raise ServiceError(
                "provider_unavailable",
                "The data provider is temporarily unavailable. Try again shortly.",
                503,
            )
        try:
            data = response.json()
        except ValueError:
            raise ServiceError(
                "provider_response", "The data provider returned an unreadable response."
            ) from None
        return status, data
    raise AssertionError("Request loop did not complete.")


def require_key() -> str:
    if not settings.ORS_API_KEY:
        raise ServiceError(
            "live_not_configured",
            "Live routing needs a HeiGIT API key. Set ORS_API_KEY or try the demo.",
            503,
        )
    return settings.ORS_API_KEY


def lookup(query: str, client: httpx.Client) -> list[dict]:
    key = require_key()
    digest = hashlib.sha256(query.casefold().encode()).hexdigest()
    cache_key = f"pelias:{digest}"
    if (cached := cache.get(cache_key)) is not None:
        return cached
    status, data = request_json(
        client, "GET", PELIAS, params={"text": query, "size": 6}, headers={"Authorization": key}
    )
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise ServiceError("geocode_response", "Location search is temporarily unavailable.")
    results = []
    seen = set()
    for feature in data["features"]:
        try:
            coord = coordinate(feature["geometry"]["coordinates"])
            name = feature["properties"]["label"]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if coord in seen or not isinstance(name, str) or not name.strip():
            continue
        seen.add(coord)
        results.append({"name": name[:200], "longitude": coord[0], "latitude": coord[1]})
    cache.set(cache_key, results, 3600)
    return results


def coordinate(raw) -> Coord:
    lon, lat = float(raw[0]), float(raw[1])
    if not (-180 <= lon <= 180 and -85 <= lat <= 85):
        raise ValueError("Unsupported coordinate.")
    return lon, lat


def parse_ors_routes(data: dict) -> list[Route]:
    routes = []
    for feature in data["features"]:
        props = feature["properties"]
        summary = props["summary"]
        coordinates = [coordinate(point) for point in feature["geometry"]["coordinates"]]
        distance, duration = float(summary["distance"]), float(summary["duration"])
        if len(coordinates) < 2 or not all(isfinite(n) and n > 0 for n in (distance, duration)):
            continue
        legs = []
        for segment in props.get("segments", ()):
            for step in segment.get("steps", ()):
                start, end = step["way_points"]
                if end > start:
                    legs.append(
                        Leg(
                            start,
                            end,
                            float(step["distance"]),
                            float(step["duration"]),
                            step.get("name", ""),
                        )
                    )
        roads = {}
        for leg in legs:
            if leg.road and leg.road != "-":
                roads[leg.road] = roads.get(leg.road, 0) + leg.distance_m
        name = f"Via {max(roads, key=roads.get)}" if roads else "Truck route"
        routes.append(Route("", name, coordinates, distance, duration, tuple(legs), "driving-hgv"))
    return routes


def route_signature(route: Route) -> list[Coord]:
    linear = LinearRoute.build(route)
    return [
        linear.position(min(i, route.distance_m))[0]
        for i in range(0, int(route.distance_m) + 1000, 1000)
    ]


def is_distinct(candidate: list[Coord], signatures: list[list[Coord]]) -> bool:
    # Mark a corridor cell as covered if any existing sample falls within its neighboring cells.
    # Reject alternatives that differ only in short junction or local snap details.
    for signature in signatures:
        cells = {(round(lon * 100), round(lat * 100)) for lon, lat in signature}
        unmatched = 0
        for lon, lat in candidate:
            x, y = round(lon * 100), round(lat * 100)
            if all((x + dx, y + dy) not in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                unmatched += 1
        if unmatched < max(2, len(candidate) * 0.05):
            return False
    return True


def via_candidates(route: Route, origin: Coord, destination: Coord) -> list[Coord]:
    line = LinearRoute.build(route)
    lon, lat = line.position(route.distance_m / 2)[0]
    scale = max(0.1, cos(radians(lat)))
    dx = ((destination[0] - origin[0] + 180) % 360 - 180) * scale
    dy = destination[1] - origin[1]
    length = hypot(dx, dy)
    offset = min(0.58, max(0.17, route.distance_m / 800_000))
    return [
        (
            (lon - sign * offset * dy / length / scale + 180) % 360 - 180,
            max(-85.0, min(85.0, lat + sign * offset * dx / length)),
        )
        for sign in (1, -1)
    ]


def excess_retracing(signature: list[Coord]) -> bool:
    cells = [(round(lon * 100), round(lat * 100)) for lon, lat in signature]
    visits = [cell for cell, _ in groupby(cells)]
    return len(visits) - len(set(visits)) > max(2, len(visits) * 0.06)


def truck_routes(origin: Coord, destination: Coord, client: httpx.Client) -> list[Route]:
    key = require_key()
    proximity = haversine(origin, destination)
    if proximity > MAX_MILES * 1609.344:
        raise ServiceError(
            "trip_too_long", f"Analyze trips of {MAX_MILES:,} miles or less in sections.", 400
        )

    def directions(**parameters):
        code, data = request_json(
            client,
            "POST",
            ORS,
            headers={"Authorization": key},
            json={"coordinates": [origin, destination], "instructions": True, **parameters},
        )
        if 400 <= code < 500:
            return []
        if code != 200 or not isinstance(data, dict):
            raise ServiceError("route_response", "Routing provider returned an invalid response.")
        try:
            return parse_ors_routes(data)
        except (ValueError, TypeError, KeyError, IndexError):
            raise ServiceError(
                "route_response", "Routing provider returned invalid geometry."
            ) from None

    routes: list[Route] = []
    signatures: list[list[Coord]] = []
    base_options = {"vehicle_type": "hgv"}
    options = []
    if proximity < 100_000:
        options.append(
            {
                "alternative_routes": {
                    "target_count": 3,
                    "share_factor": 0.8,
                    "weight_factor": 1.65,
                },
                "options": base_options,
            }
        )
    options += [
        {"options": base_options},
        {"preference": "shortest", "options": base_options},
        {"options": {**base_options, "avoid_features": ["tollways"]}},
        {"options": {**base_options, "avoid_features": ["highways"]}},
    ]

    def requests():
        yield from ((parameters, None) for parameters in options)
        if routes and proximity >= 100_000:
            primary = routes[0]
            for via in via_candidates(primary, origin, destination):
                yield (
                    {
                        "coordinates": [origin, via, destination],
                        "radiuses": [1000, 3500, 1000],
                        "options": base_options,
                    },
                    primary,
                )

    for parameters, primary in requests():
        if len(routes) == 3:
            break
        try:
            found = directions(**parameters)
        except ServiceError:
            if routes:
                break
            raise
        for candidate in found:
            if candidate.distance_m > MAX_MILES * 1609.344:
                continue
            signature = route_signature(candidate)
            if primary and (
                candidate.distance_m > primary.distance_m * 1.35
                or candidate.duration_s > primary.duration_s * 1.60
                or excess_retracing(signature)
            ):
                continue
            if not routes or is_distinct(signature, signatures):
                routes.append(
                    Route(
                        str(len(routes) + 1),
                        candidate.name,
                        candidate.coordinates,
                        candidate.distance_m,
                        candidate.duration_s,
                        candidate.legs,
                        candidate.profile,
                    )
                )
                signatures.append(signature)
            if len(routes) == 3:
                break
    if not routes:
        raise ServiceError(
            "no_routes",
            "No truck route was found within 1,000 miles. Try different locations or a shorter leg.",
            422,
        )
    return routes


def numeric(value) -> float | None:
    return float(value) if type(value) in (int, float) and isfinite(value) else None


def nonnegative(value) -> float | None:
    result = numeric(value)
    return result if result is not None and result >= 0 else None


def normalize_row(temperature, wind, rain, showers, snow) -> Weather:
    rain_mm, shower_mm, snow_cm = map(nonnegative, (rain, showers, snow))
    return Weather(
        numeric(temperature),
        nonnegative(wind),
        float((Decimal(str(rain_mm)) + Decimal(str(shower_mm))) / Decimal("25.4"))
        if rain_mm is not None and shower_mm is not None
        else None,
        float(Decimal(str(snow_cm)) / Decimal("2.54")) if snow_cm is not None else None,
    )


@dataclass(frozen=True)
class Series:
    hours: dict[int, Weather]
    retrieved_at: datetime
    source: str = OPEN_METEO


def hourly_reference(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def weather_key(coord: Coord) -> Coord:
    return round(coord[0], 3), round(coord[1], 3)


def parse_weather(payload: dict, retrieved_at: datetime) -> Series:
    hourly = payload["hourly"]
    units = payload["hourly_units"]
    if any(
        units[name] != expected
        for name, expected in zip(WEATHER_FIELDS, ("°F", "mp/h", "mm", "mm", "cm"), strict=True)
    ):
        raise ValueError("Unexpected forecast units.")
    hours = {}
    for index, stamp in enumerate(hourly["time"]):
        if not isinstance(stamp, int):
            continue
        values = [hourly.get(field) or [] for field in WEATHER_FIELDS]
        hours[stamp] = normalize_row(
            *(series[index] if index < len(series) else None for series in values)
        )
    return Series(hours, retrieved_at)


def weather_batch(points: list[Coord], client: httpx.Client) -> list[Series | None]:
    status, data = request_json(
        client,
        "GET",
        METEO,
        params={
            "longitude": ",".join(str(point[0]) for point in points),
            "latitude": ",".join(str(point[1]) for point in points),
            "hourly": ",".join(WEATHER_FIELDS),
            "timeformat": "unixtime",
            "timezone": "GMT",
            "forecast_hours": FORECAST_HOURS,
            "wind_speed_unit": "mph",
            "temperature_unit": "fahrenheit",
        },
    )
    data = data if isinstance(data, list) else [data]
    if status != 200 or len(data) != len(points):
        raise ServiceError("weather_response", "Forecast provider returned invalid data.")
    retrieved_at = datetime.now(UTC)
    parsed = []
    for item in data:
        try:
            parsed.append(parse_weather(item, retrieved_at))
        except (KeyError, TypeError, ValueError):
            parsed.append(None)
    return parsed


def match_weather(series: Series | None, at: datetime) -> tuple[Weather, datetime | None]:
    """Instantaneous values use the nearest hour; accumulation uses the hour ending at/after ETA."""
    blank = Weather(None, None, None, None)
    if series is None:
        return blank, None
    seconds = at.timestamp()
    previous = int(seconds // 3600) * 3600
    instant = previous + (3600 if seconds - previous >= 1800 else 0)
    accumulation = previous + (3600 if seconds > previous else 0)
    first = series.hours.get(instant, blank)
    second = series.hours.get(accumulation, blank)
    return Weather(first.temperature_f, first.wind_mph, second.rain_in, second.snow_in), (
        datetime.fromtimestamp(instant, UTC)
        if instant in series.hours or accumulation in series.hours
        else None
    )


def get_forecasts(
    points: list[Coord], reference: datetime, client: httpx.Client
) -> dict[Coord, Series]:
    location_cache = caches["weather"]
    keys = {
        point: f"om:v1:{int(reference.timestamp())}:{point[0]}:{point[1]}"
        for point in dict.fromkeys(map(weather_key, points))
    }
    # Serialize cache misses across jobs while keeping bounded per-provider batching.
    with WEATHER_LOCK, ThreadPoolExecutor(max_workers=3) as executor:
        cached = location_cache.get_many(keys.values())
        result = {point: cached[key] for point, key in keys.items() if key in cached}
        pending = batched((point for point in keys if point not in result), 25, strict=False)
        first = next(pending, ())
        wave = (first,) if first else ()
        while wave and not location_cache.get(METEO_COOLDOWN):
            work = [executor.submit(weather_batch, list(batch), client) for batch in wave]
            for batch, future in zip(wave, work, strict=True):
                try:
                    entries = future.result()
                except ServiceError as error:
                    logger.warning(
                        "event=forecast_batch_failed source=meteo code=%s locations=%d",
                        error.get_codes(),
                        len(batch),
                    )
                    continue
                for point, forecast in zip(batch, entries, strict=True):
                    if forecast is not None and forecast.hours:
                        result[point] = forecast
                        location_cache.set(keys[point], forecast, 1500)
            wave = next(batched(pending, 3, strict=False), ())
        result.update(
            ndfd_forecasts([point for point in keys if point not in result], client, executor)
        )
    return result


def ndfd_forecasts(
    points: list[Coord], client: httpx.Client, executor: ThreadPoolExecutor
) -> dict[Coord, Series]:
    location_cache = caches["weather"]
    requested = {
        point: ndfd.point_key(point)
        for point in points
        if -180 <= point[0] <= -60 and 17 <= point[1] <= 72
    }
    keys = {point: f"ndfd:v1:{point[0]}:{point[1]}" for point in dict.fromkeys(requested.values())}
    cached = location_cache.get_many(keys.values())
    forecasts = {point: cached[key] for point, key in keys.items() if key in cached}
    batches = batched((point for point in keys if point not in forecasts), 50, strict=False)
    for wave in batched(batches, 2, strict=False):
        if location_cache.get("ndfd:cooldown"):
            break
        work = [executor.submit(ndfd.fetch_batch, client, list(batch)) for batch in wave]
        for batch, future in zip(wave, work, strict=True):
            try:
                data = future.result()
            except ServiceError as error:
                logger.warning(
                    "event=forecast_batch_failed source=ndfd code=%s locations=%d",
                    error.get_codes(),
                    len(batch),
                )
                if error.get_codes() == "provider_quota":
                    location_cache.set("ndfd:cooldown", True, 3600)
                data = {}
            retrieved_at = datetime.now(UTC)
            for point in batch:
                hours = data.get(point)
                series = Series(hours, retrieved_at, ndfd.SOURCE) if hours else None
                forecasts[point] = series
                location_cache.set(keys[point], series, 3600)
    return {
        point: forecasts[key] for point, key in requested.items() if forecasts.get(key) is not None
    }
