"""
Project Billing Workflow (Tab 5)
================================
Encapsulates configuring billing schedules (Recurring / One-Time), line items,
taxes, auto-generate toggles, and saving the plan.
"""

import logging
from datetime import datetime
from playwright.sync_api import Page
from pages.project_page import ProjectPage

logger = logging.getLogger(__name__)


class ProjectBillingWorkflow:
    def __init__(self, page: Page):
        self.page = page
        self.project_page = ProjectPage(page)

    def _ensure_billing_entity_selected(self) -> None:
        """Select the required Billing Entity ('Company *') dropdown if it still shows 'Select company'."""
        btn = self.page.get_by_role("button", name="Select company")
        if btn.count() > 0 and btn.is_visible():
            logger.info("Selecting required Billing Entity ('Company *')...")
            btn.click()
            options = self.page.get_by_role("menuitem").or_(self.page.get_by_role("option"))
            preferred = options.filter(has_text="INFUSIVE")
            if preferred.count() > 0:
                preferred.first.wait_for(state="visible", timeout=5000)
                preferred.first.click()
                logger.info("Selected Billing Entity: INFUSIVE")
                return
            options.first.wait_for(state="visible", timeout=5000)
            logger.info(f"Selected Billing Entity: {options.first.inner_text().strip()}")
            options.first.click()

    def setup_recurring_billing_plan(
        self,
        company_name: str = None,
        cycle: str = "Weekly",
        currency: str = "USD",
        unit_price: str = "500",
        qty: str = "1",
        service_name: str = None,
        start_date: str = None,
        next_invoice_date: str = None,
        auto_generate: bool = True,
        generate_invoice_now: bool = True,
    ) -> dict:
        """
        Open Tab 5, configure recurring plan, add service, and save via 'Create Plan'
        or 'Create Plan & Generate Invoice Now'.
        """
        today_str = datetime.now().strftime("%Y-%m-%d")
        effective_start = start_date or today_str
        effective_next = next_invoice_date or today_str

        logger.info(f"Setting up Tab 5 Recurring Plan (Cycle: {cycle}, Currency: {currency}, Service: {service_name}, Next Date: {effective_next}, GenerateNow: {generate_invoice_now})...")
        self.project_page.open_billing_invoices_tab(company_name=company_name)
        self.page.wait_for_timeout(1000)

        self.project_page.select_billing_type("Recurring")
        self.project_page.select_billing_currency(currency)
        self._ensure_billing_entity_selected()
        self.project_page.select_billing_cycle(cycle)
        self.project_page.set_recurring_dates(start_date=effective_start, next_invoice_date=effective_next)
        self.project_page.toggle_auto_generate_invoice(enable=auto_generate)

        # Add Service Row
        self.project_page.click_add_service()
        self.project_page.fill_service_row(
            row_index=0,
            service_name=service_name or "",
            service_option_index=1,
            description=f"{cycle} Retainer Service",
            qty=qty,
            unit_price=unit_price,
            gst_percent="18",
        )

        # Ensure recipient email and billing entity are selected before submit
        self.project_page.select_to_email()
        self._ensure_billing_entity_selected()

        captured_config_id = None
        captured_project_id = None

        def on_response(response):
            nonlocal captured_config_id, captured_project_id
            if response.request.method in ("POST", "PUT"):
                try:
                    import re
                    match = re.search(r"/api/projects/(\d+)/billing", response.url)
                    if match:
                        captured_project_id = int(match.group(1))
                        logger.info(f"Captured Project ID: {captured_project_id}")

                    b = response.json()
                    logger.info(f"API Response [{response.status}] from {response.url}: {b}")
                    if isinstance(b, dict):
                        cfg_id = (
                            b.get("id")
                            or b.get("configId")
                            or b.get("billingConfigurationId")
                            or (b.get("data") if isinstance(b.get("data"), int) else None)
                            or (b.get("data", {}).get("id") if isinstance(b.get("data"), dict) else None)
                        )
                        if cfg_id:
                            captured_config_id = cfg_id
                            logger.info(f"Captured Billing Configuration ID: {captured_config_id}")
                except Exception:
                    pass

        self.page.on("response", on_response)

        # Click Create Plan
        logger.info(f"Submitting plan (generate_invoice_now={generate_invoice_now})...")
        self.project_page.click_create_plan(generate_invoice_now=generate_invoice_now)

        # Capture toast notification
        try:
            toast = self.page.locator(".chakra-toast, [role='status'], [role='alert']").first
            if toast.is_visible(timeout=5000):
                toast_msg = toast.inner_text().strip()
                logger.info(f"Captured Tab 5 Plan Submission Toast: '{toast_msg}'")
        except Exception:
            pass

        self.page.wait_for_timeout(2000)

        return {
            "config_id": captured_config_id,
            "project_id": captured_project_id,
            "today_str": today_str,
            "cycle": cycle,
            "currency": currency,
            "amount": str(float(unit_price) * float(qty)),
            "generate_invoice_now": generate_invoice_now,
        }

    def setup_one_time_billing_plan(
        self,
        company_name: str = None,
        currency: str = "USD",
        unit_price: str = "100",
        qty: str = "1",
        service_name: str = None,
        invoice_date: str = None,
        due_date: str = None,
        generate_invoice_now: bool = True,
    ) -> dict:
        """
        Open Tab 5, configure One-Time plan, add service, and save via 'Create Plan & Generate Invoice Now'.
        """
        today_str = datetime.now().strftime("%Y-%m-%d")
        effective_inv = invoice_date or today_str
        effective_due = due_date or today_str

        logger.info(f"Setting up Tab 5 One-Time Plan (Currency: {currency}, Service: {service_name}, Date: {effective_inv}, GenerateNow: {generate_invoice_now})...")
        self.project_page.open_billing_invoices_tab(company_name=company_name)
        self.page.wait_for_timeout(1000)

        self.project_page.select_billing_type("One-Time")
        self.project_page.select_billing_currency(currency)
        self._ensure_billing_entity_selected()
        self.project_page.set_one_time_dates(invoice_date=effective_inv, due_date=effective_due)

        # Add Service Row
        self.project_page.click_add_service()
        self.project_page.fill_service_row(
            row_index=0,
            service_name=service_name or "",
            service_option_index=1,
            description="One-Time Milestone Service",
            qty=qty,
            unit_price=unit_price,
            gst_percent="18",
        )

        # Ensure recipient email and billing entity are selected before submit
        self.project_page.select_to_email()
        self._ensure_billing_entity_selected()

        # Submit plan
        logger.info(f"Submitting One-Time plan (generate_invoice_now={generate_invoice_now})...")
        self.project_page.click_create_plan(generate_invoice_now=generate_invoice_now)

        try:
            toast = self.page.locator(".chakra-toast, [role='status'], [role='alert']").first
            if toast.is_visible(timeout=5000):
                logger.info(f"Captured One-Time Plan Submission Toast: '{toast.inner_text().strip()}'")
        except Exception:
            pass

        self.page.wait_for_timeout(2500)

        return {
            "billing_type": "One-Time",
            "currency": currency,
            "amount": str(float(unit_price) * float(qty)),
            "generate_invoice_now": generate_invoice_now,
        }
