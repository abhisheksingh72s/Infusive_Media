# Module Test Cases: 07 — All Company & Lead Creation Flows

> **Environment:** STAGE (`https://infusive-front.jobvritta.com` / `https://infusive-back.jobvritta.com/api/`)
> **Primary Entry Page:** `/company` (`+ Add New Company` dropdown)
> **Test Data Policy:** Realistic **Faker** data only (no `QA*`, `Test123`, `dummy*`, or synthetic prefixes).
> **Verification Rule:** Always confirm **API response + reloaded UI table** (never rely on toast or HTTP `200` alone).

---

## 1. All Ways to Create a Company / Lead

### From `/company` → `+ Add New Company` Dropdown
1. **Add New Company**
2. **Add New Company & POC**
3. **Add Quick Lead**
4. **Extract Content**

### Other Lead Creation Entry Points
5. `/lead-pool` → **Add Lead** & **Bulk Upload**
6. `/my-leads` → **+ Add New Lead** *(BDM role)*

---

## 2. Test Cases — `/company` → `Add New Company`

| TC ID | Scenario | Type | Steps | Expected Result |
| --- | --- | --- | --- | --- |
| `CMP_01` | Create brand-new company with valid Faker data | Positive | Open `/company` → `+ Add New Company` → `Add New Company` → fill required fields → Save → reload `/company` | `200/201` API response; company appears in `/company` after reload. |
| `CMP_02` | Submit empty form | Negative | Open `Add New Company` → click Save with blank required fields | Required field validations displayed; no API `200` save. |
| `CMP_03` | Invalid email / short phone / invalid URL format | Negative | Enter malformed email (`abc@domain`), short phone (`12345`) → Save | Validation blocks submission with clear inline error. |
| `CMP_04` | Duplicate POC email/phone from another company (`INF_30`) | Business Rule | Submit with existing POC email/phone from another company | Allowed by design (`200 OK` — *"Duplicate Lead Added Successfully"*). Confirm persisted record after reload. |
| `CMP_05` | Cancel / Close modal discards unsaved data | UI | Enter partial fields → Cancel/Close → reopen | Form resets cleanly; no orphan record created. |
| `CMP_06` | Role access check (Pre-Sales & Admin) | RBAC | Verify both Pre-Sales and Admin can open & submit form | Accessible to authorized roles; unauthorized roles blocked. |

---

## 3. Test Cases — `/company` → `Add New Company & POC`

| TC ID | Scenario | Type | Steps | Expected Result |
| --- | --- | --- | --- | --- |
| `CMP_POC_01` | Create new Company + brand-new POC (2-step flow) | Positive | Step 1: Company details → Next → Step 2: Faker POC details → Save → reload | Company + POC saved; lead appears in `/lead-pool` / `/created-lead` after reload. |
| `CMP_POC_02` | Step 1 required-field validation | Negative | Leave required Company fields blank → click Next | Stays on Step 1 with validation errors; cannot proceed to Step 2. |
| `CMP_POC_03` | Step 2 required-field validation | Negative | Complete Step 1 → leave POC Name/Email/Phone blank → Save | Inline errors shown; Save button does not stay stuck spinning. |
| `CMP_POC_04` | Case B duplicate (cross-company POC) (`INF_28`, `INF_29`) | Negative / Dup | Step 2: use another company's POC email/phone → Save | Blocked (`canProceed: false`) for **both** Non-Admin and Admin; warning modal shown (expected wording: *"Please contact admin"*); Save spinner stops cleanly. |
| `CMP_POC_05` | Case E conflict (email from POC 1 + phone from POC 2) (`INF_31`) | Negative / Dup | Step 2: combine email of POC 1 and phone of POC 2 → Save | Blocked with conflicting-POC / *"contact admin"* message; Save spinner stops cleanly. |
| `CMP_POC_06` | Allocation check on creation | Integration | Create with Country having active BDM vs Source only vs neither | Assigned by priority: **Country → Source → Unassigned (Lead Pool)**. |
| `CMP_POC_07` | Back navigation preserves Step 1 values | UI | Fill Step 1 → go to Step 2 → click Back | Step 1 values remain intact without clearing. |

---

## 4. Test Cases — `/company` → `Add Quick Lead`

| TC ID | Scenario | Type | Steps | Expected Result |
| --- | --- | --- | --- | --- |
| `QL_01` | Create brand-new Quick Lead (valid Faker data) | Positive | `/company` → `+ Add New Company` → `Add Quick Lead` → fill Name, Email, Phone, Country, Country Code, Service → Save | `200/201`; lead appears in `/created-lead` and `/lead-pool` after reload. |
| `QL_02` | Empty / missing required fields | Negative | Click Save with blank fields (Name/Email/Phone/Country/Service) | Submission blocked with inline validation errors. |
| `QL_03` | Invalid email / non-numeric or short phone | Negative | Enter `abc@domain` or `12345` → Save | Validation rejects invalid values. |
| `QL_04` | Case A (exact same email + phone, same company) | Duplicate | Re-submit same email & phone → confirm modal | Warning: *"POC already exists in this company"*; creates duplicate lead on existing POC (no new POC). |
| `QL_05` | Case B (email/phone belongs to another company) | Duplicate | Submit match from a different company | Blocked for both Non-Admin & Admin with warning message. |
| `QL_06` | Case C (same phone, different email, same company) (`INF_18`, `INF_19`) | Duplicate | Submit same phone + new Faker email → inspect modal & test both buttons | Modal shows `Cancel`, `No, create duplicate lead`, `Update Email & Create Lead` with **no overlap/clipping**. Both buttons behave per spec and persist after reload. |
| `QL_07` | Case D (same email, different phone, same company) (`INF_18`, `INF_19`) | Duplicate | Submit same email + new Faker phone → inspect modal & test both buttons | Modal shows `Cancel`, `No, create duplicate lead`, `Update Phone & Create Lead` with **no overlap/clipping**. Persists after reload. |
| `QL_08` | Case E (email matches POC 1, phone matches POC 2) | Duplicate | Combine email of POC 1 + phone of POC 2 → Save | Blocked with conflict / contact admin message. |
| `QL_09` | Allocation — Country rule (Priority 1) | Allocation | Create Quick Lead with `United States` (active BDM mapped) | Auto-assigned to active country team member (e.g., `BDM 1`). |
| `QL_10` | Allocation — Unassigned fallback (Priority 3) | Allocation | Create Quick Lead with unmapped Country and no Source | `ASSIGNED TO` remains blank / Unassigned in `/lead-pool`. |
| `QL_11` | Double-click protection on Save | Resilience | Click Save twice quickly | Only 1 lead created (no accidental duplicate record). |

---

## 5. Test Cases — `/company` → `Extract Content`

| TC ID | Scenario | Type | Steps | Expected Result |
| --- | --- | --- | --- | --- |
| `EXT_01` | Extract valid unstructured content into form fields | Positive | `/company` → `+ Add New Company` → `Extract Content` → paste realistic business signature/text (Faker name, company, email, phone, website) → Extract | Fields populate accurately (Company, POC, Email, Phone, etc.) without truncation or swapped values. |
| `EXT_02` | Save extracted lead and verify persistence | Positive | Review extracted fields → Save → reload `/company` and `/lead-pool` | Lead/company saved (`200/201`) and visible after reload with matching values. |
| `EXT_03` | Extract with blank / empty input | Negative | Click Extract with empty text box | Clear validation error; no crash or spinner freeze. |
| `EXT_04` | Extract with gibberish / missing email or phone | Negative | Paste plain text with no contact details → Extract → try Save | Graceful handling; missing required fields flagged before Save. |
| `EXT_05` | Edit extracted fields before saving | Functional | Extract content → correct a field (e.g., phone or country) → Save | Updated value (not original raw extraction) is persisted. |
| `EXT_06` | Duplicate check on extracted contact | Duplicate | Extract content matching an existing POC (Case A/B/C/D/E) → Save | Same duplicate matrix rules apply as manual creation. |

---

## 6. Test Cases — Other Lead Creation Entry Points

| TC ID | Entry Point | Scenario | Expected Result |
| --- | --- | --- | --- |
| `LP_01` | `/lead-pool` → `Add Lead` | Create lead with Source selected (e.g. `Facebook`) | Lead appears in `/lead-pool`, follows **Country → Source → Unassigned** rule, and shows up in **Source Wise Report**. |
| `LP_02` | `/lead-pool` → `Bulk Upload` | Upload valid CSV/Excel with realistic Faker rows | Valid rows imported cleanly; count matches uploaded rows after reload. |
| `LP_03` | `/lead-pool` → `Bulk Upload` | Upload file with invalid/duplicate/missing-column rows | Invalid rows rejected with clear row-level error report; no partial corruption. |
| `ML_01` | `/my-leads` → `+ Add New Lead` | BDM adds brand-new POC (`INF_21`) | `200 OK`; new lead + POC persist in `/my-leads` after reload. |
| `ML_02` | `/my-leads` → `+ Add New Lead` | BDM Case C → **`Yes, update email`** (`INF_22`) | **Currently OPEN bug:** Must update existing POC email (no new POC) and show new email in `/my-leads` after reload. |
| `ML_03` | `/my-leads` → `+ Add New Lead` | BDM Case C → **`No, create duplicate`** | Creates duplicate lead on existing POC; original email stays unchanged. |

---

## 7. Quick Execution Notes

- **Official Duplicate Matrix Reference (A–E):**
  - **A** Exact same company (email + phone match same POC) → warn & allow duplicate lead on existing POC.
  - **B** Different company → **blocked for everyone** (including Admin).
  - **C** Same phone, different email (same company) → prompt update email or create duplicate.
  - **D** Same email, different phone (same company) → prompt update phone or create duplicate.
  - **E** Conflict (email = POC 1, phone = POC 2) → **blocked** / contact admin.
- **Allocation Priority:** **Country → Source → Unassigned (Lead Pool)**.
