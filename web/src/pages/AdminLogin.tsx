import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useSession } from "../session";

export default function AdminLogin() {
  const { me, refresh } = useSession();
  const navigate = useNavigate();
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (me?.kind === "admin") return <Navigate to="/map" replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.adminSignIn(token);
      await refresh();
      navigate("/map", { replace: true });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="phone">
      <main className="feed-main center">
        <form className="card form" onSubmit={submit}>
          <span className="brand">Org Atlas</span>
          <h1>Administrator sign-in</h1>
          <label className="field">
            <span>Administrator token</span>
            <input type="password" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="current-password" required />
          </label>
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="primary" disabled={busy || !token}>
            Sign in
          </button>
          <p className="muted small">The owner's token is whatever ORG_ATLAS_ADMIN_TOKEN is set to where the API runs. Other administrators use the
            token the owner gave them.</p>
        </form>
      </main>
    </div>
  );
}
