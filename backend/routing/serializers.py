from rest_framework import serializers


class RiskAssessRequestSerializer(serializers.Serializer):
    wind_mph = serializers.FloatField(min_value=0, help_text='Sustained wind speed (mph)')
    rain_in_hr = serializers.FloatField(min_value=0, help_text='Rain rate (inches per hour)')
    snow_in_hr = serializers.FloatField(min_value=0, help_text='Snowfall rate (inches per hour)')
    load_lb = serializers.FloatField(min_value=0, max_value=200_000, help_text='Load weight (lb)')


class RouteOptionsRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200, help_text='Address, city, or "lat, lon"')
    destination = serializers.CharField(max_length=200, help_text='Address, city, or "lat, lon"')


class PlaceSerializer(serializers.Serializer):
    name = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class RouteSerializer(serializers.Serializer):
    id = serializers.CharField()
    distance_miles = serializers.FloatField()
    duration_s = serializers.IntegerField()
    geometry = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        help_text='Route line as [[lat, lon], ...]',
    )


class RouteOptionsResponseSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    routes = RouteSerializer(many=True)


class RiskAssessResponseSerializer(serializers.Serializer):
    level = serializers.CharField()
    score = serializers.IntegerField(help_text='0 = Low, 1 = Moderate, 2 = High, 3 = Severe, 4 = No Travel')
    wind = serializers.CharField()
    rain = serializers.CharField()
    snow = serializers.CharField()
    reasons = serializers.ListField(child=serializers.CharField())
