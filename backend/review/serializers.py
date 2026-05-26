from rest_framework import serializers

from accounts.models import TenantMembership
from ingestion.models import IngestionBatch, IngestionRow, RowAuditEvent


class IngestionRowSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionRow
        fields = [
            "id",
            "source_type",
            "source_row_key",
            "canonical_activity_type",
            "scope",
            "activity_description",
            "activity_value",
            "activity_unit",
            "emissions_kgco2e",
            "parse_status",
            "parse_errors",
            "suspicion_reasons",
            "review_state",
            "locked",
            "locked_at",
            "reviewed_at",
            "notes",
        ]


class ApproveRowSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)
    override_activity_value = serializers.DecimalField(required=False, allow_null=True, max_digits=20, decimal_places=6)
    override_activity_unit = serializers.CharField(required=False, allow_blank=True)


class RejectRowSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)

