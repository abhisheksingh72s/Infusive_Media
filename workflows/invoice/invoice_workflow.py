"""
Invoice Ledger Workflow
=======================
Encapsulates searching, inspecting, and asserting generated invoices
in the Master Invoices ledger (/invoice-list-page).
"""

import logging
from playwright.sync_api import Page
from pages.invoice_page import InvoicePage

logger = logging.getLogger(__name__)


class InvoiceWorkflow:
    def __init__(self, page: Page):
        self.page = page
        self.invoice_page = InvoicePage(page)

    def verify_invoice_in_ledger(
        self,
        company_name: str,
        expected_status: str = "Pending",
    ) -> dict:
        """Search invoices by company/project and assert presence and status."""
        logger.info(f"Checking Invoices ledger for '{company_name}'...")
        self.invoice_page.go_to_invoices()
        self.page.wait_for_timeout(1000)
        self.invoice_page.search_invoices(company_name)
        self.page.wait_for_timeout(1000)

        rows = self.invoice_page.get_table_rows()
        inv_data = {}
        assert rows.count() > 0, f"Expected at least 1 invoice row in Ledger for '{company_name}', but found 0!"

        inv_data = self.invoice_page.get_invoice_row_data(0)
        if inv_data:
            inv_data["invoice_number"] = inv_data.get("invoice_no")
        logger.info(f"Verified Invoice in Ledger: {inv_data}")
        if expected_status:
            assert expected_status.lower() in inv_data["status"].lower(), (
                f"Expected status '{expected_status}', got '{inv_data['status']}'"
            )

        return inv_data

    def verify_all_invoices_in_ledger(
        self,
        company_name: str,
        expected_count: int = 2,
    ) -> list[dict]:
        """Search invoices by company and assert that all expected invoices are present."""
        logger.info(f"Checking Invoices ledger for '{company_name}' (expected count: {expected_count})...")
        self.invoice_page.go_to_invoices()
        self.page.wait_for_timeout(1000)
        self.invoice_page.search_invoices(company_name)
        self.page.wait_for_timeout(1500)

        rows = self.invoice_page.get_table_rows()
        count = rows.count()
        logger.info(f"Found {count} invoice rows for '{company_name}' in Ledger.")
        assert count >= expected_count, (
            f"Expected at least {expected_count} invoices for '{company_name}', but found {count}!"
        )

        invoices = []
        for i in range(count):
            row_data = self.invoice_page.get_invoice_row_data(i)
            invoices.append(row_data)
            logger.info(f"  Invoice #{i+1}: No='{row_data.get('invoice_no')}', Amount='{row_data.get('amount_usd') or row_data.get('amount_inr')}', Status='{row_data.get('status')}'")

        return invoices

    def inspect_invoice_as_bdm(
        self,
        company_name: str,
        row_index: int = 0,
        screenshot_prefix: str = "bdm_invoice",
        shots_dir: str = "screenshots",
        try_verify: bool = False,
    ) -> dict:
        """
        Navigate to /my-project -> Project Detail -> Billing & Invoices -> Invoices as BDM,
        capture screenshots, log all visible action buttons, and optionally click Verify if present.
        """
        import pathlib

        out_dir = pathlib.Path(shots_dir)
        out_dir.mkdir(exist_ok=True)

        base_url = self.invoice_page.get_base_url()
        self.page.goto(f"{base_url}/my-project", wait_until="domcontentloaded", timeout=30000)

        project_row = self.page.get_by_role("row").filter(has_text=company_name)
        project_row.wait_for(state="visible", timeout=20000)
        project_link = project_row.get_by_role("link").filter(has_text=company_name)
        if project_link.count() > 0:
            project_link.click()
        else:
            project_row.get_by_role("cell").filter(has_text=company_name).click()

        billing_tab = self.page.get_by_role("tab", name="Billing & Invoices")
        billing_tab.wait_for(state="visible", timeout=20000)
        billing_tab.click()

        invoices_subtab = self.page.get_by_role("tab", name="Invoices").or_(
            self.page.get_by_role("button", name="Invoices", exact=True)
        )
        invoices_subtab.wait_for(state="visible", timeout=20000)
        invoices_subtab.click()

        rows = self.page.locator("table tbody tr")
        rows.first.wait_for(state="visible", timeout=20000)
        self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_ledger.png"))

        row_count = rows.count()
        assert row_count > row_index, (
            f"Expected invoice row index {row_index} for '{company_name}', found {row_count}"
        )

        target_row = rows.nth(row_index)
        row_data = {"raw": target_row.inner_text().replace("\n", " | ").strip()}
        self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_detail.png"))

        visible_buttons = [
            (b.inner_text().strip() or b.get_attribute("aria-label") or b.get_attribute("title") or "")
            for b in target_row.get_by_role("button").all()
            if (b.inner_text().strip() or b.get_attribute("aria-label") or b.get_attribute("title"))
        ]
        logger.info(
            f"[BDM INSPECT] {screenshot_prefix} | Row: {row_data.get('raw')[:120]} | "
            f"Buttons: {visible_buttons}"
        )

        verified = False
        if try_verify:
            verify_btn = target_row.get_by_role("button", name="Verify invoice").or_(
                target_row.get_by_role("button", name="Verify")
            )
            if verify_btn.count() > 0 and verify_btn.is_visible():
                verify_btn.click()
                confirm_btn = self.page.get_by_role("dialog").get_by_role(
                    "button", name="Confirm"
                ).or_(
                    self.page.get_by_role("dialog").get_by_role("button", name="Verify")
                )
                if confirm_btn.count() > 0 and confirm_btn.is_visible():
                    confirm_btn.click()
                    self.page.get_by_role("dialog").wait_for(state="hidden", timeout=15000)
                verified = True
                self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_after_verify.png"))
                logger.info(f"[BDM INSPECT] Clicked Verify on {row_data.get('raw')[:80]}")
            else:
                logger.info(f"[BDM INSPECT] Verify button NOT visible on {row_data.get('raw')[:80]}")

        return {
            "row_data": row_data,
            "visible_buttons": visible_buttons,
            "verified": verified,
        }
