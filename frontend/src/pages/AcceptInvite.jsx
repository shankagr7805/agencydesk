import { useEffect, useState } from "react";
import { api, setSession } from "../lib/api";

export default function AcceptInvite({ token, onAccepted, onCancel }) {
  const [needsAccount, setNeedsAccount] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e?.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = { token };
      if (needsAccount) {
        body.name = name;
        body.password = password;
      }
      const resp = await api.post("/auth/accept-invite", body);
      setSession(resp.access_token, resp.context);
      onAccepted(resp.context);
    } catch (err) {
      if (err.message?.toLowerCase().includes("required")) {
        setNeedsAccount(true);
      } else {
        setError(err.message);
      }
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    // First attempt with no name/password -- if the account already exists
    // (e.g. this person already has a login elsewhere), this alone
    // completes the accept. If it's a brand-new email, the API tells us
    // name+password are required and we show that form instead.
    submit();
  }, []);

  return (
    <div className="login-wrap">
      <div className="login-card">
        <h1 className="login-wordmark">AgencyDesk</h1>
        <p className="login-sub">Accepting your invite...</p>
        {error && <div className="error-banner">{error}</div>}

        {needsAccount && (
          <form onSubmit={submit}>
            <p className="muted" style={{ fontSize: 13, marginBottom: 16 }}>
              This is a new account -- set a name and password to finish joining.
            </p>
            <div className="field">
              <label>Your name</label>
              <input type="text" value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
            </div>
            <div className="field">
              <label>Password</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required />
            </div>
            <button className="btn btn-primary" style={{ width: "100%", justifyContent: "center" }} disabled={busy}>
              {busy ? "Joining..." : "Accept invite"}
            </button>
          </form>
        )}

        <button className="btn" style={{ marginTop: 16 }} onClick={onCancel}>&larr; Back to sign in</button>
      </div>
    </div>
  );
}
