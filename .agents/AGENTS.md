# Workspace Agent Rules

## API Testing Environment Rule
- **Default Environment**: By default, all API tests MUST target the **STAGE** environment (`BASE_API_URL_STG = https://infusive-back.jobvritta.com/api/`).
- **Production Environment Switching**: Tests should only execute against **PROD** (`BASE_API_URL_PROD = https://crmapi.infusivemedia.com/api/`) when the user explicitly passes `--env=prod` / `--env=PRODUCTION` or explicitly requests Production execution.

## Google Spreadsheet Scope Rule (Infusive Media Only)
- For updating Infusive Media defects, test results, or latest-run statuses, **only** use the spreadsheet documented in `docs/google_sheets_metadata.md`:
  - **Title**: `Infusive Media Defect Register`
  - **Spreadsheet ID**: `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U`
  - **Tab**: `Company Document` (`gid=1932341161`)
- Do **not** access or modify spreadsheets belonging to other projects unless the user explicitly asks for them.
- Read `docs/google_sheets_metadata.md` for the exact column schema (`A:Q`) and update rules before writing.

