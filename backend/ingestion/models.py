from django.conf import settings
from django.db import models


class IngestionBatch(models.Model):
    class SourceType(models.TextChoices):
        SAP_FUEL_PROCUREMENT = "SAP_FUEL_PROCUREMENT", "SAP (Fuel/Procurement)"
        UTILITY_ELECTRICITY = "UTILITY_ELECTRICITY", "Utility (Electricity)"
        CORPORATE_TRAVEL = "CORPORATE_TRAVEL", "Corporate Travel"

    class Status(models.TextChoices):
        RECEIVED = "RECEIVED", "Received"
        PROCESSING = "PROCESSING", "Processing"
        COMPLETE = "COMPLETE", "Complete"
        FAILED = "FAILED", "Failed"

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="ingestion_batches")
    source_type = models.CharField(max_length=60, choices=SourceType.choices)
    source_label = models.CharField(max_length=200, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ingestion_batches")
    created_at = models.DateTimeField(auto_now_add=True)

    status = models.CharField(max_length=30, choices=Status.choices, default=Status.RECEIVED)
    file_original_name = models.CharField(max_length=500, blank=True)
    file_size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    file_sha256 = models.CharField(max_length=64, blank=True)
    raw_file = models.FileField(upload_to="ingestion_raw/%Y/%m/%d/", blank=True, null=True)

    stats = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"Batch {self.id} ({self.source_type})"


class IngestionRow(models.Model):
    class ReviewState(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved (locked)"
        REJECTED = "REJECTED", "Rejected"

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="ingestion_rows")
    batch = models.ForeignKey(IngestionBatch, on_delete=models.CASCADE, related_name="rows")

    source_type = models.CharField(max_length=60)
    source_row_key = models.CharField(max_length=250)
    source_payload = models.JSONField(default=dict, blank=True)

    # Normalized (defensible) activity fields
    canonical_activity_type = models.CharField(max_length=80)
    scope = models.CharField(max_length=3)  # "1","2","3"
    activity_description = models.CharField(max_length=300, blank=True)
    activity_value = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    activity_unit = models.CharField(max_length=50, blank=True)

    # Factor + emissions
    emission_factor_label = models.CharField(max_length=200, blank=True)
    emission_factor_kgco2e_per_unit = models.DecimalField(max_digits=20, decimal_places=10, null=True, blank=True)
    emissions_kgco2e = models.DecimalField(max_digits=30, decimal_places=6, null=True, blank=True)

    # Parsing + review
    parse_status = models.CharField(max_length=20, default="SUSPICIOUS")  # OK / FAILED / SUSPICIOUS
    parse_errors = models.JSONField(default=list, blank=True)
    suspicion_reasons = models.JSONField(default=list, blank=True)

    review_state = models.CharField(max_length=20, choices=ReviewState.choices, default=ReviewState.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_ingestion_rows")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    locked = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)

    # Audit / provenance
    notes = models.TextField(blank=True)
    edited_fields = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Row {self.id} [{self.source_type}] {self.source_row_key}"


class RowAuditEvent(models.Model):
    class EventType(models.TextChoices):
        INGESTED = "INGESTED", "Ingested"
        PARSED = "PARSED", "Parsed"
        EDITED = "EDITED", "Edited"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="row_audit_events")
    row = models.ForeignKey(IngestionRow, on_delete=models.CASCADE, related_name="audit_events")
    event_type = models.CharField(max_length=30, choices=EventType.choices)

    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    details = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"{self.row_id} {self.event_type} @ {self.at}"
