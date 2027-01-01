from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()


def as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    watch_dir: Path
    processed_dir: Path
    failed_dir: Path
    data_dir: Path
    log_dir: Path
    timezone: str
    poll_seconds: int
    youtube_enabled: bool
    youtube_privacy: str
    youtube_category: str
    instagram_enabled: bool
    instagram_api_version: str
    instagram_token: str
    instagram_user_id: str
    public_video_base_url: str
    public_video_token: str
    public_server_host: str
    public_server_port: int
    drive_enabled: bool
    drive_folder_id: str
    drive_poll_seconds: int


def get_config() -> Config:
    return Config(
        watch_dir=Path(os.getenv("WATCH_DIR", "output/reels")),
        processed_dir=Path(os.getenv("PROCESSED_DIR", "processed")),
        failed_dir=Path(os.getenv("FAILED_DIR", "failed")),
        data_dir=Path(os.getenv("DATA_DIR", "data")),
        log_dir=Path(os.getenv("LOG_DIR", "logs")),
        timezone=os.getenv("TIMEZONE", "Asia/Kolkata"),
        poll_seconds=int(os.getenv("POLL_SECONDS", "10")),
        youtube_enabled=as_bool(os.getenv("YOUTUBE_ENABLED"), True),
        youtube_privacy=os.getenv("YOUTUBE_PRIVACY_STATUS", "private"),
        youtube_category=os.getenv("YOUTUBE_CATEGORY_ID", "22"),
        instagram_enabled=as_bool(os.getenv("INSTAGRAM_ENABLED"), False),
        instagram_api_version=os.getenv("INSTAGRAM_API_VERSION", "v27.0"),
        instagram_token=os.getenv("INSTAGRAM_ACCESS_TOKEN", ""),
        instagram_user_id=os.getenv("INSTAGRAM_USER_ID", ""),
        public_video_base_url=os.getenv("PUBLIC_VIDEO_BASE_URL", "").rstrip("/"),
        public_video_token=os.getenv("PUBLIC_VIDEO_TOKEN", ""),
        public_server_host=os.getenv("PUBLIC_SERVER_HOST", "0.0.0.0"),
        public_server_port=int(os.getenv("PUBLIC_SERVER_PORT", "8765")),
        drive_enabled=as_bool(os.getenv("DRIVE_ENABLED"), False),
        drive_folder_id=os.getenv("DRIVE_FOLDER_ID", ""),
        drive_poll_seconds=int(os.getenv("DRIVE_POLL_SECONDS", "30")),
    )
