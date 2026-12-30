const API_BASE =
  window.location.port === "5500" ? "http://127.0.0.1:8000" : "";
  
function getToken() {
  return localStorage.getItem("sb_token");
}

function getStoredUser() {
  try {
    const raw = localStorage.getItem("sb_user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveSession(tokenResponse) {
  localStorage.setItem("sb_token", tokenResponse.access_token);
  localStorage.setItem("sb_user", JSON.stringify(tokenResponse.usuario));
}

function clearSession() {
  localStorage.removeItem("sb_token");
  localStorage.removeItem("sb_user");
}

async function apiRequest(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const isJson = (resp.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await resp.json() : null;

  if (!resp.ok) {
    let msg = "Ocurrió un error al comunicarse con el servidor.";
    if (data && data.detail) {
      if (typeof data.detail === "string") {
        msg = data.detail;
      } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
        msg = data.detail[0].msg;
      }
    }
    const err = new Error(msg);
    err.status = resp.status;
    throw err;
  }
  return data;
}

async function apiFetchBlob(path) {
  const headers = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (!resp.ok) {
    throw new Error("No se pudo cargar la imagen del comprobante.");
  }
  return resp.blob();
}

function formatCOP(value) {
  const num = Number(value || 0);
  return new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "COP",
    maximumFractionDigits: 0,
  }).format(num);
}

function formatDateTime(iso) {
  const d = new Date(iso);
  return d.toLocaleString("es-CO", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
    timeZone: "America/Bogota",
  });
}

function todayLocalISO() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().split("T")[0];
}

function badgeClass(estado) {
  if (estado === "COMPLETADA") return "badge-completada";
  if (estado === "CANCELADA") return "badge-cancelada";
  return "badge-confirmada";
}

function showAlert(el, message, type = "error") {
  el.textContent = message;
  el.className = `alert alert-${type}`;
  el.classList.remove("hidden");
}

function hideAlert(el) {
  el.classList.add("hidden");
  el.textContent = "";
}
