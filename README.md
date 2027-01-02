# Antigravity Reel Publisher

A local, terminal-only Python worker that watches a folder for videos exported by Google Antigravity and publishes them to YouTube and Instagram using official APIs.

## What this does

1. Antigravity saves an MP4 into a specific Google Drive folder.
2. The worker polls that Drive folder and downloads new videos into `output/reels`.
3. The worker waits until the file is fully written.
4. It uploads to YouTube through YouTube Data API v3.
5. It publishes to Instagram through Meta's Instagram Graph API.
6. It records IDs in `data/processed.json` and moves completed files to `processed`.

This does not increase Antigravity's free generation quota. It automates publishing after Antigravity has created the video.

## API cost

The YouTube Data API and Meta Instagram publishing API do not require a paid subscription for your own accounts. YouTube uses a free project quota; the default video-upload bucket is 100 uploads/day. Meta may require app/account permissions and review, but there is no per-Reel API charge. Hosting a public video URL for Instagram can be free with a local HTTPS tunnel, but tunnel uptime and provider limits are separate from API cost.

## Antigravity scheduling behavior

- `/schedule` is conversation-scoped. It wakes the current conversation and requires the Antigravity app/session and computer to remain available.
- `/automation` creates a recurring background automation. In the local app it persists as a sidecar; cloud automations require a paid/eligible hosted-agent plan.
- Antigravity schedules are approximate, not guaranteed to fire on the exact minute.
- Unattended runs deny actions that normally require approval, so test the automation and permissions first.

For this publisher, use the Python worker's scheduling metadata for local publishing times. Antigravity only needs to create the finished MP4 in the Drive folder.

## Setup

### 1. Install

PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
New-Item -ItemType Directory -Force output\reels, processed, failed, data, logs
```

### 2. YouTube

1. Create/select a Google Cloud project.
2. Enable **YouTube Data API v3**.
3. Create an OAuth client ID of type **Desktop app**.
4. Download the JSON file as `client_secrets.json` in this folder.
5. Set `YOUTUBE_PRIVACY_STATUS=private` for the first test.

The first run opens Google's OAuth consent screen and saves `token.json`. The token is local and should not be committed.

### 3. Google Drive

1. Enable **Google Drive API** in the same Google Cloud project.
2. Copy the folder ID from the Drive URL: `https://drive.google.com/drive/folders/FOLDER_ID`.
3. Set `DRIVE_FOLDER_ID` in `.env`.
4. The first Drive run opens OAuth and saves `drive_token.json`.

The Drive scope is read-only. The worker downloads new video files; it does not delete or move anything in Drive.

### 4. Instagram

Use an Instagram **Professional** account (Business or Creator). Create a Meta developer app and configure Instagram Login or the Facebook Login route. Request the publishing permission supported by the route you choose, then put the resulting long-lived access token and Instagram user ID in `.env`.

Instagram's Reel container API fetches the video from an HTTPS `video_url`; `localhost` is not reachable by Meta. Choose one:

- Put videos in a public HTTPS object store and set `PUBLIC_VIDEO_BASE_URL` to its URL.
- Or run a free HTTPS tunnel such as Cloudflare Tunnel to this local server and set `PUBLIC_VIDEO_BASE_URL` to the tunnel URL.

The included server exposes only files in `output/reels` and uses a random public token in the URL. Do not expose the whole project directory.

### 5. Configure `.env`

```env
WATCH_DIR=output/reels
PROCESSED_DIR=processed
FAILED_DIR=failed
DATA_DIR=data
LOG_DIR=logs
TIMEZONE=Asia/Kolkata
POLL_SECONDS=10

DRIVE_ENABLED=true
DRIVE_FOLDER_ID=your_google_drive_folder_id
DRIVE_POLL_SECONDS=30

YOUTUBE_ENABLED=true
YOUTUBE_PRIVACY_STATUS=private
YOUTUBE_CATEGORY_ID=22

INSTAGRAM_ENABLED=false
INSTAGRAM_API_VERSION=v23.0
INSTAGRAM_ACCESS_TOKEN=
INSTAGRAM_USER_ID=
PUBLIC_VIDEO_BASE_URL=
PUBLIC_VIDEO_TOKEN=
PUBLIC_SERVER_HOST=0.0.0.0
PUBLIC_SERVER_PORT=8765
```

Generate a token with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set the same value in `.env` and in the URL/tunnel configuration if you use one.

### 6. Metadata and scheduling

For `output/reels/my-reel.mp4`, create `output/reels/my-reel.json`:

```json
{
  "title": "My Reel title",
  "description": "Description for both platforms",
  "tags": ["shorts", "reels"],
  "caption": "Instagram caption #reels",
  "scheduled_at": "2027-01-01T20:00:00+05:30",
  "youtube_scheduled_at": "2027-01-01T20:00:00+05:30"
}
```

If `scheduled_at` is omitted, the worker publishes immediately. `youtube_scheduled_at` uses YouTube's native scheduled publish. Instagram has no equivalent scheduling field in this flow, so the worker waits locally and publishes at `scheduled_at`.

### 7. Run

Start the public file server in one terminal if Instagram is enabled:

```powershell
python publisher.py serve
```

Expose port 8765 through your HTTPS tunnel, then start the worker in another terminal:

```powershell
python publisher.py watch
```

For the Antigravity-to-Drive workflow, run:

```powershell
python publisher.py drive-watch
```

Test without uploading:

```powershell
python publisher.py scan --dry-run
```

Publish one file manually:

```powershell
python publisher.py publish output\reels\my-reel.mp4
```

## Important limitations

- The computer and worker must remain running for local Instagram scheduling.
- Do not use Selenium, password automation, or unofficial Instagram endpoints.
- Never commit `.env`, `client_secrets.json`, or `token.json`.
- Keep the first YouTube test private and Instagram disabled until OAuth and the public URL have been verified.

## Frontend upload mode

The included `SM_.1%Growth.html` dashboard can send a local video file to the backend bridge without changing the Drive automation.

Start the bridge:

```powershell
python api_bridge.py
```

Open `SM_.1%Growth.html` in a browser. In **Settings**, enter:

```text
Backend URL: http://127.0.0.1:8787
Admin API Secret Key: change-this-local-secret
```

Click **Save Config**, then **Test Connection**. Use **New Post**, select **All connected platforms**, choose a video, and click **Send to Live Backend**. The bridge saves the upload in `output/reels` and reuses the existing enabled YouTube/Instagram publishers. The current bridge publishes immediately; the Drive watcher remains a separate continuous automation.
"# Video-Automation" 
