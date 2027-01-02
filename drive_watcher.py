from __future__ import annotations

import json
import logging
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
VIDEO_MIME_TYPES = {"video/mp4", "video/quicktime", "video/x-m4v"}
log = logging.getLogger(__name__)


class DriveWatcher:
    def __init__(self, folder_id: str, watch_dir: Path, data_dir: Path):
        if not folder_id:
            raise ValueError("DRIVE_FOLDER_ID is required")
        self.folder_id = folder_id
        self.watch_dir = watch_dir
        self.state_file = data_dir / "drive_seen.json"
        self.service = self._service()
        self.seen = self._read_state()

    def _service(self):
        token_file = Path("drive_token.json")
        creds = None
        if token_file.exists():
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not Path("client_secrets.json").exists():
                    raise FileNotFoundError("client_secrets.json is required for Google Drive OAuth")
                flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
                creds = flow.run_local_server(port=0)
            token_file.write_text(creds.to_json(), encoding="utf-8")
        return build("drive", "v3", credentials=creds)

    def _read_state(self) -> set[str]:
        if not self.state_file.exists():
            return set()
        return set(json.loads(self.state_file.read_text(encoding="utf-8")))

    def _write_state(self):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(sorted(self.seen), indent=2), encoding="utf-8")

    def download_new(self) -> list[Path]:
        log.info("DRIVE STEP 1: Checking folder %s for new videos", self.folder_id)
        query = (
            f"'{self.folder_id}' in parents and trashed = false "
            "and mimeType != 'application/vnd.google-apps.folder'"
        )
        response = self.service.files().list(
            q=query,
            fields="files(id,name,mimeType,size,modifiedTime,capabilities)",
            orderBy="modifiedTime asc",
            pageSize=100,
        ).execute()
        self.watch_dir.mkdir(parents=True, exist_ok=True)
        downloaded = []
        for item in response.get("files", []):
            file_id = item["id"]
            name = item.get("name", "")
            if file_id in self.seen or item.get("mimeType") not in VIDEO_MIME_TYPES:
                continue
            destination = self.watch_dir / Path(name).name
            log.info("Downloading Drive video: %s", name)
            request = self.service.files().get_media(fileId=file_id)
            with destination.open("wb") as handle:
                downloader = MediaIoBaseDownload(handle, request, chunksize=10 * 1024 * 1024)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
            log.info("DRIVE STEP 2: Download complete: %s", destination)
            self.seen.add(file_id)
            downloaded.append(destination)
        if downloaded:
            self._write_state()
            log.info("DRIVE STEP 3: Recorded %s downloaded video(s)", len(downloaded))
        else:
            log.info("DRIVE STEP 2: No new videos found")
        return downloaded
