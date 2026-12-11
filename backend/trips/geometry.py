from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from math import asin, atan2, cos, degrees, hypot, isclose, radians, sin, sqrt

from .models_core import MILE_METERS, Checkpoint, Coord, Route

EARTH_RADIUS_M = 6_371_008.8


def haversine(a: Coord, b: Coord) -> float:
    longitude, latitude = map(radians, a)
    end_longitude, end_latitude = map(radians, b)
    h = sin((end_latitude - latitude) / 2) ** 2 + (
        cos(latitude) * cos(end_latitude) * sin((end_longitude - longitude) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * asin(min(1, sqrt(h)))


def interpolate(a: Coord, b: Coord, fraction: float) -> Coord:
    if fraction <= 0 or a == b:
        return a
    if fraction >= 1:
        return b
    distance = haversine(a, b) / EARTH_RADIUS_M
    if distance < 1e-12:
        return a
    start_weight = sin((1 - fraction) * distance) / sin(distance)
    end_weight = sin(fraction * distance) / sin(distance)
    lon1, lat1 = map(radians, a)
    lon2, lat2 = map(radians, b)
    x = start_weight * cos(lat1) * cos(lon1) + end_weight * cos(lat2) * cos(lon2)
    y = start_weight * cos(lat1) * sin(lon1) + end_weight * cos(lat2) * sin(lon2)
    z = start_weight * sin(lat1) + end_weight * sin(lat2)
    return degrees(atan2(y, x)), degrees(atan2(z, hypot(x, y)))


@dataclass
class LinearRoute:
    coordinates: list[Coord]
    meters: list[float]
    seconds: list[float]
    method: str

    @classmethod
    def build(cls, route: Route):
        edge_meters = [haversine(a, b) for a, b in pairwise(route.coordinates)]
        if not edge_meters or not sum(edge_meters) or route.distance_m <= 0:
            raise ValueError("Route has no traversable geometry.")
        meters, seconds = [0.0], [0.0]
        legs = route.legs
        method = "provider_segments"
        if not (
            legs
            and legs[0].start == 0
            and legs[-1].end == len(edge_meters)
            and all(a.end == b.start for a, b in pairwise(legs))
            and all(
                0 <= leg.start < leg.end <= len(edge_meters)
                and leg.distance_m > 0
                and leg.duration_s > 0
                and sum(edge_meters[leg.start : leg.end]) > 0
                for leg in legs
            )
        ):
            method = "distance_proportional"
            cumulative = 0.0
            geometry_length = sum(edge_meters)
            for edge in edge_meters:
                cumulative += edge
                meters.append(cumulative / geometry_length * route.distance_m)
                seconds.append(cumulative / geometry_length * route.duration_s)
        else:
            leg_meters = sum(leg.distance_m for leg in legs)
            leg_seconds = sum(leg.duration_s for leg in legs)
            for leg in legs:
                length = sum(edge_meters[leg.start : leg.end])
                for edge in edge_meters[leg.start : leg.end]:
                    meters.append(
                        meters[-1] + edge / length * leg.distance_m * route.distance_m / leg_meters
                    )
                    seconds.append(
                        seconds[-1]
                        + edge / length * leg.duration_s * route.duration_s / leg_seconds
                    )
        meters[-1], seconds[-1] = route.distance_m, route.duration_s
        return cls(route.coordinates, meters, seconds, method)

    def position(self, meters: float) -> tuple[Coord, float]:
        if meters <= 0:
            return self.coordinates[0], 0.0
        if meters >= self.meters[-1]:
            return self.coordinates[-1], self.seconds[-1]
        index = bisect_left(self.meters, meters)
        fraction = (meters - self.meters[index - 1]) / (self.meters[index] - self.meters[index - 1])
        coordinate = interpolate(self.coordinates[index - 1], self.coordinates[index], fraction)
        seconds = self.seconds[index - 1] + fraction * (
            self.seconds[index] - self.seconds[index - 1]
        )
        return coordinate, seconds

    def slice(self, start: Checkpoint, end: Checkpoint) -> list[Coord]:
        first = bisect_left(self.meters, start.miles * MILE_METERS)
        last = bisect_left(self.meters, end.miles * MILE_METERS)
        return [start.coordinate, *self.coordinates[first:last], end.coordinate]

    def checkpoints(self, interval_miles: int, departure: datetime) -> list[Checkpoint]:
        total = self.meters[-1]
        interval = interval_miles * MILE_METERS
        distances = [0.0]
        for index in range(1, int(total / interval) + 1):
            distance = index * interval
            if not isclose(distance, total, abs_tol=1e-5):
                distances.append(distance)
        distances.append(total)
        return [
            Checkpoint(
                index, coordinate, distance / MILE_METERS, departure + timedelta(seconds=seconds)
            )
            for index, distance in enumerate(distances, 1)
            for coordinate, seconds in [self.position(distance)]
        ]


def corridor_samples(routes: list[LinearRoute]) -> list[Coord]:
    """Sample along each route and about 12 km to either side of local bearings."""
    points: dict[Coord, None] = {}
    for route in routes:
        total = route.meters[-1]
        count = max(4, min(12, round(total / 32_000)))
        for index in range(count):
            distance = total * index / (count - 1)
            lon, lat = route.position(distance)[0]
            start = route.position(max(0, distance - 3000))[0]
            end = route.position(min(total, distance + 3000))[0]
            dy = end[1] - start[1]
            scale = max(0.1, cos(radians(lat)))
            dx = ((end[0] - start[0] + 180) % 360 - 180) * scale
            bearing = atan2(dy, dx)
            for offset in (0, -0.11, 0.11):
                sample_lon = (lon - offset * sin(bearing) / scale + 180) % 360 - 180
                sample_lat = max(-85, min(85, lat + offset * cos(bearing)))
                points[(round(sample_lon, 2), round(sample_lat, 2))] = None
    return list(points)
