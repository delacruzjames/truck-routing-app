from django.urls import path

from . import views

urlpatterns = [
    path('health', views.health, name='health'),
    path('risk/assess', views.assess_risk, name='assess-risk'),
    path('routes/options', views.route_options, name='route-options'),
]
