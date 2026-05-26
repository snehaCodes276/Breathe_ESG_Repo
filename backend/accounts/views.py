from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import Tenant, TenantMembership


class MyTenantsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        memberships = TenantMembership.objects.filter(user=request.user).select_related("tenant")
        tenants = [m.tenant for m in memberships]
        payload = []
        # Preserve each user's membership role (tenant-level authorization).
        for t in tenants:
            membership = next(m for m in memberships if m.tenant_id == t.id)
            payload.append({"id": t.id, "name": t.name, "role": membership.role})
        return Response(payload)


__all__ = ["TokenObtainPairView", "MyTenantsView"]
