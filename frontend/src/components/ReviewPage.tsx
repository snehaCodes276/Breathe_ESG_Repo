import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { approveRow, listReviewRows, rejectRow, ReviewRow, ReviewResponse } from "../api";

function badgeClass(parseStatus: string) {
  if (parseStatus === "OK") return "ok";
  if (parseStatus === "FAILED") return "failed";
  return "suspicious";
}

export default function ReviewPage() {
  const { batchId } = useParams();
  const batchIdNum = Number(batchId);

  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState<ReviewRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [notesByRow, setNotesByRow] = useState<Record<number, string>>({});
  const [overrideByRow, setOverrideByRow] = useState<Record<number, string>>({});

  async function load() {
    if (!batchIdNum) return;
    setLoading(true);
    setError(null);
    try {
      const res = await listReviewRows(batchIdNum, "PENDING");
      setRows((res.rows || []) as ReviewRow[]);
    } catch (e: any) {
      setError(e?.message || "Failed to load review rows");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [batchIdNum]);

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const r of rows) {
      c[r.parse_status] = (c[r.parse_status] || 0) + 1;
    }
    return c;
  }, [rows]);

  async function onApprove(row: ReviewRow) {
    const rowId = row.id;
    const notes = notesByRow[rowId] || row.notes || "";
    const override = overrideByRow[rowId];

    const payload: any = { notes };
    if (override && override.trim().length > 0) {
      payload.override_activity_value = override.trim();
    }

    await approveRow(rowId, payload);
    await load();
  }

  async function onReject(row: ReviewRow) {
    const rowId = row.id;
    const notes = notesByRow[rowId] || row.notes || "";
    await rejectRow(rowId, { notes });
    await load();
  }

  if (!batchIdNum) {
    return (
      <div className="container">
        <div className="card">Missing batch id.</div>
      </div>
    );
  }

  return (
    <div className="container">
      <div className="row" style={{ justifyContent: "space-between", alignItems: "center" }}>
        <h1>Review Dashboard</h1>
        <div className="muted">
          Batch <b>{batchIdNum}</b>
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <div>
              <span className="badge ok">OK: {counts["OK"] || 0}</span>{" "}
              <span className="badge failed">Failed: {counts["FAILED"] || 0}</span>{" "}
              <span className="badge suspicious">Suspicious: {counts["SUSPICIOUS"] || 0}</span>
            </div>
            <div className="muted" style={{ marginTop: 8 }}>
              Pending rows are not locked for audit until you approve.
            </div>
          </div>
        </div>

        {error ? <p style={{ color: "crimson" }}>{error}</p> : null}
        {loading ? <p className="muted">Loading...</p> : null}

        {!loading && rows.length === 0 ? <p className="muted">No pending rows.</p> : null}

        {!loading ? (
          <div style={{ marginTop: 12, overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: 8, borderBottom: "1px solid #eee" }}>Status</th>
                  <th style={{ textAlign: "left", padding: 8, borderBottom: "1px solid #eee" }}>Activity</th>
                  <th style={{ textAlign: "left", padding: 8, borderBottom: "1px solid #eee" }}>Emissions</th>
                  <th style={{ textAlign: "left", padding: 8, borderBottom: "1px solid #eee" }}>Suspicion</th>
                  <th style={{ padding: 8, borderBottom: "1px solid #eee" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const suspicionCount = (r.suspicion_reasons?.length || 0) + (r.parse_errors?.length || 0);
                  const parseStatus = r.parse_status;
                  const notesVal = notesByRow[r.id] ?? r.notes ?? "";
                  const overrideVal = overrideByRow[r.id] ?? "";
                  return (
                    <tr key={r.id}>
                      <td style={{ padding: 8, borderBottom: "1px solid #f2f2f2", verticalAlign: "top" }}>
                        <span className={`badge ${badgeClass(parseStatus)}`}>{parseStatus}</span>
                        <div className="muted" style={{ marginTop: 6, fontSize: 12 }}>
                          {r.review_state}
                        </div>
                      </td>
                      <td style={{ padding: 8, borderBottom: "1px solid #f2f2f2", verticalAlign: "top" }}>
                        <div style={{ fontWeight: 600 }}>{r.activity_description}</div>
                        <div className="muted" style={{ fontSize: 12 }}>
                          Scope {r.scope} • {r.activity_value ?? "—"} {r.activity_unit || ""}
                        </div>
                        <details style={{ marginTop: 8 }}>
                          <summary className="muted">Details</summary>
                          <div style={{ marginTop: 8, fontSize: 12 }}>
                            {r.suspicion_reasons?.length ? (
                              <>
                                <div className="muted">Suspicion reasons:</div>
                                <ul>
                                  {r.suspicion_reasons.map((s, i) => (
                                    <li key={i}>{s}</li>
                                  ))}
                                </ul>
                              </>
                            ) : null}
                            {r.parse_errors?.length ? (
                              <>
                                <div className="muted">Parse errors:</div>
                                <ul>
                                  {r.parse_errors.slice(0, 8).map((e: any, i: number) => (
                                    <li key={i}>
                                      {e.field}: {e.reason}
                                    </li>
                                  ))}
                                </ul>
                              </>
                            ) : null}
                            <div className="muted">
                              Source key: <code>{r.source_row_key}</code>
                            </div>
                          </div>
                        </details>
                      </td>
                      <td style={{ padding: 8, borderBottom: "1px solid #f2f2f2", verticalAlign: "top" }}>
                        <div style={{ fontWeight: 600 }}>
                          {r.emissions_kgco2e ?? "—"} <span className="muted">kgCO2e</span>
                        </div>
                        <div className="muted" style={{ fontSize: 12 }}>
                          {r.emissions_kgco2e == null ? "Factor missing or activity not computed." : ""}
                        </div>
                      </td>
                      <td style={{ padding: 8, borderBottom: "1px solid #f2f2f2", verticalAlign: "top" }}>
                        <div className="muted">
                          {suspicionCount === 0 ? "No flags" : `${suspicionCount} flags`}
                        </div>
                      </td>
                      <td style={{ padding: 8, borderBottom: "1px solid #f2f2f2", verticalAlign: "top" }}>
                        <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 280 }}>
                          <div>
                            <label>Analyst notes</label>
                            <textarea
                              value={notesVal}
                              onChange={(e) => setNotesByRow((prev) => ({ ...prev, [r.id]: e.target.value }))}
                              rows={3}
                              style={{ resize: "vertical" }}
                            />
                          </div>

                          {r.parse_status !== "FAILED" ? (
                            <div>
                              <label>Override activity value (optional)</label>
                              <input
                                value={overrideVal}
                                onChange={(e) => setOverrideByRow((prev) => ({ ...prev, [r.id]: e.target.value }))}
                                placeholder="e.g. 123.45"
                              />
                            </div>
                          ) : null}

                          <div className="row" style={{ gap: 8 }}>
                            {r.parse_status !== "FAILED" ? (
                              <button type="button" onClick={() => onApprove(r)}>
                                Approve
                              </button>
                            ) : (
                              <button type="button" className="secondary" onClick={() => onReject(r)}>
                                Reject
                              </button>
                            )}
                            <button
                              type="button"
                              className="secondary"
                              onClick={() => onReject(r)}
                              disabled={r.parse_status !== "FAILED" && r.review_state !== "PENDING"}
                              title="Reject (does not lock)"
                            >
                              Reject
                            </button>
                          </div>
                          <div className="muted" style={{ fontSize: 12 }}>
                            Approving locks this row for audit.
                          </div>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </div>
  );
}

