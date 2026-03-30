# Feature Spec: Idea Leaderboard Application

## Summary

The current application is a local-first idea leaderboard system built with FastAPI, SQLite, and a static HTML dashboard. It ingests Microsoft Forms export data from the newest Excel file in a configured drop folder, stores normalized idea submissions in SQLite, and exposes weekly leaderboard, stats, trend, and manual refresh endpoints consumed by the browser UI.

## Product Intent

The system gives teams a lightweight way to visualize idea-submission activity by contributor and by account. It favors operational simplicity over a complex admin workflow: source files are dropped into a folder, the backend polls for updates, and the dashboard reflects the latest aggregated results.

## Users

### Operations user

An operator or automation flow places `.xlsx` exports into the configured drop folder and expects the backend to ingest them automatically without manual data-entry work.

### Dashboard viewer

A team member opens the web app to see current-week rankings, historical weekly trend counts, and summary stats without needing direct database or Excel access.

## Functional Scope

### Data ingestion

- The app must watch a configured local folder for Excel workbooks.
- The app must consider only files matching the configured Excel glob.
- If multiple matching files exist, the app must read the most recently modified one.
- The app must parse workbook data with pandas.
- The app must rename workbook headers through a configurable column map.
- The app must require the normalized fields `form_id`, `user_name`, `account`, and `submitted_at`.
- The app must treat `idea_text` as optional.
- The app must drop empty rows, trim text fields, normalize timestamps, and discard invalid required rows.
- The app must deduplicate repeated rows inside the workbook by `form_id`, keeping the last one.
- The app must insert rows into SQLite with idempotent behavior so previously imported ideas are not duplicated.

### Persistence

- The app must store ideas in a local SQLite database named `leaderboard.db`.
- Each idea record must include:
  - a unique `form_id`
  - `user_name`
  - `account`
  - optional `idea_text`
  - `submitted_at`
- The app must support repeated refreshes against the same source file without inflating counts.

### Background refresh

- On application startup, the app must initialize the database schema.
- On application startup, the app must perform an immediate sync attempt.
- The app must start a background polling loop after startup.
- The poller must repeat refresh attempts at the configured interval.
- The system must continue running if a poll attempt fails.

### API behavior

- `GET /api/leaderboard` must return weekly totals and top rankings for users and accounts.
- `GET /api/leaderboard` must support a `week_offset` parameter where `0` means the current week and negative values mean prior weeks.
- `GET /api/leaderboard` must support a `top` parameter to limit result size.
- `GET /api/stats` must return all-time idea count, current-week idea count, and most recent synced submission time.
- `GET /api/trend` must return weekly idea counts for a configurable number of weeks ending with the current week.
- `POST /api/refresh` must trigger the same ingestion path used by startup and the background poller.

### Aggregation rules

- Weekly calculations must use Monday through Sunday boundaries.
- Leaderboard totals must count ideas whose `submitted_at` date falls within the requested week.
- User rankings must group by `user_name`.
- Account rankings must group by `account`.
- Trend data must return one count per week start date.

### Frontend behavior

- The root route `/` must serve a static dashboard page.
- The frontend must load leaderboard, stats, and trend data from same-origin API endpoints.
- The dashboard must render:
  - current-week total ideas
  - all-time total ideas
  - top user for the selected week
  - top account for the selected week
  - ranked contributor list
  - ranked account list
  - six-week trend bar chart
  - last-sync time
- The dashboard must support navigating to previous weeks and returning to the current week.
- The dashboard must allow a manual refresh action that triggers backend ingestion and then reloads visible data.
- The dashboard must auto-refresh its displayed data every five minutes.

## Non-Goals

- Authentication or authorization.
- Direct editing of ideas from the UI.
- Multi-tenant separation.
- Database migrations beyond schema initialization in application code.
- Administrative file-management features such as archiving or deleting processed workbooks.
- Real-time push updates over websockets.

## Constraints

- The backend runs as a single FastAPI process with an in-process polling thread.
- The database is SQLite, not a remote relational store.
- The UI is a single static HTML file with inline CSS and JavaScript.
- Cross-origin requests are broadly allowed through permissive CORS configuration.
- Current ingestion is limited to `.xlsx` files.

## Failure Handling

- Missing drop folder must be logged and skipped without crashing the app.
- Empty drop folder must be logged and skipped without crashing the app.
- Missing required workbook headers must fail the refresh attempt and be logged.
- Invalid timestamps or empty required fields must be dropped before insertion.
- Refresh errors must be logged while leaving the API process alive.

## Success Criteria

- A newly dropped workbook is reflected in the leaderboard after the next refresh cycle or manual refresh.
- Re-reading the same workbook does not create duplicate idea records.
- Weekly leaderboard and trend results remain queryable even when no new workbook is available.
- A browser user can view stats, rankings, and recent trend data without any manual data import step.
