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
        Navigate to /invoice-list-page as BDM, search company, capture ledger & detail screenshots,
        log all visible action buttons, and optionally click Verify if present.
        """
        import pathlib

        out_dir = pathlib.Path(shots_dir)
        out_dir.mkdir(exist_ok=True)

        self.invoice_page.go_to_invoices()
        self.page.wait_for_timeout(1000)
        self.invoice_page.search_invoices(company_name)
        self.page.wait_for_timeout(1500)

        self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_ledger.png"))

        rows = self.invoice_page.get_table_rows()
        row_count = rows.count()
        assert row_count > row_index, (
            f"Expected invoice row index {row_index} for '{company_name}', found {row_count}"
        )

        row_data = self.invoice_page.get_invoice_row_data(row_index)
        target_row = rows.nth(row_index)
        view_btn = target_row.locator(
            "a, button:has-text('View'), button[aria-label*='view' i], button[title*='View' i]"
        ).first
        if view_btn.count() > 0 and view_btn.is_visible():
            view_btn.click()
            self.page.wait_for_timeout(2000)
        else:
            target_row.click()
            self.page.wait_for_timeout(2000)

        self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_detail.png"))

        visible_buttons = [
            b.inner_text().strip()
            for b in self.page.locator("button:visible").all()
            if b.inner_text().strip()
        ]
        logger.info(
            f"[BDM INSPECT] {screenshot_prefix} | Row: {row_data.get('invoice_no')} | "
            f"Status: {row_data.get('status')} | Buttons: {visible_buttons}"
        )

        verified = False
        if try_verify:
            verify_btn = self.page.locator("button:has-text('Verify')").first
            if verify_btn.count() > 0 and verify_btn.is_visible():
                verify_btn.click()
                self.page.wait_for_timeout(1500)
                confirm_btn = self.page.locator(
                    "button:has-text('Confirm'), button:has-text('Yes'), button:has-text('Submit')"
                ).first
                if confirm_btn.count() > 0 and confirm_btn.is_visible():
                    confirm_btn.click()
                    self.page.wait_for_timeout(2000)
                verified = True
                self.page.screenshot(path=str(out_dir / f"{screenshot_prefix}_after_verify.png"))
                logger.info(f"[BDM INSPECT] Clicked Verify on {row_data.get('invoice_no')}")
            else:
                logger.info(f"[BDM INSPECT] Verify button NOT visible on {row_data.get('invoice_no')}")

        return {
            "row_data": row_data,
            "visible_buttons": visible_buttons,
            "verified": verified,
        }
