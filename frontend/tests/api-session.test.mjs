import assert from "node:assert/strict";
import { test } from "node:test";
import { checkApiSession, resolveAnalysisApiUrl, resolveApiUrl } from "../lib/api-session.mjs";

test("API URLs require HTTPS or loopback HTTP on a loopback page", () => {
  for (const value of [undefined, "", "garbage", "http://api.example.com", "http://localhost:8000", "https://localhost:8000", "https://user:pass@example.com", "https://example.com/?x=1"]) {
    assert.equal(resolveApiUrl(value, "fish.example.com"), null, String(value));
  }
  assert.equal(resolveApiUrl("https://api.example.com/", "fish.example.com"), "https://api.example.com");
  assert.equal(resolveApiUrl("http://localhost:8000/", "localhost"), "http://localhost:8000");
  assert.equal(resolveApiUrl("http://[::1]:8000", "[::1]"), "http://[::1]:8000");
  assert.equal(resolveApiUrl("http://192.168.1.1", "localhost"), null);
});

test("production analysis uses a dedicated HTTPS API origin, never the Vercel rewrite", () => {
  assert.equal(resolveAnalysisApiUrl(undefined, "https://fish.example.com", "fish.example.com"), "https://fishreview-api-tshhnjycjq-ew.a.run.app");
  assert.equal(resolveAnalysisApiUrl("https://api.example.com", "https://fish.example.com", "fish.example.com"), "https://api.example.com");
  assert.equal(resolveAnalysisApiUrl(undefined, "http://localhost:8000", "localhost"), "http://localhost:8000");
});

test("invalid configuration never requests a token or sends a request", async () => {
  const user = { getIdToken: () => { throw new Error("token requested"); } };
  assert.equal(await checkApiSession(undefined, "example.com", user, false, new AbortController().signal), "configuration");
  assert.equal(await checkApiSession("http://localhost:8000", "example.com", user, false, new AbortController().signal), "configuration");
});

test("session check rejects redirects and reports 401", async (t) => {
  let calls = 0;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls++;
    assert.equal(url, "https://api.example.com/api/me");
    assert.equal(options.redirect, "error");
    assert.equal(options.headers.Authorization, "Bearer token");
    return new Response(null, { status: 401 });
  });
  const user = { getIdToken: async (refresh) => { assert.equal(refresh, true); return "token"; } };
  assert.equal(await checkApiSession("https://api.example.com", "example.com", user, true, new AbortController().signal), "unauthorized");
  assert.equal(calls, 1);
});
