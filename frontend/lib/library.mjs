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
  if (response.status === 429) throw new Error("Analysis attempt limit reached for this video.");
  if (!response.ok) throw new Error("Could not analyze this video. Please try again.");
  return response.json();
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
