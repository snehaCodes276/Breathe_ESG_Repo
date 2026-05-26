import csv
import hashlib
import io
import re
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Tuple

from accounts.models import Tenant, TenantMembership
from ingestion.models import IngestionBatch, IngestionRow, RowAuditEvent
from lookup.models import Airport, EmissionFactor, Plant, UnitNormalizationRule
from django.core.files.base import ContentFile


CANONICAL_UNIT_BY_ACTIVITY_TYPE: Dict[str, str] = {
    "FUEL_CONSUMPTION": "L",
    "ELECTRICITY_CONSUMPTION": "kWh",
    "TRAVEL_DISTANCE": "km",
    "TRAVEL_GROUND_KM": "km",
    "TRAVEL_HOTEL_NIGHT": "night",
}


def _colkey(s: str) -> str:
    # Normalize headers like "Posting Date", "PostingDate", "Datum", "BUDAT" -> "posting date"
    s = (s or "").strip().lower()
    s = re.sub(r"[\(\)]", "", s)
    s = re.sub(r"[_\-]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _find_first_key(row: Dict[str, Any], candidates: Iterable[str]) -> Optional[str]:
    lowered = {_colkey(k): k for k in row.keys()}
    for cand in candidates:
        ck = _colkey(cand)
        if ck in lowered:
            return lowered[ck]
    return None


def parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    # Common SAP + facilities exports: YYYY-MM-DD, DD.MM.YYYY, MM/DD/YYYY
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass

    # Numeric fallback: sometimes SAP emits yyyymmdd
    if re.fullmatch(r"\d{8}", s):
        try:
            return datetime.strptime(s, "%Y%m%d").date()
        except ValueError:
            return None

    return None


def parse_decimal(value: Any) -> Optional[Decimal]:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    # Handle "1.234,56" (European) and "1,234.56" (US)
    # Strategy: if both '.' and ',' exist, treat the last separator as decimal point.
    if "," in s and "." in s:
        last_comma = s.rfind(",")
        last_dot = s.rfind(".")
        if last_comma > last_dot:
            # decimal comma: 1.234,56 -> 1234.56
            s = s.replace(".", "")
            s = s.replace(",", ".")
        else:
            # decimal dot: 1,234.56 -> 1234.56
            s = s.replace(",", "")
    else:
        # only comma -> decimal comma
        if "," in s and "." not in s:
            s = s.replace(".", "")
            s = s.replace(",", ".")
        # only dot: might still include thousand separators; remove commas already absent

    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def normalize_unit(tenant: Tenant, from_unit: str, canonical_unit: str) -> Tuple[Optional[Decimal], Optional[str]]:
    """
    Returns (factor_to_canonical, canonical_from_rule_used).
    If no conversion rule exists, returns (None, None).
    """
    if not from_unit or not canonical_unit:
        return None, None

    # Normalize "kwh", "kWh ", "kWh (meter)" -> "kwh meter" rough
    from_unit_norm = _colkey(from_unit).replace(" ", "")
    canonical_unit_norm = _colkey(canonical_unit).replace(" ", "")

    # First try tenant-specific rules, then global rules (tenant NULL)
    rules = list(
        UnitNormalizationRule.objects.filter(
            canonical_unit__iexact=canonical_unit_norm, tenant=tenant
        ).values("from_unit", "factor_to_canonical")
    )
    if not rules:
        rules = list(
            UnitNormalizationRule.objects.filter(
                canonical_unit__iexact=canonical_unit_norm, tenant__isnull=True
            ).values("from_unit", "factor_to_canonical")
        )

    for r in rules:
        if _colkey(r["from_unit"]).replace(" ", "").lower() == from_unit_norm.lower():
            return r["factor_to_canonical"], canonical_unit
    return None, None


def get_emission_factor(
    tenant: Tenant,
    source_type: str,
    activity_type: str,
    canonical_unit: str,
    scope: str,
) -> Optional[EmissionFactor]:
    qs = EmissionFactor.objects.filter(
        tenant=tenant,
        source_type=source_type,
        activity_type=activity_type,
        canonical_unit__iexact=canonical_unit,
        scope=scope,
    )
    factor = qs.first()
    if factor:
        return factor
    return (
        EmissionFactor.objects.filter(
            tenant__isnull=True,
            source_type=source_type,
            activity_type=activity_type,
            canonical_unit__iexact=canonical_unit,
            scope=scope,
        ).first()
    )


def _sha256_of_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def ingest_csv(
    *,
    user,
    tenant: Tenant,
    source_type: str,
    source_label: str,
    uploaded_file,
) -> IngestionBatch:
    """
    Ingest + normalize CSV for one source_type.
    The normalization is intentionally scoped to a defensible subset and records
    parse errors + suspicion reasons for analyst review.
    """
    if not TenantMembership.objects.filter(user=user, tenant=tenant).exists():
        raise PermissionError("Not a tenant member")

    raw_bytes = uploaded_file.read()
    file_sha = _sha256_of_bytes(raw_bytes)
    decoded = raw_bytes.decode("utf-8-sig", errors="replace")

    batch = IngestionBatch.objects.create(
        tenant=tenant,
        source_type=source_type,
        source_label=source_label,
        created_by=user,
        status=IngestionBatch.Status.PROCESSING,
        file_original_name=getattr(uploaded_file, "name", "") or "",
        file_size_bytes=getattr(uploaded_file, "size", None),
        file_sha256=file_sha,
    )

    # Store original file for later audit/debugging.
    if getattr(uploaded_file, "name", None):
        filename = uploaded_file.name
    else:
        filename = f"upload_{batch.id}.csv"
    batch.raw_file.save(filename, ContentFile(raw_bytes), save=True)

    # Parse
    try:
        reader = csv.DictReader(io.StringIO(decoded))
        row_dicts = list(reader)

        if source_type == IngestionBatch.SourceType.SAP_FUEL_PROCUREMENT:
            parsed_rows = list(_parse_sap_fuel_procurement_rows(tenant, row_dicts))
        elif source_type == IngestionBatch.SourceType.UTILITY_ELECTRICITY:
            parsed_rows = list(_parse_utility_electricity_rows(tenant, row_dicts))
        elif source_type == IngestionBatch.SourceType.CORPORATE_TRAVEL:
            parsed_rows = list(_parse_travel_rows(tenant, row_dicts))
        else:
            raise ValueError(f"Unsupported source_type: {source_type}")

        # Insert rows
        ok = 0
        failed = 0
        suspicious = 0
        row_objs: List[IngestionRow] = []

        for pr in parsed_rows:
            pr = dict(pr)
            pr.pop("batch", None)
            row = IngestionRow(batch=batch, **pr)
            row_objs.append(row)
            if row.parse_status == "OK":
                ok += 1
            elif row.parse_status == "FAILED":
                failed += 1
            else:
                suspicious += 1

        IngestionRow.objects.bulk_create(row_objs)

        # Re-fetch IDs for audit events (bulk_create doesn't populate IDs reliably across DBs).
        created_rows = IngestionRow.objects.filter(batch=batch).order_by("id")
        for r in created_rows:
            RowAuditEvent.objects.create(
                tenant=tenant,
                row=r,
                event_type=RowAuditEvent.EventType.PARSED,
                by=user,
                details={"source_type": source_type, "parse_status": r.parse_status},
            )

        batch.status = IngestionBatch.Status.COMPLETE
        batch.stats = {
            "total_rows": len(row_objs),
            "ok_rows": ok,
            "failed_rows": failed,
            "suspicious_rows": suspicious,
        }
        batch.save(update_fields=["status", "stats"])
        return batch
    except Exception as e:
        batch.status = IngestionBatch.Status.FAILED
        batch.stats = {"error": str(e)}
        batch.save(update_fields=["status", "stats"])
        raise


def _parse_sap_fuel_procurement_rows(tenant: Tenant, rows: List[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    """
    Defensible subset:
    - Interprets all rows as either fuel or electricity based on an "EnergyKind"/"Material Group" column.
    - Uses plant code for suspicion when we can't find it in tenant lookup.
    """
    for idx, row in enumerate(rows):
        col_plant = _find_first_key(row, ["plant", "werk", "werk code", "werks", "sap plant"])
        col_date = _find_first_key(row, ["posting date", "datum", "date", "budad", "budat", "posting_date"])
        col_qty = _find_first_key(row, ["quantity", "menge", "mengen", "verbrauch", "amount"])
        col_unit = _find_first_key(row, ["uom", "unit", "einheit", "meins", "unit code", "uom (meins)"])
        col_energy_kind = _find_first_key(row, ["energykind", "energy kind", "material group", "material_group", "energiekind", "commodity"])

        plant_code = str(row.get(col_plant)).strip() if col_plant else ""
        dt = parse_date(row.get(col_date)) if col_date else None
        qty = parse_decimal(row.get(col_qty)) if col_qty else None
        from_unit = str(row.get(col_unit)).strip() if col_unit else ""
        energy_kind = str(row.get(col_energy_kind)).strip() if col_energy_kind else ""

        suspicion_reasons: List[str] = []
        parse_errors: List[Dict[str, Any]] = []

        energy_kind_norm = _colkey(energy_kind)
        if any(k in energy_kind_norm for k in ["elec", "electric", "strom", "power"]):
            canonical_activity_type = "ELECTRICITY_CONSUMPTION"
            scope = "2"
        else:
            canonical_activity_type = "FUEL_CONSUMPTION"
            scope = "1"

        expected_canonical_unit = CANONICAL_UNIT_BY_ACTIVITY_TYPE[canonical_activity_type]
        conversion_factor, _ = normalize_unit(tenant, from_unit, expected_canonical_unit)

        if not dt:
            parse_errors.append({"field": "date", "reason": "unparseable_date", "value": row.get(col_date) if col_date else None})
        if qty is None:
            parse_errors.append({"field": "quantity", "reason": "unparseable_number", "value": row.get(col_qty) if col_qty else None})

        if conversion_factor is None:
            parse_errors.append({"field": "unit", "reason": "unknown_unit", "from_unit": from_unit, "expected": expected_canonical_unit})

        # Suspicion: plant code lookup
        if plant_code:
            if not Plant.objects.filter(tenant=tenant, sap_plant_code__iexact=plant_code).exists():
                suspicion_reasons.append("unknown_plant_code")
        else:
            suspicion_reasons.append("missing_plant_code")

        parse_status = "OK"
        if parse_errors:
            parse_status = "FAILED"
        elif suspicion_reasons or conversion_factor is None:
            parse_status = "SUSPICIOUS"

        activity_value: Optional[Decimal] = None
        activity_unit = expected_canonical_unit
        if qty is not None and conversion_factor is not None:
            activity_value = (qty * conversion_factor).quantize(Decimal("0.000001"))

        # Emissions factor
        if activity_value is None:
            emission_factor_label = ""
            emission_factor_value = None
            emissions = None
        else:
            factor = get_emission_factor(
                tenant=tenant,
                source_type=IngestionBatch.SourceType.SAP_FUEL_PROCUREMENT,
                activity_type=canonical_activity_type,
                canonical_unit=activity_unit,
                scope=scope,
            )
            if factor is None:
                parse_status = "SUSPICIOUS"
                suspicion_reasons.append("missing_emission_factor")
                emission_factor_label = ""
                emission_factor_value = None
                emissions = None
            else:
                emission_factor_label = factor.label or ""
                emission_factor_value = factor.factor_kgco2e_per_unit
                emissions = (activity_value * emission_factor_value).quantize(Decimal("0.000001"))

        source_row_key = f"SAP-{plant_code}-{dt.isoformat() if dt else idx}-{idx}"
        yield {
            "tenant": tenant,
            "batch": None,  # filled later by IngestionRow.objects.bulk_create? We'll set in engine.
            "source_type": IngestionBatch.SourceType.SAP_FUEL_PROCUREMENT,
            "source_row_key": source_row_key,
            "source_payload": {
                "plant_code": plant_code,
                "posting_date": dt.isoformat() if dt else None,
                "energy_kind": energy_kind,
                "raw_quantity": str(qty) if qty is not None else None,
                "raw_unit": from_unit,
                "row_index": idx,
            },
            "canonical_activity_type": canonical_activity_type,
            "scope": scope,
            "activity_description": f"{canonical_activity_type} @ plant {plant_code}".strip(),
            "activity_value": activity_value,
            "activity_unit": activity_unit,
            "emission_factor_label": emission_factor_label,
            "emission_factor_kgco2e_per_unit": emission_factor_value,
            "emissions_kgco2e": emissions,
            "parse_status": parse_status,
            "parse_errors": parse_errors,
            "suspicion_reasons": suspicion_reasons,
            "review_state": IngestionRow.ReviewState.PENDING,
            "notes": "",
        }


def _parse_utility_electricity_rows(tenant: Tenant, rows: List[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    """
    Defensible subset:
    - Expects a portal CSV that includes start/end billing dates + usage + unit.
    - Does not implement tariff tiering; stores tariff strings but treats emissions as single-factor.
    """
    for idx, row in enumerate(rows):
        col_meter = _find_first_key(row, ["meter id", "meter", "meter_id", "meter number"])
        col_start = _find_first_key(row, ["start date", "from date", "period start", "start", "begin date"])
        col_end = _find_first_key(row, ["end date", "to date", "period end", "end", "finish date"])
        col_usage = _find_first_key(row, ["usage", "consumption", "usage value", "value", "kwh", "amount"])
        col_unit = _find_first_key(row, ["usage unit", "unit", "uom", "einheit", "meins"])
        col_tariff = _find_first_key(row, ["tariff", "tariff rate", "rate", "pricing"])

        meter_id = str(row.get(col_meter)).strip() if col_meter else ""
        start = parse_date(row.get(col_start)) if col_start else None
        end = parse_date(row.get(col_end)) if col_end else None
        usage = parse_decimal(row.get(col_usage)) if col_usage else None
        from_unit = str(row.get(col_unit)).strip() if col_unit else ""
        tariff = str(row.get(col_tariff)).strip() if col_tariff else ""

        suspicion_reasons: List[str] = []
        parse_errors: List[Dict[str, Any]] = []

        if not meter_id:
            suspicion_reasons.append("missing_meter_id")
        if not start or not end:
            parse_errors.append({"field": "billing_period", "reason": "unparseable_dates", "start": row.get(col_start), "end": row.get(col_end)})
        if usage is None:
            parse_errors.append({"field": "usage", "reason": "unparseable_number", "value": row.get(col_usage) if col_usage else None})

        days = None
        if start and end:
            days = (end - start).days
            if days > 62:
                suspicion_reasons.append("billing_period_long")
            if days <= 0:
                suspicion_reasons.append("billing_period_invalid")

        expected_canonical_unit = CANONICAL_UNIT_BY_ACTIVITY_TYPE["ELECTRICITY_CONSUMPTION"]
        conversion_factor, _ = normalize_unit(tenant, from_unit, expected_canonical_unit)
        if conversion_factor is None:
            parse_errors.append({"field": "unit", "reason": "unknown_unit", "from_unit": from_unit, "expected": expected_canonical_unit})

        canonical_activity_type = "ELECTRICITY_CONSUMPTION"
        scope = "2"

        parse_status = "OK"
        if parse_errors:
            parse_status = "FAILED"
        elif suspicion_reasons:
            parse_status = "SUSPICIOUS"

        activity_value = None
        if usage is not None and conversion_factor is not None:
            activity_value = (usage * conversion_factor).quantize(Decimal("0.000001"))

        if activity_value is None:
            emission_factor_label = ""
            emission_factor_value = None
            emissions = None
        else:
            factor = get_emission_factor(
                tenant=tenant,
                source_type=IngestionBatch.SourceType.UTILITY_ELECTRICITY,
                activity_type=canonical_activity_type,
                canonical_unit=expected_canonical_unit,
                scope=scope,
            )
            if factor is None:
                parse_status = "SUSPICIOUS"
                suspicion_reasons.append("missing_emission_factor")
                emission_factor_label = ""
                emission_factor_value = None
                emissions = None
            else:
                emission_factor_label = factor.label or ""
                emission_factor_value = factor.factor_kgco2e_per_unit
                emissions = (activity_value * emission_factor_value).quantize(Decimal("0.000001"))

        if tariff == "":
            suspicion_reasons.append("missing_tariff")

        source_row_key = f"UTILITY-{meter_id}-{start.isoformat() if start else idx}-{idx}"
        yield {
            "tenant": tenant,
            "batch": None,
            "source_type": IngestionBatch.SourceType.UTILITY_ELECTRICITY,
            "source_row_key": source_row_key,
            "source_payload": {
                "meter_id": meter_id,
                "start_date": start.isoformat() if start else None,
                "end_date": end.isoformat() if end else None,
                "tariff": tariff or None,
                "raw_usage": str(usage) if usage is not None else None,
                "raw_unit": from_unit,
                "row_index": idx,
            },
            "canonical_activity_type": canonical_activity_type,
            "scope": scope,
            "activity_description": f"Electricity usage @ meter {meter_id}".strip(),
            "activity_value": activity_value,
            "activity_unit": expected_canonical_unit,
            "emission_factor_label": emission_factor_label,
            "emission_factor_kgco2e_per_unit": emission_factor_value,
            "emissions_kgco2e": emissions,
            "parse_status": parse_status,
            "parse_errors": parse_errors,
            "suspicion_reasons": suspicion_reasons,
            "review_state": IngestionRow.ReviewState.PENDING,
            "notes": "",
        }


def _parse_travel_rows(tenant: Tenant, rows: List[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    """
    Defensible subset:
    - CSV includes category + either distance or nights depending on category.
    - Uses airport codes only for suspicion (not for any routing).
    - Maps categories to activity_type + canonical unit.
    """
    for idx, row in enumerate(rows):
        col_trip = _find_first_key(row, ["trip id", "trip_id", "booking id", "report id"])
        col_category = _find_first_key(row, ["category", "expense type", "type"])
        col_from_airport = _find_first_key(row, ["from airport", "origin airport", "depart airport", "departure airport", "from"])
        col_to_airport = _find_first_key(row, ["to airport", "destination airport", "arrive airport", "arrival airport", "to"])
        col_distance = _find_first_key(row, ["distance", "segment distance", "distance km", "distance (km)"])
        col_distance_unit = _find_first_key(row, ["distance unit", "distance uom", "unit distance", "distance_uom"])
        col_nights = _find_first_key(row, ["nights", "num nights", "night count", "hotel nights"])

        trip_id = str(row.get(col_trip)).strip() if col_trip else ""
        category = str(row.get(col_category)).strip() if col_category else ""
        from_airport = str(row.get(col_from_airport)).strip().upper() if col_from_airport else ""
        to_airport = str(row.get(col_to_airport)).strip().upper() if col_to_airport else ""
        distance = parse_decimal(row.get(col_distance)) if col_distance else None
        from_unit = str(row.get(col_distance_unit)).strip() if col_distance_unit else ""
        nights = parse_decimal(row.get(col_nights)) if col_nights else None

        suspicion_reasons: List[str] = []
        parse_errors: List[Dict[str, Any]] = []

        category_norm = _colkey(category)
        if any(k in category_norm for k in ["air", "flight", "plane"]):
            canonical_activity_type = "TRAVEL_DISTANCE"
            scope = "3"
            expected_canonical_unit = "km"
            activity_value = None
            # distance required for travel distance
            if distance is None:
                parse_errors.append({"field": "distance", "reason": "missing_distance"})
            else:
                conversion_factor, _ = normalize_unit(tenant, from_unit, expected_canonical_unit)
                if conversion_factor is None:
                    parse_errors.append({"field": "unit", "reason": "unknown_unit", "from_unit": from_unit, "expected": expected_canonical_unit})
                else:
                    activity_value = (distance * conversion_factor).quantize(Decimal("0.000001"))
        elif any(k in category_norm for k in ["hotel", "lodging"]):
            canonical_activity_type = "TRAVEL_HOTEL_NIGHT"
            scope = "3"
            expected_canonical_unit = "night"
            activity_value = None
            if nights is None:
                parse_errors.append({"field": "nights", "reason": "missing_nights"})
            else:
                # Hotel nights are already nights; still allow unit normalization for robustness.
                activity_value = nights.quantize(Decimal("0.000001"))
                # If distance unit exists, ignore; if a unit column exists, we'd normalize here.
        else:
            # Treat everything else as ground transport; distance required (or suspicious if missing).
            canonical_activity_type = "TRAVEL_GROUND_KM"
            scope = "3"
            expected_canonical_unit = "km"
            activity_value = None
            if distance is None:
                if from_airport and to_airport:
                    suspicion_reasons.append("missing_distance")
                else:
                    parse_errors.append({"field": "distance", "reason": "missing_distance"})
            else:
                conversion_factor, _ = normalize_unit(tenant, from_unit, expected_canonical_unit)
                if conversion_factor is None:
                    parse_errors.append({"field": "unit", "reason": "unknown_unit", "from_unit": from_unit, "expected": expected_canonical_unit})
                else:
                    activity_value = (distance * conversion_factor).quantize(Decimal("0.000001"))

        # Airport lookup suspicion
        unknown_airports: List[str] = []
        for code in [from_airport, to_airport]:
            if code:
                if not Airport.objects.filter(tenant=tenant, iata_code__iexact=code).exists():
                    unknown_airports.append(code)
        if unknown_airports:
            suspicion_reasons.append("unknown_airport_code")

        parse_status = "OK"
        if parse_errors:
            parse_status = "FAILED"
        elif suspicion_reasons:
            parse_status = "SUSPICIOUS"

        if activity_value is None:
            emission_factor_label = ""
            emission_factor_value = None
            emissions = None
        else:
            factor = get_emission_factor(
                tenant=tenant,
                source_type=IngestionBatch.SourceType.CORPORATE_TRAVEL,
                activity_type=canonical_activity_type,
                canonical_unit=expected_canonical_unit,
                scope=scope,
            )
            if factor is None:
                parse_status = "SUSPICIOUS"
                suspicion_reasons.append("missing_emission_factor")
                emission_factor_label = ""
                emission_factor_value = None
                emissions = None
            else:
                emission_factor_label = factor.label or ""
                emission_factor_value = factor.factor_kgco2e_per_unit
                emissions = (activity_value * emission_factor_value).quantize(Decimal("0.000001"))

        source_row_key = f"TRAVEL-{trip_id or idx}-{category_norm}-{idx}"
        yield {
            "tenant": tenant,
            "batch": None,
            "source_type": IngestionBatch.SourceType.CORPORATE_TRAVEL,
            "source_row_key": source_row_key,
            "source_payload": {
                "trip_id": trip_id or None,
                "category": category or None,
                "from_airport": from_airport or None,
                "to_airport": to_airport or None,
                "distance": str(distance) if distance is not None else None,
                "distance_unit": from_unit or None,
                "nights": str(nights) if nights is not None else None,
                "row_index": idx,
            },
            "canonical_activity_type": canonical_activity_type,
            "scope": scope,
            "activity_description": f"{canonical_activity_type}: {trip_id or ''}".strip(),
            "activity_value": activity_value,
            "activity_unit": expected_canonical_unit,
            "emission_factor_label": emission_factor_label,
            "emission_factor_kgco2e_per_unit": emission_factor_value,
            "emissions_kgco2e": emissions,
            "parse_status": parse_status,
            "parse_errors": parse_errors,
            "suspicion_reasons": suspicion_reasons,
            "review_state": IngestionRow.ReviewState.PENDING,
            "notes": "",
        }

