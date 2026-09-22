# Cloud Run production checklist

This is deployment guidance, not authorization to collect participant data. A real deployment requires institutional approval of the storage location, retention policy, access model, logging policy, and incident process.

## Architecture

```text
Phase 1 HTTPS origin
        ↓ authenticated multipart request
Cloud Run ingestion gateway
        ↓ workload identity / least-privilege IAM
private GCS bucket
```

For participant access, keep the public surface limited to an HTTPS recorder origin and an
authenticated API edge. A recommended production shape is:

```text
Firebase Hosting (static recorder, HTTPS)
        ↓ participant JWT / short-lived study token
API Gateway (public, validates participant identity and quotas)
        ↓ service identity
private Cloud Run ingestion gateway
        ↓ least-privilege service identity
private GCS bucket
```

Phase 3 workers and Phase 4 alignment/dataset jobs remain private and are never called by the
participant browser. If the institution chooses a different edge, it must preserve the same two
trust boundaries: participant authentication at the public edge and workload authentication to
the private ingestion service.

The container filesystem is used only for runtime internals. Permanent masters go directly through the GCS adapter. Configure the bucket with uniform bucket-level access and public access prevention. Google-managed encryption is the minimum; choose a CMEK through deployment configuration if governance later requires it. Never embed a service-account key in the image.

## Starting Cloud Run settings

- 1 vCPU and 1 GiB memory
- request-based billing
- minimum instances: 0
- maximum instances: 5
- concurrency: 4–8
- a governance-approved region supplied to deployment commands, not application code

`asia-southeast1` may reduce Vietnam latency, but it must not be selected for real voice data until the responsible institution approves the data location.

## Application configuration

Set at minimum:

```text
ENVIRONMENT=production
STORAGE_BACKEND=gcs
GCS_BUCKET=<private-bucket>
CORS_ORIGINS=https://recorder.example.edu
```

Production startup deliberately has no working bearer verifier. Integrate the institutional short-lived token verifier through the `TokenVerifier` abstraction before deployment. If API Gateway terminates the participant JWT, add a narrowly scoped trusted-principal adapter rather than trusting a browser-supplied identity header. `X-Debug-Speaker-ID` is ignored outside local/test environments.

The Cloud Run service identity needs only the bucket permissions required to create, read during staging/copy, and delete staging/rollback objects. Deny public access. Add retention/lock policy only after testing rollback and deletion workflows; a locked staging object would prevent cleanup.

## Logging policy

The Docker command disables Uvicorn access logs because their default format includes client network information. Application JSON logs contain only generated correlation ID, event, status, duration, size, and error code. Cloud Run load-balancer/request logs may still contain network data. Review and configure platform log routing, retention, access, and exclusions before participant use.

## Build and deploy outline

Use explicit project, repository, service account, region, and bucket values managed outside this repository:

```bash
gcloud builds submit --tag REGION-docker.pkg.dev/PROJECT/REPOSITORY/capt-ingestion:VERSION

gcloud run deploy capt-ingestion \
  --image REGION-docker.pkg.dev/PROJECT/REPOSITORY/capt-ingestion:VERSION \
  --region REGION \
  --service-account SERVICE_ACCOUNT \
  --no-allow-unauthenticated \
  --cpu 1 \
  --memory 1Gi \
  --min 0 \
  --max 5 \
  --concurrency 4 \
  --set-env-vars ENVIRONMENT=production,STORAGE_BACKEND=gcs,GCS_BUCKET=BUCKET,CORS_ORIGINS=https://recorder.example.edu
```

Cloud Run/IAM authentication and the application’s participant upload token are separate layers. Decide whether both are required and provide the frontend a safe invocation architecture; do not make the service public merely to bypass application authorization.

## Before participant collection

- Institutional review approves region, storage, retention, access, and deletion policy.
- Institutional bearer-token verification and key rotation are implemented and penetration tested.
- The private bucket has public access prevention, uniform access, audit logging, lifecycle policy, backups/versioning decision, and least-privilege IAM.
- Platform request logging is reviewed for IP/network information.
- CORS contains only the production recorder origin.
- Load, timeout, retry, idempotency, rollback, monitoring, alerting, and disaster recovery are tested in a non-participant environment.
- GCS retention settings do not interfere with failed-upload cleanup.
- End-to-end checks prove the stored SHA-256 matches the browser master and no direct identifiers cross into Tier 2.

## Official references

- [Cloud Run deploy command reference](https://docs.cloud.google.com/sdk/gcloud/reference/run/deploy)
- [Cloud Run memory configuration](https://docs.cloud.google.com/run/docs/configuring/services/memory-limits)
- [Cloud Run logging](https://docs.cloud.google.com/run/docs/logging)
- [Cloud Storage uniform bucket-level access](https://docs.cloud.google.com/storage/docs/using-uniform-bucket-level-access)
- [Cloud Storage public access prevention](https://docs.cloud.google.com/storage/docs/public-access-prevention)
