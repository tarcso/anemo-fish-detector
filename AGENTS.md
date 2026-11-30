# Anemo fish detector — Codex instructions

This repository is for a fish-detection project. Its implementation, dataset, runtime, and deployment target have not been selected yet; do not invent them as established facts.

For Google Cloud (GCP) design, infrastructure, deployment, IAM, or operations tasks, read `.agents/skills/gcp/SKILL.md` before acting. Prefer the simplest GCP architecture that meets the stated requirements and explain cost and security tradeoffs.

Before changing cloud resources, ask for the target project ID, region, environment, budget constraints, and required services if not already supplied. Treat production deployments, destructive operations, IAM changes, public exposure, and billable resource creation as approval-gated. Never commit credentials, service-account keys, datasets containing sensitive information, or generated state files. Use current official Google Cloud documentation for service limits, commands, and pricing instead of guessing.

When implementing code, add targeted tests and run the relevant checks. Report what was verified and what still requires a live GCP environment.
