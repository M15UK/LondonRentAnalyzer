// Small helper shared by every page: keeps the login token and calls the API.
const TOKEN_KEY = "rentAnalyzerToken";
const USER_KEY = "rentAnalyzerUser";

function saveLogin(token, username) {
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(USER_KEY, username);
}

function logout() {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(USER_KEY);
  window.location.href = "/login";
}

function requireLogin() {
  if (!sessionStorage.getItem(TOKEN_KEY)) {
    window.location.href = "/login";
    return null;
  }
  return sessionStorage.getItem(USER_KEY);
}

function errorText(body, fallback) {
  if (!body || !body.detail) return fallback;
  if (typeof body.detail === "string") return body.detail;
  // FastAPI validation errors arrive as a list
  return body.detail
    .map((d) => `${d.loc ? d.loc[d.loc.length - 1] : ""}: ${d.msg.replace("Value error, ", "")}`)
    .join(". ");
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch {
    throw new Error("Cannot reach the server. Is it running?");
  }
  const body = await response.json().catch(() => null);
  if (response.status === 401 && path !== "/api/auth/login") {
    logout();
    throw new Error("Your session has ended. Please log in again.");
  }
  if (!response.ok) throw new Error(errorText(body, `Request failed (${response.status})`));
  return body;
}

function pounds(value) {
  return `£${Number(value).toFixed(0)}`;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text);
  return div.innerHTML;
}

// Verdict to colour class, used by the results page and the history table
const VERDICT_CLASS = { "Under priced": "under", "Fairly priced": "fair", "Over priced": "over" };
