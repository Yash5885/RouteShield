import httpx
from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import jobs
from .errors import ServiceError
from .providers import lookup, require_key
from .serializers import AnalyzeInput, Job, Place, Timeline


class GeocodeLimit(AnonRateThrottle):
    scope = "geocode"


class AnalysisLimit(AnonRateThrottle):
    scope = "analysis"


class PollLimit(AnonRateThrottle):
    scope = "poll"


@extend_schema(
    responses=inline_serializer(
        "Health",
        fields={
            "status": serializers.CharField(),
            "live_configured": serializers.BooleanField(),
        },
    )
)
@api_view(["GET"])
def health(request):
    return Response({"status": "ok", "live_configured": bool(settings.ORS_API_KEY)})


@extend_schema(
    parameters=[OpenApiParameter("query", str, required=True)], responses=Place(many=True)
)
@api_view(["GET"])
@throttle_classes([GeocodeLimit])
def geocode(request):
    query = serializers.CharField(max_length=200, min_length=2).run_validation(
        request.query_params.get("query", "")
    )
    with httpx.Client(timeout=httpx.Timeout(5, connect=3)) as client:
        return Response(lookup(query, client))


@extend_schema(request=AnalyzeInput, responses={202: Job})
@api_view(["POST"])
@throttle_classes([AnalysisLimit])
def analyze(request):
    if int(request.META.get("CONTENT_LENGTH") or 0) > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
        raise ServiceError("body_too_large", "The trip request exceeds 16 KB.", 413)
    serializer = AnalyzeInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if data["mode"] == "live":
        require_key()
    identifier = jobs.submit(data)
    return Response({"id": identifier, "status": "queued"}, status=202)


@extend_schema(responses=Job)
@api_view(["GET"])
@throttle_classes([PollLimit])
def status(request, analysis_id):
    if (current := jobs.snapshot(analysis_id)) is None:
        raise ServiceError(
            "analysis_expired", "This analysis has expired. Run the trip again.", 404
        )
    return Response(current, headers={"Cache-Control": "no-store"})


@extend_schema(responses=Timeline)
@api_view(["GET"])
@throttle_classes([PollLimit])
def weather(request, analysis_id):
    if (forecast := jobs.timeline(analysis_id)) is None:
        raise ServiceError("weather_not_ready", "No forecast is available for this analysis.", 404)
    return Response(forecast, headers={"Cache-Control": "private, max-age=300"})
