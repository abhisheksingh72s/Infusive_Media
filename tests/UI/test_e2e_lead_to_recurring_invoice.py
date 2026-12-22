"""
End-to-End Test: Lead -> Won -> Project Configuration -> Billing Plan -> API Trigger -> Invoice Generation
=============================================================================================================
Chain of Modular Workflows:
  - workflows.lead.LeadWorkflow
  - workflows.project.ProjectDetailsWorkflow (Tab 1)
  - workflows.project.ServiceBudgetWorkflow (Tab 2)
  - workflows.project.ProjectBillingWorkflow (Tab 5)
  - workflows.billing.BillingSchedulerWorkflow
  - workflows.invoice.InvoiceWorkflow
"""

import os
import pathlib
import pytest
from playwright.sync_api import Page

from datetime import datetime
from pages.company_page import CompanyPage
from workflows.lead import LeadWorkflow
from workflows.project import (
    ProjectDetailsWorkflow,
    ServiceBudgetWorkflow,
    ProjectBillingWorkflow,
)
from workflows.billing import BillingSchedulerWorkflow
from workflows.invoice import InvoiceWorkflow
from utilities.matrix_data_generator import get_client_by_id, WORD_NUMBERS


@pytest.mark.ui
def test_e2e_lead_won_to_recurring_invoice_chain(page: Page, company_count: int, poc_count: int):
    """
    E2E Event Chain:
      Phase 1: Create Quick Lead (Pre-Sales role).
      Phase 1b: Add POCs to the company via dynamic #poc-form.
      Phase 2: BDM accepts lead from /my-leads & marks status as 'Won'.
      Phase 3: Login as Admin -> Configure Project Tab 1 (Details: Services, Currency, Budget, Duration, Start Date).
      Phase 4: Configure Project Tab 2 (Budget: Recurring service budget).
      Phase 5: Configure Project Tab 5 (Billing & Invoices) with Today's Date & Save via 'Create Plan'.
      Phase 6: Trigger Developer's Scheduler Test API.
      Phase 7: Validate generated Invoice in Master Invoices ledger (/invoice-list-page) and /allBillingPlans.
    """
    shots_dir = pathlib.Path("screenshots")
    shots_dir.mkdir(exist_ok=True)

    # 1. Instantiate modular workflows
    lead_flow = LeadWorkflow(page)
    company_page = CompanyPage(page)
    tab1_flow = ProjectDetailsWorkflow(page)
    tab2_flow = ServiceBudgetWorkflow(page)
    tab5_flow = ProjectBillingWorkflow(page)
    scheduler_flow = BillingSchedulerWorkflow(page)
    invoice_flow = InvoiceWorkflow(page)

    for c_idx in range(1, company_count + 1):
        client_def = get_client_by_id(c_idx)
        country = client_def["country"]
        country_code = client_def["country_code"]
        initial = client_def.get("initial", f"C{c_idx}")
        currency = client_def["pocs"][0]["currency"]
        budget = client_def["pocs"][0]["budget"]
        service = client_def["pocs"][0]["service"]

        timestamp = datetime.now().strftime("%d%H%M%S")
        company_name = f"{initial} Global {timestamp}_{c_idx}"
        company_email = f"contact+{initial.lower()}_{timestamp}@tekinspirations.com"
        company_phone = f"98{timestamp[:6]}{c_idx:02d}"

        print("\n" + "=" * 70)
        print(f"PROCESSING PIPELINE [{c_idx}/{company_count}]: {company_name} ({country})")
        print("=" * 70)

        # -------------------------------------------------------------------------
        # Phase 1: Pre-Sales creates Quick Lead
        # -------------------------------------------------------------------------
        lead = lead_flow.create_quick_lead(
            company_name=company_name,
            country=country,
            country_code=country_code,
            email=company_email,
            phone=company_phone,
            service=service,
        )
        assigned_bdm = lead["assigned_to"]
        page.screenshot(path=str(shots_dir / f"phase1_lead_created_{c_idx}.png"))

        # -------------------------------------------------------------------------
        # Phase 1b: Add Multi-POCs to Company via #poc-form
        # -------------------------------------------------------------------------
        if poc_count > 0:
            print(f"Adding {poc_count} POC(s) for '{company_name}' in /company...")
            company_page.go_to_company()
            page.wait_for_timeout(1000)
            company_page.search_company(company_name)
            page.wait_for_timeout(1500)
            company_page.expand_company_pocs(company_name)
            page.wait_for_timeout(1000)

            add_poc_btn = page.locator("button:has-text('Add New POC')").first
            if add_poc_btn.is_visible():
                company_page.click_add_new_poc_button()
                page.wait_for_timeout(1000)

                target_pocs = client_def["pocs"][:poc_count]
                for p_idx, p_def in enumerate(target_pocs):
                    if p_idx > 0:
                        company_page.click_add_more_poc_button(expected_next_index=p_idx)

                    poc_num_word = WORD_NUMBERS[p_idx] if p_idx < len(WORD_NUMBERS) else str(p_idx + 1)
                    poc_name = f"{initial} POC {poc_num_word}"
                    poc_email = f"qa.tekinspirations+{initial.lower()}_{p_idx}_{timestamp}@gmail.com"
                    poc_phone = f"97{timestamp[:6]}{p_idx:02d}"

                    company_page.fill_add_new_poc_form(
                        name=poc_name,
                        email=poc_email,
                        designation=p_def.get("designation", "Manager"),
                        phone=poc_phone,
                        country_code=country_code,
                        same_as_phone=True,
                        index=p_idx,
                    )

                company_page.save_add_new_poc_form()
                page.wait_for_timeout(2000)
                print(f"Added {len(target_pocs)} POC(s) to '{company_name}' ✓")

        # -------------------------------------------------------------------------
        # Phase 2: BDM accepts lead & converts to Won
        # -------------------------------------------------------------------------
        won_status = lead_flow.mark_lead_won(company_name, assigned_bdm)
        assert won_status == "Won", f"Expected Lead Status 'Won', got '{won_status}'"
        page.screenshot(path=str(shots_dir / f"phase2_lead_won_{c_idx}.png"))

        # -------------------------------------------------------------------------
        # Switch to Admin
        # -------------------------------------------------------------------------
        admin_email = os.environ.get("EMAIL")
        admin_pass = os.environ.get("PASSWORD")
        if not admin_email or not admin_pass:
            raise ValueError("Admin credentials (EMAIL and PASSWORD) must be defined in .env / environment.")
        lead_flow.login_page.logout()
        lead_flow.login_page.login(admin_email, admin_pass)
        lead_flow.login_page.wait_for_dashboard()

        # -------------------------------------------------------------------------
        # Phase 3: Project Tab 1 (Details)
        # -------------------------------------------------------------------------
        monthly_budget_val = str(int(float(budget))) if float(budget) >= 50 else "100"
        tab1_services = [service, "Meta Ads", "SEO", "UI/UX Design", "Web Development"]
        unique_services = []
        for s in tab1_services:
            if s not in unique_services:
                unique_services.append(s)
        while len(unique_services) < 5:
            for extra in ["Content Marketing", "Performance Marketing", "Social Media Marketing"]:
                if extra not in unique_services:
                    unique_services.append(extra)
                if len(unique_services) >= 5:
                    break

        tab1_data = tab1_flow.configure_details(
            company_name=company_name,
            currency=currency if currency in ["USD", "EUR", "GBP", "INR", "CAD", "AUD"] else "USD",
            status="Active",
            services=unique_services,
            monthly_budget=monthly_budget_val,
            duration="3",
        )
        page.screenshot(path=str(shots_dir / f"phase3_tab1_details_{c_idx}.png"))

        # -------------------------------------------------------------------------
        # Phase 4: Project Tab 2 (Service Budget)
        # -------------------------------------------------------------------------
        tab2_flow.configure_service_budget(service_type="Recurring", amount=int(monthly_budget_val), duration=3)
        page.screenshot(path=str(shots_dir / f"phase4_tab2_budget_{c_idx}.png"))

        # -------------------------------------------------------------------------
        # Phase 5: Project Tab 5 (Billing & Invoices) - Generate 2 Invoices per Company:
        #   Invoice 1: One-Time Milestone Plan
        #   Invoice 2: Recurring Retainer Plan
        # -------------------------------------------------------------------------
        # 5a. One-Time Plan -> Generates Invoice #1
        one_time_plan = tab5_flow.setup_one_time_billing_plan(
            company_name=company_name,
            currency=currency if currency in ["USD", "EUR", "GBP", "INR", "CAD", "AUD"] else "USD",
            unit_price=monthly_budget_val,
            service_name="PPC" if service != "PPC" else "Meta Ads",
            generate_invoice_now=True,
        )
        page.screenshot(path=str(shots_dir / f"phase5a_tab5_onetime_{c_idx}.png"))

        # 5b. Recurring Plan -> Generates Invoice #2
        plan = tab5_flow.setup_recurring_billing_plan(
            company_name=company_name,
            cycle="Monthly",
            currency=currency if currency in ["USD", "EUR", "GBP", "INR", "CAD", "AUD"] else "USD",
            unit_price=monthly_budget_val,
            service_name=service,
            generate_invoice_now=True,
        )
        page.screenshot(path=str(shots_dir / f"phase5b_tab5_recurring_{c_idx}.png"))

        # -------------------------------------------------------------------------
        # Phase 6: Scheduler Trigger
        # -------------------------------------------------------------------------
        api_result = scheduler_flow.trigger_scheduler_job(
            project_id=plan.get("project_id"),
            config_id=plan.get("config_id"),
            date_str=plan.get("today_str"),
        )

        # -------------------------------------------------------------------------
        # Phase 7: Verification in Invoices Ledger & Billing Plans Ledger
        # -------------------------------------------------------------------------
        invoices = invoice_flow.verify_all_invoices_in_ledger(company_name, expected_count=2)
        page.screenshot(path=str(shots_dir / f"phase6_invoice_ledger_{c_idx}.png"))

        scheduler_flow.verify_plan_in_ledger(company_name, expected_invoices=1)
        page.screenshot(path=str(shots_dir / f"phase7_billing_plans_ledger_{c_idx}.png"))

        # Print final verified evidence
        print("\n" + "=" * 60)
        print(f"PIPELINE [{c_idx}/{company_count}] VERIFIED EVIDENCE (2 Invoices Generated):")
        print(f"  Company Name:   {company_name}")
        for idx, inv in enumerate(invoices, 1):
            print(f"  Invoice #{idx}:   {inv.get('invoice_no')} | Amount: {inv.get('amount_usd') or inv.get('amount_inr')} | Status: {inv.get('status')}")
        print("=" * 60 + "\n")

        # -------------------------------------------------------------------------
        # Phase 8: BDM verifies the FIRST recurring invoice
        # -------------------------------------------------------------------------
        bdm_email = os.environ.get("BDM_EMAIL")
        bdm_pass = os.environ.get("BDM_PASSWORD")
        if bdm_email and bdm_pass:
            lead_flow.login_page.logout()
            lead_flow.login_page.login(bdm_email, bdm_pass)
            lead_flow.login_page.wait_for_dashboard()
            first_bdm_result = invoice_flow.inspect_invoice_as_bdm(
                company_name=company_name,
                row_index=0,
                screenshot_prefix=f"phase8_bdm_inv1_{c_idx}",
                shots_dir=str(shots_dir),
                try_verify=True,
            )
            print(f"[PHASE 8] BDM 1st Invoice buttons: {first_bdm_result['visible_buttons']} | verified={first_bdm_result['verified']}")

            # -------------------------------------------------------------------------
            # Phase 9: Trigger Scheduler again for subsequent recurring invoice
            # -------------------------------------------------------------------------
            scheduler_flow.trigger_scheduler_job(
                project_id=plan.get("project_id"),
                config_id=plan.get("config_id"),
                date_str=plan.get("today_str"),
            )
            page.screenshot(path=str(shots_dir / f"phase9_after_second_trigger_{c_idx}.png"))

            # -------------------------------------------------------------------------
            # Phase 10: BDM inspects LATER recurring invoice (read-only + download check)
            # -------------------------------------------------------------------------
            second_bdm_result = invoice_flow.inspect_invoice_as_bdm(
                company_name=company_name,
                row_index=0,
                screenshot_prefix=f"phase10_bdm_inv2_{c_idx}",
                shots_dir=str(shots_dir),
                try_verify=False,
            )
            print(f"[PHASE 10] BDM Later Invoice buttons: {second_bdm_result['visible_buttons']}")
        else:
            print("[SKIP] BDM_EMAIL / BDM_PASSWORD not set in environment; skipping Phases 8-10.")

