#!/bin/bash
# Sync organized CAPT recordings from Cloud VM directly into Fulbright University OneDrive

DEST_DIR="$HOME/OneDrive - Fulbright University Vietnam/CAPT_Recordings"
mkdir -p "$DEST_DIR"

# Only attempt sync if host is reachable
if nc -z -w 3 136.85.29.56 22 >/dev/null 2>&1; then
    /usr/bin/rsync -avz --update \
        -e "ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new" \
        thao@136.85.29.56:recordings_organized/ \
        "$DEST_DIR/" >/dev/null 2>&1
fi
