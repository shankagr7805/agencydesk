import { useEffect, useState } from "react";
import { api } from "../lib/api";
import ProjectBoard from "../components/ProjectBoard";

export default function ClientShell({ context, onLogout }) {
  const [projects, setProjects] = useState([]);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    api.get("/projects").then((p) => {
      setProjects(p);
      if (p.length && !selectedId) setSelectedId(p[0].id);
    });
  }, []);

  const selected = projects.find((p) => p.id === selectedId);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <h1 className="wordmark">AgencyDesk</h1>
        <p className="context-pill">{context.agency_name} &middot; {context.client_name}</p>

        <p className="nav-section-label">Your projects</p>
        {projects.map((p) => (
          <button key={p.id} className={`nav-link ${selectedId === p.id ? "active" : ""}`} onClick={() => setSelectedId(p.id)}>
            {p.name}
          </button>
        ))}
        {projects.length === 0 && <p className="muted" style={{ fontSize: 13, padding: "0 12px" }}>No projects yet.</p>}

        <div className="sidebar-footer">
          <div className="user-chip">
            {context.client_name}
            <span className="role">Client portal</span>
          </div>
          <button className="nav-link" onClick={onLogout}>Sign out</button>
        </div>
      </aside>

      <main className="main">
        {selected ? (
          <ProjectBoard project={selected} viewerType="client" team={null} />
        ) : (
          <div className="empty-state card">Nothing to show yet -- your agency will add projects here.</div>
        )}
      </main>
    </div>
  );
}
