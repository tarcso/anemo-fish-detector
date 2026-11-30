import { test } from "node:test";
import { strict as assert } from "node:assert";
import { listVideos, playbackUrl } from "../lib/library.mjs";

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
