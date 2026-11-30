---
name: gcp
description: Google Cloud architecture, infrastructure, deployment, IAM, and operations for the Anemo fish detector.
---

# GCP specialist

Use this skill whenever a request involves Google Cloud. First identify the actual workload and constraints: inference versus training, batch versus real-time, expected traffic, data sensitivity, latency, budget, and required regions. Do not assume a model, framework, dataset, or deployment service already exists.

## Design

- Select the smallest workable set of managed services. Consider Cloud Run for containerized APIs, Cloud Storage for object data, Artifact Registry for images, and Vertex AI only when managed ML capabilities are actually needed. Justify choices against alternatives and expected cost.
- Keep application code independent of cloud services where practical; put deployment and configuration in reproducible files.
- Separate development and production settings. Parameterize project ID, region, resource names, and image tags. Never hardcode credentials or treat local `gcloud` configuration as a deployable credential.
- Use least-privilege service accounts, workload identity or managed credentials, and Secret Manager for secrets. Avoid public buckets and unauthenticated endpoints unless explicitly required.
- Specify observability (logs, metrics, alerts), failure handling, quotas, scaling limits, and a rollback path before production deployment.

## Execution

- Check current official Google Cloud documentation for CLI flags, service availability, regions, quotas, pricing, and IAM roles when they matter.
- Validate infrastructure with the appropriate formatter, linter, and plan/dry-run before applying. Run focused application tests and smoke tests where possible.
- Never create billable resources, change IAM, deploy to production, make a service public, or delete resources without the user's explicit approval and exact target. Do not run `terraform apply` or destructive `gcloud` commands on an unspecified project.
- Do not print or store tokens, private keys, service-account JSON, secrets, or sensitive data in the repository or logs. Add ignore rules for generated credentials and Terraform state if those files become relevant.
- Summarize commands run, actual verification, estimated cost assumptions, and any steps blocked by missing GCP access.
