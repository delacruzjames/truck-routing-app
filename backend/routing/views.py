from drf_spectacular.utils import OpenApiExample, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from .risk import assess_checkpoint
from .serializers import (
    RiskAssessRequestSerializer,
    RiskAssessResponseSerializer,
    RouteOptionsRequestSerializer,
    RouteOptionsResponseSerializer,
)
from .services.geocoding import GeocodingError, geocode
from .services.routing import RoutingError, get_route_options

ROUTE_IDS = 'ABC'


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


@extend_schema(
    summary='Geocode origin/destination and fetch up to 3 truck route options',
    request=RouteOptionsRequestSerializer,
    responses=RouteOptionsResponseSerializer,
    examples=[
        OpenApiExample(
            'Denver to Salt Lake City',
            value={'origin': 'Denver, CO', 'destination': 'Salt Lake City, UT'},
            request_only=True,
        ),
    ],
)
@api_view(['POST'])
def route_options(request):
    params = RouteOptionsRequestSerializer(data=request.data)
    params.is_valid(raise_exception=True)

    try:
        origin = geocode(params.validated_data['origin'])
        destination = geocode(params.validated_data['destination'])
    except GeocodingError as exc:
        raise ValidationError({'location': str(exc)})

    try:
        routes = get_route_options(origin.point, destination.point)
    except RoutingError as exc:
        raise UpstreamServiceError(str(exc))

    return Response({
        'origin': origin.to_dict(),
        'destination': destination.to_dict(),
        'routes': [{'id': ROUTE_IDS[i], **route.to_dict()} for i, route in enumerate(routes)],
    })
