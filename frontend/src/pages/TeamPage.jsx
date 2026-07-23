import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { RolePill } from "../components/Pills";

export default function TeamPage({ isAdmin, team, onTeamChanged }) {
  const [invites, setInvites] = useState([]);
  const [clients, setClients] = useState([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("agency_member");
  const [inviteClientId, setInviteClientId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function loadInvites() {
    if (isAdmin) setInvites(await api.get("/invites"));
  }
  useEffect(() => {
    loadInvites();
    api.get("/clients").then(setClients);
  }, []);

  async function sendInvite(e) {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      const body = { email: inviteEmail, role: inviteRole };
      if (inviteRole === "client_user") body.client_id = inviteClientId;
      const invite = await api.post("/invites", body);
      setNotice(`Invite link: ${window.location.origin}/accept-invite?token=${invite.token}`);
      setInviteEmail("");
      loadInvites();
    } catch (e) { setError(e.message); }
  }

  async function resendInvite(invite) {
    setError(""); setNotice("");
    try {
      const body = { email: invite.email, role: invite.role };
      if (invite.client_id) body.client_id = invite.client_id;
      const refreshed = await api.post("/invites", body);
      setNotice(`Invite link: ${window.location.origin}/accept-invite?token=${refreshed.token}`);
      loadInvites();
    } catch (e) { setError(e.message); }
  }

  async function revoke(id) {
    await api.post(`/invites/${id}/revoke`, {});
    loadInvites();
  }

  async function removeMember(membershipId, name) {
    if (!confirm(`Remove ${name} from the team? Their assigned tasks will be unassigned and flagged for reassignment.`)) return;
    setError("");
    try {
      const result = await api.post(`/team/${membershipId}/remove`, {});
      setNotice(`${name} removed. ${result.tasks_flagged_for_reassignment} task(s) flagged for reassignment.`);
      onTeamChanged();
    } catch (e) { setError(e.message); }
  }

  return (
    <div>
      <h1 className="page-title">Team &amp; invites</h1>
      <p className="page-subtitle">Manage agency staff and client portal access.</p>
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="card" style={{ padding: 12, marginBottom: 16, fontSize: 13, wordBreak: "break-all" }}>{notice}</div>}

      <table className="table" style={{ marginBottom: 28 }}>
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th>{isAdmin && <th></th>}</tr></thead>
        <tbody>
          {team.map((m) => (
            <tr key={m.id}>
              <td>{m.name}</td>
              <td className="mono">{m.email}</td>
              <td><RolePill role={m.role} /></td>
              <td>{m.status === "removed" ? <span className="pill pill-warn">Removed</span> : <span className="pill pill-status-done">Active</span>}</td>
              {isAdmin && (
                <td>
                  {m.status === "active" && (
                    <button className="btn btn-sm btn-danger" onClick={() => removeMember(m.id, m.name)}>Remove</button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>

      {isAdmin && (
        <>
          <h2 style={{ fontFamily: "var(--font-display)", fontSize: 18 }}>Invite someone</h2>
          <form onSubmit={sendInvite} className="card" style={{ padding: 16, maxWidth: 440, marginBottom: 28 }}>
            <div className="field">
              <label>Email</label>
              <input type="email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} required />
            </div>
            <div className="field">
              <label>Role</label>
              <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
                <option value="agency_member">Agency member</option>
                <option value="agency_admin">Agency admin</option>
                <option value="client_user">Client contact</option>
              </select>
            </div>
            {inviteRole === "client_user" && (
              <div className="field">
                <label>Client</label>
                <select value={inviteClientId} onChange={(e) => setInviteClientId(e.target.value)} required>
                  <option value="">Select a client...</option>
                  {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
            )}
            <button className="btn btn-primary">Send invite</button>
          </form>

          <h2 style={{ fontFamily: "var(--font-display)", fontSize: 18 }}>Invites</h2>
          <table className="table">
            <thead><tr><th>Email</th><th>Role</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {invites.map((i) => (
                <tr key={i.id}>
                  <td className="mono">{i.email}</td>
                  <td>{i.role.replace("_", " ")}</td>
                  <td>{i.status}</td>
                  <td>
                    {i.status === "pending" && (
                      <div className="flex-row">
                        <button className="btn btn-sm" onClick={() => resendInvite(i)}>Resend</button>
                        <button className="btn btn-sm btn-danger" onClick={() => revoke(i.id)}>Revoke</button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
              {invites.length === 0 && <tr><td colSpan={4} className="muted">No invites yet.</td></tr>}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
