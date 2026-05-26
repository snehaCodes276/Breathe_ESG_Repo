from django.urls import path

from .views import SAPIngestView, TravelIngestView, UtilityIngestView

urlpatterns = [
    path("ingest/sap/", SAPIngestView.as_view(), name="ingest_sap"),
    path("ingest/utility/", UtilityIngestView.as_view(), name="ingest_utility"),
    path("ingest/travel/", TravelIngestView.as_view(), name="ingest_travel"),
]

