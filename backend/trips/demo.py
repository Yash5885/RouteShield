import json
from datetime import datetime
from functools import lru_cache
from math import cos, exp, sin
from pathlib import Path

from .models_core import Coord, Leg, Route, Weather

ORIGIN = {"name": "Denver, CO", "latitude": 39.7392, "longitude": -104.9903}
DESTINATION = {"name": "Grand Junction, CO", "latitude": 39.0639, "longitude": -108.5506}


@lru_cache(maxsize=1)
def demo_routes() -> list[Route]:
    data = json.loads(Path(__file__).with_name("demo_routes.json").read_text(encoding="utf-8"))
    return [
        Route(
            route["id"],
            route["name"],
            list(map(tuple, route["coordinates"])),
            route["distance_m"],
            route["duration_s"],
            tuple(Leg(*leg) for leg in route["legs"]),
            "demo-osrm-car",
        )
        for route in data
    ]


def demo_reading(point: Coord, at: datetime, reference: datetime) -> Weather:
    """Deterministic synthetic weather cells superimposed over the recorded road routes."""
    lon, lat = point
    hour = (at - reference).total_seconds() / 3600

    def cell(x, y, sx, sy):
        return exp(-(((lon - x) / sx) ** 2) - ((lat - y) / sy) ** 2)

    shift = 0.018 * hour
    ridge = cell(-105.93 + shift, 39.68, 0.46, 0.17)
    valley = cell(-106.32 + shift, 39.13, 0.26, 0.28)
    south = cell(-106.55 + shift, 38.54, 0.8, 0.24)
    north = cell(-107.42 + shift, 39.62, 0.6, 0.19)
    wind = 15 + 27 * ridge + 38 * valley + 19 * south + 19 * north
    rain = 0.018 + 0.35 * south + 0.10 * north
    snow = 0.05 + 0.94 * ridge + 1.34 * valley
    temperature = 47 - 20 * ridge - 17 * valley - 6 * north + 6 * sin(hour / 4) + 4 * cos(lon)
    return Weather(*(round(value, 3) for value in (temperature, wind, rain, snow)))
