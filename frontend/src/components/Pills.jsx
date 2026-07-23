export function StatusPill({ status }) {
  return <span className={`pill pill-status-${status}`}>{status.replace("_", " ")}</span>;
}

export function PriorityPill({ priority }) {
  return <span className={`pill pill-priority-${priority}`}>{priority}</span>;
}

export function VisibilityPill({ visibility }) {
  return visibility === "internal"
    ? <span className="pill pill-internal">Internal</span>
    : <span className="pill pill-client">Client-visible</span>;
}

export function RolePill({ role }) {
  const label = role === "agency_admin" ? "Admin" : role === "agency_member" ? "Member" : "Client";
  return <span className={`pill ${role === "agency_admin" ? "pill-admin" : "pill-member"}`}>{label}</span>;
}
