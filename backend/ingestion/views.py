from django.http import Http404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Tenant, TenantMembership
from ingestion.ingest_engine import ingest_csv
from ingestion.models import IngestionBatch
from .serializers import IngestFileSerializer


class _BaseIngestView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    source_type: str = ""

    def post(self, request):
        ser = IngestFileSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        tenant_id = ser.validated_data["tenant_id"]
        tenant = Tenant.objects.filter(id=tenant_id).first()
        if tenant is None:
            raise Http404("Tenant not found")

        if not TenantMembership.objects.filter(user=request.user, tenant=tenant).exists():
            return Response({"detail": "Not a tenant member"}, status=status.HTTP_403_FORBIDDEN)

        uploaded_file = ser.validated_data["file"]
        source_label = ser.validated_data.get("source_label") or str(self.source_type)

        try:
            batch = ingest_csv(
                user=request.user,
                tenant=tenant,
                source_type=self.source_type,
                source_label=source_label,
                uploaded_file=uploaded_file,
            )
        except Exception as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "batch": {
                    "id": batch.id,
                    "source_type": batch.source_type,
                    "status": batch.status,
                    "stats": batch.stats,
                }
            },
            status=status.HTTP_201_CREATED,
        )


class SAPIngestView(_BaseIngestView):
    source_type = IngestionBatch.SourceType.SAP_FUEL_PROCUREMENT


class UtilityIngestView(_BaseIngestView):
    source_type = IngestionBatch.SourceType.UTILITY_ELECTRICITY


class TravelIngestView(_BaseIngestView):
    source_type = IngestionBatch.SourceType.CORPORATE_TRAVEL
