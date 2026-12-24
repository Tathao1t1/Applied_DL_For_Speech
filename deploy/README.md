# Single-VM deployment

Runs the recorder and the upload API on one machine:

```text
Browser ──HTTPS──▶ web (Caddy: HTTPS certificate, password gate, recorder files)
                     └─ /api/* ─▶ backend (FastAPI :8080) ─▶ GCS bucket or local volume
```

The Phase 3 worker and Phase 4 alignment are not included; they run later, off the VM.

## Before you start

- A VM with Docker and the Compose plugin (e2-small or larger).
- Firewall rules allowing TCP 80 and 443 (and UDP 443 for HTTP/3).
- A domain whose A record points at the VM's external IP. Caddy needs it to obtain the
  certificate; the browser only allows microphone access over HTTPS.
- For `STORAGE_BACKEND=gcs`: a private bucket, and a service account attached to the VM with
  permission to create, read and delete objects in it. No key file is needed.

## Deploy

```bash
git clone <repo> && cd <repo>/deploy
cp .env.example .env    # then fill in DOMAIN, the password hash and storage settings
docker compose up -d --build
docker compose logs -f
```

Open `https://<DOMAIN>`, enter the shared password, and record one block to confirm the upload
reaches the bucket (or the `recordings` volume).

## Update after code changes

```bash
git pull && docker compose up -d --build
```

`DOMAIN` is compiled into the recorder, so changing it also requires `--build`.

## Security limits

`ENVIRONMENT=local` makes the backend accept the speaker ID the recorder sends. Anyone with the
shared password can upload as any speaker. That is acceptable for pilot testing, not for real
participant data; see "Application configuration" in `../upload_server/docs-cloud-run.md` for the
token verifier the backend expects.
