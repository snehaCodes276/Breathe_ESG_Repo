# Breathe ESG Prototype Data Model

This document describes the core normalized data model, multi-tenancy, and audit/review workflow used by the Django REST + React prototype.

## Goals (what the model must support)

1. **Multi-tenancy**: the same platform ingests data for multiple enterprise clients (tenants) and analysts must not see rows outside their tenant.
2. **Scope categorization**: each normalized row is tagged as **Scope 1 / 2 / 3** based on the source + activity type.
3. **Source-of-truth + provenance**: keep a stable link to *which source* produced the row and retain the parsed *raw payload* needed for audit/debug.
4. **Unit normalization**: convert incoming units (e.g., `MWh -> kWh`, `miles -> km`, `GAL -> L`) into canonical units before applying emission factors.
5. **Audit trail**: every ingestion parse and every analyst action (approve/reject) is recorded as an immutable event log.
6. **Review + locking**: analysts can review suspicious/failed rows, approve them, and once approved the row is **locked** for audit.

## Entities (Django models)

### `accounts.Tenant` and `accounts.TenantMembership`

- `Tenant`: `id`, `name`, `created_at`.
- `TenantMembership`: `(tenant, user)` with `role` = `ADMIN | ANALYST | AUDITOR`.

Authorization is enforced in API views:
- listing review rows requires membership in the row's tenant
- approving/rejecting requires an `ANALYST/AUDITOR/ADMIN` role

### `lookup.UnitNormalizationRule`

- Optional `tenant` FK (nullable = global default rules).
- `from_unit` (incoming string, e.g. `GAL`, `miles`)
- `canonical_unit` (e.g. `L`, `km`)
- `factor_to_canonical`

Normalization uses:

`canonical_value = incoming_value * factor_to_canonical`

If no rule exists for `(tenant or global) + from_unit -> canonical_unit`, the ingestion row is flagged with a unit error.

### `lookup.EmissionFactor`

Emission factors are templates used to compute:

`emissions_kgco2e = activity_value * factor_kgco2e_per_unit`

Key fields:
- `tenant` (nullable = global defaults)
- `source_type`: `SAP_FUEL_PROCUREMENT | UTILITY_ELECTRICITY | CORPORATE_TRAVEL`
- `activity_type`: canonical activity type used by normalization:
  - `FUEL_CONSUMPTION`
  - `ELECTRICITY_CONSUMPTION`
  - `TRAVEL_DISTANCE`
  - `TRAVEL_GROUND_KM`
  - `TRAVEL_HOTEL_NIGHT`
- `canonical_unit`: e.g. `L`, `kWh`, `km`, `night`
- `scope`: `1 | 2 | 3`
- `factor_kgco2e_per_unit`, `label`

### `ingestion.IngestionBatch`

Represents a single upload/ingestion operation:
- `tenant`, `source_type`, `source_label`
- `created_by`, `created_at`
- `status`: `RECEIVED | PROCESSING | COMPLETE | FAILED`
- `file_original_name`, `file_size_bytes`, `file_sha256`
- `raw_file`: original uploaded file stored for audit/debug
- `stats`: totals by parse outcome

### `ingestion.IngestionRow`

Represents one normalized, reviewable line item derived from the source file.

Core provenance:
- `tenant`
- `batch` (links row to the exact upload)
- `source_type` (SAP/Utility/Travel)
- `source_row_key`: stable identifier created from key source columns
- `source_payload`: JSON containing the parsed raw fields used for normalization

Normalized audit-ready activity fields:
- `canonical_activity_type`
- `scope`
- `activity_description`
- `activity_value` + `activity_unit` (canonical units)

Computed emissions:
- `emission_factor_label`
- `emission_factor_kgco2e_per_unit`
- `emissions_kgco2e`

Ingestion parsing outcome:
- `parse_status`: `OK | FAILED | SUSPICIOUS`
- `parse_errors` (JSON list)
- `suspicion_reasons` (JSON list)

Review and locking:
- `review_state`: `PENDING | APPROVED | REJECTED`
- `locked`: boolean + `locked_at`
- `reviewed_by`, `reviewed_at`
- `notes`: analyst notes

Edits (defensibility for “was it edited?”):
- `edited_fields`: JSON describing analyst overrides applied during approval.

### `ingestion.RowAuditEvent`

Immutable action log used for audit:
- `row`
- `event_type`: `INGESTED | PARSED | EDITED | APPROVED | REJECTED`
- `by`, `at`
- `details` (JSON payload: overrides, parse status summary, notes)

The prototype records at least `PARSED` events and always records `APPROVED/REJECTED` events.

## Review workflow

1. Analyst uploads a file → `IngestionBatch` created.
2. Parser produces `IngestionRow` records with:
   - normalized activity fields if possible
   - `parse_errors` for failures
   - `suspicion_reasons` for questionable records
3. Analyst reviews `/api/review/batches/:batch_id/rows/`:
   - rows shown in `review_state=PENDING`
4. Analyst approves:
   - only `parse_status != FAILED` can be approved
   - row becomes `review_state=APPROVED`, `locked=true`
   - optional activity override values are persisted in `edited_fields`
   - `RowAuditEvent` is recorded
5. Analyst rejects:
   - row becomes `review_state=REJECTED`
   - row remains unlocked
   - `RowAuditEvent` is recorded

