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
