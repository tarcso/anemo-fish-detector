# FishReview — Phase 2

FishReview provides email/password authentication, private direct video uploads, and an account-scoped Video Library with signed playback. There is no fish detection functionality yet. The frontend uses Next.js, TypeScript, Tailwind CSS, shadcn-style components and Firebase Auth; the API uses FastAPI and Firebase Admin.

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

Open http://localhost:3000. Register or sign in, visit Upload and Video Library, and log out. Password reset emails depend on Firebase project configuration. Authentication persists in browser local storage. Client-side route protection hides workspace content while the session is restored; it is not a security boundary for API data. The API independently verifies the Firebase ID token supplied as a bearer token at `GET /api/me`; `GET /health` is public and reports process liveness only, not Firebase readiness. When the Firebase project ID is absent, `/api/me` returns 503; successful token verification also requires working Firebase credentials and network access. Token verification does not check revocation.

For an Auth emulator, use the same `demo-*` project ID on both sides, set the optional loopback emulator variables shown in both examples, and start a separately installed and configured Firebase Auth emulator. Never use emulator mode for a real project. Emulator accounts and emails are local to the emulator.

## Phase 2 upload configuration

Uploads remain disabled (503) until `FIREBASE_PROJECT_ID`, `UPLOAD_BUCKET`, and `UPLOAD_SIGNING_SERVICE_ACCOUNT` are set. Set the bucket to the existing private fishreview bucket name and the signer to the approved service account email; the API uses the default Firestore database in the Firebase project. Use Application Default Credentials, not a service-account key. Install `ffprobe` in the API runtime and confirm it is on PATH. No resources or permissions are provisioned by this repository.

Before enabling uploads, separately review and approve these cloud changes:

- The API runtime identity needs Firestore document create/get/update permissions for the default database (`datastore.entities.create`, `datastore.entities.get`, `datastore.entities.update`) and `storage.objects.get` on the bucket to inspect and download uploads. Firestore server clients use IAM, not Firestore security rules; ensure client access rules do not allow users to modify these records.
- The signing service account needs `storage.objects.create` and `storage.objects.get` on the bucket (Object Creator and Object Viewer are predefined options for uploads and playback). The API runtime identity needs `iam.serviceAccounts.signBlob` on that signer (Service Account Token Creator includes broader permissions); the IAM Service Account Credentials API must be enabled. Use managed identity/ADC; signing does not require a downloaded key. See [Google's signing guidance](https://docs.cloud.google.com/storage/docs/access-control/signing-urls-with-helpers) and [signBlob guidance](https://docs.cloud.google.com/storage/docs/authentication/creating-signatures).
- Configure the bucket's XML API CORS for the exact frontend origins, method `PUT`, and headers `Content-Type`, `x-goog-content-length-range`, and `x-goog-if-generation-match`. Test preflight separately after approval. See [Cloud Storage CORS](https://docs.cloud.google.com/storage/docs/cross-origin) and [configuration examples](https://docs.cloud.google.com/storage/docs/cors-configurations). Keep public access disabled.

Each video must be MP4, MOV, or WebM, no larger than 250 MiB and at most 60 seconds. A 10-minute V4 URL permits one create-only PUT with the declared exact byte count. The API records a pending upload and, on completion, checks object size/type, downloads the specific generation and probes the real container and video stream with ffprobe. Server verification downloads up to 250 MiB to temporary storage per concurrent completion; provision disk, memory, timeout and concurrency accordingly. Firestore stores the verified generation, duration, dimensions, frame rate and status. Signed URLs are bearer capabilities until expiry: do not log or share them. Upload and verification can incur Storage, Firestore, network and compute charges; cost depends on usage. Failed or abandoned attempts can leave pending documents or private objects; no automatic cleanup is configured. Establish an approved lifecycle and quotas before production. A retry after uncertain transfer may create another pending object.

Unit tests use fake cloud boundaries. A separate live development smoke test verified Firebase authentication, a signed upload, server-side media verification, account-scoped listing, and signed playback against the configured private bucket; its temporary account, object, and document were removed. This does not verify a deployed environment. Before production, test the full flow in that environment and review ffprobe isolation, quotas, and rate limits for untrusted media.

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
