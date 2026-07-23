import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { PriorityPill, VisibilityPill } from "./Pills";
import TaskDrawer from "./TaskDrawer";
import ProjectDashboard from "./ProjectDashboard";

const COLUMNS = [
  { key: "todo", label: "To do" },
  { key: "in_progress", label: "In progress" },
  { key: "in_review", label: "In review" },
  { key: "done", label: "Done" },
];

export default function ProjectBoard({ project, viewerType, team }) {
  const [tasks, setTasks] = useState([]);
  const [search, setSearch] = useState("");
  const [openTaskId, setOpenTaskId] = useState(null);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");
  const isStaff = viewerType === "staff";

  async function loadTasks(q = "") {
    const qs = q ? `&q=${encodeURIComponent(q)}` : "";
    const data = await api.get(`/tasks?project_id=${project.id}${qs}`);
    setTasks(data);
  }

  useEffect(() => { loadTasks(); }, [project.id]);

  function handleSearch(e) {
    e.preventDefault();
    loadTasks(search);
  }

  return (
    <div>
      <div className="section-head">
        <div>
          <h1 className="page-title">{project.name}</h1>
          {project.description && <p className="page-subtitle">{project.description}</p>}
        </div>
        {isStaff && <button className="btn btn-primary" onClick={() => setShowCreate(true)}>+ New task</button>}
      </div>

      <ProjectDashboard projectId={project.id} />

      <form onSubmit={handleSearch} className="flex-row" style={{ marginBottom: 4, maxWidth: 320 }}>
        <input type="text" placeholder="Search tasks..." value={search} onChange={(e) => setSearch(e.target.value)} />
        <button className="btn btn-sm">Search</button>
        {search && <button type="button" className="btn btn-sm" onClick={() => { setSearch(""); loadTasks(""); }}>Clear</button>}
      </form>

      {error && <div className="error-banner">{error}</div>}

      <div className="board">
        {COLUMNS.map((col) => {
          const colTasks = tasks.filter((t) => t.status === col.key);
          return (
            <div key={col.key}>
              <div className="board-col-head">
                <span>{col.label}</span>
                <span>{colTasks.length}</span>
              </div>
              {colTasks.map((t) => (
                <div
                  key={t.id}
                  className={`task-card ${t.visibility} ${t.needs_reassignment ? "needs-reassignment" : ""}`}
                  onClick={() => setOpenTaskId(t.id)}
                >
                  <div className="task-title">{t.title}</div>
                  <div className="task-meta">
                    <PriorityPill priority={t.priority} />
                    <VisibilityPill visibility={t.visibility} />
                  </div>
                  {t.due_date && <div className="task-due" style={{ marginTop: 6 }}>due {t.due_date}</div>}
                  {t.needs_reassignment && <div className="pill pill-warn" style={{ marginTop: 6 }}>Needs reassignment</div>}
                </div>
              ))}
              {colTasks.length === 0 && <p className="muted" style={{ fontSize: 12 }}>Nothing here.</p>}
            </div>
          );
        })}
      </div>

      {openTaskId && (
        <TaskDrawer
          taskId={openTaskId}
          viewerType={viewerType}
          team={team}
          onClose={() => setOpenTaskId(null)}
          onChanged={() => loadTasks(search)}
        />
      )}

      {showCreate && (
        <CreateTaskModal
          projectId={project.id}
          team={team}
          onClose={() => setShowCreate(false)}
          onCreated={() => { setShowCreate(false); loadTasks(search); }}
        />
      )}
    </div>
  );
}

function CreateTaskModal({ projectId, team, onClose, onCreated }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [visibility, setVisibility] = useState("internal");
  const [assignee, setAssignee] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    try {
      await api.post("/tasks", {
        project_id: projectId, title, description: description || null, priority, visibility,
        assignee_membership_id: assignee || null, due_date: dueDate || null,
      });
      onCreated();
    } catch (e) { setError(e.message); }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>New task</h2>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={submit}>
          <div className="field">
            <label>Title</label>
            <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} required autoFocus />
          </div>
          <div className="field">
            <label>Description</label>
            <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="field">
            <label>Priority</label>
            <select value={priority} onChange={(e) => setPriority(e.target.value)}>
              {["low", "medium", "high", "urgent"].map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </div>
          <div className="field">
            <label>Visibility</label>
            <select value={visibility} onChange={(e) => setVisibility(e.target.value)}>
              <option value="internal">Internal (agency-only)</option>
              <option value="client_visible">Client-visible</option>
            </select>
          </div>
          <div className="field">
            <label>Assignee</label>
            <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
              <option value="">Unassigned</option>
              {team?.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label>Due date</label>
            <input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
          </div>
          <div className="flex-row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary">Create task</button>
          </div>
        </form>
      </div>
    </div>
  );
}
