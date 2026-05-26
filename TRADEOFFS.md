# Deliberate Trade-offs (what the prototype does NOT build)

The assignment is only 4 days; the prototype prioritizes the defensible data model, realistic ingestion failure modes, and an analyst review/audit workflow. Below are three notable omissions.

## 1) No PDF parsing for utility bills
- Real-world utility bills arrive as PDFs and require OCR/table extraction.
- The prototype focuses on the **portal CSV export** path because it is usually structurally consistent and directly maps to meter reading + billing period fields.
- Missing PDF support would break ingestion for clients that only provide PDFs, but it would not change the core model.

## 2) No live API integration (SAP/OData, Concur OAuth/API pull)
- SAP OData/BAPI/IDoc and Concur/booking APIs exist, but wiring OAuth, pagination, scopes, and incremental sync takes longer than building a correct audit trail + review workflow.
- The prototype uses file upload so ingestion can be evaluated realistically without getting stuck on auth plumbing.

## 3) No airport-to-distance calculation when distance is missing
- In travel exports, it’s common to have airports but not distances.
- This prototype **flags** missing distances rather than calling a third-party geo/distance service or computing Haversine distance.
- This keeps the evaluation honest: the suspicious rows require analyst intervention or a rules update, instead of silently guessing.

