import { useState } from "react";
import { api, setSession } from "../lib/api";

export default function LoginFlow({ onLoggedIn }) {
  const [mode, setMode] = useState("login"); // login | signup
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [agencyName, setAgencyName] = useState("");
  const [contexts, setContexts] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submitLogin(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const resp = await api.post("/auth/login", { email, password });
      if (resp.contexts.length === 1) {
        await pickContext(resp.contexts[0]);
      } else {
        setContexts(resp.contexts);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function pickContext(ctx) {
    setError("");
    setBusy(true);
    try {
      const resp = await api.post("/auth/login-as", {
        email, password, context_type: ctx.context_type,
        agency_id: ctx.agency_id, client_id: ctx.client_id || null,
      });
      setSession(resp.access_token, resp.context);
      onLoggedIn(resp.context);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitSignup(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const resp = await api.post("/auth/signup", { email, password, name, agency_name: agencyName });
      setSession(resp.access_token, resp.context);
      onLoggedIn(resp.context);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (contexts) {
    return (
      <div className="login-wrap">
        <div className="login-card">
          <h1 className="login-wordmark">AgencyDesk</h1>
          <p className="login-sub">You have access to more than one workspace. Choose one to continue.</p>
          {error && <div className="error-banner">{error}</div>}
          {contexts.map((ctx, i) => (
            <button key={i} className="context-choice" onClick={() => pickContext(ctx)} disabled={busy}>
              <span>
                <span className="name">{ctx.agency_name}</span>
                <span className="sub">
                  {ctx.context_type === "staff" ? ctx.role.replace("_", " ") : `Client portal · ${ctx.client_name}`}
                </span>
              </span>
              <span className="muted">&rarr;</span>
            </button>
          ))}
          <button className="btn" style={{ marginTop: 10 }} onClick={() => setContexts(null)}>
            &larr; Back
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <h1 className="login-wordmark">AgencyDesk</h1>
        <p className="login-sub">
          {mode === "login" ? "Client & project management for agency-client work." : "Start a new agency workspace."}
        </p>
        {error && <div className="error-banner">{error}</div>}

        {mode === "login" ? (
          <form onSubmit={submitLogin}>
            <div className="field">
              <label>Email</label>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
            </div>
            <div className="field">
              <label>Password</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>
        ) : (
          <form onSubmit={submitSignup}>
            <div className="field">
              <label>Your name</label>
              <input type="text" value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
            </div>
            <div className="field">
              <label>Agency name</label>
              <input type="text" value={agencyName} onChange={(e) => setAgencyName(e.target.value)} required />
            </div>
            <div className="field">
              <label>Email</label>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div className="field">
              <label>Password</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                     minLength={8} required />
            </div>
            <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
              {busy ? "Creating..." : "Create agency workspace"}
            </button>
          </form>
        )}

        <p style={{ marginTop: 18, fontSize: 13 }} className="muted">
          {mode === "login" ? (
            <>New agency? <a href="#" onClick={(e) => { e.preventDefault(); setMode("signup"); setError(""); }}>Create a workspace</a></>
          ) : (
            <>Already have access? <a href="#" onClick={(e) => { e.preventDefault(); setMode("login"); setError(""); }}>Sign in</a></>
          )}
        </p>
        <p className="muted" style={{ fontSize: 12, marginTop: 20 }}>
          Client portal invites arrive by link -- there's no separate client sign-up here.
        </p>
      </div>
    </div>
  );
}
