from django.urls import path
from drf_spectacular.views import SpectacularJSONAPIView

from trips import views

urlpatterns = [
    path("api/v1/health/", views.health),
    path("api/v1/geocode/", views.geocode),
    path("api/v1/trips/analyze/", views.analyze),
    path("api/v1/trips/<uuid:analysis_id>/", views.status),
    path("api/v1/trips/<uuid:analysis_id>/weather/", views.weather),
    path("api/v1/schema/", SpectacularJSONAPIView.as_view(), name="schema"),
]
