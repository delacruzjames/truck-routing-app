from django.urls import path

from . import views

urlpatterns = [
    path('health', views.health, name='health'),
    path('risk/assess', views.assess_risk, name='assess-risk'),
    path('routes/plan', views.plan_trip, name='plan-trip'),
    path('weather/heatmap', views.weather_heatmap, name='weather-heatmap'),
]
