from dataclasses import dataclass
from datetime import datetime

Coord = tuple[float, float]  # Longitude, latitude (GeoJSON/WGS84).
MILE_METERS = 1609.344


@dataclass(frozen=True)
class Leg:
    start: int
    end: int
    distance_m: float
    duration_s: float
    road: str = ""


@dataclass(frozen=True)
class Route:
    id: str
    name: str
    coordinates: list[Coord]
    distance_m: float
    duration_s: float
    legs: tuple[Leg, ...]
    profile: str


@dataclass(frozen=True)
class Checkpoint:
    index: int
    coordinate: Coord
    miles: float
    eta: datetime


@dataclass(frozen=True)
class Weather:
    temperature_f: float | None
    wind_mph: float | None
    rain_in: float | None
    snow_in: float | None
