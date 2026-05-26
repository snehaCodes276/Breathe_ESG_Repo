# Research Notes (SAP, Utility Electricity, Travel)

This file documents what “realistic input shapes” I looked for, what I learned, and how the prototype’s sample data matches those expectations.

## 1) SAP (fuel + procurement) export shape

### What I researched
- SAP commonly supports exporting list/report views to spreadsheet/CSV (often from an ALV/list UI flow), even when the system is also capable of OData/API/IDoc-based extraction.
  - Example reference: https://www.walkme.com/blog/export-data-sap-excel/
- SAP integration options exist beyond flat exports:
  - OData vs BAPI trade-offs: https://stackoverflow.com/questions/52362498/odata-vs-bapi-in-sap-environment
  - IDoc/EDI vs OData: https://avotechs.com/blog/odata-apis-vs-idocs/

### What I learned about “realistic SAP exports”
- Header names vary by configuration/language; it’s common to see inconsistent column labels.
- Units and date formats can be inconsistent (e.g. local formatting like `DD.MM.YYYY` or mixed with `YYYY-MM-DD`).
- Plant/site codes matter for audit, but they are often meaningless without a tenant-specific lookup.

### How my sample data is shaped
- `sample_data/sap_fuel_procurement_export.csv`
  - Uses German-ish headers (`Werk`, `Datum`, `MEINS`, `Material Group`).
  - Contains mixed date formats: `26.05.2026`, `14/03/2026`, `2026-04-15`, `2026/02/10`.
  - Contains mixed numeric formatting: `1.234,56`.
  - Contains both fuel-like and electricity-like material groups (`DIESEL VERBRAUCH` vs `Strom Bezug`).
  - Includes an unknown plant code (`9999`) to trigger analyst review.

### What would break in a real deployment
- SAP exports that use totally different “semantic columns” (e.g. do not expose a material/energy grouping column usable for activity-type inference).
- Date parsing edge-cases outside the supported formats (would require configurable date format maps).
- Clients whose unit conversion requires domain-specific rules beyond generic `L/GAL` and `kWh/MWh`.

## 2) Utility electricity (meter readings + billing period)

### What I researched
- Utility providers that offer “download my data” style exports typically expose:
  - `meter id`
  - `start date` / `end date` billing period
  - `usage` values and `units`
  - sometimes tariff/rate plan identifiers
  - reference (Green Button style): https://docs.oracle.com/en/industries/utilities/digital-self-service/energy-management-overview/green-button-downloadmydata.html
- Some utility APIs/documentation explicitly name tariff and period fields.
  - reference: https://docs.arcadia.com/docs/plug-api-field-descriptions

### What I learned about “realistic utility exports”
- Billing periods rarely align perfectly with calendar months; analysts need visibility into read start/end dates.
- Portal exports can include blanks (e.g. missing end date) and missing tariff/rate-plan identifiers.
- Unit may arrive as `kWh` or `MWh`.

### How my sample data is shaped
- `sample_data/utility_electricity_portal_export.csv`
  - Includes:
    - long billing period (suspicious): `01/01/2026` to `15/03/2026`
    - missing tariff (suspicious)
    - missing end date (failed)
    - unit variety: `kWh` and `MWh`

### What would break in a real deployment
- Tariff tiering (multiple rates per billing period) would require splitting a single row into sub-rows.
- If a provider exports interval-level AMI data rather than period-aggregated usage, ingestion would need a different parser strategy.

## 3) Corporate travel (Concur/Navan-like)

### What I researched
- SAP Concur’s developer docs show that flight segment data uses:
  - IATA airport codes (e.g. `originationAirportIATACode`, `destinationAirportIATACode`)
  - distance concepts such as `totalDistance` with units like `mi` or `km`
  - reference (receipt types): https://preview.developer.concur.com/api-reference/receipts/supported-receipt-types.html
- Booking/itinerary endpoints represent segments and commonly expose city/airport codes:
  - reference (booking resource): https://preview.developer.concur.com/api-reference/travel/itinerary/booking/booking-resource.html
- Navan positions its travel booking APIs around segments/legs (airport codes exist but exact distance availability varies by segment type):
  - reference: https://navan.com/uk/integrations

### What I learned about “realistic travel exports”
- Airport codes are present, but distances can be missing depending on segment data availability.
- Categories imply different emission calculations:
  - airfare/flight -> typically distance-based
  - hotel -> night-based
  - ground transport -> distance or per-transaction based

### How my sample data is shaped
- `sample_data/travel_concur_export.csv`
  - Includes:
    - airfare with distance in miles (converted to km via unit rules)
    - hotel rows with nights but without distance
    - ground-transport rows missing distance but still containing airports (flagged)
    - a flight with an unknown airport code (flagged, but emissions still computable with distance)
    - an airfare row with missing distance (failed)

### What would break in a real deployment
- If the customer’s export uses different field names (`StartCityCode`/`EndCityCode`, nested segment objects, etc.), the parser would need additional column/scheme mappings.
- If emissions factor selection requires cabin class, carrier, or geography beyond “distance proxy”, the prototype’s single-factor approach would be too simplistic.

