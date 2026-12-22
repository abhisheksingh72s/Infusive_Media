# Infusive Media — Google Spreadsheet Metadata

This file defines the **only** Google Spreadsheet scoped to the `Infusive_Media` workspace. Agents must **not** read or write unrelated project spreadsheets (e.g., HR Lense, Talent Connect, Jobvritta) when updating Infusive Media defects or test results.

## Defect Register

| Property | Value |
| --- | --- |
| **Title** | Infusive Media Defect Register |
| **Spreadsheet ID** | `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` |
| **URL** | https://docs.google.com/spreadsheets/d/1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U/edit?usp=sharing |
| **Primary Tab** | `Company Document` |
| **Sheet ID (`gid`)** | `1932341161` |
| **Locale / TimeZone** | `en_GB` / `America/New_York` |
| **Grid Dimensions** | `1155` rows × `33` columns |
| **ID Pattern** | `INF_XX` (e.g., `INF_01`, `INF_20`) |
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

## Usage Rules for Agents

1. **Scope strictly to Infusive Media:** Only access Spreadsheet ID `1OmXfbzcwkipSp_3469NONBVHRQ9_RdYf0LzGuco7N5U` for Infusive defect/test updates.
2. **Use `google-sheets` MCP tools:** Read live headers/rows before updating so row numbers match the current sheet state.
3. **Binary status updates only:** Use clear pass/fail statuses (e.g., `Open` / `Closed` or `Verified` / `Not Verified`). Never mark partial statuses.
4. **Evidence-backed updates:** Only close/verify a defect after verifying persisted state (reloaded UI table and/or API response), never from a toast message or HTTP `200` alone.
5. **Preserve existing rows:** Match by `Task _id` in column `A` before editing; do not overwrite unrelated rows or columns.
