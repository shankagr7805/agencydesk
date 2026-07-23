import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { StatusPill, PriorityPill, VisibilityPill } from "./Pills";

const STATUSES = ["todo", "in_progress", "in_review", "done"];

export default function TaskDrawer({ taskId, viewerType, team, onClose, onChanged }) {
  const [task, setTask] = useState(null);
  const [comments, setComments] = useState([]);
  const [timeEntries, setTimeEntries] = useState([]);
  const [files, setFiles] = useState([]);
  const [newComment, setNewComment] = useState("");
  const [commentVisibility, setCommentVisibility] = useState("client_visible");
  const [timeForm, setTimeForm] = useState({ duration_minutes: "", note: "", entry_date: today() });
  const [error, setError] = useState("");
  const isStaff = viewerType === "staff";

  function today() { return new Date().toISOString().slice(0, 10); }

  async function loadAll() {
    const [t, c, f] = await Promise.all([
      api.get(`/tasks/${taskId}`),
      api.get(`/tasks/${taskId}/comments`),
      api.get(`/tasks/${taskId}/files`),
    ]);
    setTask(t);
    setComments(c);
    setFiles(f);
    if (isStaff) {
      setTimeEntries(await api.get(`/tasks/${taskId}/time-entries`));
    }
  }

  useEffect(() => { loadAll().catch((e) => setError(e.message)); }, [taskId]);

  async function updateTask(patch) {
    setError("");
    try {
      const updated = await api.patch(`/tasks/${taskId}`, patch);
      setTask(updated);
      onChanged?.();
    } catch (e) { setError(e.message); }
  }

  async function submitComment(e) {
    e.preventDefault();
    if (!newComment.trim()) return;
    try {
      const c = await api.post(`/tasks/${taskId}/comments`, {
        body: newComment, visibility: isStaff ? commentVisibility : "client_visible",
      });
      setComments([...comments, c]);
      setNewComment("");
    } catch (e) { setError(e.message); }
  }

  async function submitTime(e) {
    e.preventDefault();
    try {
      const entry = await api.post(`/tasks/${taskId}/time-entries`, {
        duration_minutes: Number(timeForm.duration_minutes), note: timeForm.note, entry_date: timeForm.entry_date,
      });
      setTimeEntries([entry, ...timeEntries]);
      setTimeForm({ duration_minutes: "", note: "", entry_date: today() });
      onChanged?.();
    } catch (e) { setError(e.message); }
  }

  async function uploadFile(e) {
    const file = e.target.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("upload", file);
    form.append("visibility", "internal");
    try {
      const rec = await api.upload(`/tasks/${taskId}/files`, form);
      setFiles([rec, ...files]);
    } catch (e) { setError(e.message); }
    e.target.value = "";
  }

  async function reviewFile(fileId, status) {
    try {
      const updated = await api.post(`/tasks/${taskId}/files/${fileId}/review`, { status });
      setFiles(files.map((f) => (f.id === fileId ? updated : f)));
    } catch (e) { setError(e.message); }
  }

  async function downloadFile(f) {
    try {
      await api.download(`/tasks/${taskId}/files/${f.id}/download`, f.filename);
    } catch (e) { setError(e.message); }
  }

  if (!task) return null;

  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} />
      <div className="drawer">
        <div className="flex-between" style={{ marginBottom: 6 }}>
          <button className="btn btn-sm" onClick={onClose}>&larr; Close</button>
        </div>
        {error && <div className="error-banner">{error}</div>}

        {isStaff ? (
          <input
            className="task-title-input"
            style={{ fontFamily: "var(--font-display)", fontSize: 20, fontWeight: 600, border: "none", padding: "8px 0", width: "100%" }}
            value={task.title}
            onChange={(e) => setTask({ ...task, title: e.target.value })}
            onBlur={(e) => updateTask({ title: e.target.value })}
          />
        ) : (
          <h2 style={{ fontFamily: "var(--font-display)", fontSize: 20, margin: "8px 0" }}>{task.title}</h2>
        )}

        <div className="task-meta" style={{ marginBottom: 16 }}>
          <StatusPill status={task.status} />
          <PriorityPill priority={task.priority} />
          <VisibilityPill visibility={task.visibility} />
          {task.needs_reassignment && <span className="pill pill-warn">Needs reassignment</span>}
        </div>

        {isStaff && (
          <div className="card" style={{ padding: 14, marginBottom: 18 }}>
            <div className="field">
              <label>Status</label>
              <select value={task.status} onChange={(e) => updateTask({ status: e.target.value })}>
                {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Priority</label>
              <select value={task.priority} onChange={(e) => updateTask({ priority: e.target.value })}>
                {["low", "medium", "high", "urgent"].map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Visibility</label>
              <select value={task.visibility} onChange={(e) => updateTask({ visibility: e.target.value })}>
                <option value="internal">Internal (agency-only)</option>
                <option value="client_visible">Client-visible</option>
              </select>
            </div>
            <div className="field">
              <label>Assignee</label>
              <select
                value={task.assignee_membership_id || ""}
                onChange={(e) => updateTask({ assignee_membership_id: e.target.value || null })}
              >
                <option value="">Unassigned</option>
                {team?.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Due date</label>
              <input type="date" value={task.due_date || ""} onChange={(e) => updateTask({ due_date: e.target.value || null })} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label>Description</label>
              <textarea rows={3} value={task.description || ""}
                        onChange={(e) => setTask({ ...task, description: e.target.value })}
                        onBlur={(e) => updateTask({ description: e.target.value })} />
            </div>
          </div>
        )}

        {!isStaff && task.description && (
          <p className="muted" style={{ marginBottom: 18 }}>{task.description}</p>
        )}

        {/* Files */}
        <h3 style={{ fontSize: 13, textTransform: "uppercase", letterSpacing: "0.04em", color: "var(--text-muted)" }}>Files</h3>
        {files.length === 0 && <p className="muted" style={{ fontSize: 13 }}>No files yet.</p>}
        {files.map((f) => (
          <div key={f.id} className="flex-between" style={{ padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
            <div>
              <button className="btn btn-sm" onClick={() => downloadFile(f)}>{f.filename}</button>{" "}
              <VisibilityPill visibility={f.visibility} />{" "}
              <span className={`pill ${f.status === "approved" ? "pill-status-done" : f.status === "needs_changes" ? "pill-warn" : "pill-status-todo"}`}>
                {f.status.replace("_", " ")}
              </span>
            </div>
            {!isStaff && f.status === "pending" && (
              <div className="flex-row">
                <button className="btn btn-sm" onClick={() => reviewFile(f.id, "approved")}>Approve</button>
                <button className="btn btn-sm btn-danger" onClick={() => reviewFile(f.id, "needs_changes")}>Needs changes</button>
              </div>
            )}
          </div>
        ))}
        {isStaff && (
          <div style={{ marginTop: 10 }}>
            <label className="btn btn-sm">
              Upload file
              <input type="file" style={{ display: "none" }} onChange={uploadFile} />
            </label>
          </div>
        )}

        <hr className="divider" />

        {/* Time entries (staff only) */}
        {isStaff && (
          <>
            <h3 style={{ fontSize: 13, textTransform: "uppercase", letterSpacing: "0.04em", color: "var(--text-muted)" }}>Time logged</h3>
            {timeEntries.length === 0 && <p className="muted" style={{ fontSize: 13 }}>No time logged yet.</p>}
            {timeEntries.map((t) => (
              <div key={t.id} className="flex-between" style={{ padding: "6px 0", fontSize: 13 }}>
                <span>{t.note || <span className="muted">(no note)</span>}</span>
                <span className="mono">{(t.duration_minutes / 60).toFixed(1)}h &middot; {t.entry_date}</span>
              </div>
            ))}
            <form onSubmit={submitTime} className="flex-row" style={{ marginTop: 10, alignItems: "flex-end" }}>
              <div className="field" style={{ marginBottom: 0, width: 90 }}>
                <label>Minutes</label>
                <input type="number" min={1} required value={timeForm.duration_minutes}
                       onChange={(e) => setTimeForm({ ...timeForm, duration_minutes: e.target.value })} />
              </div>
              <div className="field" style={{ marginBottom: 0, flex: 1 }}>
                <label>Note</label>
                <input type="text" value={timeForm.note} onChange={(e) => setTimeForm({ ...timeForm, note: e.target.value })} />
              </div>
              <div className="field" style={{ marginBottom: 0, width: 140 }}>
                <label>Date</label>
                <input type="date" value={timeForm.entry_date} onChange={(e) => setTimeForm({ ...timeForm, entry_date: e.target.value })} />
              </div>
              <button className="btn btn-sm btn-primary">Log</button>
            </form>
            <hr className="divider" />
          </>
        )}

        {/* Comments */}
        <h3 style={{ fontSize: 13, textTransform: "uppercase", letterSpacing: "0.04em", color: "var(--text-muted)" }}>Comments</h3>
        {comments.length === 0 && <p className="muted" style={{ fontSize: 13 }}>No comments yet.</p>}
        {comments.map((c) => (
          <div key={c.id} className="comment">
            <div className="comment-meta">
              <strong>{c.author_name || (c.author_type === "client" ? "Client" : "Staff")}</strong>
              <VisibilityPill visibility={c.visibility} />
              <span>{new Date(c.created_at).toLocaleString()}</span>
            </div>
            <div className="comment-body">{c.body}</div>
          </div>
        ))}
        <form onSubmit={submitComment} style={{ marginTop: 12 }}>
          <textarea rows={2} placeholder="Write a comment..." value={newComment}
                    onChange={(e) => setNewComment(e.target.value)} />
          <div className="flex-between" style={{ marginTop: 8 }}>
            {isStaff ? (
              <select value={commentVisibility} onChange={(e) => setCommentVisibility(e.target.value)}
                      style={{ width: 180 }}>
                <option value="client_visible">Visible to client</option>
                <option value="internal">Internal only</option>
              </select>
            ) : <span />}
            <button className="btn btn-sm btn-primary">Post comment</button>
          </div>
        </form>
      </div>
    </>
  );
}
