# Infusive Media — Google Spreadsheet Metadata

This file defines the **only** Google Spreadsheet scoped to the `Infusive_Media` workspace. Agents must **not** read or write unrelated project spreadsheets (e.g., HR Lense, Talent Connect, Jobvritta) when updating Infusive Media defects or test results.

## Defect Register

| Property | Value |
| --- | --- |
| **Title** | Infusive Media Defect Register |
| **Spreadsheet ID** | `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` |
| **URL** | https://docs.google.com/spreadsheets/d/1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U/edit?usp=sharing |
| **Primary Tab** | `Defect` (renamed from `Company Document`) |
| **Summary Tab** | `Summary` (`gid=1884632373`) |
| **Sheet ID (`gid`)** | `1932341161` |
| **Locale / TimeZone** | `en_GB` / `America/New_York` |
| **Grid Dimensions** | `1155` rows × `33` columns |
| **ID Pattern** | `INF_XX` (e.g., `INF_01`, `INF_20`) |
| **Default Environment** | STAGE (`https://infusive-front.jobvritta.com` / `https://infusive-back.jobvritta.com/api/`) |

## Column Schema (`Defect!A:R`)

| Column | Header | Purpose |
| --- | --- | --- |
| `A` | `Task _id` | Unique defect identifier (`INF_XX` or synced `TC_*`) |
| `B` | `Date_Logged` | Date defect was logged (`DD/MM/YYYY`) |
| `C` | `Module` | Application module name (matches module tab) |
| `D` | `Submodule` | Specific feature / sub-module within the module |
| `E` | `Step To Execute` | Reproduction path / page / endpoint |
| `F` | `Summary` | Concise issue description |
| `G` | `Severity` | Defect severity (`Critical`, `High`, `Medium`, `Low`) |
| `H` | `Impact` | Business / user impact (`High`, `Medium`, `Low`) |
| `I` | `Priority` | Priority level (`P0`–`P4`) |
| `J` | `Assign to` | Assigned developer / team |
| `K` | `Developer Status` | Developer-side status |
| `L` | `Developer_Start_Date` | Date developer started work |
| `M` | `Tested_By` | QA engineer who verified |
| `N` | `Regression_Test_Covered` | Boolean (`TRUE`/`FALSE`) |
| `O` | `Attachment` | Screenshot / evidence / linked defect reference |
| `P` | `Close_Logged` | Date closed / verified |
| `Q` | `Current_Status` | Status (`Open` / `Closed / Verified` on manual rows; `Pass` / `Fail` / `Blocked` / `Not Executed` on module sheets) |
| `R` | `Comment` | Latest run evidence, retest notes, or verification result |

## Module Sheets & Auto-Sync Architecture

- Dedicated per-module test case tabs (`A:S`, where `S` = `Expected Result`): `Dashboard`, `Companies`, `Leads`, `Customers`, `Projects`, `Task Management`, `Billing & Invoices`, `Reports`, `Admin Control`, `Masters & Settings`.
- `Defect` (`gid=1932341161`) has a frozen 4-row header (`Row 1`: Title banner, `Row 2`: Live KPI strip, `Row 3`: Spacer, `Row 4`: Column headers), manual defects in `A5:R47` (`INF_01`–`INF_43`), divider in `Row 48`, and a live `QUERY` in `Defect!A49` over all 10 module tabs (`Col17 = 'Fail'`): any row set to `Fail` in any module tab automatically syncs into `Defect!A49+`, and disappears automatically when updated to `Pass`. Do **not** manually overwrite `Defect!A48:R90`.
- `Summary!A1:G` (`gid=1884632373`) aggregates live KPIs and per-module pass/fail metrics from all 10 module tabs plus an auto-synced tracker from `Defect!A5:R`.

## Usage Rules for Agents

1. **Scope strictly to Infusive Media:** Only access Spreadsheet ID `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` for Infusive defect/test updates.
2. **Use `google-sheets` MCP tools:** Read live headers/rows before updating so row numbers match the current sheet state.
3. **Binary status updates only:** Use clear pass/fail statuses (e.g., `Open` / `Closed` or `Verified` / `Not Verified`). Never mark partial statuses.
4. **Evidence-backed updates:** Only close/verify a defect after verifying persisted state (reloaded UI table and/or API response), never from a toast message or HTTP `200` alone.
5. **Preserve existing rows:** Match by `Task _id` in column `A` before editing; do not overwrite unrelated rows or columns.
