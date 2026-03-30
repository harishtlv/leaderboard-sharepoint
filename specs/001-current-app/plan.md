# Technical Plan: Current Application

## Scope

The application ingests Microsoft Forms export data from the newest Excel file in a local drop folder, stores normalized idea submissions in SQLite, calculates weekly leaderboard and trend aggregates, and serves a static dashboard plus JSON API endpoints for viewing and refreshing the data.

## Architecture Overview

### Backend

- Framework: FastAPI
- Storage: SQLite via the standard `sqlite3` module
- Data ingestion: pandas plus openpyxl-backed Excel parsing
- Background work: a daemon thread running an infinite polling loop
- Static hosting: FastAPI serves `static/index.html` and `/static`

### Frontend

- Delivery model: one static HTML page
- Styling: inline CSS
- Interaction layer: inline vanilla JavaScript using `fetch`
- Rendering model: client-side DOM updates after API calls

## Current Components

### Configuration

Top-level constants in `main.py` define:

- database path
- poll interval
- Excel drop folder
- filename glob
- source-column mapping

These values are currently code-configured rather than environment-configured.

### Database schema

The app initializes a single `ideas` table with a unique constraint on `form_id` and indexes for `submitted_at`, `user_name`, and `account`.

Current normalized fields:

| Field | Type | Notes |
|---|---|---|
| `id` | integer primary key | internal surrogate key |
| `form_id` | text unique | deduplication key from Microsoft Forms export |
| `user_name` | text not null | contributor display name |
| `account` | text not null | account label used in ranking |
| `idea_text` | text nullable | optional idea content |
| `submitted_at` | datetime not null | submission timestamp used for weekly grouping |

### Ingestion pipeline

Current sync flow:

1. Resolve the newest workbook in the configured folder.
2. Read it with `pandas.read_excel`.
3. Drop entirely empty rows.
4. Rename source headers to normalized field names.
5. Validate required normalized columns.
6. Add `idea_text` if absent.
7. Restrict to the normalized field set.
8. Deduplicate rows by `form_id`.
9. Trim strings and coerce timestamps.
10. Drop invalid required rows.
11. Insert with `INSERT OR IGNORE` into SQLite.

This design makes repeated imports idempotent as long as `form_id` remains stable.

### Polling model

The app performs an immediate refresh during startup and then launches a daemon thread that calls the sync function in an endless loop with `time.sleep(POLL_INTERVAL)`.

This is simple and operationally cheap, but it means:

- refresh scheduling is tied to the API process lifetime
- there is no external job coordination
- there is no file-level processing state beyond the unique database key

### Aggregation logic

Weekly ranges are computed in application code using Monday as week start and Sunday as week end. All leaderboard and trend queries filter by `DATE(submitted_at)` between those boundaries.

Current endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /api/leaderboard` | returns week range, total ideas, top users, top accounts |
| `GET /api/stats` | returns all-time count, current-week count, and max submitted time |
| `GET /api/trend` | returns weekly counts over a requested lookback window |
| `POST /api/refresh` | runs the sync function immediately |
| `GET /` | serves dashboard HTML |

## Frontend Rendering Model

The frontend calls:

- `/api/leaderboard?week_offset=<n>`
- `/api/stats`
- `/api/trend?weeks=6`

It renders:

- four summary cards
- two ranking boards with medal treatment for the top three
- a simple bar chart for weekly trend
- previous and next week navigation
- a manual refresh button
- a five-minute client-side auto-refresh loop

The UI assumes same-origin API access and does not include route-based navigation or application state beyond a single `weekOffset` variable.

## Operational Assumptions

- Power Automate or an equivalent process drops Excel files into the configured folder.
- Source workbook headers match or can be mapped by the configured column map.
- `form_id` values are stable and unique across exports.
- The latest modified workbook is the correct workbook to process.
- SQLite is sufficient for the expected traffic and dataset size.

## Known Limitations

- The sync entrypoint is still named `fetch_from_sharepoint()`, which no longer matches behavior.
- Config is hard-coded instead of externalized.
- The app tracks the latest submission time, not the latest refresh execution time.
- A malformed newest workbook can block ingestion of older valid files until a newer valid file appears.
- The frontend handles API failures quietly with minimal user-facing feedback.
- There are no automated tests in the current repo.
- There is no concurrency control beyond SQLite uniqueness and the single background thread.

## Verification

To validate the current app state after changes:

- Python syntax should compile cleanly.
- The app should start and create `leaderboard.db` if missing.
- Dropping a valid workbook into the source folder should update rankings after refresh.
- Re-running refresh against the same workbook should not duplicate records.
- Week navigation should update leaderboard data without changing trend or all-time stats logic.
