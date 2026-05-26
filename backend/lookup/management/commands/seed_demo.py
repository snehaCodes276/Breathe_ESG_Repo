from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from accounts.models import Tenant, TenantMembership
from ingestion.models import IngestionBatch, IngestionRow
from lookup.models import Airport, EmissionFactor, Plant, SourceType, UnitNormalizationRule


User = get_user_model()


GLOBAL_TENANT = None


class Command(BaseCommand):
    help = "Seed demo tenant, demo users, unit normalization rules, emission factors, and lookup tables."

    def handle(self, *args, **options):
        # 1) Demo users + tenant
        tenant, _ = Tenant.objects.get_or_create(name="Breathe DemoCo")

        # Create demo users (idempotent)
        demo_users = [
            ("analyst@demo.co", "Breathe123!", TenantMembership.Role.ANALYST),
            ("auditor@demo.co", "Breathe123!", TenantMembership.Role.AUDITOR),
            ("admin@demo.co", "Breathe123!", TenantMembership.Role.ADMIN),
        ]

        for username, password, role in demo_users:
            user, _ = User.objects.get_or_create(username=username, defaults={"is_active": True})
            if not user.check_password(password):
                user.set_password(password)
                user.save(update_fields=["password"])
            TenantMembership.objects.update_or_create(tenant=tenant, user=user, defaults={"role": role})

        # 2) Unit normalization rules (global)
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="L",
            canonical_unit="L",
            defaults={"factor_to_canonical": 1},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="liter",
            canonical_unit="L",
            defaults={"factor_to_canonical": 1},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="GAL",
            canonical_unit="L",
            defaults={"factor_to_canonical": 3.78541},
        )

        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="kWh",
            canonical_unit="kWh",
            defaults={"factor_to_canonical": 1},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="MWh",
            canonical_unit="kWh",
            defaults={"factor_to_canonical": 1000},
        )

        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="km",
            canonical_unit="km",
            defaults={"factor_to_canonical": 1},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="mile",
            canonical_unit="km",
            defaults={"factor_to_canonical": 1.60934},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="miles",
            canonical_unit="km",
            defaults={"factor_to_canonical": 1.60934},
        )

        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="night",
            canonical_unit="night",
            defaults={"factor_to_canonical": 1},
        )
        UnitNormalizationRule.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            from_unit="nights",
            canonical_unit="night",
            defaults={"factor_to_canonical": 1},
        )

        # 3) Emission factors (global)
        EmissionFactor.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            source_type=IngestionBatch.SourceType.SAP_FUEL_PROCUREMENT,
            activity_type="FUEL_CONSUMPTION",
            canonical_unit="L",
            scope="1",
            defaults={"factor_kgco2e_per_unit": 2.68, "label": "Diesel-like fuel (kgCO2e per liter)"},
        )
        EmissionFactor.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            source_type=IngestionBatch.SourceType.UTILITY_ELECTRICITY,
            activity_type="ELECTRICITY_CONSUMPTION",
            canonical_unit="kWh",
            scope="2",
            defaults={"factor_kgco2e_per_unit": 0.4, "label": "Grid electricity (avg kgCO2e per kWh)"},
        )

        EmissionFactor.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            source_type=IngestionBatch.SourceType.CORPORATE_TRAVEL,
            activity_type="TRAVEL_DISTANCE",
            canonical_unit="km",
            scope="3",
            defaults={"factor_kgco2e_per_unit": 0.115, "label": "Air travel proxy (kgCO2e per km)"},
        )
        EmissionFactor.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            source_type=IngestionBatch.SourceType.CORPORATE_TRAVEL,
            activity_type="TRAVEL_GROUND_KM",
            canonical_unit="km",
            scope="3",
            defaults={"factor_kgco2e_per_unit": 0.2, "label": "Ground transport proxy (kgCO2e per km)"},
        )
        EmissionFactor.objects.update_or_create(
            tenant=GLOBAL_TENANT,
            source_type=IngestionBatch.SourceType.CORPORATE_TRAVEL,
            activity_type="TRAVEL_HOTEL_NIGHT",
            canonical_unit="night",
            scope="3",
            defaults={"factor_kgco2e_per_unit": 20.0, "label": "Hotel night proxy (kgCO2e per night)"},
        )

        # 4) Tenant-specific lookup tables (plants + airports)
        Plant.objects.update_or_create(tenant=tenant, sap_plant_code="1000", defaults={"description": "Berlin Plant"})
        Plant.objects.update_or_create(tenant=tenant, sap_plant_code="2000", defaults={"description": "Hamburg Plant"})

        Airport.objects.update_or_create(tenant=tenant, iata_code="JFK", defaults={"city": "New York", "country": "US"})
        Airport.objects.update_or_create(tenant=tenant, iata_code="LHR", defaults={"city": "London", "country": "UK"})
        Airport.objects.update_or_create(tenant=tenant, iata_code="CDG", defaults={"city": "Paris", "country": "FR"})
        Airport.objects.update_or_create(tenant=tenant, iata_code="FRA", defaults={"city": "Frankfurt", "country": "DE"})

        self.stdout.write(self.style.SUCCESS("Seeded demo tenant/users + default factors/lookups."))

