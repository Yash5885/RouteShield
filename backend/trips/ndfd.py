"""NOAA/NWS National Digital Forecast Database DWML adapter."""

from bisect import bisect_right
from datetime import datetime
from decimal import Decimal
from itertools import pairwise
from math import isfinite
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .errors import ServiceError
from .models_core import Coord, Weather

URL = "https://digital.weather.gov/xml/sample_products/browser_interface/ndfdXMLclient.php"
SOURCE = "NOAA/NWS NDFD"
KNOT_TO_MPH = 1.150779448
HOUR = 3600
MAX_XML_BYTES = 2_000_000
RAIN_TYPES = frozenset({"rain", "rain showers", "drizzle", "thunderstorms"})
FROZEN_TYPES = frozenset(
    {"snow", "snow showers", "freezing rain", "freezing drizzle", "ice pellets", "hail"}
)
OTHER_TYPES = frozenset(
    {"fog", "freezing fog", "haze", "smoke", "blowing dust", "blowing snow", "frost", "none"}
)


def point_key(coord: Coord) -> Coord:
    return round(coord[0], 2), round(coord[1], 2)


def timestamp(text: str | None) -> int:
    value = datetime.fromisoformat(text or "")
    if value.utcoffset() is None:
        raise ValueError("Missing timestamp offset")
    return int(value.timestamp())


def reading(element: Element, *, nonnegative: bool = False) -> float | None:
    try:
        value = float(element.text or "")
    except ValueError:
        return None
    return value if isfinite(value) and (not nonnegative or value >= 0) else None


def field(node: Element, path: str, layouts: dict, units: str | None = None):
    series = node.find(path)
    if series is None or (units and series.get("units") != units):
        return [], [], []
    starts, ends = layouts.get(series.get("time-layout"), ([], []))
    return starts, ends, series.findall("value" if units else "weather-conditions")


def instantaneous(node: Element, path: str, layouts: dict, units: str) -> dict[int, float]:
    starts, _, values = field(node, path, layouts, units)
    readings = {}
    for stamp, value in zip(starts, values, strict=False):
        result = reading(value, nonnegative=units == "knots")
        if result is not None:
            readings[stamp] = result
    for first, last in pairwise(starts):
        if first in readings and last in readings and 0 < last - first <= 3 * HOUR:
            for hour in range(first + HOUR, last, HOUR):
                fraction = (hour - first) / (last - first)
                readings[hour] = readings[first] + fraction * (readings[last] - readings[first])
    return readings


def accumulations(node: Element, kind: str, layouts: dict) -> dict[tuple[int, int], float | None]:
    starts, ends, values = field(node, f"precipitation[@type='{kind}']", layouts, "inches")
    return {
        (start, end): reading(value, nonnegative=True)
        for start, end, value in zip(starts, ends, values, strict=False)
        if 0 < end - start <= 6 * HOUR
    }


def rain_amount(
    qpf: float | None, snow: float | None, ice: float | None, types: set[str]
) -> float | None:
    if qpf is None or qpf == 0:
        return qpf
    precip_types = types - OTHER_TYPES
    if precip_types and precip_types <= FROZEN_TYPES:
        return 0.0
    if snow == ice == 0 and precip_types <= RAIN_TYPES:
        return qpf
    return None  # Mixed or unexplained frozen precipitation has no quantitative rain split.


def parse_location(node: Element, layouts: dict) -> dict[int, Weather]:
    temps = instantaneous(node, "temperature[@type='hourly']", layouts, "Fahrenheit")
    winds = instantaneous(node, "wind-speed[@type='sustained']", layouts, "knots")
    liquid = accumulations(node, "liquid", layouts)
    snow = accumulations(node, "snow", layouts)
    ice = accumulations(node, "ice", layouts)
    phase_times, _, phase_elements = field(node, "weather", layouts)
    phase = {
        stamp: {
            value.get("weather-type", "").lower()
            for value in element.findall("value")
            if value.get("weather-type")
        }
        for stamp, element in zip(phase_times, phase_elements, strict=False)
        if element.get("{http://www.w3.org/2001/XMLSchema-instance}nil") != "true"
    }
    phase_times = sorted(phase)
    hourly_rain, hourly_snow = {}, {}
    for start, end in liquid.keys() | snow.keys():
        duration = Decimal(end - start) / HOUR
        first = bisect_right(phase_times, start - 1)
        types = set().union(
            *(phase[t] for t in phase_times[first : bisect_right(phase_times, end - 1)])
        )
        prior = bisect_right(phase_times, start) - 1
        if prior >= 0 and start - phase_times[prior] < 3 * HOUR:
            types.update(phase[phase_times[prior]])
        depth = snow.get((start, end))
        amount = rain_amount(liquid.get((start, end)), depth, ice.get((start, end)), types)
        for hour in range(start + HOUR, end + 1, HOUR):
            hourly_rain[hour] = (
                float(Decimal(str(amount)) / duration) if amount is not None else None
            )
            hourly_snow[hour] = float(Decimal(str(depth)) / duration) if depth is not None else None

    return {
        hour: Weather(
            temps.get(hour),
            winds[hour] * KNOT_TO_MPH if hour in winds else None,
            hourly_rain.get(hour),
            hourly_snow.get(hour),
        )
        for hour in temps.keys() | winds.keys() | hourly_rain.keys() | hourly_snow.keys()
    }


def parse_dwml(xml: bytes) -> dict[Coord, dict[int, Weather]]:
    root = fromstring(xml, forbid_dtd=True)
    if root.tag != "dwml":
        raise ValueError("Expected NDFD forecast document")
    result = {}
    for data in root.findall("data"):
        locations, layouts = {}, {}
        for location in data.findall("location"):
            point, key = location.find("point"), location.findtext("location-key")
            if point is not None and key:
                lon, lat = float(point.attrib["longitude"]), float(point.attrib["latitude"])
                locations[key] = point_key((lon, lat))
        for layout in data.findall("time-layout"):
            layouts[layout.findtext("layout-key")] = (
                [timestamp(item.text) for item in layout.findall("start-valid-time")],
                [timestamp(item.text) for item in layout.findall("end-valid-time")],
            )
        for parameters in data.findall("parameters"):
            if (key := parameters.get("applicable-location")) in locations:
                result[locations[key]] = parse_location(parameters, layouts)
    return result


def fetch_batch(client: httpx.Client, points: list[Coord]) -> dict[Coord, dict[int, Weather]]:
    params = {name: name for name in ("temp", "wspd", "qpf", "snow", "wx", "iceaccum")}
    params.update(
        listLatLon=" ".join(f"{lat:.2f},{lon:.2f}" for lon, lat in points),
        product="time-series",
        XMLformat="DWML",
        Unit="e",
    )
    try:
        with client.stream(
            "GET", URL, params=params, timeout=httpx.Timeout(14, connect=4)
        ) as response:
            response.raise_for_status()
            xml = bytearray()
            for chunk in response.iter_bytes(chunk_size=65536):
                xml.extend(chunk)
                if len(xml) > MAX_XML_BYTES:
                    raise ValueError("Forecast response too large")
        return parse_dwml(bytes(xml))
    except httpx.HTTPStatusError as error:
        code = "provider_quota" if error.response.status_code == 429 else "provider_unavailable"
        raise ServiceError(
            code, "The National Weather Service forecast is temporarily unavailable."
        ) from None
    except (httpx.TransportError, ParseError, DefusedXmlException, KeyError, TypeError, ValueError):
        raise ServiceError(
            "weather_response", "The National Weather Service forecast could not be processed."
        ) from None
