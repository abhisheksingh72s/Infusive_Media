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
| **Primary Tab** | `Defect` (renamed from `Company Document`) |
| **Summary Tab** | `Summary` (`gid=1884632373`) |
| **Sheet ID (`gid`)** | `1932341161` |
| **Locale / TimeZone** | `en_GB` / `America/New_York` |
| **ID Patterns** | Defects: `INF_XX` (`Defect` tab) · Test cases: `TC_CMP_XX` (`Companay`), `TC_LD_XX` (`Leads`), etc. |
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
