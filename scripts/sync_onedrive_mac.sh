#!/bin/bash
# Copy new CAPT block recordings from the GCS bucket into OneDrive, one folder per speaker:
#   <DEST_DIR>/<speaker_id>/<block_id>_attempt<n>_<recording_id>.wav (+ .json)
# Run every 2 minutes by ~/Library/LaunchAgents/com.capt.onedrive.sync.plist.
# Consent records (CONSENT/) are deliberately not copied.

set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
# Private settings live outside the repo, in ~/.capt_onedrive_sync.env:
#   CAPT_GCLOUD_ACCOUNT="<google account with bucket access>"
#   CAPT_BUCKET="gs://<bucket name>"
CONFIG="$HOME/.capt_onedrive_sync.env"
[ -f "$CONFIG" ] && . "$CONFIG"
if [ -z "${CAPT_GCLOUD_ACCOUNT:-}" ] || [ -z "${CAPT_BUCKET:-}" ]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') ERROR: set CAPT_GCLOUD_ACCOUNT and CAPT_BUCKET in $CONFIG"
    exit 1
fi
# Always use the CAPT account, whatever account gcloud currently has active.
export CLOUDSDK_CORE_ACCOUNT="$CAPT_GCLOUD_ACCOUNT"

BUCKET="$CAPT_BUCKET"
DEST_DIR="$HOME/OneDrive - Fulbright University Vietnam/CAPT_Recordings"
STATE_FILE="$HOME/.capt_onedrive_synced_ids"   # recording IDs already copied
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }

mkdir -p "$DEST_DIR" || { log "ERROR: cannot create $DEST_DIR"; exit 1; }
touch "$STATE_FILE"

if ! listing="$(gcloud storage ls "$BUCKET/RAW_MASTER/*.json" 2>&1)"; then
    case "$listing" in
        *"matched no objects"*|*"One or more URLs matched no objects"*) exit 0 ;;
    esac
    log "ERROR: cannot list bucket: $listing"
    exit 1
fi

copied=0
while IFS= read -r json_url; do
    [ -z "$json_url" ] && continue
    rid="$(basename "$json_url" .json)"
    grep -qxF "$rid" "$STATE_FILE" && continue

    meta="$TMP_DIR/$rid.json"
    gcloud storage cp -q "$json_url" "$meta" || { log "ERROR: download failed: $json_url"; continue; }
    name="$(/usr/bin/python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d["speaker_id"] + "/" + d["block_id"] + "_attempt" + str(d.get("block_attempt_number", 1)) + "_" + d["recording_id"])
' "$meta")" || { log "ERROR: unreadable metadata: $json_url"; continue; }

    mkdir -p "$DEST_DIR/$(dirname "$name")"
    # Write into OneDrive only through gcloud: under launchd, macOS privacy controls block
    # /bin/mv, /bin/cp and /bin/rm inside ~/Library/CloudStorage but allow gcloud to create files.
    # gcloud downloads to a temporary name itself and renames when the download is complete.
    if gcloud storage cp -q "${json_url%.json}.wav" "$DEST_DIR/$name.wav" \
        && gcloud storage cp -q "$json_url" "$DEST_DIR/$name.json"; then
        echo "$rid" >> "$STATE_FILE"
        log "copied $name"
        copied=$((copied + 1))
    else
        log "ERROR: download failed for $rid (will retry next run)"
    fi
done <<< "$listing"

[ "$copied" -gt 0 ] && log "done: $copied new recording(s)"
exit 0
