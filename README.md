# FishReview — Phase 1

FishReview provides email/password authentication and a protected workspace with Upload and Video Library placeholders. There is no video upload, storage, or detection functionality in this phase. The frontend uses Next.js, TypeScript, Tailwind CSS, shadcn-style components and Firebase Auth; the API uses FastAPI and Firebase Admin.

## Local setup

Requirements: Node.js 20.19 or later, npm, Python 3.12 or later, and [uv](https://docs.astral.sh/uv/). Use an existing Firebase project and web app with Email/Password sign-in enabled, or a separately configured Firebase Auth emulator. No cloud resources are created by this repository.

1. Copy `frontend/.env.example` to `frontend/.env.local`. Fill in the Firebase web app configuration and API URL. The `NEXT_PUBLIC_` values are included in the browser bundle; they are not service account credentials. Rebuild and restart the frontend after changing them. `NEXT_PUBLIC_API_URL` is required: use HTTPS for remote APIs. HTTP is permitted only when both the page and API use loopback (`localhost`, `127.0.0.1`, or `::1`). A deployed page cannot target a loopback API. Invalid configuration prevents the frontend from obtaining or sending an ID token. API redirects are rejected.
2. Copy `backend/.env.example` to `backend/.env`. Set `FIREBASE_PROJECT_ID` to the same project ID and `FRONTEND_ORIGIN` to the exact browser origin. If needed, provide Application Default Credentials outside the repository. The API does not automatically load `.env`; export its values in the shell before starting it.
3. In one terminal:

   ```sh
   cd backend
   uv sync --locked
   set -a; source .env; set +a
   uv run uvicorn fishreview.main:app --reload --host 127.0.0.1 --port 8000
   ```

4. In another terminal:

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

Open http://localhost:3000. Register or sign in, visit both workspace placeholders, and log out. Password reset emails depend on Firebase project configuration. Authentication persists in browser local storage. Client-side route protection hides workspace content while the session is restored; it is not a security boundary for API data. The API independently verifies the Firebase ID token supplied as a bearer token at `GET /api/me`; `GET /health` is public and reports process liveness only, not Firebase readiness. When the Firebase project ID is absent, `/api/me` returns 503; successful token verification also requires working Firebase credentials and network access. Token verification does not check revocation.

For an Auth emulator, use the same `demo-*` project ID on both sides, set the optional loopback emulator variables shown in both examples, and start a separately installed and configured Firebase Auth emulator. Never use emulator mode for a real project. Emulator accounts and emails are local to the emulator.

## Checks

```sh
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

```sh
cd backend
uv run ruff format --check .
uv run ruff check .
uv run python -m pytest -q
```

Frontend unit tests exercise URL validation, API session handling, and authentication error messages. Backend tests mock Firebase token verification. Do not commit `.env` files or credentials.

### Optional Auth emulator integration test

Install the Firebase CLI (`firebase-tools`) beforehand, as well as the local dependencies above. This test requires the Auth emulator at `127.0.0.1:9099` and the backend at `127.0.0.1:8000`. It uses the fixed project ID `demo-fishreview`, fake credentials, and only loopback endpoints. It creates a uniquely named local emulator account each run; the reset request does not send a real email. The emulator may log its own local reset link.

In separate terminals, from the repository root:

```sh
firebase emulators:start --only auth --project demo-fishreview --config firebase.emulator.json
```

```sh
cd backend
FIREBASE_PROJECT_ID=demo-fishreview FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 .venv/bin/uvicorn fishreview.main:app --host 127.0.0.1 --port 8000
```

```sh
cd frontend
npm run test:emulator
```

The optional test exercises registration, auth-state changes, sign-out, sign-in with the same UID, a password reset request, and real Admin SDK verification at `/api/me`, including invalid and missing tokens. It does not test browser reload or local-storage persistence. Keep both services running until the test finishes; the regular `npm test` does not require them.

### Optional browser authentication regression test

This separate Playwright test exercises the actual UI, browser-local session persistence across reload, protected-route redirects, API verification, sign-out, sign-in, and the reset confirmation. It creates a fresh fake account in the Auth emulator. No screenshots, video, traces, or credential-bearing action logs are produced by the test runner. The emulator itself may print a local reset link. Browser requests are restricted to the three local services below; do not point the frontend or backend at a real Firebase project.

Install the local dependencies from the setup above, install the Firebase CLI separately, and install Playwright's Chromium browser from `frontend`:

```sh
cd frontend
npm ci
npx playwright install chromium
```

On Linux, Chromium may also need system libraries; if Playwright reports missing dependencies, follow its install instructions (for example, `npx playwright install-deps chromium`, which may require administrator privileges). The test uses a fresh isolated browser context each run. It is not part of `npm test`.

Start these three processes in separate terminals from the repository root. Use exactly these loopback addresses and ports, and leave them running during the test. The explicit frontend environment overrides any corresponding values in `.env.local`; restart the frontend if its configuration changes.

```sh
firebase emulators:start --only auth --project demo-fishreview --config firebase.emulator.json
```

```sh
cd backend
FIREBASE_PROJECT_ID=demo-fishreview FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 FRONTEND_ORIGIN=http://localhost:3000 .venv/bin/uvicorn fishreview.main:app --host 127.0.0.1 --port 8000
```

```sh
cd frontend
NEXT_PUBLIC_FIREBASE_API_KEY=fake-api-key NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=demo-fishreview.firebaseapp.com NEXT_PUBLIC_FIREBASE_PROJECT_ID=demo-fishreview NEXT_PUBLIC_FIREBASE_APP_ID=fake-app-id NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL=http://127.0.0.1:9099 NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev -- --hostname 127.0.0.1 --port 3000
```

In a fourth terminal:

```sh
cd frontend
npm run test:browser
```

The runner reports the failing test and source location without printing action logs, which can contain the generated password. All three services must be reachable for a meaningful result. Stop them after testing; emulator accounts are local and disposable.
