import axios from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("signalscope_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem("signalscope_token");
      localStorage.removeItem("signalscope_user");
      if (window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  },
);

export function getStoredUser() {
  try {
    const raw = localStorage.getItem("signalscope_user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function loginUser(username, password) {
  const form = new URLSearchParams();
  form.append("username", username);
  form.append("password", password);
  const { data } = await api.post("/auth/login", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  localStorage.setItem("signalscope_token", data.access_token);
  localStorage.setItem(
    "signalscope_user",
    JSON.stringify({
      username: data.username,
      full_name: data.full_name,
      role: data.role,
    }),
  );
  return data;
}

export function logoutUser() {
  localStorage.removeItem("signalscope_token");
  localStorage.removeItem("signalscope_user");
}

export async function fetchSignals(params) {
  const cleanParams = Object.fromEntries(
    Object.entries(params || {}).filter(
      ([, v]) => v !== "" && v !== null && v !== undefined,
    ),
  );
  const { data } = await api.get("/signals", { params: cleanParams });
  return data;
}

export async function fetchSignalById(signalId) {
  const { data } = await api.get(`/signals/${signalId}`);
  return data;
}

export async function fetchDrugEventStats(drug, event) {
  const { data } = await api.get(
    `/stats/${encodeURIComponent(drug)}/${encodeURIComponent(event)}`,
  );
  return data;
}

export async function fetchSignalComments(signalId) {
  const { data } = await api.get(`/signals/${signalId}/comments`);
  return data;
}

export async function postSignalComment(signalId, body) {
  const { data } = await api.post(`/signals/${signalId}/comments`, { body });
  return data;
}

export async function askLabelChat(question, drugName = null, topK = 4) {
  const { data } = await api.post("/chat", {
    question,
    drug_name: drugName || null,
    top_k: topK,
  });
  return data;
}

export async function triggerAgentDraft(signalId) {
  const { data } = await api.post(`/assessments/${signalId}/draft`);
  return data;
}

export async function fetchAssessments(params = {}) {
  const { data } = await api.get("/assessments", { params });
  return data;
}

export async function submitPhysicianDecision(assessmentId, payload) {
  const { data } = await api.post(
    `/assessments/${assessmentId}/decision`,
    payload,
  );
  return data;
}

export async function fetchDqResults() {
  const { data } = await api.get("/dq-results");
  return data;
}

export async function fetchAuditLog(limit = 30) {
  const { data } = await api.get("/audit-log", { params: { limit } });
  return data;
}

export default api;
