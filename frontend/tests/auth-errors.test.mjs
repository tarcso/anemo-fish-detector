import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";

const require = createRequire(import.meta.url);
const { FirebaseError } = require("firebase/app");
const { authErrorMessage } = require("../.next/test-build/auth-errors.js");

test("an invalid Firebase API key explains the configuration problem", () => {
  assert.equal(
    authErrorMessage(new FirebaseError("auth/invalid-api-key", "invalid key")),
    "Firebase Authentication is misconfigured. Check the frontend Firebase API key and restart the app.",
  );
});
