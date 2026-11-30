const loopback = (hostname) => hostname === "localhost" || hostname === "127.0.0.1" || hostname === "[::1]";

export function resolveApiUrl(value, pageHostname) {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.username || url.password || url.search || url.hash) return null;
    const localPage = loopback(pageHostname);
    const localApi = loopback(url.hostname);
    if (localApi && !localPage) return null;
    if (url.protocol !== "https:" && !(url.protocol === "http:" && localPage && localApi)) return null;
    return url.href.replace(/\/$/, "");
  } catch {
    return null;
  }
}

export async function checkApiSession(value, pageHostname, user, refresh, signal) {
  const apiUrl = resolveApiUrl(value, pageHostname);
  if (!apiUrl) return "configuration";
  try {
    const token = await user.getIdToken(refresh);
    if (signal.aborted) return "unavailable";
    const response = await fetch(`${apiUrl}/api/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    });
    if (response.ok) return "verified";
    if (response.status === 401) return "unauthorized";
  } catch {
    // Keep navigation and logout available when verification fails.
  }
  return "unavailable";
}
