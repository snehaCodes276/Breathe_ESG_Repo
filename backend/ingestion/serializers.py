from rest_framework import serializers

from ingestion.models import IngestionBatch


class IngestionBatchResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngestionBatch
        fields = ["id", "source_type", "source_label", "status", "stats", "file_original_name", "created_at"]


class IngestFileSerializer(serializers.Serializer):
    tenant_id = serializers.IntegerField()
    source_label = serializers.CharField(required=False, allow_blank=True)
    file = serializers.FileField()

