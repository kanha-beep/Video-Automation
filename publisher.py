from __future__ import annotations

import argparse
import json
import logging
import shutil
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs

from config import get_config
from instagram_uploader import InstagramUploader
from youtube_uploader import YouTubeUploader
from drive_watcher import DriveWatcher

VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v"}


def configure_logging(log_dir: Path):
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(log_dir / "automation.log", encoding="utf-8")],
    )


def load_metadata(video: Path) -> dict:
    sidecar = video.with_suffix(".json")
    if not sidecar.exists():
        return {}
    return json.loads(sidecar.read_text(encoding="utf-8"))


def wait_until_stable(path: Path, seconds: int = 10) -> bool:
    try:
        first = path.stat().st_size
    except FileNotFoundError:
        return False
    time.sleep(seconds)
    try:
        return path.exists() and path.stat().st_size == first and path.stat().st_size > 0
    except FileNotFoundError:
        return False


def read_processed(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_processed(path: Path, records: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def is_due(metadata: dict, cfg) -> bool:
    value = metadata.get("scheduled_at")
    if not value:
        return True
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("scheduled_at must include a timezone offset")
    return datetime.now(timezone.utc) >= dt.astimezone(timezone.utc)


class Publisher:
    def __init__(self, cfg, dry_run: bool = False):
        self.cfg = cfg
        self.processed_file = cfg.data_dir / "processed.json"
        self.records = read_processed(self.processed_file)
        self.youtube = None
        if cfg.youtube_enabled and not dry_run:
            self.youtube = YouTubeUploader(cfg.youtube_privacy, cfg.youtube_category)
        self.instagram = None
        if cfg.instagram_enabled and not dry_run:
            self.instagram = InstagramUploader(cfg.instagram_api_version, cfg.instagram_user_id, cfg.instagram_token, cfg.public_video_base_url, cfg.public_video_token)
        self.dry_run = dry_run
        logging.info("Publisher ready: YouTube=%s Instagram=%s", cfg.youtube_enabled, cfg.instagram_enabled)

    def publish(self, path: Path, dry_run: bool = False, platforms=None):
        logging.info("PUBLISH START: %s", path)
        key = str(path.resolve())
        if key in self.records and not dry_run:
            logging.info("Already processed: %s", path.name)
            return
        metadata = load_metadata(path)
        logging.info("Metadata loaded for %s", path.name)
        if not is_due(metadata, self.cfg):
            logging.info("Waiting for scheduled_at: %s", path.name)
            return
        if not dry_run and not wait_until_stable(path):
            logging.warning("File disappeared or is still changing: %s", path)
            return
        selected_platforms = {str(platform).strip().lower() for platform in platforms} if platforms else None
        logging.info("Platforms selected for %s: %s", path.name, selected_platforms or "all enabled")
        result = {"file": key, "processed_at": datetime.now(timezone.utc).isoformat(), "metadata": metadata}
        try:
            if (selected_platforms is None or "youtube" in selected_platforms) and (self.youtube or (dry_run and self.cfg.youtube_enabled)):
                logging.info("YouTube step started: %s", path.name)
                uploader = self.youtube or YouTubeUploader.__new__(YouTubeUploader)
                if self.youtube is None:
                    uploader.privacy_status = self.cfg.youtube_privacy
                    uploader.category_id = self.cfg.youtube_category
                result["youtube_id"] = uploader.upload(path, metadata, dry_run)
                logging.info("YouTube step finished: %s", result["youtube_id"])
            if (selected_platforms is None or "instagram" in selected_platforms) and (self.instagram or (dry_run and self.cfg.instagram_enabled)):
                logging.info("Instagram step started: %s", path.name)
                uploader = self.instagram or InstagramUploader.__new__(InstagramUploader)
                if self.instagram is None:
                    uploader.base_url = self.cfg.public_video_base_url
                    uploader.public_token = self.cfg.public_video_token
                result["instagram_id"] = uploader.publish(path, metadata, dry_run)
                logging.info("Instagram step finished: %s", result["instagram_id"])
            if not dry_run:
                logging.info("Saving processed record for %s", path.name)
                self.records[key] = result
                write_processed(self.processed_file, self.records)
                destination = self.cfg.processed_dir / path.name
                self.cfg.processed_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(destination))
                sidecar = path.with_suffix(".json")
                if sidecar.exists():
                    shutil.move(str(sidecar), str(self.cfg.processed_dir / sidecar.name))
                logging.info("PUBLISH COMPLETE: moved %s to %s", path.name, destination)
            return result
        except Exception:
            logging.exception("Publishing failed: %s", path)
            if not dry_run:
                self.cfg.failed_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, self.cfg.failed_dir / path.name)
            raise

    def scan(self, dry_run=False):
        self.cfg.watch_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.cfg.watch_dir.iterdir()):
            if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
                self.publish(path, dry_run)

    def watch(self, dry_run=False):
        logging.info("Watching %s", self.cfg.watch_dir.resolve())
        while True:
            self.scan(dry_run)
            time.sleep(self.cfg.poll_seconds)


class MediaHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        cfg = get_config()
        parsed = urlparse(self.path)
        query_token = parse_qs(parsed.query).get("token", [""])[0]
        if cfg.public_video_token and query_token != cfg.public_video_token:
            self.send_error(403)
            return
        prefix = "/media/"
        if not parsed.path.startswith(prefix):
            self.send_error(404)
            return
        name = Path(unquote(parsed.path[len(prefix):])).name
        file_path = cfg.watch_dir / name
        if not file_path.exists() or file_path.suffix.lower() not in VIDEO_EXTENSIONS:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(file_path.stat().st_size))
        self.end_headers()
        with file_path.open("rb") as source:
            shutil.copyfileobj(source, self.wfile)

    def log_message(self, fmt, *args):
        logging.info("public-server " + fmt, *args)


def serve(cfg):
    cfg.watch_dir.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((cfg.public_server_host, cfg.public_server_port), MediaHandler)
    logging.info("Serving %s on %s:%s", cfg.watch_dir.resolve(), cfg.public_server_host, cfg.public_server_port)
    server.serve_forever()


def main():
    cfg = get_config()
    configure_logging(cfg.log_dir)
    parser = argparse.ArgumentParser(description="Antigravity Reel Publisher")
    parser.add_argument("command", choices=["watch", "drive-watch", "scan", "publish", "serve"])
    parser.add_argument("path", nargs="?")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "serve":
        serve(cfg)
        return
    publisher = Publisher(cfg, args.dry_run)
    if args.command == "watch":
        publisher.watch(args.dry_run)
    elif args.command == "drive-watch":
        if args.dry_run:
            logging.info("DRY RUN Drive mode: no Drive OAuth or downloads will be started")
            return
        drive = DriveWatcher(cfg.drive_folder_id, cfg.watch_dir, cfg.data_dir)
        logging.info("Watching Google Drive folder %s", cfg.drive_folder_id)
        while True:
            drive.download_new()
            publisher.scan(False)
            time.sleep(cfg.drive_poll_seconds)
    elif args.command == "scan":
        publisher.scan(args.dry_run)
    elif args.command == "publish":
        if not args.path:
            parser.error("publish requires a video path")
        publisher.publish(Path(args.path), args.dry_run)


if __name__ == "__main__":
    main()
