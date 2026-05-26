# Prototype Decisions (and what I would ask the PM)

This document lists the ambiguities the assignment forced and how the prototype resolves them.

## 1) SAP fuel/procurement ingestion mechanism

### What I chose
- **Input mechanism**: file upload of a **flat CSV export** (exported from an SAP list/ALV-style report).
- **Parsing subset**:
  - I handle rows that contain (or can be inferred to contain) `plant code`, `posting date`, `quantity`, `uom`, and an energy/material grouping column.
  - I infer **activity type** via the energy/material grouping string:
    - if the grouping contains `elec/electric/strom/power` -> treat as electricity (Scope 2)
    - otherwise -> treat as fuel (Scope 1)

### Why this is defensible
- In real SAP work, teams often export list results to CSV for downstream normalization (even if the source system can also expose OData/BAPI/IDoc).
- The prototype explicitly records `source_payload` and creates `parse_errors` / `suspicion_reasons` instead of pretending every SAP export is perfectly consistent.

### What I would ask the PM
- “Which SAP material groups / document types should be treated as **Scope 1 fuel**, and which map to **Scope 2 purchased electricity** or other categories?”
- “Do you have a canonical plant lookup table that I should use for unknown plant detection?”

## 2) Utility electricity ingestion mechanism

### What I chose
- **Input mechanism**: **CSV export from a facility/utility portal** (file upload).
- **Parsing subset**:
  - expects `meter id`, `start date`, `end date`, `usage` and `unit`
  - stores `tariff` if present but does not implement multi-tariff tiering logic
  - computes activity emissions from a single emission-factor template after unit normalization

### Why this is defensible
- Utility portals commonly export CSV/zip bundles with `meter id`, `start/end dates`, `usage`, and `units`.
- Even when PDF bills exist, the CSV export is often the quickest path to structured normalization.

### What I would ask the PM
- “Should emissions be driven by *consumption (kWh)* or by *bill cost + factor*?”
- “Do we need to break out import vs export kWh (net vs gross)? If so, which column names appear in your exports?”

## 3) Corporate travel ingestion mechanism

### What I chose
- **Input mechanism**: **CSV export** representing Concur-like itinerary/expense data.
- **Parsing subset**:
  - maps:
    - airfare/flight -> `TRAVEL_DISTANCE` (needs `distance`)
    - hotel -> `TRAVEL_HOTEL_NIGHT` (needs `nights`)
    - ground transport -> `TRAVEL_GROUND_KM` (uses distance if present)
  - stores `from/to airport` and flags unknown airports via a lookup table

### Why this is defensible
- Concur’s API artifacts (e.g. receipts/itinerary) commonly expose IATA airport codes and a totalDistance with unit (mi/km).
- In this prototype, I use the *same concepts* but choose file upload because implementing OAuth + API integration in 4 days would swamp the core data-model/audit/review work.

### What I would ask the PM
- “Do we need to classify travel by cabin/class, or by corporate policy GL codes?”
- “If distance is missing but IATA codes exist, do you want airport-to-airport distance calculation, or should those rows remain suspicious for manual intervention?”

## 4) Unit normalization + emission factor computation

### What I chose
- Unit conversion is done via `lookup.UnitNormalizationRule` and applied *before* emission factor matching.
- Emissions are computed via `lookup.EmissionFactor` templates:
  - match by `source_type`, `activity_type`, `canonical_unit`, and `scope`
  - prefer tenant-specific templates, fallback to global templates

### Why this is defensible
- Inconsistent units are a major real-world issue; this design makes unit conversion auditable and queryable.

## 5) Analyst UX + review logic

### What I chose
- Only allow **Approve** when `parse_status != FAILED`.
- Approved rows become `locked=true` and are excluded from the pending review queue.
- Analysts can override `activity_value` (and optionally `activity_unit` if a factor exists); overrides are recorded in `edited_fields`.

### Why this is defensible
- Approving failed/unparseable rows without any manual mapping breaks audit defensibility.

