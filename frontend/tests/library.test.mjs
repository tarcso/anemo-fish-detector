import { test } from "node:test";
import { strict as assert } from "node:assert";
import { ANALYSIS_TIMEOUT_MS, analyzeVideo, deleteVideo, getAnalysis, listVideos, playbackUrl } from "../lib/library.mjs";

test("library requests only the signed-in user's videos and validates playback destination", async () => {
  const calls = [];
  const fetcher = async (url, options) => {
    calls.push({ url, options });
    return { ok: true, json: async () => url.endsWith("/playback")
      ? { url: "https://storage.googleapis.com/private/video?signature=short-lived" }
      : [{ id: "a", filename: "fish.mp4" }] };
  };
  const videos = await listVideos("https://api.example.test", "id-token", fetcher);
  assert.deepEqual(videos, [{ id: "a", filename: "fish.mp4" }]);
  const url = await playbackUrl("https://api.example.test", "id-token", "a", fetcher);
  assert.match(url, /^https:\/\/storage\.googleapis\.com\//);
  assert.equal(calls[0].url, "https://api.example.test/api/videos");
  assert.equal(calls[1].url, "https://api.example.test/api/videos/a/playback");
  assert.equal(calls[0].options.headers.Authorization, "Bearer id-token");
  assert.equal(calls[0].options.redirect, "error");
  await assert.rejects(
    playbackUrl("https://api.example.test", "id-token", "a", async () => ({ ok: true, json: async () => ({ url: "https://attacker.example/video" }) })),
    /destination/i,
  );
});

test("library can request another page without changing the authenticated user", async () => {
  const fetcher = async (url, options) => {
    assert.equal(url, "https://api.example.test/api/videos?page=1");
    assert.equal(options.headers.Authorization, "Bearer id-token");
    return { ok: true, json: async () => [] };
  };
  assert.deepEqual(await listVideos("https://api.example.test", "id-token", fetcher, 1), []);
});

test("analysis requests carry the current token and POST waits for inference", async () => {
  assert.equal(ANALYSIS_TIMEOUT_MS, 660000);
  const calls = [];
  const fetcher = async (url, options) => {
    calls.push({ url, options });
    return { ok: true, json: async () => ({ detections: [], duration: 5 }) };
  };
  assert.deepEqual(await getAnalysis("https://api.test", "token", "a", fetcher), { detections: [], duration: 5 });
  await analyzeVideo("https://api.test", "token", "a", { fetcher });
  await analyzeVideo("https://api.test", "token", "a", { rerun: true, fetcher });
  assert.equal(calls[0].url, "https://api.test/api/videos/a/analysis");
  assert.equal(calls[1].url, "https://api.test/api/videos/a/analyze");
  assert.equal(calls[2].url, "https://api.test/api/videos/a/analyze?rerun=true");
  assert.equal(calls[1].options.method, "POST");
  assert.equal(calls[1].options.headers.Authorization, "Bearer token");
  assert.equal(calls[1].options.redirect, "error");
  assert.equal(await getAnalysis("https://api.test", "token", "missing", async () => ({ status: 404, ok: false })), null);
});

test("deleting a video uses the current token and reports a running analysis", async () => {
  let called;
  await deleteVideo("https://api.test", "token", "a/b", async (url, options) => {
    called = { url, options };
    return { status: 204, ok: true };
  });
  assert.equal(called.url, "https://api.test/api/videos/a%2Fb");
  assert.equal(called.options.method, "DELETE");
  assert.equal(called.options.headers.Authorization, "Bearer token");
  assert.equal(called.options.redirect, "error");
  await assert.rejects(
    deleteVideo("https://api.test", "token", "a", async () => ({
      status: 409, ok: false, json: async () => ({ detail: "Wait for analysis to finish before deleting." }),
    })),
    /Wait for analysis to finish/,
  );
});

test("a lost deletion response is reconciled by retrying an already removed video", async () => {
  let attempts = 0;
  await deleteVideo("https://api.test", "token", "a", async () => {
    attempts += 1;
    if (attempts === 1) throw new TypeError("Network response lost");
    return { status: 404, ok: false, json: async () => ({ detail: "Video not found." }) };
  });
  assert.equal(attempts, 2);
});

test("a partial deletion failure is retried once before asking the user to retry", async () => {
  let attempts = 0;
  await deleteVideo("https://api.test", "token", "a", async () => {
    attempts += 1;
    return attempts === 1
      ? { status: 503, ok: false, json: async () => ({ detail: "Video deletion is unavailable. Please retry." }) }
      : { status: 204, ok: true };
  });
  assert.equal(attempts, 2);
});
