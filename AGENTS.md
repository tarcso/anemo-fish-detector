# Anemo fish detector — Codex instructions

FishReview Phase 1 uses a Next.js App Router frontend with Firebase Authentication and a FastAPI backend that verifies Firebase ID tokens. The chosen deployment targets are Vercel for the frontend and Google Cloud Run for the backend; neither has been deployed yet. Upload and Video Library are placeholders. The dataset and detection implementation have not been selected; do not invent them as established facts.

For Google Cloud (GCP) design, infrastructure, deployment, IAM, or operations tasks, read `.agents/skills/gcp/SKILL.md` before acting. Prefer the simplest GCP architecture that meets the stated requirements and explain cost and security tradeoffs.

Before changing cloud resources, ask for the target project ID, region, environment, budget constraints, and required services if not already supplied. Treat production deployments, destructive operations, IAM changes, public exposure, and billable resource creation as approval-gated. Never commit credentials, service-account keys, datasets containing sensitive information, or generated state files. Use current official Google Cloud documentation for service limits, commands, and pricing instead of guessing.

For future tests, follow Matt Pocock's TDD workflow: exercise public behavior in one vertical slice at a time, observe a failing test (RED), make the minimal production change to pass (GREEN), then refactor if useful. Do not write tests in bulk. Run relevant checks and report what was verified and what still requires a live GCP environment.
