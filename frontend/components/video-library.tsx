"use client";

import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { resolveApiUrl } from "@/lib/api-session.mjs";
import { listVideos, playbackUrl, type LibraryVideo } from "@/lib/library.mjs";

export function VideoLibrary() {
  const auth = useAuth();
  const user = auth.status === "ready" ? auth.user : null;
  const [videos, setVideos] = useState<LibraryVideo[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [page, setPage] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState("");
  const [playing, setPlaying] = useState<{ id: string; url: string } | null>(null);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    Promise.resolve()
      .then(async () => {
        if (!api) throw new Error("API configuration is unavailable.");
        return listVideos(api, await user.getIdToken());
      })
      .then((items) => { if (!cancelled) { setVideos(items); setHasMore(items.length === 100); } })
      .catch(() => { if (!cancelled) setError("Could not load the video library. Please try again."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [user]);

  async function loadMore() {
    if (!user || loadingMore) return;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("API configuration is unavailable."); return; }
    setLoadingMore(true);
    setError("");
    try {
      const nextPage = page + 1;
      const items = await listVideos(api, await user.getIdToken(), fetch, nextPage);
      setVideos((previous) => [...previous, ...items.filter((item) => !previous.some((video) => video.id === item.id))]);
      setPage(nextPage);
      setHasMore(items.length === 100);
    } catch {
      setError("Could not load more videos. Please try again.");
    } finally {
      setLoadingMore(false);
    }
  }

  async function play(id: string) {
    if (!user) return;
    setError("");
    setPlaying(null);
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("API configuration is unavailable."); return; }
    try {
      const url = await playbackUrl(api, await user.getIdToken(), id);
      setPlaying({ id, url });
    } catch {
      setError("Could not play this video. Please try again.");
    }
  }

  return <section>
    <h1 className="mb-3 text-3xl font-bold">Video Library</h1>
    <p className="mb-6 text-muted-foreground">Your uploaded videos are private to your account.</p>
    {loading && <p role="status">Loading videos…</p>}
    {error && <p role="alert" className="mb-4 text-destructive">{error}</p>}
    {!loading && !error && videos.length === 0 && <p>No videos yet. Upload one to get started.</p>}
    <ul className="space-y-4">
      {videos.map((video) => <li key={video.id} className="rounded-xl border border-border bg-card p-4">
        <p className="break-all font-semibold">{video.filename}</p>
        <p className="text-sm text-muted-foreground">{Math.round(video.duration)} seconds · {(video.size / 1024 / 1024).toFixed(2)} MiB</p>
        <button type="button" className="mt-3 rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground" onClick={() => void play(video.id)}>
          Play {video.filename}
        </button>
        {playing?.id === video.id && <video key={playing.url} className="mt-4 max-h-[70vh] w-full" controls autoPlay preload="metadata" src={playing.url} aria-label={video.filename} />}
      </li>)}
    </ul>
    {hasMore && <button type="button" className="mt-4 rounded-lg border border-border px-4 py-2" disabled={loadingMore} onClick={() => void loadMore()}>
      {loadingMore ? "Loading…" : "Load more videos"}
    </button>}
  </section>;
}
