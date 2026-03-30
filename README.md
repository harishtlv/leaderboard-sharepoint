# Idea Leaderboard

FastAPI + SQLite backend with HTML frontend for tracking Microsoft Forms idea submissions.

## Local Setup

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Then open http://localhost:8000

## Runtime Configuration

The backend reads these environment variables at startup:

```bash
DB_PATH=./leaderboard.db
POLL_INTERVAL=3600
EXCEL_DROP_FOLDER=./excel_drop
EXCEL_FILE_GLOB=*.xlsx
MIN_FILE_AGE_SECONDS=120
```

Relative paths are resolved from the project root.

## Docker Compose

1. Copy `.env.example` to `.env` if you want to override defaults.
2. Make sure the host folders in `.env` exist. With the Linux example values, create:
   - `/srv/idea-leaderboard/data`
   - `/srv/idea-leaderboard/excel_drop`
3. Start the backend:

```bash
docker compose up --build -d
```

Then open http://localhost:8000

Default container mapping:

- backend API: `http://localhost:8000`
- database inside container: `/app/data/leaderboard.db`
- Excel drop folder inside container: `/app/excel_drop`

Recommended Linux host folders:

- `/srv/idea-leaderboard/data`
- `/srv/idea-leaderboard/excel_drop`

If you want those exact locations, set them in `.env`:

```bash
HOST_DATA_DIR=/srv/idea-leaderboard/data
HOST_EXCEL_DROP_DIR=/srv/idea-leaderboard/excel_drop
```

On Linux, make sure the host directories exist before starting Compose and that the process writing Excel files and the Docker runtime can both access them.

## Excel Drop Folder Workflow

Power Automate should place exported Excel files into the app's drop folder. On startup and every polling interval, the app reads the newest `.xlsx` file from that folder and inserts only unseen responses into SQLite.

The container reads from the bind-mounted host folder. Power Automate does not write into Docker directly.
The backend skips files modified more recently than `MIN_FILE_AGE_SECONDS` so it does not read a workbook while it is still being written.

If your Excel headers differ, update the column mapping:

```python
EXCEL_COLUMN_MAP = {
    "ID": "form_id",
    "Name": "user_name",
    "Account Name": "account",
    "Your Idea": "idea_text",
    "Completion time": "submitted_at",
}
```

Required mapped fields are `form_id`, `user_name`, `account`, and `submitted_at`. `idea_text` is optional.

## Power Automate Notes

For a Linux-hosted Docker deployment, the practical setup is:

1. Have Power Automate or an intermediate process upload the workbook over SFTP into the Linux host folder.
2. Save the Excel file into the host folder exposed at `HOST_EXCEL_DROP_DIR`.
3. Bind-mount the same host folder into the backend container as `EXCEL_DROP_FOLDER`.

Challenges to expect:

- The SFTP user must have write permission to the Linux host folder.
- Docker must also be allowed to read the same folder.
- File ownership and permissions must let the container process read uploaded files after transfer.
- If the flow writes the `.xlsx` slowly, the backend may try to read it before the file is complete. `MIN_FILE_AGE_SECONDS` reduces this risk by delaying processing of very recent files.
- If the file source becomes unreliable, a backend upload endpoint or cloud storage pull is usually more robust than direct filesystem drops.

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /api/leaderboard?week_offset=0` | Weekly top users + accounts |
| `GET /api/stats` | All-time and this-week totals |
| `GET /api/trend?weeks=6` | Weekly idea counts for chart |
| `POST /api/refresh` | Manually trigger Excel sync |

## Project Structure

```
idea-leaderboard/
├── Dockerfile
├── docker-compose.yml
├── main.py           ← FastAPI app + SQLite + poller
├── requirements.txt
├── data/             ← host-mounted SQLite storage
├── excel_drop/       ← host-mounted Excel drop folder
└── static/
    └── index.html    ← frontend
```
