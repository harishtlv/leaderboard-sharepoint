# 💡 Idea Leaderboard

FastAPI + SQLite backend with HTML frontend for tracking Microsoft Forms idea submissions.

## Setup

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Then open http://localhost:8000

## Connect to SharePoint

In `main.py`, inside `fetch_from_sharepoint()`:

1. Remove the demo data block
2. Uncomment the SharePoint block
3. Fill in the config at the top of the file:

```python
SP_SITE_URL = "https://yourcompany.sharepoint.com/sites/yoursite"
SP_FILE_URL = "/sites/yoursite/Shared Documents/Ideas.xlsx"
SP_USERNAME = "you@company.com"
SP_PASSWORD  = "your_password"
```

4. Rename the column mapping to match your actual Forms question text:
```python
df = df.rename(columns={
    "ID":              "form_id",
    "Name":            "user_name",
    "Account Name":    "account",
    "Your Idea":       "idea_text",
    "Completion time": "submitted_at",
})
```

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /api/leaderboard?week_offset=0` | Weekly top users + accounts |
| `GET /api/stats` | All-time and this-week totals |
| `GET /api/trend?weeks=6` | Weekly idea counts for chart |
| `POST /api/refresh` | Manually trigger SharePoint sync |

## Project Structure

```
idea-leaderboard/
├── main.py           ← FastAPI app + SQLite + poller
├── requirements.txt
├── leaderboard.db    ← auto-created on first run
└── static/
    └── index.html    ← frontend
```
