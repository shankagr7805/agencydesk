import { useEffect, useState } from "react";
import { api } from "../lib/api";
import ProjectBoard from "../components/ProjectBoard";
import ClientsPage from "./ClientsPage";
import TeamPage from "./TeamPage";

export default function StaffShell({ context, onLogout }) {
  const [view, setView] = useState({ type: "projects" });
  const [projects, setProjects] = useState([]);
  const [team, setTeam] = useState([]);
  const isAdmin = context.role === "agency_admin";

  async function refreshProjects() {
    setProjects(await api.get("/projects"));
  }
  async function refreshTeam() {
    setTeam(await api.get("/team"));
  }

  useEffect(() => {
    refreshProjects();
    refreshTeam();
  }, []);

  const selectedProject = view.type === "project" ? projects.find((p) => p.id === view.id) : null;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <h1 className="wordmark">AgencyDesk</h1>
        <p className="context-pill">{context.agency_name}</p>

        <button className={`nav-link ${view.type === "projects" ? "active" : ""}`} onClick={() => setView({ type: "projects" })}>
          Projects
        </button>

        {projects.length > 0 && (
          <div style={{ marginLeft: 6 }}>
            {projects.map((p) => (
              <button key={p.id} className={`nav-link ${view.type === "project" && view.id === p.id ? "active" : ""}`}
                      style={{ fontSize: 13 }} onClick={() => setView({ type: "project", id: p.id })}>
                {p.name}
              </button>
            ))}
          </div>
        )}

        <p className="nav-section-label">Manage</p>
        <button className={`nav-link ${view.type === "clients" ? "active" : ""}`} onClick={() => setView({ type: "clients" })}>
          Clients
        </button>
        <button className={`nav-link ${view.type === "team" ? "active" : ""}`} onClick={() => setView({ type: "team" })}>
          Team &amp; invites
        </button>

        <div className="sidebar-footer">
          <div className="user-chip">
            {context.agency_name}
            <span className="role">{context.role.replace("_", " ")}</span>
          </div>
          <button className="nav-link" onClick={onLogout}>Sign out</button>
        </div>
      </aside>

      <main className="main">
        {view.type === "projects" && (
          <ProjectsOverview projects={projects} onOpen={(id) => setView({ type: "project", id })} />
        )}
        {view.type === "project" && selectedProject && (
          <ProjectBoard project={selectedProject} viewerType="staff" team={team} />
        )}
        {view.type === "clients" && (
          <ClientsPage isAdmin={isAdmin} onProjectCreated={refreshProjects} />
        )}
        {view.type === "team" && (
          <TeamPage isAdmin={isAdmin} team={team} onTeamChanged={refreshTeam} />
        )}
      </main>
    </div>
  );
}

function ProjectsOverview({ projects, onOpen }) {
  return (
    <div>
      <h1 className="page-title">Projects</h1>
      <p className="page-subtitle">Everything you have access to, across all clients.</p>
      {projects.length === 0 && (
        <div className="empty-state card">No projects yet -- create a client first, then a project for them.</div>
      )}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 14 }}>
        {projects.map((p) => (
          <button key={p.id} className="card" style={{ textAlign: "left", padding: 18 }} onClick={() => onOpen(p.id)}>
            <div style={{ fontWeight: 600, marginBottom: 4 }}>{p.name}</div>
            <div className="muted" style={{ fontSize: 13 }}>{p.description}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
