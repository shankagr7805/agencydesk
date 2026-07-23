const BASE = "/api";

function getToken() {
  return localStorage.getItem("agencydesk_token");
}

export function setSession(token, context) {
  localStorage.setItem("agencydesk_token", token);
  localStorage.setItem("agencydesk_context", JSON.stringify(context));
}

export function getContext() {
  const raw = localStorage.getItem("agencydesk_context");
  return raw ? JSON.parse(raw) : null;
}

export function clearSession() {
  localStorage.removeItem("agencydesk_token");
  localStorage.removeItem("agencydesk_context");
}

class ApiError extends Error {
  constructor(status, detail) {
    super(detail || `Request failed (${status})`);
    this.status = status;
  }
}

async function request(path, { method = "GET", body, isForm = false } = {}) {
  const token = getToken();
  const headers = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  let payload = body;
  if (body && !isForm) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const resp = await fetch(`${BASE}${path}`, { method, headers, body: payload });
  if (resp.status === 204) return null;
  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;
  if (!resp.ok) {
    if (resp.status === 401) {
      clearSession();
      window.location.reload();
    }
    throw new ApiError(resp.status, data?.detail);
  }
  return data;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: "POST", body }),
  patch: (path, body) => request(path, { method: "PATCH", body }),
  del: (path) => request(path, { method: "DELETE" }),
  upload: (path, formData) => request(path, { method: "POST", body: formData, isForm: true }),
  download: async (path, filename) => {
    const token = getToken();
    const resp = await fetch(`${BASE}${path}`, { headers: { Authorization: `Bearer ${token}` } });
    if (!resp.ok) throw new ApiError(resp.status, "Download failed");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "download";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

export { ApiError };
