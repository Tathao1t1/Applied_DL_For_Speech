# Researcher-first staging deployment contract

Status: proposed implementation contract. This is not a live deployment and does not authorize
student recruitment. The first participants are research-team members using designated test audio.
The staging path should exercise the same capture, validation, identity, session, and storage
boundaries intended for later collection.

## Target architecture

```text
Researcher browser on HTTPS static host
  -> short-lived, session-bound upload credential
  -> authenticated API edge
  -> FastAPI ingestion service on Cloud Run
  -> private Cloud Storage staging and immutable raw-master objects
  -> server-owned Firestore session ledger and researcher-only inspection/export
```

The research computer and Google Drive for Desktop are not part of this path. Any later Drive
copy is an asynchronous, access-controlled export from accepted cloud masters, not the upload
acknowledgement condition. Phase 3/4 processing remains private and is not called by the browser.

## Implementation gates, in dependency order

1. **Identity and authorization.** Add a real production `TokenVerifier`; the current rejecting
   default must remain the fallback. A trusted issuance flow gives each researcher a short-lived
   credential whose subject is an opaque speaker ID and whose scope is `recording:upload`. The
   browser sends it as a bearer token. No shared secret or service-account key is built into
   JavaScript. Reject expired, malformed, wrong-scope, and wrong-session credentials.
2. **Server-owned sessions.** Use a private Firestore collection to store session ID, assigned
   registry version, authorized speaker,
   expected block, accepted block attempts, and completion in a durable session ledger. Add a
   status endpoint so a returning browser can resume at the first unaccepted block. Do not
   reconstruct session status from browser memory or from raw-master filenames.
3. **Idempotent accepted-block transition.** Bind the retry key to the authenticated subject,
   session, block, attempt, and payload digest. A byte-identical retry returns the original
   accepted result; a different payload with the same key is a conflict. Advance the session
   only after the WAV/JSON pair is durably committed. Firestore and Cloud Storage do not share
   a transaction, so add reconciliation for a crash between master commit and ledger update.
   Provide a status lookup for the case in which the commit succeeds but the `201` response is
   lost.
4. **Recover the pending upload.** Save a completed, not-yet-accepted WAV and its metadata in
   browser durable storage before starting the upload. Restore it after a reload and remove it
   only after server confirmation. An interrupted active recording may be discarded and
   re-recorded; an already accepted block must never need re-recording.
5. **Upload-size strategy.** A 130-second mono Float32 WAV is about 25 MB at 48 kHz and 50 MB at
   96 kHz. The current Cloud Run HTTP/1 request path cannot be assumed to accept the latter.
   Use a backend-initiated Cloud Storage resumable session restricted to one private staging
   object. Treat its session URI as a temporary bearer credential: never log it, expose it to
   another user, or use it as proof of an accepted master. The browser uploads in resumable
   chunks; a separate authenticated finalize request makes the backend validate the complete
   object and commit the immutable pair. Never resample the native master merely to fit an
   upload limit.
6. **Cloud configuration.** Use an approved region, a private test bucket with public-access
   prevention, least-privilege service identities, an exact HTTPS CORS origin, restricted logs,
   a budget alert, and a documented test-data retention/deletion procedure. Keep staging data
   separate from later participant data.
7. **Real-device acceptance test.** Run all six blocks on supported desktop, iOS, and Android
   devices. Test microphone denial, phone sleep/backgrounding, weak/offline Wi-Fi, response loss,
   duplicate retry, browser reload, expired credentials, and a high-rate microphone.

## Acceptance evidence for one complete test session

- Six server-authorized blocks, `BLK_001` through `BLK_006`, using the pinned 60-prompt registry.
- Six accepted native Float32 mono WAV/JSON pairs in the private bucket; each WAV duration and
  SHA-256 verified against its accepted metadata.
- No extra master from a duplicate retry and no block advance from a failed upload.
- A page reload after Block 2 resumes at Block 3; a page reload during a pending upload restores
  that same block without a second recording.
- An invalid/expired credential cannot upload or read recordings.
- A researcher can audit success/failure without exposing names, tokens, raw audio, or IP
  addresses in application logs.

## Existing code versus work remaining

The existing browser captures six deterministic blocks and retries a failed upload while the
page remains open. The backend validates the WAV and JSON, calculates SHA-256, supports private
Cloud Storage, and records an idempotency marker. However, production token verification is not
configured, the browser sends no bearer token, sessions are held in browser memory, the pending
WAV is not reload-safe, and the existing idempotency marker does not validate payload equality.
These gaps must be closed before the staging environment is considered end-to-end reliable.

## Inputs needed to execute a cloud deployment

- Institution-approved Google Cloud project and billing owner.
- Approved data region and the test-data retention period.
- Researcher identity/credential issuer and the list of pilot testers.
- Public staging hostname or acceptance of a provider-issued HTTPS hostname.
- Confirmation that Firestore and Cloud Storage resumable uploads are institutionally permitted.

Until these inputs and gates are complete, a publicly hosted mock frontend is only a UI preview,
not a successful recording-pipeline pilot.
