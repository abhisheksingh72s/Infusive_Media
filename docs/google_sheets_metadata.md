# Infusive Media — Google Spreadsheet Metadata

This file defines the **only** Google Spreadsheet scoped to the `Infusive_Media` workspace. Agents must **not** read or write unrelated project spreadsheets (e.g., HR Lense, Talent Connect, Jobvritta) when updating Infusive Media defects or test results.

## Defect Register

| Property | Value |
| --- | --- |
| **Title** | Infusive Media Defect Register |
| **Spreadsheet ID** | `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` |
| **URL** | https://docs.google.com/spreadsheets/d/1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U/edit?usp=sharing |
| **Primary Defect Tab** | `Defect` (`gid=1932341161`, formerly `Company Document`) |
| **Module Tabs** | `Summary`, `Dashboard`, `Companay` (`547474600`), `Leads` (`1532472853`), `Customers` (`1279893637`), `Projects` (`1315052359`), `Task Management` (`189006969`), `Billing & Invoices` (`5879294`), `Reports` (`365256712`), `Admin Control` (`1245951450`), `Masters & Settings` (`577013795`) |
| **Locale / TimeZone** | `en_GB` / `America/New_York` |
| **ID Patterns** | Defects: `INF_XX` (`Defect` tab) · Test cases: `TC_CMP_XX` (`Companay`), `TC_LD_XX` (`Leads`), etc. |
| **Default Environment** | STAGE (`https://infusive-front.jobvritta.com` / `https://infusive-back.jobvritta.com/api/`) |

## Column Schema (`'Company Document'!A:Q`)

| Column | Header | Purpose |
| --- | --- | --- |
| `A` | `Task _id` | Unique defect identifier (`INF_XX`) |
| `B` | `Date_Logged` | Date defect was logged (`DD/MM/YYYY`) |
| `C` | `Module` | Application module / feature area |
| `D` | `Step To Execute` | Reproduction path / page / endpoint |
| `E` | `Summary` | Concise issue description |
| `F` | `Severity` | Defect severity (`High`, `Medium`, `Low`, etc.) |
| `G` | `Impact` | Business / user impact |
| `H` | `Priority` | Priority level (`P1`–`P4`) |
| `I` | `Assign to` | Assigned developer |
| `J` | `Developer Status` | Developer-side status |
| `K` | `Developer_Start_Date` | Date developer started work |
| `L` | `Tested_By` | QA engineer who verified |
| `M` | `Regression_Test_Covered` | Boolean (`TRUE`/`FALSE`) |
| `N` | `Attachment` | Screenshot / evidence link |
| `O` | `Close_Logged` | Date closed / verified |
| `P` | `Current_Status` | Binary QA status (`Open` / `Closed` / `Verified` — never partial) |
| `Q` | `Comment` | Latest run evidence, retest notes, or verification result |

## Native Google Sheets Tables (All 9 Module Tabs)

| Tab Name | Table Name | Table ID | Current Range | Schema |
| --- | --- | --- | --- | --- |
| `Companay` | `Companay` | `2120838660` | `Companay!A1:S84` | `A:S` (19 cols) |
| `Leads` | `Leads` | `1634377344` | `Leads!A1:S31` | `A:S` (19 cols) |
| `Customers` | `Customers` | `1140268949` | `Customers!A1:S3` | `A:S` (19 cols) |
| `Projects` | `Projects` | `523947979` | `Projects!A1:S15` | `A:S` (19 cols) |
| `Task Management` | `TaskManagement` | `1474156452` | `Task Management!A1:S6` | `A:S` (19 cols) |
| `Billing & Invoices` | `BillingInvoices` | `704730594` | `Billing & Invoices!A1:S10` | `A:S` (19 cols) |
| `Reports` | `Reports` | `666710738` | `Reports!A1:S5` | `A:S` (19 cols) |
| `Admin Control` | `AdminControl` | `1854809230` | `Admin Control!A1:S19` | `A:S` (19 cols) |
| `Masters & Settings` | `MastersSettings` | `1640626440` | `Masters & Settings!A1:S6` | `A:S` (19 cols) |

> **Dropdown Validation Columns:** `Severity` (`Critical`, `High`, `Medium`, `Low`), `Impact` (`High`, `Medium`, `Low`), `Priority` (`P0`–`P4`), `Current_Status` (`Pass`, `Fail`, `Blocked`, `Not Executed`).
> **Do NOT convert** `Summary`, `Dashboard`, or `Defect` (title/KPI banner rows + summary formulas).

## Usage Rules for Agents

1. **Scope strictly to Infusive Media:** Only access Spreadsheet ID `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` for Infusive defect/test updates.
2. **Never edit `Defect` rows directly (READ-ONLY `QUERY`):** `Defect!A5` runs a live `QUERY()` formula across all 10 module tabs (`where Col17 = 'Fail'`). Writing to `Defect!A5:S500` breaks the table with `#REF!`. Always update `Dev Status` / `Current_Status` in the **source module tab** (`Companay`, `Leads`, `Projects`, `Billing & Invoices`, `Admin Control`, `Masters & Settings`, etc.).
3. **Never create redundant tabs:** Always run `sheets_get_metadata` first and write into the existing module tab (`Companay`, `Leads`, etc.).
4. **Check & expand native table range BEFORE writing:** Before inserting/appending rows into any module tab, call `sheets_get_tables` to check `gridRange.endRowIndex`. If new rows exceed it, call `sheets_update_table` (`fields="range"`) to expand the table range first.
5. **Match dropdown values exactly:** Use `Not Executed`, `Pass`, `Fail`, `Blocked` for `Current_Status` (never `Not Run` or partial statuses).
6. **Evidence-backed updates:** Only mark `Pass` / `Closed / Verified` after verifying persisted state (reloaded UI table and/or API response), never from a toast message or HTTP `200` alone.
7. **Preserve existing rows:** Match by `Task _id` in column `A` before editing; do not overwrite unrelated rows or columns.
