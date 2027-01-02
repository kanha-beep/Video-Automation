"""Local HTTP bridge for the SM_.1%Growth HTML dashboard.

This is deliberately separate from publisher.py so the Drive automation remains
unchanged. The bridge accepts a multipart video upload and delegates publishing
to the existing Publisher class.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request
from dotenv import load_dotenv

from config import get_config
from publisher import Publisher, configure_logging, load_metadata

load_dotenv()
cfg = get_config()
configure_logging(cfg.log_dir)
log = logging.getLogger(__name__)
app = Flask(__name__)
API_SECRET = os.getenv("LOCAL_API_SECRET", "")


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


def authorized() -> bool:
    if not API_SECRET:
        return True
    return request.headers.get("Authorization", "") == f"Bearer {API_SECRET}"


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name or "video.mp4").name)
    if Path(cleaned).suffix.lower() not in {".mp4", ".mov", ".m4v"}:
        cleaned += ".mp4"
    return cleaned


@app.route("/api/health", methods=["GET", "OPTIONS"])
def health():
    if request.method == "OPTIONS":
        return "", 204
    return jsonify({
        "status": "ok",
        "service": "antigravity-social-automation",
        "youtube_enabled": cfg.youtube_enabled,
        "instagram_enabled": cfg.instagram_enabled,
    })


@app.route("/api/publish", methods=["POST", "OPTIONS"])
def publish():
    if request.method == "OPTIONS":
        return "", 204
    log.info("STEP 1/7: Publish request received")
    if not authorized():
        log.warning("Publish request rejected: unauthorized")
        return jsonify({"error": "Unauthorized"}), 401
    upload = request.files.get("video")
    if upload is None or not upload.filename:
        return jsonify({"error": "Attach a video using the 'video' field"}), 400
    if Path(upload.filename).suffix.lower() not in {".mp4", ".mov", ".m4v"}:
        return jsonify({"error": "Only MP4, MOV and M4V videos are supported"}), 400
    log.info("STEP 2/7: Received video=%s", upload.filename)

    cfg.watch_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"frontend_{stamp}_{safe_filename(upload.filename)}"
    video_path = cfg.watch_dir / filename
    upload.save(video_path)
    upload.close()
    log.info("STEP 3/7: Saved upload to %s", video_path)

    metadata = {
        "title": request.form.get("title") or Path(upload.filename).stem,
        "description": request.form.get("caption", ""),
        "caption": request.form.get("caption", ""),
        "tags": [x.strip() for x in request.form.get("tags", "").split(",") if x.strip()],
    }
    video_path.with_suffix(".json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("STEP 4/7: Saved metadata sidecar %s", video_path.with_suffix('.json'))
    try:
        requested_platforms = [
            item.strip().lower()
            for item in request.form.get("platforms", "").split(",")
            if item.strip()
        ]
        log.info("STEP 5/7: Selected platforms=%s", requested_platforms or "all enabled")
        log.info("STEP 6/7: Starting publisher")
        result = Publisher(cfg).publish(video_path, platforms=requested_platforms or None)
        completed = []
        if result and result.get("youtube_id"):
            completed.append("YouTube")
        if result and result.get("instagram_id"):
            completed.append("Instagram")
        log.info("STEP 7/7: Publishing completed successfully for %s (%s)", filename, completed or "no platform result")
        return jsonify({"status": "published", "file": filename, "platforms_completed": completed, "message": "Published to enabled platforms"}), 200
    except Exception as exc:
        log.exception("Frontend publish failed")
        return jsonify({"status": "failed", "error": str(exc), "file": filename}), 500


if __name__ == "__main__":
    port = int(os.getenv("API_BRIDGE_PORT", "8787"))
    log.info("Starting local frontend API bridge on http://127.0.0.1:%s", port)
    app.run(host="127.0.0.1", port=port, debug=False)
