const TOKEN_KEY = "ams_access_token";
const USER_KEY = "ams_user";

let resolvedApiBase = null;

export async function getApiBase() {
  if (resolvedApiBase) return resolvedApiBase;
  const configuredBase = window.HABITORIA_API_BASE_URL?.trim();
  if (configuredBase) {
    resolvedApiBase = configuredBase.replace(/\/+$/, "");
    return resolvedApiBase;
  }
  try {
    const res = await fetch("/api/health", { method: "GET" });
    if (res.ok) {
      resolvedApiBase = "/api";
      return resolvedApiBase;
    }
  } catch (_err) {
    // Fallback below for local static server without Nginx proxy
  }
  const host = window.location.hostname || "127.0.0.1";
  const proto = window.location.protocol === "https:" ? "https:" : "http:";
  resolvedApiBase = `${proto}//${host}:8000/api`;
  return resolvedApiBase;
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getStoredUser() {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(message, status = 500, details = null) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

export async function apiRequest(path, options = {}) {
  const base = await getApiBase();
  const token = getToken();
  const headers = { ...(options.headers || {}) };

  const isFormData = options.body instanceof FormData;
  if (!isFormData && options.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${base}${path}`, {
    ...options,
    headers,
    body: !isFormData && options.body && typeof options.body !== "string"
      ? JSON.stringify(options.body)
      : options.body,
  });

  if (res.status === 204) return null;

  const contentType = res.headers.get("content-type") || "";
  let data = null;
  if (contentType.includes("application/json")) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth/login") && !path.startsWith("/auth/signup")) {
      clearSession();
      window.dispatchEvent(new CustomEvent("ams:unauthorized"));
    }
    const details = data?.error?.details || null;
    const detailMsg = Array.isArray(details) && details.length > 0
      ? details.map((d) => String(d?.msg || "").replace(/^Value error,\s*/i, "")).filter(Boolean).join(" ")
      : null;
    const msg = detailMsg || data?.error?.message || data?.detail || `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, details);
  }

  return data;
}

export async function apiDownloadBlob(path) {
  const base = await getApiBase();
  const token = getToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(`${base}${path}`, { headers });
  if (!res.ok) {
    throw new ApiError(`Download failed (${res.status})`, res.status);
  }
  return res.blob();
}
