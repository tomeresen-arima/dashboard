// Auth uses an httpOnly cookie set by the backend, so we never store the token
// in JS. We just send same-origin credentials with every request.
// CSRF: read the csrf_token cookie (not httpOnly) and send it as a header on
// state-changing requests so the backend can verify double-submit.
export function getCsrfToken() {
  const match = document.cookie.match(
    /(?:^|; )\s*csrf_token=([^;]+)/
  );
  return match ? decodeURIComponent(match[1]) : "";
}

export async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  const method = (opts.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(`/api${path}`, {
    ...opts,
    headers,
    credentials: "include",
  });
  if (res.status === 403) {
    // CSRF mismatch — clear session and force re-login.
    document.cookie = "access_token=; Max-Age=0; path=/";
    document.cookie = "csrf_token=; Max-Age=0; path=/";
    throw new Error("Session invalid. Please log in again.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = j.detail || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}