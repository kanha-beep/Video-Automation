from pathlib import Path
import json
import logging
import time
from datetime import datetime, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
log = logging.getLogger(__name__)


class YouTubeUploader:
    def __init__(self, privacy_status: str = "private", category_id: str = "22"):
        self.privacy_status = privacy_status
        self.category_id = category_id
        self.service = self._service()

    def _service(self):
        token_file = Path("token.json")
        creds = None
        if token_file.exists():
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not Path("client_secrets.json").exists():
                    raise FileNotFoundError("client_secrets.json is required for YouTube OAuth")
                flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
                creds = flow.run_local_server(port=0)
            token_file.write_text(creds.to_json(), encoding="utf-8")
        return build("youtube", "v3", credentials=creds)

    def upload(self, path: Path, metadata: dict, dry_run: bool = False) -> str:
        log.info("YouTube upload preparing: %s", path.name)
        title = metadata.get("title") or path.stem
        description = metadata.get("description", "")
        tags = metadata.get("tags", [])
        body = {
            "snippet": {
                "title": title[:100],
                "description": description,
                "tags": tags,
                "categoryId": str(self.category_id),
            },
            "status": {"privacyStatus": self.privacy_status},
        }
        scheduled_at = metadata.get("youtube_scheduled_at")
        if scheduled_at:
            dt = datetime.fromisoformat(scheduled_at)
            if dt.tzinfo is None:
                raise ValueError("youtube_scheduled_at must include a timezone offset")
            body["status"]["privacyStatus"] = "private"
            body["status"]["publishAt"] = dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        if dry_run:
            log.info("DRY RUN YouTube: %s", json.dumps(body, ensure_ascii=False))
            return "dry-run-youtube"
        request = self.service.videos().insert(
            part="snippet,status",
            body=body,
            media_body=MediaFileUpload(str(path), chunksize=-1, resumable=True),
        )
        log.info("YouTube upload request created: %s", path.name)
        response = None
        retries = 0
        while response is None:
            try:
                _, response = request.next_chunk()
                retries = 0
            except Exception as exc:
                retries += 1
                if retries > 3:
                    raise
                delay = 2 ** retries
                log.warning("YouTube upload connection interrupted (%s); retrying in %ss", exc, delay)
                time.sleep(delay)
        video_id = response["id"]
        log.info("YouTube upload complete: https://youtu.be/%s", video_id)
        return video_id
