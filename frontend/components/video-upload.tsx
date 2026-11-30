"use client";

import { useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { resolveApiUrl } from "@/lib/api-session.mjs";
import { validateVideo } from "@/lib/upload.mjs";

type Item = { key: string; file: File; status: string; progress: number; error?: string; uploadId?: string; transferred?: boolean };

function durationOf(file: File): Promise<number> {
  return new Promise((resolve, reject) => {
    const video = document.createElement("video");
    const url = URL.createObjectURL(file);
    const timer = setTimeout(() => finish(), 15000);
    function finish(duration?: number) {
      clearTimeout(timer);
      video.removeAttribute("src");
      video.load();
      URL.revokeObjectURL(url);
      if (duration === undefined) reject(new Error("Could not read video duration."));
      else resolve(duration);
    }
    video.preload = "metadata";
    video.onloadedmetadata = () => finish(video.duration);
    video.onerror = () => finish();
    video.src = url;
  });
}

function putFile(url: string, headers: Record<string, string>, file: File, progress: (n: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.timeout = 10 * 60 * 1000;
    for (const [name, value] of Object.entries(headers)) xhr.setRequestHeader(name, value);
    xhr.upload.onprogress = (event) => { if (event.lengthComputable) progress(Math.round(event.loaded / event.total * 100)); };
    xhr.onload = () => xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error("Upload failed. Please retry."));
    xhr.onerror = xhr.ontimeout = () => reject(new Error("Upload connection failed. Please retry."));
    xhr.send(file);
  });
}

export function VideoUpload() {
  const auth = useAuth();
  const [items, setItems] = useState<Item[]>([]);
  const itemsRef = useRef<Item[]>([]);
  function update(key: string, patch: Partial<Item>) {
    itemsRef.current = itemsRef.current.map((item) => item.key === key ? { ...item, ...patch } : item);
    setItems(itemsRef.current);
  }
  async function run(item: Item) {
    if (auth.status !== "ready" || !auth.user) return;
    update(item.key, { status: "Checking", error: undefined });
    try {
      const validation = validateVideo(item.file, await durationOf(item.file));
      if (validation) throw new Error(validation);
      const api = resolveApiUrl(process.env.NEXT_PUBLIC_API_URL, window.location.hostname);
      if (!api) throw new Error("API configuration is unavailable.");
      const token = await auth.user.getIdToken();
      const request = async (path: string, body?: unknown) => {
        const response = await fetch(`${api}${path}`, { method: "POST", headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined, redirect: "error", cache: "no-store", signal: AbortSignal.timeout(90000) });
        if (!response.ok) {
          const data = await response.json().catch(() => ({}));
          throw new Error(typeof data.detail === "string" ? data.detail : "Request failed. Please retry.");
        }
        return response.json();
      };
      let id = item.uploadId;
      if (!item.transferred || !id) {
        update(item.key, { status: "Preparing", progress: 0 });
        const result = await request("/api/uploads/initiate", { filename: item.file.name, content_type: item.file.type, size: item.file.size });
        id = result.id;
        const signed = new URL(result.url);
        if (signed.protocol !== "https:" || signed.hostname !== "storage.googleapis.com" || !id) throw new Error("Invalid upload destination.");
        update(item.key, { status: "Uploading", uploadId: id });
        await putFile(result.url, result.headers, item.file, (progress) => update(item.key, { progress }));
        update(item.key, { transferred: true, uploadId: id });
      }
      update(item.key, { status: "Verifying" });
      await request(`/api/uploads/${encodeURIComponent(id)}/complete`);
      update(item.key, { status: "Uploaded", progress: 100 });
    } catch (error) {
      update(item.key, { status: "Failed", error: error instanceof Error ? error.message : "Upload failed. Please retry." });
    }
  }
  function add(files: FileList | File[]) {
    const added = Array.from(files, (file): Item => ({ key: crypto.randomUUID(), file, status: "Waiting", progress: 0 }));
    itemsRef.current = [...itemsRef.current, ...added];
    setItems(itemsRef.current);
    added.forEach((item) => void run(item));
  }
  return <section>
    <h1 className="mb-3 text-3xl font-bold">Upload videos</h1>
    <p className="mb-6 text-muted-foreground">MP4, MOV or WebM, up to 60 seconds and 250 MiB each.</p>
    <div className="rounded-2xl border-2 border-dashed border-border bg-card p-8 text-center" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); add(event.dataTransfer.files); }}>
      <p className="mb-4">Drag and drop videos here, or choose files.</p>
      <label className="inline-block cursor-pointer rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground">Choose videos<input className="sr-only" type="file" accept="video/mp4,video/quicktime,video/webm" multiple onChange={(event) => { if (event.target.files) add(event.target.files); event.target.value = ""; }} /></label>
    </div>
    <ul className="mt-6 space-y-4" aria-label="Video uploads">{items.map((item) => <li key={item.key} className="rounded-xl border border-border bg-card p-4">
      <p className="break-all font-semibold">{item.file.name}</p><p className="text-sm text-muted-foreground">{(item.file.size / 1024 / 1024).toFixed(2)} MiB · {item.status}</p>
      <progress className="mt-2 w-full" max={100} value={item.progress} aria-label={`Upload progress for ${item.file.name}`} />
      {item.error && <p role="alert" className="text-sm text-destructive">{item.error}</p>}
      {item.status === "Failed" && <button className="mt-2 underline" onClick={() => void run(item)}>Retry {item.file.name}</button>}
    </li>)}</ul>
  </section>;
}
