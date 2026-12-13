from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .checkpoints import INTERVAL_CHOICES

MAX_DEPARTURE_PAST = timedelta(hours=1)
MAX_DEPARTURE_AHEAD = timedelta(days=7)
MAX_LOAD_LB = 200_000


def load_field():
    return serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB, help_text='Load weight (lb)')


class RiskAssessRequestSerializer(serializers.Serializer):
    wind_mph = serializers.FloatField(min_value=0, help_text='Sustained wind speed (mph)')
    rain_in_hr = serializers.FloatField(min_value=0, help_text='Rain rate (inches per hour)')
    snow_in_hr = serializers.FloatField(min_value=0, help_text='Snowfall rate (inches per hour)')
    load_lb = load_field()


class RiskAssessResponseSerializer(serializers.Serializer):
    level = serializers.CharField()
    score = serializers.IntegerField(help_text='0 = Low, 1 = Moderate, 2 = High, 3 = Severe, 4 = No Travel')
    wind = serializers.CharField()
    rain = serializers.CharField()
    snow = serializers.CharField()
    reasons = serializers.ListField(child=serializers.CharField())


class TripPlanRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, help_text='Address, city, or "lat, lon"')
    destination = serializers.CharField(max_length=200, help_text='Address, city, or "lat, lon"')
    departure_time = serializers.DateTimeField(
        required=False, help_text='ISO 8601 with timezone, e.g. 2026-12-14T08:00:00-07:00. Defaults to now.'
    )
    interval_miles = serializers.ChoiceField(
        choices=INTERVAL_CHOICES, default=25, help_text='Distance between weather checkpoints'
    )
    load_lb = load_field()

    def validate_departure_time(self, value):
        now = timezone.now()
        if value < now - MAX_DEPARTURE_PAST:
            raise serializers.ValidationError('Departure time is in the past.')
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError('Departure must be within 7 days (forecast range).')
        return value


class HeatmapRequestSerializer(TripPlanRequestSerializer):
    interval_miles = None


class HeatmapResponseSerializer(serializers.Serializer):
    spacing_miles = serializers.FloatField(help_text='Distance between grid points')
    hours = serializers.ListField(
        child=serializers.DateTimeField(), help_text='Forecast hours; index 0 is the departure hour'
    )
    points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()), help_text='Grid points as [[lat, lon], ...]'
    )
    risk = serializers.ListField(
        child=serializers.ListField(child=serializers.IntegerField()),
        help_text='risk[hour][point]: load-adjusted level, 0 = Low ... 4 = No Travel',
    )
    wind_mph = serializers.ListField(
        child=serializers.ListField(child=serializers.IntegerField()),
        help_text='wind_mph[hour][point]: sustained wind',
    )


class WeatherSampleSerializer(serializers.Serializer):
    time = serializers.DateTimeField(help_text='Forecast hour used (nearest to the ETA)')
    wind_mph = serializers.FloatField()
    gust_mph = serializers.FloatField(help_text='Shown for context; risk uses sustained wind')
    rain_in_hr = serializers.FloatField()
    snow_in_hr = serializers.FloatField()


class CheckpointSerializer(serializers.Serializer):
    index = serializers.IntegerField()
    mile = serializers.FloatField(help_text='Distance from origin along the route')
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    eta = serializers.DateTimeField(help_text='Estimated arrival time at this checkpoint')
    elapsed_s = serializers.IntegerField(help_text='Seconds after departure')
    segment_miles = serializers.FloatField(help_text='Miles of road this checkpoint represents')
    weather = WeatherSampleSerializer()
    risk = RiskAssessResponseSerializer()


class PlaceSerializer(serializers.Serializer):
    name = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class RiskSegmentSerializer(serializers.Serializer):
    level = serializers.CharField()
    geometry = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text='Stretch of the route at this risk level, as [[lat, lon], ...]',
    )


class RouteSummarySerializer(serializers.Serializer):
    miles_by_level = serializers.DictField(
        child=serializers.FloatField(), help_text='Road miles at each risk level (keys: Low ... No Travel)'
    )
    severe_miles = serializers.FloatField(help_text='Severe or No Travel miles')
    high_miles = serializers.FloatField()
    no_travel_miles = serializers.FloatField()
    average_risk = serializers.FloatField(help_text='Mile-weighted mean score, 0 (Low) to 4 (No Travel)')
    worst_level = serializers.CharField()


class RouteSerializer(serializers.Serializer):
    id = serializers.CharField()
    distance_miles = serializers.FloatField()
    duration_s = serializers.IntegerField()
    geometry = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text='Route line as [[lat, lon], ...]',
    )
    risk_segments = RiskSegmentSerializer(many=True)
    summary = RouteSummarySerializer()
    rank = serializers.IntegerField(help_text='1 = recommended')
    recommended = serializers.BooleanField()
    checkpoints = CheckpointSerializer(many=True)


class RecommendationSerializer(serializers.Serializer):
    route_id = serializers.CharField()
    ranking = serializers.ListField(child=serializers.CharField(), help_text='Route ids, best first')
    reason = serializers.CharField(help_text='Which ranking criterion decided, compared with the runner-up')
    warning = serializers.CharField(allow_null=True, help_text='Set when even the best route has Severe or No Travel miles')


class TripPlanResponseSerializer(serializers.Serializer):
    departure_time = serializers.DateTimeField()
    interval_miles = serializers.IntegerField()
    load_lb = serializers.FloatField()
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    recommendation = RecommendationSerializer()
    routes = RouteSerializer(many=True)
