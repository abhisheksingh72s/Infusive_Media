"""
Batch Lead Add Script
=====================
Creates `n` Quick Leads using Faker and existing LeadWorkflow methods,
and optionally cycles their LEAD STATUS across the dropdown options as the assigned BDM.

Usage:
    ivenv\\Scripts\\python.exe scripts/batch_lead_add.py --n 10
    ivenv\\Scripts\\python.exe scripts/batch_lead_add.py --n 5 --update-statuses
    ivenv\\Scripts\\python.exe scripts/batch_lead_add.py --n 3 --country "United States" --country-code "+1" --service "PPC"
"""

import argparse
import os
import pathlib
import sys
from dotenv import load_dotenv
from faker import Faker
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.getcwd())
load_dotenv()

from workflows.lead import LeadWorkflow

SHOTS_DIR = pathlib.Path("screenshots")


def create_batch_leads(
    n: int,
    country: str = "United States",
    country_code: str = "+1",
    service: str = "PPC",
    update_statuses: bool = False,
) -> list[dict]:
    """Create `n` Quick Leads using Faker and optionally update each lead's status."""
    if n < 1:
        raise ValueError(f"Parameter n must be >= 1, got {n}")

    fake = Faker()
    SHOTS_DIR.mkdir(exist_ok=True)
    created_leads: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        lead_flow = LeadWorkflow(page)

        for i in range(1, n + 1):
            company_name = fake.company()
            email = fake.company_email()
            phone = fake.numerify("98########")

            lead = lead_flow.create_quick_lead(
                company_name=company_name,
                country=country,
                country_code=country_code,
                email=email,
                phone=phone,
                service=service,
            )
            created_leads.append(lead)
            print(f"[CREATE {i}/{n}] {lead['company_name']} | {lead['email']} | Assigned: {lead.get('assigned_to')}")

        page.screenshot(path=str(SHOTS_DIR / f"batch_lead_add_{n}_created.png"))

        if update_statuses and created_leads:
            _update_lead_statuses(page, lead_flow, created_leads)

        browser.close()

    return created_leads


def _update_lead_statuses(page, lead_flow: LeadWorkflow, created_leads: list[dict]) -> None:
    """Log in as assigned BDM and cycle each lead through available LEAD STATUS options."""
    bdm_name = created_leads[0].get("assigned_to") or "BDM 1"
    bdm_email, bdm_pass = lead_flow.get_user_credentials(bdm_name)
    print(f"Logging in as BDM '{bdm_name}' ({bdm_email})...")

    lead_flow.login_page.logout()
    lead_flow.login_page.login(bdm_email, bdm_pass)
    lead_flow.login_page.wait_for_dashboard()

    lead_flow.my_leads_page.go_to_my_leads()
    page.wait_for_timeout(1500)

    dropdown_options: list[str] = []
    for idx, lead in enumerate(created_leads):
        company_name = lead["company_name"]
        lead_flow.my_leads_page.search_lead(company_name)
        page.wait_for_timeout(1500)

        table = lead_flow.my_leads_page._get_table()
        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        lead_flow.my_leads_page.accept_lead_if_assigned(row)
        page.wait_for_timeout(1000)

        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        status_cell = row.get_cell("LEAD STATUS")
        status_cell.scroll_into_view_if_needed()
        status_cell.click(force=True)

        modal = page.locator(
            "section[aria-modal='true']:visible, [role='dialog']:visible, .chakra-modal__content:visible"
        ).first
        modal.wait_for(state="visible", timeout=10000)

        select_el = modal.locator("select").first
        if not dropdown_options:
            opts = select_el.locator("option").all_inner_texts()
            dropdown_options = [
                o.strip() for o in opts if o.strip() and "select" not in o.strip().lower()
            ]
            print(f"Discovered LEAD STATUS options ({len(dropdown_options)}): {dropdown_options}")

        target_status = dropdown_options[idx % len(dropdown_options)]
        select_el.select_option(label=target_status)

        desc = modal.locator("textarea")
        if desc.is_visible():
            desc.fill(f"Batch status update to '{target_status}'.")

        submit_btn = modal.locator(
            "button:has-text('Update'), button:has-text('Save'), button:has-text('Submit')"
        ).first
        if submit_btn.count() > 0 and submit_btn.is_visible() and submit_btn.is_enabled():
            submit_btn.click()
            page.wait_for_timeout(2000)
            print(f"[STATUS {idx + 1}/{len(created_leads)}] {company_name} -> {target_status}")
        else:
            print(f"[SKIP {idx + 1}/{len(created_leads)}] {company_name} -> {target_status} (button disabled or missing)")
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)

    page.screenshot(path=str(SHOTS_DIR / f"batch_lead_add_{len(created_leads)}_statuses.png"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create N leads in batch using Faker and LeadWorkflow.")
    parser.add_argument("--n", type=int, default=10, help="Number of leads to create (default: 10).")
    parser.add_argument("--country", type=str, default="United States", help="Lead country.")
    parser.add_argument("--country-code", type=str, default="+1", help="Phone country code.")
    parser.add_argument("--service", type=str, default="PPC", help="Service name.")
    parser.add_argument(
        "--update-statuses",
        action="store_true",
        help="After creating leads, log in as BDM and cycle each lead through LEAD STATUS options.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    leads = create_batch_leads(
        n=args.n,
        country=args.country,
        country_code=args.country_code,
        service=args.service,
        update_statuses=args.update_statuses,
    )
    print(f"\nDone. Created {len(leads)} lead(s).")
