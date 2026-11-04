# AGENTS.md
Read `docs/PROJECT_MAP.md` first. Skill config lives in
`docs/agents/{issue-tracker,triage-labels,domain}.md`.
Issue tracker: local markdown in `.scratch/`, one file per ticket, `Status:` line.

## Hard rules
- Verify with pytest/curl/sqlite3/DOM only. No screenshots, no computer control.
- User data is not test data: isolated DB copy, or delete by id and recheck counts.
- Runtime data is `~/Documents/DietCalendar/data/` (outside the repo); pass via DATA_DIR.
- A deploy isn't done until `curl /static/app.js` BUILD hash changes.
- Rescaling follows `hasPer100`, never edit history.
- No sheet/mask animation; no UI state transitions on requestAnimationFrame.
