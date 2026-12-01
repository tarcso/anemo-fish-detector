# FishReview — video review and fish tracking

FishReview provides email/password authentication, private direct video uploads, an account-scoped Video Library with signed playback, and on-demand underwater fish detection/tracking. The frontend uses Next.js, TypeScript, Tailwind CSS, shadcn-style components and Firebase Auth; the API uses FastAPI and Firebase Admin.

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

Video deletion additionally requires `storage.objects.delete` on the private bucket and `datastore.entities.delete` on the Firestore database for the API runtime identity. Verify the existing roles cover these permissions before deploying the deletion feature; grant only the missing permissions with separate approval. See [Storage permissions](https://docs.cloud.google.com/storage/docs/access-control/iam-permissions) and [Firestore permissions](https://docs.cloud.google.com/firestore/native/docs/security/iam).

Each video must be MP4, MOV, or WebM, no larger than 250 MiB and at most 70 seconds. A 10-minute V4 URL permits one create-only PUT with the declared exact byte count. The API records a pending upload and, on completion, checks object size/type, downloads the specific generation and probes the real container and video stream with ffprobe. Firestore transactions limit each account to 20 upload initiations per UTC day and three verification attempts per upload; daily counters are stored in `upload_quotas`, while verification attempts are counted on each upload document. If signing fails after the quota reservation, the attempt still counts and its pending record remains. Server verification downloads up to 250 MiB to temporary storage per concurrent completion; provision disk, memory, timeout and concurrency accordingly. Firestore stores the verified generation, duration, dimensions, frame rate and status. Signed URLs are bearer capabilities until expiry: do not log or share them. Upload and verification can incur Storage, Firestore, network and compute charges; cost depends on usage. Failed or abandoned attempts can leave pending documents or private objects; no automatic cleanup is configured. Establish an approved lifecycle, global abuse protection, and concurrency limits before production. A retry after uncertain transfer may create another pending object.

Unit tests use fake cloud boundaries. A separate live development smoke test verified Firebase authentication, a signed upload, server-side media verification, account-scoped listing, and signed playback against the configured private bucket; its temporary account, object, and document were removed. This does not verify a deployed environment. Before production, test the full flow in that environment and review ffprobe isolation, quotas, and rate limits for untrusted media.

## On-demand fish analysis

Video Library shows whether a video has saved analysis and whether a run is in progress. **Analyze again** requests fresh inference and keeps the previous result available until the new run succeeds. The library polls job status and reconnects after reload without submitting another job. The wait estimate is not server-reported progress. Open the player to review normalized boxes, confidence scores and individual tracks. The confidence slider and track selector update the overlay, summary and Skip to Action. Skip to Action appears when the next detection is at least three seconds away and seeks to half a second before it.

Community Fish Detector RF-DETR Nano detects fish at approximately five sampled frames per second; ByteTrack links detections across frames. Analysis is limited to 2,073,600 pixels per frame. Low visibility can hide fish, and other animals can be misclassified. MaxN is the largest number of detections in a sampled frame, not a verified fish count. Images fetch the [Community Fish Detector weights](https://github.com/filippovarini/community-fish-detector) at build time and verify the SHA-256 digest; weights are not in Git. For local CPU use, leave `GPU_ANALYSIS_JOB` unset, run `python scripts/fetch_model.py /path/outside/repository/cfd-nano.pth` from `backend`, and set `MODEL_PATH` to that absolute path. Review the detector, training-data and Ultralytics licensing terms for your use case.

`DELETE /api/videos/{id}` requires the owner's Firebase token. It removes the verified video and its referenced saved analysis JSON by exact object generation, then removes the upload record. An active analysis blocks deletion; a partial storage failure leaves the video listed so the user can retry. Deletion is irreversible in the app, but the bucket's configured soft-delete retention may preserve recoverable objects and incur storage charges. An unexpired signed upload URL may also recreate an orphan object after deletion; this endpoint does not clean up previously orphaned result objects. Review retention and cleanup separately. See [soft delete](https://docs.cloud.google.com/storage/docs/soft-delete) and [signed URLs](https://docs.cloud.google.com/storage/docs/access-control/signed-urls).

`POST /api/videos/{id}/analyze` returns a saved result if one exists unless `?rerun=true` is set. When GPU analysis is configured, a new run returns `202 Accepted` after Cloud Run accepts the job, not after inference. `GET /api/videos/{id}/analysis?status_only=true` reads the persisted status; omit the query parameter to read the saved result. These endpoints require a Firebase ID token and check ownership. Firestore prevents overlapping runs for a video and limits analysis to three attempts per video. A stale running lease is treated as failed after ten minutes and can be retried if attempts remain.

### Production configuration and rollout

- Vercel serves the frontend. The `fishreview-api` Cloud Run service in project `fishreview`, region `europe-west1`, stays on CPU. Keep `NEXT_PUBLIC_API_URL` for ordinary requests and `NEXT_PUBLIC_ANALYSIS_API_URL` for the direct HTTPS analysis origin if overriding the built-in default. `FRONTEND_ORIGIN` must match the browser origin for authenticated cross-origin requests.
- The Dockerfile defaults to the `cpu` stage. Build the `gpu` stage separately for `fishreview-gpu-analysis`: one NVIDIA L4, four vCPUs, 16 GiB RAM, one task, zero retries and a 240-second task deadline. The worker downloads the verified object generation, runs CUDA detection with CPU tracking, and publishes the JSON result to the private bucket. Firestore stores the saved result's path and generation. Cloud Run startup is separate from inference and can dominate the total wait.
- Set `GPU_ANALYSIS_JOB=projects/fishreview/locations/europe-west1/jobs/fishreview-gpu-analysis` and `GPU_RUN_RESERVATION_ORE=250` on the API. Its runtime identity needs job-scoped permission to run with overrides, plus its existing Firestore permissions. The GPU worker needs access to the verified object, Firestore lease and result metadata, and the existing signed-write workflow. Use managed identities, not downloaded keys.
- The app reserves 250 øre before each launch against a shared 5,000 øre allowance that resets Monday UTC. The reservation is not refunded after an ambiguous or failed launch. A budget denial doesn't consume a video attempt. This controls app-initiated launches, not the Google Cloud invoice; builds, storage, direct job invocations and other charges are outside the guard.
- Ship the reload-aware frontend before switching API traffic. Deploy the API revision with zero traffic first and check `/health`. Then verify a signed-in rerun on an owned video: the request should return `202`, reload should recover the running status without launching a duplicate, and the saved result should appear when ready. Check Cloud Run job executions and logs for failures. Roll traffic back to the previous CPU revision if the smoke test fails.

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
