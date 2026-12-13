from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from .heatmap import build_heatmap
from .planner import plan_routes
from .risk import assess_checkpoint
from .serializers import (
    HeatmapRequestSerializer,
    HeatmapResponseSerializer,
    RiskAssessRequestSerializer,
    RiskAssessResponseSerializer,
    TripPlanRequestSerializer,
    TripPlanResponseSerializer,
)
from .services.geocoding import GeocodingError, geocode
from .services.routing import RoutingError, get_route_options
from .services.weather import WeatherError


class UpstreamServiceError(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = 'upstream_error'


@extend_schema(
    summary='Health check',
    responses=inline_serializer('Health', {'status': serializers.CharField()}),
)
@api_view(['GET'])
def health(request):
    return Response({'status': 'ok'})


@extend_schema(
    summary='Classify weather risk for one checkpoint',
    request=RiskAssessRequestSerializer,
    responses=RiskAssessResponseSerializer,
    examples=[
        OpenApiExample(
            'Heavy load in high wind',
            value={'wind_mph': 40, 'rain_in_hr': 0.05, 'snow_in_hr': 0, 'load_lb': 45000},
            request_only=True,
        ),
    ],
)
@api_view(['POST'])
def assess_risk(request):
    params = RiskAssessRequestSerializer(data=request.data)
    params.is_valid(raise_exception=True)
    return Response(assess_checkpoint(**params.validated_data).to_dict())


def _trip_routes(data):
    """Geocode the trip and fetch its route options (both cached), mapping failures to HTTP errors."""
    try:
        origin = geocode(data['origin'])
        destination = geocode(data['destination'])
    except GeocodingError as exc:
        raise ValidationError({'location': str(exc)})
    try:
        routes = get_route_options(origin.point, destination.point)
    except RoutingError as exc:
        raise UpstreamServiceError(str(exc))
    return origin, destination, routes


@extend_schema(
    summary='Fetch up to 3 truck routes with checkpoints scored by forecast weather at each ETA',
    request=TripPlanRequestSerializer,
    responses=TripPlanResponseSerializer,
    examples=[
        OpenApiExample(
            'Denver to Salt Lake City',
            value={'origin': 'Denver, CO', 'destination': 'Salt Lake City, UT', 'interval_miles': 50, 'load_lb': 42000},
            request_only=True,
        ),
    ],
)
@api_view(['POST'])
def plan_trip(request):
    params = TripPlanRequestSerializer(data=request.data)
    params.is_valid(raise_exception=True)
    origin, destination, routes = _trip_routes(params.validated_data)

    departure = params.validated_data.get('departure_time') or timezone.now()
    interval = params.validated_data['interval_miles']
    load_lb = params.validated_data['load_lb']
    try:
        plan = plan_routes(routes, departure, interval, load_lb)
    except WeatherError as exc:
        raise UpstreamServiceError(str(exc))

    return Response({
        'departure_time': departure.isoformat(),
        'interval_miles': interval,
        'load_lb': load_lb,
        'origin': origin.to_dict(),
        'destination': destination.to_dict(),
        **plan.to_dict(),
    })


@extend_schema(
    summary='Hourly weather risk and wind over the trip corridor, departure hour + 0..48 h',
    request=HeatmapRequestSerializer,
    responses=HeatmapResponseSerializer,
    examples=[
        OpenApiExample(
            'Denver to Salt Lake City',
            value={'origin': 'Denver, CO', 'destination': 'Salt Lake City, UT', 'load_lb': 42000},
            request_only=True,
        ),
    ],
)
@api_view(['POST'])
def weather_heatmap(request):
    params = HeatmapRequestSerializer(data=request.data)
    params.is_valid(raise_exception=True)
    _, _, routes = _trip_routes(params.validated_data)

    departure = params.validated_data.get('departure_time') or timezone.now()
    try:
        return Response(build_heatmap(routes, departure, params.validated_data['load_lb']))
    except WeatherError as exc:
        raise UpstreamServiceError(str(exc))
