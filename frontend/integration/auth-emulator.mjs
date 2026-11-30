import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";
import { deleteApp, initializeApp } from "firebase/app";
import {
  connectAuthEmulator,
  createUserWithEmailAndPassword,
  getIdToken,
  initializeAuth,
  onAuthStateChanged,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
} from "firebase/auth";

// Fixed loopback endpoints and a demo project prevent accidental cloud requests.
const app = initializeApp({ apiKey: "fake-api-key", projectId: "demo-fishreview" });
const auth = initializeAuth(app);
connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
const api = "http://127.0.0.1:8000/api/me";

test("emulator account can authenticate with the API and request a password reset", { timeout: 20000 }, async () => {
  const email = `fishreview-${randomUUID()}@example.test`;
  const password = `Test-${randomUUID()}-a1!`;
  const states = [];
  const unsubscribe = onAuthStateChanged(auth, (user) => states.push(user?.uid ?? null));
  try {
    await auth.authStateReady();
    const registered = await createUserWithEmailAndPassword(auth, email, password);
    const uid = registered.user.uid;
    assert.ok(uid);
    await signOut(auth);
    assert.equal(auth.currentUser, null);
    const signedIn = await signInWithEmailAndPassword(auth, email, password);
    assert.equal(signedIn.user.uid, uid);
    await sendPasswordResetEmail(auth, email);

    const token = await getIdToken(signedIn.user);
    const accepted = await fetch(api, { headers: { Authorization: `Bearer ${token}` }, redirect: "error" });
    assert.equal(accepted.status, 200);
    const account = await accepted.json();
    assert.ok(account.uid === uid && account.email === email, "API returns the signed-in account");
    const invalid = await fetch(api, { headers: { Authorization: "Bearer invalid-token" }, redirect: "error" });
    assert.equal(invalid.status, 401);
    const missing = await fetch(api, { redirect: "error" });
    assert.equal(missing.status, 401);
    assert.deepEqual(states, [null, uid, null, uid]);
  } finally {
    unsubscribe();
    await deleteApp(app);
  }
});
