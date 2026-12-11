from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers as s


class Place(s.Serializer):
    name = s.CharField(max_length=200)
    latitude = s.FloatField(min_value=-85, max_value=85)
    longitude = s.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        from math import isfinite

        if not all(isfinite(attrs[name]) for name in ("latitude", "longitude")):
            raise s.ValidationError("Use finite geographic coordinates.")
        return attrs


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string"},
            {
                "type": "object",
                "required": ["name", "latitude", "longitude"],
                "properties": {
                    "name": {"type": "string"},
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                },
            },
        ]
    }
)
class LocationInput(s.Field):
    def to_internal_value(self, data):
        if isinstance(data, str):
            return s.CharField(min_length=2, max_length=200).run_validation(data)
        serializer = Place(data=data)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data


class AnalyzeInput(s.Serializer):
    mode = s.ChoiceField(choices=["live", "demo"], default="live")
    origin = LocationInput(required=False)
    destination = LocationInput(required=False)
    departure_time = s.CharField(max_length=50, required=False)
    timezone = s.CharField(max_length=64, required=False)
    load_weight_lbs = s.IntegerField(min_value=0, max_value=200_000, required=False)
    checkpoint_interval_miles = s.ChoiceField(choices=[10, 25, 50], default=25)

    def validate(self, attrs):
        if attrs["mode"] == "live":
            required = ("origin", "destination", "departure_time", "timezone", "load_weight_lbs")
            if errors := {
                key: "This field is required for live analysis."
                for key in required
                if key not in attrs
            }:
                raise s.ValidationError(errors)
        attrs.setdefault("load_weight_lbs", 42_000)
        zone = attrs.setdefault("timezone", "America/Denver")
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            raise s.ValidationError({"timezone": "Select a valid IANA timezone."}) from None
        if value := attrs.get("departure_time"):
            try:
                departure = parse_datetime(value)
            except ValueError:
                departure = None
            if departure is None or departure.utcoffset() is None:
                raise s.ValidationError(
                    {"departure_time": "Use an ISO 8601 datetime with an explicit UTC offset."}
                )
            departure = departure.astimezone(UTC)
            now = datetime.now(UTC)
            if not now - timedelta(hours=1) <= departure <= now + timedelta(days=7):
                raise s.ValidationError(
                    {"departure_time": "Choose a departure within the next seven days."}
                )
            attrs["departure_time"] = departure
        return attrs


class WeatherReading(s.Serializer):
    temperature_f = s.FloatField(allow_null=True)
    wind_mph = s.FloatField(allow_null=True)
    rain_in = s.FloatField(allow_null=True)
    snow_in = s.FloatField(allow_null=True)


def coordinate():
    return s.ListField(child=s.FloatField(), min_length=2, max_length=2)


class CheckpointResponse(s.Serializer):
    index = s.IntegerField()
    coordinate = coordinate()
    miles = s.FloatField()
    eta = s.DateTimeField()
    weather = WeatherReading()
    forecast_at = s.DateTimeField(allow_null=True)
    retrieved_at = s.DateTimeField(allow_null=True)
    forecast_provider = s.CharField(allow_null=True)
    risk = s.CharField()
    risk_score = s.IntegerField(allow_null=True)
    individual = s.DictField(child=s.CharField())
    escalation = s.CharField(allow_null=True)
    known_no_travel = s.BooleanField()
    reasons = s.ListField(child=s.CharField())


class RouteRisk(s.Serializer):
    mileage = s.DictField(child=s.FloatField())
    average = s.FloatField(allow_null=True)
    coverage = s.FloatField()
    complete = s.BooleanField()


class Segment(s.Serializer):
    risk = s.CharField()
    coordinates = s.ListField(child=coordinate())


class RouteResponse(s.Serializer):
    id = s.CharField()
    name = s.CharField()
    distance_miles = s.FloatField()
    duration_s = s.FloatField()
    arrival = s.DateTimeField()
    eta_method = s.CharField()
    profile = s.CharField()
    geometry = s.ListField(child=coordinate())
    risk = RouteRisk()
    checkpoints = CheckpointResponse(many=True)
    segments = Segment(many=True)


class Recommendation(s.Serializer):
    route_id = s.CharField(allow_null=True)
    fastest_id = s.CharField()
    ranked_ids = s.ListField(child=s.CharField())
    excluded = s.DictField(child=s.CharField())
    criteria = s.ListField(child=s.CharField())
    explanation = s.CharField()
    versus_fastest = s.DictField(child=s.FloatField(), allow_null=True)


class AnalysisResponse(s.Serializer):
    mode = s.CharField()
    origin = Place()
    destination = Place()
    departure = s.DateTimeField()
    timezone = s.CharField()
    load_weight_lbs = s.IntegerField()
    checkpoint_interval_miles = s.IntegerField()
    routes = RouteResponse(many=True)
    recommendation = Recommendation()
    warnings = s.ListField(child=s.CharField())
    forecast_reference = s.DateTimeField()
    forecast_retrieved_at = s.DateTimeField(allow_null=True)
    providers = s.DictField(child=s.CharField())


class Job(s.Serializer):
    id = s.UUIDField()
    status = s.ChoiceField(choices=["queued", "running", "complete", "failed"])
    stage = s.CharField(required=False)
    result = AnalysisResponse(required=False)
    error = s.DictField(required=False)


class Sample(s.Serializer):
    coordinate = coordinate()
    provider = s.CharField(allow_null=True)
    hours = s.ListField(
        child=s.ListField(child=s.FloatField(allow_null=True), min_length=5, max_length=5),
        min_length=49,
        max_length=49,
        help_text="Hourly [temperature °F, wind mph, rain in/h, snow in/h, combined risk score].",
    )


class Timeline(s.Serializer):
    reference = s.DateTimeField()
    samples = Sample(many=True)
