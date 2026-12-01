"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { resolveAnalysisApiUrl, resolveApiUrl } from "@/lib/api-session.mjs";
import { filterDetections, formatElapsed, skipTarget, summarizeDetections, visibleAt } from "@/lib/analysis.mjs";
import { analyzeVideo, deleteVideo, getAnalysis, listVideos, playbackUrl, waitForAnalysis, type Analysis, type LibraryVideo } from "@/lib/library.mjs";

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
  const [analyses, setAnalyses] = useState<Record<string, Analysis>>({});
  const [analyzing, setAnalyzing] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [analysisStartedAt, setAnalysisStartedAt] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [threshold, setThreshold] = useState(0.25);
  const [selectedTrack, setSelectedTrack] = useState<number | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const playRequest = useRef(0);
  const analysisVersion = useRef<Record<string, number>>({});
  const deletedIds = useRef(new Set<string>());
  const currentAnalysis = playing ? analyses[playing.id] : null;
  const detections = useMemo(() => currentAnalysis ? filterDetections(currentAnalysis.detections, threshold, selectedTrack) : [], [currentAnalysis, threshold, selectedTrack]);
  const summary = currentAnalysis ? summarizeDetections(detections, currentAnalysis.duration) : null;
  const nextAction = currentAnalysis ? skipTarget(detections, currentTime, currentAnalysis.duration) : null;

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    Promise.resolve()
      .then(async () => {
        if (!api) throw new Error("API configuration is unavailable.");
        return listVideos(api, await user.getIdToken());
      })
      .then((items) => { if (!cancelled) { setVideos(items.filter((item) => !deletedIds.current.has(item.id))); setHasMore(items.length === 100); } })
      .catch(() => { if (!cancelled) setError("Could not load the video library. Please try again."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [user]);

  useEffect(() => {
    if (!user) return;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) return;
    const controller = new AbortController();
    for (const video of videos.filter((item) => item.analysis_status === "running")) {
      void waitForAnalysis(api, () => user.getIdToken(), video.id, controller.signal).then((result) => {
        if (controller.signal.aborted) return;
        setAnalyses((previous) => ({ ...previous, [video.id]: result }));
        setVideos((previous) => previous.map((item) => item.id === video.id ? { ...item, analysis_status: "ready", has_analysis: true } : item));
      }).catch(() => {
        if (controller.signal.aborted) return;
        setVideos((previous) => previous.map((item) => item.id === video.id ? { ...item, analysis_status: "failed" } : item));
        setError("Could not recover the analysis result. Reload to check its status.");
      });
    }
    return () => controller.abort();
  }, [user, videos]);

  useEffect(() => {
    if (!analyzing) return;
    const timer = window.setInterval(() => setElapsedSeconds(Math.floor((Date.now() - analysisStartedAt) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [analyzing, analysisStartedAt]);

  async function loadMore() {
    if (!user || loadingMore) return;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("API configuration is unavailable."); return; }
    setLoadingMore(true);
    setError("");
    try {
      const nextPage = page + 1;
      const items = await listVideos(api, await user.getIdToken(), fetch, nextPage);
      setVideos((previous) => [...previous, ...items.filter((item) => !deletedIds.current.has(item.id) && !previous.some((video) => video.id === item.id))]);
      setPage(nextPage);
      setHasMore(items.length === 100);
    } catch {
      setError("Could not load more videos. Please try again.");
    } finally {
      setLoadingMore(false);
    }
  }

  async function toggleVideo(id: string) {
    if (!user || deletingId) return;
    videoRef.current?.pause();
    if (playing?.id === id) {
      ++playRequest.current;
      setPlaying(null);
      setCurrentTime(0);
      return;
    }
    const request = ++playRequest.current;
    const version = analysisVersion.current[id] ?? 0;
    setError("");
    setPlaying(null);
    setCurrentTime(0);
    setSelectedTrack(null);
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("API configuration is unavailable."); return; }
    try {
      const url = await playbackUrl(api, await user.getIdToken(), id);
      if (request !== playRequest.current) return;
      setPlaying({ id, url });
    } catch {
      if (request !== playRequest.current) return;
      setError("Could not play this video. Please try again.");
      return;
    }
    try {
      const saved = await getAnalysis(api, await user.getIdToken(), id);
      if (request !== playRequest.current || version !== (analysisVersion.current[id] ?? 0)) return;
      if (saved) setAnalyses((previous) => ({ ...previous, [id]: saved }));
    } catch {
      if (request !== playRequest.current || version !== (analysisVersion.current[id] ?? 0)) return;
      setError("Playback is available, but analysis could not be loaded.");
    }
  }

  async function analyze(id: string, rerun: boolean) {
    if (!user || analyzing || deletingId) return;
    const api = resolveAnalysisApiUrl(process.env.NEXT_PUBLIC_ANALYSIS_API_URL, process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("Analysis API configuration is unavailable."); return; }
    setAnalyzing(id);
    setAnalysisStartedAt(Date.now());
    setElapsedSeconds(0);
    setError("");
    const version = (analysisVersion.current[id] ?? 0) + 1;
    analysisVersion.current[id] = version;
    try {
      const result = await analyzeVideo(api, await user.getIdToken(), id, { rerun });
      if (version === analysisVersion.current[id]) {
        setAnalyses((previous) => ({ ...previous, [id]: result }));
        if (playing?.id === id) setSelectedTrack(null);
      }
    } catch (error) {
      setError(error instanceof Error && ["Analysis attempt limit reached for this video.", "Weekly GPU analysis allowance reached."].includes(error.message)
        ? error.message : "Could not analyze this video. Please try again.");
    } finally {
      setAnalyzing(null);
    }
  }

  async function removeVideo(video: LibraryVideo) {
    if (!user || analyzing || deletingId) return;
    if (!window.confirm(`Delete ${video.filename} and its detections? This cannot be undone in the app.`)) return;
    const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
    if (!api) { setError("API configuration is unavailable."); return; }
    setDeletingId(video.id);
    setError("");
    try {
      await deleteVideo(api, await user.getIdToken(), video.id);
      deletedIds.current.add(video.id);
      ++playRequest.current;
      analysisVersion.current[video.id] = (analysisVersion.current[video.id] ?? 0) + 1;
      if (playing?.id === video.id) {
        videoRef.current?.pause();
        setPlaying(null);
        setCurrentTime(0);
        setSelectedTrack(null);
      }
      setVideos((previous) => previous.filter((item) => item.id !== video.id));
      setAnalyses((previous) => {
        const next = { ...previous };
        delete next[video.id];
        return next;
      });
    } catch (error) {
      setError(error instanceof Error ? error.message : "Could not delete video. Please retry.");
    } finally {
      setDeletingId(null);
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
        <div className="flex flex-wrap items-center gap-2">
          <p className="break-all font-semibold">{video.filename}</p>
          <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">{analyses[video.id] || video.has_analysis ? "Analyzed" : "Not analyzed"}</span>
        </div>
        <p className="text-sm text-muted-foreground">{Math.round(video.duration)} seconds · {(video.size / 1024 / 1024).toFixed(2)} MiB</p>
        <button type="button" className="mt-3 rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground" aria-expanded={playing?.id === video.id} aria-controls={`video-panel-${video.id}`} disabled={deletingId !== null} onClick={() => void toggleVideo(video.id)}>
          {playing?.id === video.id ? "Close video" : "Open video"}
        </button>
        <button type="button" className="ml-3 mt-3 rounded-lg border border-border px-4 py-2" disabled={analyzing !== null || deletingId !== null || video.analysis_status === "running"} onClick={() => void analyze(video.id, Boolean(analyses[video.id] || video.has_analysis))}>
          {analyzing === video.id || video.analysis_status === "running" ? "Analyzing…" : analyses[video.id] || video.has_analysis ? "Analyze again" : "Analyze"}
        </button>
        <button type="button" className="ml-3 mt-3 rounded-lg border border-destructive px-4 py-2 text-destructive" disabled={analyzing !== null || deletingId !== null} onClick={() => void removeVideo(video)} aria-label={`Delete video ${video.filename}`}>
          {deletingId === video.id ? "Deleting…" : "Delete video"}
        </button>
        {analyzing === video.id && <p aria-live="off" className="mt-2 text-sm text-muted-foreground">Estimated wait: up to about 10 minutes · Elapsed: {formatElapsed(elapsedSeconds)}. This is a rough wait estimate, not live progress.</p>}
        {analyses[video.id] && playing?.id !== video.id && <p className="mt-2 text-sm text-muted-foreground">Analysis ready. Open this video to review detections.</p>}
        {playing?.id === video.id && <div id={`video-panel-${video.id}`} className="mt-4">
          <div className="relative inline-block max-w-full align-top">
            <video ref={videoRef} key={playing.url} className="block max-h-[70vh] max-w-full" controls preload="metadata" src={playing.url} aria-label={video.filename} onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)} onSeeked={(event) => setCurrentTime(event.currentTarget.currentTime)} />
            <div className="pointer-events-none absolute inset-0" aria-hidden="true">
              {visibleAt(detections, currentTime).map((detection, index) => <div key={`${detection.track_id}-${index}`} className="absolute border-2 border-lime-400" style={{ left: `${detection.box[0] * 100}%`, top: `${detection.box[1] * 100}%`, width: `${(detection.box[2] - detection.box[0]) * 100}%`, height: `${(detection.box[3] - detection.box[1]) * 100}%` }}>
                <span className="absolute -top-6 left-0 whitespace-nowrap bg-lime-400 px-1 text-xs font-bold text-black">#{detection.track_id ?? "?"} · {Math.round(detection.confidence * 100)}%</span>
              </div>)}
            </div>
          </div>
          {currentAnalysis && <div className="mt-4 space-y-3">
            <div className="flex flex-wrap items-center gap-4">
              <label>Confidence ≥ {Math.round(threshold * 100)}% <input type="range" min="0.1" max="1" step="0.05" value={threshold} onChange={(event) => setThreshold(Number(event.target.value))} aria-label="Confidence threshold" /></label>
              <label>Fish track <select className="rounded border border-border bg-background p-1" value={selectedTrack ?? "all"} onChange={(event) => setSelectedTrack(event.target.value === "all" ? null : Number(event.target.value))}>
                <option value="all">All tracks</option>
                {[...new Set(currentAnalysis.detections.map((d) => d.track_id).filter((id): id is number => id !== null))].sort((a, b) => a - b).map((id) => <option key={id} value={id}>Track #{id}</option>)}
              </select></label>
              {nextAction !== null && <button type="button" className="rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground" onClick={() => { if (videoRef.current) videoRef.current.currentTime = nextAction; }}>
                Skip to Action
              </button>}
            </div>
            <p>Unique tracks: {summary?.unique_track_count} · MaxN: {summary?.max_n} · Presence: {summary?.presence_intervals.map(([start, end]) => `${start.toFixed(1)}–${end.toFixed(1)}s`).join(", ") || "none"}</p>
          </div>}
        </div>}
      </li>)}
    </ul>
    {hasMore && <button type="button" className="mt-4 rounded-lg border border-border px-4 py-2" disabled={loadingMore} onClick={() => void loadMore()}>
      {loadingMore ? "Loading…" : "Load more videos"}
    </button>}
  </section>;
}
