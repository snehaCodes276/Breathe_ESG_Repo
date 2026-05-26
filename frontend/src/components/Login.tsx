import { useState } from "react";
import { login } from "../api";
import { useNavigate } from "react-router-dom";

export default function Login({ onAuthed }: { onAuthed?: () => void }) {
  const navigate = useNavigate();
  const [username, setUsername] = useState("analyst@demo.co");
  const [password, setPassword] = useState("Breathe123!");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await login(username, password);
      localStorage.setItem("access_token", res.access);
      localStorage.setItem("refresh_token", res.refresh);
      onAuthed?.();
      navigate("/dashboard");
    } catch (err: any) {
      setError(err?.message || "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="container">
      <div className="card">
        <h1>Analyst Login</h1>
        <p className="muted">Prototype credentials are pre-seeded in the backend.</p>
        <form onSubmit={submit}>
          <div className="row" style={{ alignItems: "flex-end" }}>
            <div style={{ flex: 1, minWidth: 240 }}>
              <label>Username</label>
              <input value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div style={{ flex: 1, minWidth: 240 }}>
              <label>Password</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
          </div>
          {error ? <p style={{ color: "crimson" }}>{error}</p> : null}
          <div style={{ marginTop: 12 }}>
            <button type="submit" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"}
            </button>
          </div>
        </form>
        <p className="muted" style={{ marginTop: 10 }}>
          Demo: <code>analyst@demo.co</code> / <code>Breathe123!</code>
        </p>
      </div>
    </div>
  );
}

