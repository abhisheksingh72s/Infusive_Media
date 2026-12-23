# Workspace Agent Rules

## API Testing Environment Rule
- **Default Environment**: By default, all API tests MUST target the **STAGE** environment (`BASE_API_URL_STG = https://infusive-back.jobvritta.com/api/`).
- **Production Environment Switching**: Tests should only execute against **PROD** (`BASE_API_URL_PROD = https://crmapi.infusivemedia.com/api/`) when the user explicitly passes `--env=prod` / `--env=PRODUCTION` or explicitly requests Production execution.

## Google Spreadsheet Scope Rule (Infusive Media Only)
- For updating Infusive Media defects, test results, or latest-run statuses, **only** use the spreadsheet documented in `docs/google_sheets_metadata.md`:
  - **Title**: `Infusive Media Defect Register`
  - **Spreadsheet ID**: `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U`
  - **Module Tabs (all native Google Sheets Tables)**: `Companay`, `Leads`, `Customers`, `Projects`, `Task Management`, `Billing & Invoices`, `Reports`, `Admin Control`, `Masters & Settings`
  - **Master Defect Tab**: `Defect` (`gid=1932341161`)
- Do **not** access or modify spreadsheets belonging to other projects unless the user explicitly asks for them.
- **Always check `sheets_get_metadata` and `sheets_get_tables` before writing:** never create redundant tabs, and if new rows exceed a table's range, expand it with `sheets_update_table` first.
- Read `docs/google_sheets_metadata.md` for the exact table IDs, column schema, dropdown values (`Pass`/`Fail`/`Blocked`/`Not Executed`), and update rules before writing.
  - **Tabs**: `Defect` (`gid=1932341161`), `Summary` (`gid=1884632373`), plus per-module test case tabs (`Dashboard`, `Companies`, `Leads`, `Customers`, `Projects`, `Task Management`, `Billing & Invoices`, `Reports`, `Admin Control`, `Masters & Settings`)
- Do **not** access or modify spreadsheets belonging to other projects unless the user explicitly asks for them.
- Read `docs/google_sheets_metadata.md` for the exact column schema (`A:R`) and update rules before writing.
## Daily QA Task Sheet Format Rule
- **Target Sheet**: `Daily Developer Wise Sheet` (`1Ag5pKWvisx250lTdon8HyEDraJNzlfWlTtyD6VNWgUM`), tab `Abhishek QA`.
- **Always Read First**: Read recent rows in `Abhishek QA` before writing to match existing style and find the exact next row.
- **Keep Entries Short & Crisp**: In `Task / Activity`, write 2-4 concise, one-line numbered points (`1. ...` separated by `\n`, ~6-10 words each) matching `04-Dec-2026` / `05-Dec-2026` rows — never long verbose paragraphs.
- **Multi-Project Single Row**: When multiple projects are tested on the same day, log them in **one single row** by joining `Project Name` with `&` (e.g. `Infusive Media & Bivocal Birds`, `HR Lense & Infusive Media`) and listing concise numbered points per project in `Task / Activity`.
- **Formatting & Write Method**: Use `gsheets mutate batch -f <json>` with `"data"` so multiline `\n` bullets, `DD-MMM-YYYY` dates (e.g. `08-Dec-2026`), `HH:MM` times (`14:00`), and `100%` progress render cleanly without Windows `.cmd` `%` expansion. Use exact sheet project names (e.g. `Infusive Media`, `Bivocal Birds`).

## Test Data Generation Rule (Strict Faker Only)
- **MUST DO — Faker Only**: For ALL future test data generation — every field filled in UI forms, posted in API payloads, or composed in notes/emails/subjects (company names, POC names, emails, phone numbers, websites, remarks, project names, etc.) — MUST use `Faker` (following existing repo patterns in `tests/UI/test_company_tasks.py` / `tests/UI/test_agency.py`) to generate clean, realistic, professional business data.
- **STRICTLY AVOID**: Never use synthetic, ugly, messy, placeholder, or QA-prefixed strings (e.g., `QADec18*`, `Test123`, `DecPoc*`, `AutoTest*`, `dummy*`, random gibberish, or inappropriate text) on Stage or Prod.

