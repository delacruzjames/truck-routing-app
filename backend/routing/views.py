from drf_spectacular.utils import OpenApiExample, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .risk import assess_checkpoint
from .serializers import RiskAssessRequestSerializer, RiskAssessResponseSerializer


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
