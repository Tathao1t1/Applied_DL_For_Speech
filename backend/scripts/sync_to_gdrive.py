#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("sync_to_gdrive")

UUID_REGEX = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def export_docker_recordings(deploy_dir: Path, target_dir: Path) -> bool:
    """Copies RAW_MASTER from backend Docker container into target_dir."""
    target_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "docker",
        "compose",
        "-f",
        str(deploy_dir / "docker-compose.yml"),
        "cp",
        "backend:/service/storage/RAW_MASTER/.",
        str(target_dir),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            logger.warning("docker compose cp returned %d: %s", result.returncode, result.stderr.strip())
            return False
        return True
    except Exception as exc:
        logger.warning("Failed to copy from docker: %s", exc)
        return False


def organize_recordings(source_dir: Path, organized_dir: Path) -> int:
    """
    Scans source_dir for .json/.wav pairs and creates speaker-organized
    hardlinks or copies in organized_dir:
    <organized_dir>/<speaker_id>/<block_id>.wav
    <organized_dir>/<speaker_id>/<block_id>.json
    """
    organized_dir.mkdir(parents=True, exist_ok=True)
    count = 0

    for json_file in source_dir.glob("*.json"):
        wav_file = json_file.with_suffix(".wav")
        if not wav_file.is_file():
            continue

        try:
            metadata: dict[str, Any] = json.loads(json_file.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.error("Failed to parse JSON %s: %s", json_file.name, exc)
            continue

        speaker_id = str(metadata.get("speaker_id") or "UNKNOWN_SPEAKER").strip()
        # Clean speaker_id of any invalid folder characters
        speaker_id = re.sub(r"[^\w\-.]", "_", speaker_id)

        block_id = str(metadata.get("block_id") or metadata.get("prompt_id") or json_file.stem).strip()
        block_id = re.sub(r"[^\w\-.]", "_", block_id)

        attempt = metadata.get("block_attempt_number") or metadata.get("attempt_number") or 1
        if isinstance(attempt, int) and attempt > 1:
            base_name = f"{block_id}_attempt{attempt}"
        else:
            base_name = block_id

        speaker_folder = organized_dir / speaker_id
        speaker_folder.mkdir(parents=True, exist_ok=True)

        target_wav = speaker_folder / f"{base_name}.wav"
        target_json = speaker_folder / f"{base_name}.json"

        # Copy or update only if target doesn't exist or size differs
        if not target_wav.exists() or target_wav.stat().st_size != wav_file.stat().st_size:
            shutil.copy2(wav_file, target_wav)
            logger.info("Organized: %s -> %s", wav_file.name, target_wav.relative_to(organized_dir))
            count += 1

        if not target_json.exists() or target_json.stat().st_size != json_file.stat().st_size:
            shutil.copy2(json_file, target_json)

    return count


def sync_to_rclone(organized_dir: Path, remote_dest: str) -> bool:
    """Syncs the organized directory to Google Drive via rclone."""
    cmd = [
        "rclone",
        "copy",
        str(organized_dir),
        remote_dest,
        "--transfers=4",
        "--checkers=8",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            logger.error("rclone copy failed: %s", proc.stderr.strip())
            return False
        logger.info("Successfully synced to %s", remote_dest)
        return True
    except Exception as exc:
        logger.error("rclone execution error: %s", exc)
        return False


def clean_root_uuid_files(remote_dest: str) -> None:
    """Cleans up any raw UUID files that were previously copied to the root of the drive folder."""
    try:
        # List top-level files in remote_dest
        list_cmd = ["rclone", "lsf", "--max-depth=1", remote_dest]
        proc = subprocess.run(list_cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            return

        for line in proc.stdout.splitlines():
            item = line.strip()
            # If item ends with .wav or .json and stem is a UUID:
            stem = item.split(".")[0]
            if (item.endswith(".wav") or item.endswith(".json")) and UUID_REGEX.match(stem):
                delete_cmd = ["rclone", "deletefile", f"{remote_dest.rstrip('/')}/{item}"]
                subprocess.run(delete_cmd, check=False)
                logger.info("Removed legacy raw file from Drive: %s", item)
    except Exception as exc:
        logger.warning("Could not clean legacy UUID files: %s", exc)


def run_sync_cycle(deploy_dir: Path, cache_dir: Path, organized_dir: Path, remote_dest: str) -> None:
    export_docker_recordings(deploy_dir, cache_dir)
    organized_recordings(cache_dir, organized_dir)
    sync_to_rclone(organized_dir, remote_dest)


def parse_args() -> argparse.Namespace:
    home = Path.home()
    default_deploy = home / "Applied_DL_For_Speech" / "deploy"
    default_cache = home / "raw_master_cache"
    default_organized = home / "recordings_organized"

    parser = argparse.ArgumentParser(description="Organize CAPT recordings by speaker and sync to Google Drive.")
    parser.add_argument("--deploy-dir", type=Path, default=default_deploy, help="Path to deploy directory with docker-compose.yml")
    parser.add_argument("--cache-dir", type=Path, default=default_cache, help="Path to cache raw files from docker")
    parser.add_argument("--organized-dir", type=Path, default=default_organized, help="Path to speaker-organized files")
    parser.add_argument("--remote", type=str, default="gdrive:CAPT_Recordings", help="rclone destination")
    parser.add_argument("--clean-legacy", action="store_true", help="Remove legacy UUID files from Drive root")
    parser.add_argument("--interval", type=int, default=0, help="Loop interval in seconds (0 for single run)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.clean_legacy:
        logger.info("Cleaning legacy UUID files from %s...", args.remote)
        clean_root_uuid_files(args.remote)

    if args.interval <= 0:
        logger.info("Running single sync cycle...")
        run_sync_cycle(args.deploy_dir, args.cache_dir, args.organized_dir, args.remote)
        return 0

    logger.info("Starting continuous auto-sync daemon (interval: %ds)...", args.interval)
    while True:
        try:
            run_sync_cycle(args.deploy_dir, args.cache_dir, args.organized_dir, args.remote)
        except Exception as exc:
            logger.error("Error in sync loop: %s", exc)
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
