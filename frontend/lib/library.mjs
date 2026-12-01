export const ANALYSIS_TIMEOUT_MS = 660000;

async function apiGet(api, token, path, fetcher) {
  const response = await fetcher(`${api}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw new Error("Could not load the video library. Please try again.");
  return response.json();
}

export async function listVideos(api, token, fetcher = fetch, page = 0) {
  return apiGet(api, token, page ? `/api/videos?page=${page}` : "/api/videos", fetcher);
}

export async function playbackUrl(api, token, id, fetcher = fetch) {
  const result = await apiGet(api, token, `/api/videos/${encodeURIComponent(id)}/playback`, fetcher);
  try {
    const url = new URL(result.url);
    if (url.protocol === "https:" && url.hostname === "storage.googleapis.com" && !url.username && !url.password) return url.href;
  } catch {
    // Reject invalid storage destinations as well as non-HTTPS URLs.
  }
  throw new Error("Invalid playback destination.");
}

export async function getAnalysis(api, token, id, fetcher = fetch) {
  const response = await fetcher(`${api}/api/videos/${encodeURIComponent(id)}/analysis`, {
    headers: { Authorization: `Bearer ${token}` },
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Could not load analysis.");
  return response.json();
}

export async function analyzeVideo(api, token, id, { rerun = false, fetcher = fetch } = {}) {
  const response = await fetcher(`${api}/api/videos/${encodeURIComponent(id)}/analyze${rerun ? "?rerun=true" : ""}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(ANALYSIS_TIMEOUT_MS),
  });
  if (response.status === 429) {
    const body = await response.json().catch(() => null);
    if (body?.detail === "Weekly GPU analysis allowance reached.") throw new Error(body.detail);
    throw new Error("Analysis attempt limit reached for this video.");
  }
  if (!response.ok) throw new Error("Could not analyze this video. Please try again.");
  if (response.status === 202) return waitForAnalysis(api, () => Promise.resolve(token), id, undefined, fetcher);
  return response.json();
}

export async function waitForAnalysis(api, getToken, id, signal, fetcher = fetch) {
  const deadline = Date.now() + ANALYSIS_TIMEOUT_MS;
  while (Date.now() < deadline) {
    signal?.throwIfAborted();
    const token = await getToken();
    const response = await fetcher(`${api}/api/videos/${encodeURIComponent(id)}/analysis?status_only=true`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store", redirect: "error", signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(8000)]) : AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error("Could not check analysis status.");
    const { status } = await response.json();
    if (status === "ready") {
      const result = await getAnalysis(api, token, id, fetcher);
      if (result) return result;
    }
    if (status !== "running") break;
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
  throw new Error("Could not analyze this video. Please try again.");
}

export async function deleteVideo(api, token, id, fetcher = fetch) {
  const request = () => fetcher(`${api}/api/videos/${encodeURIComponent(id)}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(120000),
  });
  let response;
  try {
    response = await request();
  } catch {
    response = await request();
  }
  if (response.status === 503) response = await request();
  if (response.status !== 204 && response.status !== 404) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "Could not delete video. Please retry.");
  }
}
