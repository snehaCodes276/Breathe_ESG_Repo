from decimal import Decimal

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import TenantMembership
from ingestion.models import IngestionRow, RowAuditEvent
from lookup.models import EmissionFactor
from review.serializers import (
    ApproveRowSerializer,
    IngestionRowSummarySerializer,
    RejectRowSerializer,
)
from ingestion.models import IngestionBatch


def _user_membership_role(user, tenant):
    membership = TenantMembership.objects.filter(user=user, tenant=tenant).first()
    return membership.role if membership else None


class BatchReviewRowsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, batch_id: int):
        batch = get_object_or_404(IngestionBatch, id=batch_id)
        role = _user_membership_role(request.user, batch.tenant)
        if role is None:
            return Response({"detail": "Not a tenant member"}, status=status.HTTP_403_FORBIDDEN)
        if role not in [TenantMembership.Role.ANALYST, TenantMembership.Role.AUDITOR, TenantMembership.Role.ADMIN]:
            return Response({"detail": "Not allowed"}, status=status.HTTP_403_FORBIDDEN)

        review_state = request.query_params.get("review_state")
        qs = IngestionRow.objects.filter(batch=batch)
        if review_state:
            qs = qs.filter(review_state=review_state)
        else:
            qs = qs.filter(review_state=IngestionRow.ReviewState.PENDING)

        serializer = IngestionRowSummarySerializer(qs.order_by("-created_at")[:500], many=True)
        return Response({"rows": serializer.data})


class ApproveRowView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, row_id: int):
        row = get_object_or_404(IngestionRow.objects.select_related("batch", "tenant"), id=row_id)
        role = _user_membership_role(request.user, row.tenant)
        if role is None:
            return Response({"detail": "Not a tenant member"}, status=status.HTTP_403_FORBIDDEN)
        if role not in [TenantMembership.Role.ANALYST, TenantMembership.Role.AUDITOR, TenantMembership.Role.ADMIN]:
            return Response({"detail": "Not allowed"}, status=status.HTTP_403_FORBIDDEN)

        if row.locked:
            return Response({"detail": "Row already locked"}, status=status.HTTP_400_BAD_REQUEST)

        if row.parse_status == "FAILED":
            return Response({"detail": "Failed rows cannot be approved (reject instead)"}, status=status.HTTP_400_BAD_REQUEST)

        ser = ApproveRowSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        notes = ser.validated_data.get("notes", "")
        override_activity_value = ser.validated_data.get("override_activity_value")
        override_activity_unit = ser.validated_data.get("override_activity_unit")

        edited_updates = {}
        if override_activity_value is not None:
            edited_updates["activity_value"] = {"from": str(row.activity_value), "to": str(override_activity_value)}

        if override_activity_value is not None:
            row.activity_value = override_activity_value

        if override_activity_unit:
            edited_updates["activity_unit"] = {"from": row.activity_unit, "to": override_activity_unit}
            row.activity_unit = override_activity_unit
            factor = (
                EmissionFactor.objects.filter(
                    tenant=row.tenant,
                    source_type=row.source_type,
                    activity_type=row.canonical_activity_type,
                    canonical_unit__iexact=override_activity_unit,
                    scope=row.scope,
                ).first()
                or EmissionFactor.objects.filter(
                    tenant__isnull=True,
                    source_type=row.source_type,
                    activity_type=row.canonical_activity_type,
                    canonical_unit__iexact=override_activity_unit,
                    scope=row.scope,
                ).first()
            )
            if factor:
                row.emission_factor_label = factor.label or ""
                row.emission_factor_kgco2e_per_unit = factor.factor_kgco2e_per_unit
            else:
                # Unit override without a factor match breaks defensibility; keep as-is and flag.
                row.emission_factor_kgco2e_per_unit = None
                row.emissions_kgco2e = None

        # Recompute emissions if possible.
        if row.activity_value is not None and row.emission_factor_kgco2e_per_unit is not None:
            row.emissions_kgco2e = (row.activity_value * row.emission_factor_kgco2e_per_unit).quantize(
                Decimal("0.000001")
            )

        now = timezone.now()
        row.review_state = IngestionRow.ReviewState.APPROVED
        row.locked = True
        row.locked_at = now
        row.reviewed_by = request.user
        row.reviewed_at = now
        row.notes = (row.notes or "").rstrip()
        if notes:
            row.notes = (row.notes + ("\n" if row.notes else "") + notes).strip()

        if edited_updates:
            current = row.edited_fields or {}
            current.update(edited_updates)
            row.edited_fields = current

        row.save()

        RowAuditEvent.objects.create(
            tenant=row.tenant,
            row=row,
            event_type=RowAuditEvent.EventType.APPROVED,
            by=request.user,
            details={
                "notes": notes,
                "override_activity_value": str(override_activity_value) if override_activity_value is not None else None,
                "override_activity_unit": override_activity_unit,
            },
        )
        return Response({"detail": "approved"})


class RejectRowView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, row_id: int):
        row = get_object_or_404(IngestionRow, id=row_id)
        role = _user_membership_role(request.user, row.tenant)
        if role is None:
            return Response({"detail": "Not a tenant member"}, status=status.HTTP_403_FORBIDDEN)
        if role not in [TenantMembership.Role.ANALYST, TenantMembership.Role.AUDITOR, TenantMembership.Role.ADMIN]:
            return Response({"detail": "Not allowed"}, status=status.HTTP_403_FORBIDDEN)

        ser = RejectRowSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        notes = ser.validated_data.get("notes", "")

        if row.locked:
            return Response({"detail": "Locked rows cannot be rejected"}, status=status.HTTP_400_BAD_REQUEST)

        row.review_state = IngestionRow.ReviewState.REJECTED
        row.save(update_fields=["review_state"])

        RowAuditEvent.objects.create(
            tenant=row.tenant,
            row=row,
            event_type=RowAuditEvent.EventType.REJECTED,
            by=request.user,
            details={"notes": notes},
        )
        return Response({"detail": "rejected"})
