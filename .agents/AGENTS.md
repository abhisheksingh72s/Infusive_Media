# Workspace Agent Rules

## API Testing Environment Rule
- **Default Environment**: By default, all API tests MUST target the **STAGE** environment (`BASE_API_URL_STG = https://infusive-back.jobvritta.com/api/`).
- **Production Environment Switching**: Tests should only execute against **PROD** (`BASE_API_URL_PROD = https://crmapi.infusivemedia.com/api/`) when the user explicitly passes `--env=prod` / `--env=PRODUCTION` or explicitly requests Production execution.

## Daily QA Task Sheet Format Rule
- **Target Sheet**: `Daily Developer Wise Sheet` (`1Ag5pKWvisx250lTdon8HyEDraJNzlfWlTtyD6VNWgUM`), tab `Abhishek QA`.
- **Always Read First**: Read recent rows in `Abhishek QA` before writing to match existing style and find the exact next row.
- **Keep Entries Short & Crisp**: In `Task / Activity`, write 2-4 concise, one-line numbered points (`1. ...` separated by `\n`, ~6-10 words each) matching `04-Dec-2026` / `05-Dec-2026` rows — never long verbose paragraphs.
- **Multi-Project Single Row**: When multiple projects are tested on the same day, log them in **one single row** by joining `Project Name` with `&` (e.g. `Infusive Media & Bivocal Birds`, `HR Lense & Infusive Media`) and listing concise numbered points per project in `Task / Activity`.
- **Formatting & Write Method**: Use `gsheets mutate batch -f <json>` with `"data"` so multiline `\n` bullets, `DD-MMM-YYYY` dates (e.g. `08-Dec-2026`), `HH:MM` times (`14:00`), and `100%` progress render cleanly without Windows `.cmd` `%` expansion. Use exact sheet project names (e.g. `Infusive Media`, `Bivocal Birds`).
