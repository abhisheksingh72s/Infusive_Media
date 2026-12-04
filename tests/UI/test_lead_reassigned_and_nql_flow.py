"""
E2E Non-Admin Tests for Refined Lead Reassignment & BDM NQL Approval Flows
==========================================================================
Strictly uses non-admin roles (Pre-Sales, BDM, Team Lead) and realistic business
data via UI — zero Admin involvement and zero synthetic QA/test labels.

Covers:
  1. Lead Reassignment Flow (Pre-Sales -> BDM 1 (L1) -> BDM 3 (L2)):
     - Pre-Sales creates realistic company lead via UI; auto-assigned to BDM 1 (L1).
     - BDM 1 verifies active lead in /my-leads and reassigns directly via Bulk Reassign -> BDM 3 (L2).
     - L1 (BDM 1) old record becomes inactive (isActive=False, All=0) & disabled in /my-leads.
     - L2 (BDM 3) receives child record (parentLeadId=L1.leadId) with Status='Assigned'
       (NOT 'Reassigned') and original Source preserved.
  2. BDM -> NQL Creator Approval & Non-Admin Report Reflection:
     - BDM 3 marks lead as NQL with business reason -> status becomes 'Pending NQL'.
     - Lead Creator (PreSales2) sees 'Approve NQL' & 'Reject NQL' in /lead-pool Action column.
     - Reject NQL -> reverts to 'Assigned', BDM 3 retains edit access.
     - Re-submit NQL -> Approve NQL -> permanently 'NQL' & BDM 3 row disabled.
     - Non-admin Team Lead (TeamLead1) verifies NQL count increments across
       Assignment Report (/assign-report) and Creation Report (/creation-report).
"""

import json
import logging
import os
import random
from pathlib import Path

import pytest
import requests
from dotenv import load_dotenv
from faker import Faker
from playwright.sync_api import Page

from pages.lead_page import DynamicTable
from workflows.lead.lead_workflow import LeadWorkflow

load_dotenv(dotenv_path=Path(".env"), override=True)
logger = logging.getLogger(__name__)

BASE_API_URL = os.getenv(
    "BASE_API_URL",
    os.getenv("BASE_API_URL_STG", "https://infusive-back.jobvritta.com/api/"),
).rstrip("/")

SHOTS_DIR = Path("screenshots") / "lead_reassigned_nql"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)
ART_DIR = Path(r"C:\Users\User\.gemini\antigravity\brain\70e77646-b8cb-42b0-9bd1-4d7cf272ec6c")


def _snap(page: Page, name: str) -> str:
    page.set_viewport_size({"width": 1920, "height": 950})
    page.evaluate("""() => {
        document.querySelectorAll('div').forEach(el => {
            if (el.scrollWidth > el.clientWidth) {
                el.scrollLeft = el.scrollWidth;
            }
        });
    }""")
    page.wait_for_timeout(300)
    path = SHOTS_DIR / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    if ART_DIR.exists():
        import shutil
        shutil.copy2(path, ART_DIR / f"{name}.png")
    return str(path)


def _generate_realistic_business_lead() -> dict:
    """Generate realistic US company, contact, and corporate domain email (zero QA/synthetic markers)."""
    fk = Faker("en_US")
    raw_company = fk.company()
    for ch in ("(", ")", "[", "]", "'", ",", ".", "-"):
        raw_company = raw_company.replace(ch, "")
    company_name = " ".join(raw_company.split()[:3])
    suffix = random.randint(100, 999)
    company_name = f"{company_name} {suffix}"

    first_name = fk.first_name().lower()
    last_name = fk.last_name().lower()
    domain_slug = "".join(c for c in company_name.lower() if c.isalnum())[:14]
    email = f"{first_name}.{last_name}@{domain_slug}.com"
    phone = fk.numerify("98########")
    return {"company_name": company_name, "email": email, "phone": phone}


def _api_login(email: str, password: str) -> str:
    resp = requests.post(
        f"{BASE_API_URL}/user/login",
        json={"email": email, "password": password},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["token"]


def _resolve_non_admin_creds(display_name: str) -> tuple[str, str]:
    """Resolve non-admin user credentials from .env or known stage role defaults without Admin login."""
    clean = display_name.strip().lower()
    for i in range(1, 35):
        for fmt in (f"{i:02d}", str(i)):
            env_name = os.getenv(f"USER_{fmt}_FULL_NAME", "")
            if env_name and env_name.strip().lower() == clean:
                email = os.getenv(f"USER_{fmt}_EMAIL", "")
                pwd = os.getenv(f"USER_{fmt}_PASSWORD", "123456") or "123456"
                if email:
                    return email, pwd

    role_map = {
        "bdm 1": ("mailnator@mailnator.com", "123456"),
        "bdm 2": ("abhisheksingh72668332855@gmail.com", "123456"),
        "bdm 3": ("bdm3@mailinator.com", "123456"),
        "presales2": (os.getenv("USER_11_EMAIL", "PreSales2@mailinator.com"), os.getenv("USER_11_PASSWORD", "123456")),
        "teamlead1": ("teamlead1@mailinator.com", "123456"),
    }
    if clean in role_map:
        return role_map[clean]
    return f"{clean.replace(' ', '')}@mailinator.com", "123456"


def _fetch_my_leads_by_company(token: str, company_name: str) -> dict:
    lp = json.dumps({"first": 0, "rows": 50, "page": 0, "sortField": "", "sortOrder": 1})
    resp = requests.get(
        f"{BASE_API_URL}/Lead/MyLeads",
        params={"lazyParams": lp, "search": company_name, "filter": "{}", "timeZone": "Asia/Calcutta"},
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def _fetch_pool_leads_by_company(token: str, company_name: str) -> list[dict]:
    lp = json.dumps({"first": 0, "rows": 50, "page": 0, "sortField": "", "sortOrder": 1})
    resp = requests.get(
        f"{BASE_API_URL}/Lead",
        params={"lazyParams": lp, "search": company_name, "filter": "{}", "timeZone": "Asia/Calcutta"},
        headers={"Authorization": f"Bearer {token}"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json().get("leads", [])


def _fetch_teamlead_report_nql_counts(tl_token: str, assignee: str = "BDM 3", creator: str = "PreSales2") -> dict:
    """Fetch NQL counts from Assignment and Creation Reports using non-admin TeamLead1 token."""
    lp = json.dumps({"first": 0, "rows": 50, "page": 0, "sortField": "", "sortOrder": 1})
    headers = {"Authorization": f"Bearer {tl_token}"}

    def _get_nql(ep: str, key: str, match: str) -> int:
        r = requests.get(
            f"{BASE_API_URL}/{ep}",
            params={"lazyParams": lp, "search": "", "filter": "{}", "timezone": "Asia/Calcutta"},
            headers=headers,
            timeout=15,
        )
        r.raise_for_status()
        for item in r.json().get("data", []):
            if (item.get(key) or "").strip().lower() == match.lower():
                return int(item.get("nql") or 0)
        raise AssertionError(f"Row '{match}' not found in {ep}")

    return {
        "assignment": _get_nql("LeadReport/UserWiseLeadReport", "userName", assignee),
        "creation": _get_nql("LeadReport/PresalesLeadReport", "userName", creator),
    }


def _login_as_user(wf: LeadWorkflow, email: str, password: str) -> None:
    wf.login_page.logout()
    wf.login_page.login(email, password)
    wf.login_page.wait_for_dashboard()


def _verify_report_ui_nql(page: Page, route: str, lookup_col: str, lookup_val: str, expected_nql: int, shot_name: str) -> None:
    front_base = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "").rstrip("/")
    page.goto(f"{front_base}/{route}", wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    row = DynamicTable(page).find_row(column=lookup_col, value=lookup_val, match_partial=False)
    ui_nql = int(row.get_value("NQL").strip())
    assert ui_nql == expected_nql, f"Report /{route} UI NQL mismatch for '{lookup_val}': expected {expected_nql}, got {ui_nql}"
    _snap(page, shot_name)


@pytest.mark.ui
def test_non_admin_lead_reassign_nql_and_report_e2e_flow(page: Page):
    """
    End-to-End Non-Admin Business Flow (Realistic Faker Data, Zero Admin Involvement):
      1. PreSales2 creates realistic US business Quick Lead via UI -> auto-assigned to BDM 1 (L1).
      2. BDM 1 (L1) logs in -> verifies active lead -> captures L1 active screenshot ->
         reassigns lead directly from /my-leads ('Bulk Reassign') to BDM 3 (L2).
      3. BDM 1 (L1) verifies old lead disabled (isActive=False, All=0, status non-editable).
      4. BDM 3 (L2) verifies child lead (parentLeadId=L1.leadId), Status='Assigned' (not 'Reassigned'),
         and original Source preserved.
      5. BDM 3 marks NQL with business reason -> status becomes 'Pending NQL'.
      6. PreSales2 (Creator) checks /lead-pool -> clicks 'Reject NQL' -> reverts to 'Assigned' for BDM 3.
      7. BDM 3 confirms reverted 'Assigned' (editable) and re-submits NQL.
      8. PreSales2 (Creator) clicks 'Approve NQL' -> status becomes 'NQL' and BDM 3 row is disabled.
      9. Non-admin TeamLead1 verifies +1 NQL count in Assignment Report & Creation Report UI/API.
    """
    page.set_viewport_size({"width": 1920, "height": 950})
    wf = LeadWorkflow(page)

    ps_email, ps_pass = _resolve_non_admin_creds("PreSales2")
    u1_email, u1_pass = _resolve_non_admin_creds("BDM 1")
    u2_email, u2_pass = _resolve_non_admin_creds("BDM 3")
    tl_email, tl_pass = _resolve_non_admin_creds("TeamLead1")

    u1_token = _api_login(u1_email, u1_pass)
    u2_token = _api_login(u2_email, u2_pass)
    ps_token = _api_login(ps_email, ps_pass)
    tl_token = _api_login(tl_email, tl_pass)

    before_reports = _fetch_teamlead_report_nql_counts(tl_token, assignee="BDM 3", creator="PreSales2")

    # 1. Pre-Sales creates realistic business lead via UI (Country=United States -> auto-assigned to BDM 1)
    lead_data = _generate_realistic_business_lead()
    company_name = lead_data["company_name"]
    lead_info = wf.create_quick_lead(
        company_name=company_name,
        country="United States",
        country_code="+1",
        email=lead_data["email"],
        phone=lead_data["phone"],
        presales_email=ps_email,
        presales_password=ps_pass,
    )
    assert "bdm 1" in (lead_info.get("assigned_to") or "").lower(), (
        f"Expected realistic US lead to auto-assign to BDM 1, got '{lead_info.get('assigned_to')}'"
    )

    u1_before = _fetch_my_leads_by_company(u1_token, company_name)
    assert len(u1_before.get("leads", [])) >= 1
    parent_lead = u1_before["leads"][0]
    parent_lead_id = parent_lead["leadId"]
    parent_source_id = parent_lead.get("sourceId")
    parent_source_name = parent_lead.get("sourceName")
    assert parent_lead.get("isActive") is True

    # 2. L1 (BDM 1) verifies active lead & reassigns directly via My Leads -> Bulk Reassign -> L2 (BDM 3)
    _login_as_user(wf, u1_email, u1_pass)
    wf.my_leads_page.go_to_my_leads()
    wf.my_leads_page.search_lead(company_name)
    u1_row_before = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert u1_row_before.get_value("LEAD STATUS").strip() == "Assigned"
    _snap(page, "00_reassign_l1_bdm1_active")

    wf.my_leads_page.reassign_lead_from_my_leads(
        company_name=company_name,
        bdm_name="BDM 3",
        note="Reassigning account coverage to regional sales representative.",
    )

    # 3. Verify L1 (BDM 1) old record is disabled / inactive
    u1_after = _fetch_my_leads_by_company(u1_token, company_name)
    u1_old = [l for l in u1_after.get("leads", []) if l["leadId"] == parent_lead_id]
    assert u1_old and u1_old[0].get("isActive") is False
    u1_all_cnt = next((s["count"] for s in u1_after.get("statusCounts", []) if s["statusName"] == "All"), None)
    assert u1_all_cnt == 0

    wf.my_leads_page.go_to_my_leads()
    wf.my_leads_page.search_lead(company_name)
    u1_row_after = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert wf.my_leads_page.is_row_status_editable(u1_row_after) is False
    _snap(page, "01_reassign_u1_bdm1_disabled")

    # 4. Verify L2 (BDM 3) receives child lead with Status='Assigned' & Source preserved
    u2_after = _fetch_my_leads_by_company(u2_token, company_name)
    assert len(u2_after.get("leads", [])) >= 1
    child_lead = u2_after["leads"][0]
    assert child_lead.get("parentLeadId") == parent_lead_id
    assert child_lead.get("leadStatus") == "Assigned"
    assert child_lead.get("sourceId") == parent_source_id and child_lead.get("sourceName") == parent_source_name
    assert (child_lead.get("sourceName") or "").lower() != "reassigned"
    assert child_lead.get("isActive") is True

    _login_as_user(wf, u2_email, u2_pass)
    wf.my_leads_page.go_to_my_leads()
    wf.my_leads_page.search_lead(company_name)
    u2_row = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert u2_row.get_value("LEAD STATUS").strip() == "Assigned"
    assert u2_row.get_value("ASSIGNED TO").strip() == "BDM 3"
    _snap(page, "02_reassign_u2_bdm3_assigned")

    # 5. BDM 3 marks lead status as NQL with business Reason *
    modal_shot = SHOTS_DIR / "03_nql_bdm3_modal_reason.png"
    wf.my_leads_page.update_row_status(
        u2_row,
        "NQL",
        reason="Prospect confirmed annual digital budget falls below minimum retainer tier.",
        modal_screenshot_path=str(modal_shot),
    )
    if ART_DIR.exists():
        import shutil
        shutil.copy2(modal_shot, ART_DIR / "03_nql_bdm3_modal_reason.png")

    row_pending = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert row_pending.get_value("LEAD STATUS").strip() == "Pending NQL"
    _snap(page, "04_nql_bdm3_pending_nql")
    assert _fetch_my_leads_by_company(u2_token, company_name)["leads"][0].get("isNqlPending") is True

    # 6. Creator (PreSales2) inspects Pending NQL in /lead-pool & Rejects NQL
    _login_as_user(wf, ps_email, ps_pass)
    wf.lead_pool_page.go_to_lead_pool()
    wf.lead_pool_page.search_lead(company_name)
    _snap(page, "05_nql_creator_pool_approve_reject_btns")
    reject_toast = wf.lead_pool_page.reject_nql_in_pool(company_name)
    _snap(page, "06_nql_creator_after_reject_pool")
    assert "reject" in reject_toast.lower() or reject_toast == ""

    pool_after_reject = _fetch_pool_leads_by_company(ps_token, company_name)[0]
    assert pool_after_reject["leadStatus"] == "Assigned"
    assert pool_after_reject["isNqlPending"] is False

    # 7. BDM 3 sees status reverted to 'Assigned' (editable) & re-submits NQL
    _login_as_user(wf, u2_email, u2_pass)
    wf.my_leads_page.go_to_my_leads()
    wf.my_leads_page.search_lead(company_name)
    row_reverted = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert row_reverted.get_value("LEAD STATUS").strip() == "Assigned"
    _snap(page, "07_nql_bdm3_reverted_assigned_after_reject")
    assert wf.my_leads_page.is_row_status_editable(row_reverted) is True

    wf.my_leads_page.update_row_status(
        row_reverted,
        "NQL",
        reason="Reconfirmed with decision maker that agency engagement is postponed indefinitely.",
    )
    assert DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True).get_value("LEAD STATUS").strip() == "Pending NQL"

    # 8. Creator (PreSales2) Approves NQL -> status='NQL' & BDM 3 row disabled
    _login_as_user(wf, ps_email, ps_pass)
    approve_toast = wf.lead_pool_page.approve_nql_in_pool(company_name)
    _snap(page, "08_nql_creator_after_approve_pool")
    assert "approve" in approve_toast.lower() or approve_toast == ""

    pool_after_approve = _fetch_pool_leads_by_company(ps_token, company_name)[0]
    assert pool_after_approve["leadStatus"] == "NQL"
    assert pool_after_approve["isNqlPending"] is False

    _login_as_user(wf, u2_email, u2_pass)
    wf.my_leads_page.go_to_my_leads()
    wf.my_leads_page.search_lead(company_name)
    row_nql = DynamicTable(page).find_row(column="COMPANY", value=company_name, match_partial=True)
    assert row_nql.get_value("LEAD STATUS").strip() == "NQL"
    assert wf.my_leads_page.is_row_status_editable(row_nql) is False
    _snap(page, "09_nql_bdm3_approved_nql_disabled")

    # 9. Non-admin TeamLead1 verifies +1 NQL count in Assignment Report & Creation Report
    after_reports = _fetch_teamlead_report_nql_counts(tl_token, assignee="BDM 3", creator="PreSales2")
    assert after_reports["assignment"] == before_reports["assignment"] + 1
    assert after_reports["creation"] == before_reports["creation"] + 1

    _login_as_user(wf, tl_email, tl_pass)
    _verify_report_ui_nql(page, "assign-report", "USER NAME", "BDM 3", after_reports["assignment"], "10_report_assignment_nql")
    _verify_report_ui_nql(page, "creation-report", "USER NAME", "PreSales2", after_reports["creation"], "11_report_creation_nql")
