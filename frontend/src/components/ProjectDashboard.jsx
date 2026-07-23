import { useEffect, useState } from "react";
import { api } from "../lib/api";

const LABELS = { todo: "To do", in_progress: "In progress", in_review: "In review", done: "Done" };

export default function ProjectDashboard({ projectId }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api.get(`/projects/${projectId}/dashboard`).then((d) => { if (!cancelled) setData(d); });
    return () => { cancelled = true; };
  }, [projectId]);

  if (!data) return null;

  const cards = Object.entries(LABELS).map(([key, label]) => (
    <div className="card stat-card" key={key}>
      <div className="stat-num">{data.task_counts_by_status[key] ?? 0}</div>
      <div className="stat-label">{label}</div>
    </div>
  ));

  if (data.total_hours !== null && data.total_hours !== undefined) {
    cards.push(
      <div className="card stat-card" key="hours">
        <div className="stat-num">{data.total_hours}</div>
        <div className="stat-label">Hours logged</div>
      </div>
    );
  }

  return <div className="stat-grid">{cards}</div>;
}
