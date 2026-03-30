# Tasks: Current App

## Phase 1: Ingestion Reliability

- Rename `fetch_from_sharepoint()` to match the actual Excel-based ingestion behavior.
- Add protection against partially written or locked Excel files in the drop folder.
- Improve handling when the newest workbook is malformed so one bad file does not block processing indefinitely.
- Add clearer logging for skipped rows, missing headers, and failed refresh attempts.

## Phase 2: Configuration and Operations

- Move folder path, poll interval, file pattern, and column mapping into environment-based configuration.
- Add startup validation for required configuration values.
- Track refresh execution metadata separately from the latest submission timestamp.
- Decide whether processed-file auditing or archival is needed for operations.

## Phase 3: Test Coverage

- Add unit tests for workbook normalization and required-column validation.
- Add tests for newest-file selection and duplicate handling.
- Add API tests for leaderboard, stats, trend, and manual refresh behavior.
- Add regression coverage for week boundary calculations.

## Phase 4: Frontend Hardening

- Show user-visible error states when API requests fail.
- Improve refresh feedback so users can distinguish successful refreshes from failed ones.
- Decide whether trend and stats should react to week navigation or remain global summaries.
- Consider splitting inline CSS and JavaScript out of `static/index.html` as the UI grows.
