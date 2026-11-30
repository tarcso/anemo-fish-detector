import { getApps, initializeApp } from "firebase/app";
import { connectAuthEmulator, initializeAuth, browserLocalPersistence, getAuth } from "firebase/auth";

const config = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
};

export function getFirebaseAuth() {
  if (!config.apiKey || !config.authDomain || !config.projectId || !config.appId) {
    throw new Error("Firebase Authentication is not configured.");
  }

  const emulatorUrl = process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL;
  if (emulatorUrl && (
    !config.projectId.startsWith("demo-") ||
    !/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(emulatorUrl)
  )) {
    throw new Error("The Auth emulator requires a loopback URL and a demo-* project.");
  }

  const existingApp = getApps().find((app) => app.name === "fishreview");
  if (existingApp) return getAuth(existingApp);

  const app = initializeApp(config, "fishreview");
  const auth = initializeAuth(app, { persistence: browserLocalPersistence });
  if (emulatorUrl) connectAuthEmulator(auth, emulatorUrl, { disableWarnings: true });
  return auth;
}
