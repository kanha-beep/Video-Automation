import logging
import time
from pathlib import Path
from urllib.parse import quote

import requests

log = logging.getLogger(__name__)


class InstagramUploader:
    def __init__(self, api_version: str, user_id: str, access_token: str, base_url: str, public_token: str):
        if not user_id or not access_token or not base_url:
            raise ValueError("Instagram requires INSTAGRAM_USER_ID, INSTAGRAM_ACCESS_TOKEN and PUBLIC_VIDEO_BASE_URL")
        self.base = f"https://graph.instagram.com/{api_version.lstrip('v') if api_version.startswith('v') else api_version}"
        self.user_id = user_id
        self.token = access_token
        self.base_url = base_url.rstrip("/")
        self.public_token = public_token

    def _video_url(self, path: Path) -> str:
        token = f"?token={quote(self.public_token)}" if self.public_token else ""
        return f"{self.base_url}/media/{quote(path.name)}{token}"

    def publish(self, path: Path, metadata: dict, dry_run: bool = False) -> str:
        caption = metadata.get("caption") or metadata.get("description") or path.stem
        if dry_run:
            log.info("DRY RUN Instagram: %s", f"{self.base_url}/media/{path.name}")
            return "dry-run-instagram"
        video_url = self._video_url(path)
        create = requests.post(
            f"{self.base}/{self.user_id}/media",
            data={"media_type": "REELS", "video_url": video_url, "caption": caption, "access_token": self.token},
            timeout=60,
        )
        create.raise_for_status()
        container_id = create.json()["id"]
        deadline = time.time() + 900
        while time.time() < deadline:
            status = requests.get(
                f"{self.base}/{container_id}",
                params={"fields": "status_code,status", "access_token": self.token},
                timeout=30,
            )
            status.raise_for_status()
            payload = status.json()
            code = payload.get("status_code")
            if code == "FINISHED":
                break
            if code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Instagram container failed: {payload}")
            time.sleep(10)
        else:
            raise TimeoutError("Instagram container did not finish within 15 minutes")
        publish = requests.post(
            f"{self.base}/{self.user_id}/media_publish",
            data={"creation_id": container_id, "access_token": self.token},
            timeout=60,
        )
        publish.raise_for_status()
        media_id = publish.json()["id"]
        log.info("Instagram Reel published: %s", media_id)
        return media_id
