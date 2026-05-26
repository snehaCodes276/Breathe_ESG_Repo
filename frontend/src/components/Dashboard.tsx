import { useEffect, useState } from "react";
import { getMyTenants, ingest, TenantMe } from "../api";
import { useNavigate } from "react-router-dom";

export default function Dashboard() {
  const navigate = useNavigate();

  const [tenants, setTenants] = useState<TenantMe[]>([]);
  const [tenantId, setTenantId] = useState<number | null>(null);
  const [sourceType, setSourceType] = useState<"sap" | "utility" | "travel">("sap");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastBatchId, setLastBatchId] = useState<number | null>(null);

  useEffect(() => {
    getMyTenants()
      .then((t) => {
        setTenants(t);
        if (t.length > 0) setTenantId(t[0].id);
      })
      .catch((e) => setError(e.message));
  }, []);

  function logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    window.location.reload();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (tenantId == null) {
      setError("Select a tenant");
      return;
    }
    if (!file) {
      setError("Choose a file first");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const res = await ingest(sourceType, tenantId, file);
      setLastBatchId(res.batch.id);
      navigate(`/review/${res.batch.id}`);
    } catch (err: any) {
      setError(err?.message || "Ingest failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="container">
      <div className="row" style={{ justifyContent: "space-between", alignItems: "center" }}>
        <h1>Breathe ESG Ingestion & Review</h1>
        <button className="secondary" onClick={logout} type="button">
          Log out
        </button>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <h2>Ingest new data</h2>
        <p className="muted">
          Upload a CSV export from SAP fuel/procurement, a utility electricity portal, or a Concur-like travel report.
        </p>

        <form onSubmit={submit} style={{ marginTop: 12 }}>
          {error ? (
            <p style={{ color: "crimson", marginTop: 0 }}>
              <b>Error:</b> {error}
            </p>
          ) : null}

          <div className="row">
            <div style={{ flex: 1, minWidth: 220 }}>
              <label>Tenant</label>
              <select value={tenantId ?? ""} onChange={(e) => setTenantId(Number(e.target.value))}>
                {tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.role})
                  </option>
                ))}
              </select>
            </div>

            <div style={{ flex: 1, minWidth: 220 }}>
              <label>Source type</label>
              <select value={sourceType} onChange={(e) => setSourceType(e.target.value as any)}>
                <option value="sap">SAP (Fuel/Procurement)</option>
                <option value="utility">Utility (Electricity)</option>
                <option value="travel">Corporate Travel (Concur-like)</option>
              </select>
            </div>
          </div>

          <div style={{ marginTop: 12 }}>
            <label>File</label>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>

          <div style={{ marginTop: 12 }}>
            <button disabled={busy} type="submit">
              {busy ? "Ingesting..." : "Ingest & Generate Review Queue"}
            </button>
          </div>
        </form>

        {lastBatchId ? (
          <p className="muted" style={{ marginTop: 12 }}>
            Last batch: <b>{lastBatchId}</b>
          </p>
        ) : null}
      </div>
    </div>
  );
}

