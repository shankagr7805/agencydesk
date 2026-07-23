import { useEffect, useState } from "react";
import { api } from "../lib/api";

export default function ClientsPage({ isAdmin, onProjectCreated }) {
  const [clients, setClients] = useState([]);
  const [newClientName, setNewClientName] = useState("");
  const [projectForms, setProjectForms] = useState({}); // clientId -> {name, description, open}
  const [error, setError] = useState("");

  async function load() {
    setClients(await api.get("/clients"));
  }
  useEffect(() => { load(); }, []);

  async function createClient(e) {
    e.preventDefault();
    setError("");
    try {
      await api.post("/clients", { name: newClientName });
      setNewClientName("");
      load();
    } catch (e) { setError(e.message); }
  }

  async function createProject(clientId) {
    const form = projectForms[clientId] || {};
    if (!form.name) return;
    try {
      await api.post("/projects", { client_id: clientId, name: form.name, description: form.description || null });
      setProjectForms({ ...projectForms, [clientId]: { name: "", description: "", open: false } });
      onProjectCreated?.();
    } catch (e) { setError(e.message); }
  }

  return (
    <div>
      <h1 className="page-title">Clients</h1>
      <p className="page-subtitle">Each client belongs to your agency and gets a portal into their own projects only.</p>
      {error && <div className="error-banner">{error}</div>}

      {isAdmin && (
        <form onSubmit={createClient} className="flex-row" style={{ marginBottom: 24, maxWidth: 420 }}>
          <input type="text" placeholder="New client name" value={newClientName}
                 onChange={(e) => setNewClientName(e.target.value)} required />
          <button className="btn btn-primary">Add client</button>
        </form>
      )}

      {clients.map((c) => {
        const form = projectForms[c.id] || { name: "", description: "", open: false };
        return (
          <div key={c.id} className="card" style={{ padding: 16, marginBottom: 12 }}>
            <div className="flex-between">
              <div style={{ fontWeight: 600 }}>{c.name}</div>
              {isAdmin && (
                <button className="btn btn-sm" onClick={() => setProjectForms({ ...projectForms, [c.id]: { ...form, open: !form.open } })}>
                  + New project
                </button>
              )}
            </div>
            {form.open && (
              <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
                <div className="field">
                  <label>Project name</label>
                  <input type="text" value={form.name}
                         onChange={(e) => setProjectForms({ ...projectForms, [c.id]: { ...form, name: e.target.value } })} />
                </div>
                <div className="field">
                  <label>Description</label>
                  <textarea rows={2} value={form.description}
                            onChange={(e) => setProjectForms({ ...projectForms, [c.id]: { ...form, description: e.target.value } })} />
                </div>
                <button className="btn btn-primary btn-sm" onClick={() => createProject(c.id)}>Create project</button>
              </div>
            )}
          </div>
        );
      })}
      {clients.length === 0 && <div className="empty-state card">No clients yet.</div>}
    </div>
  );
}
