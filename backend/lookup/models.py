from django.conf import settings
from django.db import models


class SourceType(models.TextChoices):
    SAP_FUEL_PROCUREMENT = "SAP_FUEL_PROCUREMENT", "SAP (Fuel/Procurement)"
    UTILITY_ELECTRICITY = "UTILITY_ELECTRICITY", "Utility (Electricity)"
    CORPORATE_TRAVEL = "CORPORATE_TRAVEL", "Corporate Travel"


class Plant(models.Model):
    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="plants")
    sap_plant_code = models.CharField(max_length=50)
    description = models.CharField(max_length=250, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "sap_plant_code"], name="unique_tenant_plant_code")
        ]

    def __str__(self) -> str:
        return f"{self.sap_plant_code} ({self.tenant})"


class Airport(models.Model):
    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="airports")
    iata_code = models.CharField(max_length=10)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "iata_code"], name="unique_tenant_airport_iata")
        ]

    def __str__(self) -> str:
        return f"{self.iata_code} ({self.tenant})"


class UnitNormalizationRule(models.Model):
    """
    Maps arbitrary incoming unit strings to a canonical unit + conversion factor.
    Factor is applied as: canonical_value = incoming_value * factor.
    """

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, null=True, blank=True)
    from_unit = models.CharField(max_length=50)
    canonical_unit = models.CharField(max_length=50)
    factor_to_canonical = models.DecimalField(max_digits=20, decimal_places=8)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "from_unit", "canonical_unit"],
                name="unique_unit_normalization_rule",
            )
        ]

    def __str__(self) -> str:
        scope = self.tenant.name if self.tenant else "GLOBAL"
        return f"{scope}: {self.from_unit} -> {self.canonical_unit} (x{self.factor_to_canonical})"


class EmissionFactor(models.Model):
    """
    Factor templates used to compute emissions_kgco2e for normalized activity.
    """

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, null=True, blank=True)
    source_type = models.CharField(max_length=60, choices=SourceType.choices)
    activity_type = models.CharField(max_length=80)
    canonical_unit = models.CharField(max_length=50)
    scope = models.CharField(max_length=3, choices=[("1", "Scope 1"), ("2", "Scope 2"), ("3", "Scope 3")])
    factor_kgco2e_per_unit = models.DecimalField(max_digits=20, decimal_places=10)
    label = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "source_type", "activity_type", "canonical_unit", "scope"],
                name="unique_emission_factor_template",
            )
        ]

    def __str__(self) -> str:
        scope = self.tenant.name if self.tenant else "GLOBAL"
        return f"{scope}: {self.source_type}/{self.activity_type} ({self.scope}, {self.canonical_unit})"


class DataSourceIngestionPermission(models.Model):
    """
    Optional (future): who can ingest into which tenant. For prototype, we use role checks in code.
    """

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="ingestion_permissions")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Ingestion permission for {self.tenant}"

