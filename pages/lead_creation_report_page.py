import logging
import os
import re
from typing import Any, Dict, List
from playwright.sync_api import Page, Locator
from utilities.datepicker_helper import DatePickerHelper
from utilities.table_json_parser import TableJsonParser

logger = logging.getLogger(__name__)


class LeadCreationReportPage:
    """Page Object Model for the Lead Creation Report page (/creation-report)."""

    def __init__(self, page: Page):
        self.page = page
        env_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login")
        clean_base = env_url.replace("/login", "").rstrip("/")
        self.report_url = f"{clean_base}/creation-report"

        # Sidebar & Heading Locators
        self.report_module_menu: Locator = page.locator("a:has-text('Report'), button:has-text('Report'), .nav-item:has-text('Report')")
        self.creation_report_submenu: Locator = page.locator("a[href='/creation-report'], a:has-text('Creation Report')")
        self.heading: Locator = page.locator("p:has-text('Lead Creation Report'), p:has-text('Creation Report')").first
        self.page_heading: Locator = page.locator("p.text_xxl, h1, h2, .page-title, .heading")

        # Toolbar Locators
        self.search_input: Locator = page.locator("input[placeholder*='Search' i]").first
        self.user_status_select: Locator = page.locator("select.chakra-select").first
        self.date_range_input: Locator = page.locator("input[placeholder='Select Date Range']").first

        # Filter Popover Locators
        self.filter_btn: Locator = page.locator("button:has-text('Filter')").first
        self.filter_popover: Locator = page.locator("section[role='dialog']:has(button:has-text('Apply'))").first
        self.filter_search_input: Locator = self.filter_popover.locator("input").last
        self.filter_reset_btn: Locator = self.filter_popover.locator("button:has-text('Reset')")
        self.filter_apply_btn: Locator = self.filter_popover.locator("button:has-text('Apply')")

        # Sort By, Columns & Export Locators
        self.sort_by_btn: Locator = page.locator("p:has-text('Sort By') + button").first
        self.sort_popover: Locator = page.locator("section[role='dialog']:has-text('Sort By')").first
        self.columns_btn: Locator = page.locator("button:has-text('Columns (')").first
        self.columns_popover: Locator = page.locator("section[role='dialog']:has-text('Show / Hide Columns')").first
        self.export_btn: Locator = page.locator("button:has-text('Export')").first

        # Table Locators
        self.table_locator: Locator = page.locator("table.chakra-table, table").first
        self.header_cells: Locator = page.locator("table thead tr th")
        self.body_rows: Locator = page.locator("table tbody tr")
        self.footer_row: Locator = page.locator("table tfoot tr:has-text('Grand Total'), table tfoot tr, table tbody tr:has-text('Grand Total')")

        # Pagination Locators
        self.pagination_info: Locator = page.locator("p:has-text('Showing')").first
        self.page_size_select: Locator = page.locator("select.chakra-select").last
        self.prev_page_btn: Locator = page.locator("ul.pagination li.previous a, button:has-text('Prev')").first
        self.next_page_btn: Locator = page.locator("ul.pagination li.next a, button:has-text('Next')").first

    def navigate(self):
        """Navigate to Lead Creation Report (/creation-report) via sidebar links or direct URL."""
        logger.info("Navigating to Lead Creation Report at %s...", self.report_url)
        try:
            report_menu = self.page.locator("a:has-text('Report')").first
            if report_menu.is_visible(timeout=3000):
                report_menu.click()
                self.page.wait_for_timeout(500)
                creation_sub = self.page.locator("a[href='/creation-report'], a:has-text('Creation Report')").first
                if creation_sub.is_visible(timeout=2000):
                    creation_sub.click()
                else:
                    self.page.goto(self.report_url, wait_until="domcontentloaded")
            else:
                self.page.goto(self.report_url, wait_until="domcontentloaded")
        except Exception:
            self.page.goto(self.report_url, wait_until="domcontentloaded")

        self.heading.wait_for(state="visible", timeout=15000)
        self.table_locator.wait_for(state="visible", timeout=15000)
        self.page.wait_for_timeout(1200)
        logger.info("Lead Creation Report loaded successfully at %s", self.page.url)

    def click_report_module(self):
        """Click Report module in sidebar navigation."""
        self.report_module_menu.first.click()
        self.page.wait_for_timeout(500)

    def click_creation_report(self):
        """Click Creation Report sub-menu item."""
        self.creation_report_submenu.first.click()
        self.page.wait_for_timeout(1000)

    def get_page_title(self) -> str:
        """Get the page header title text."""
        title_text = self.heading.inner_text().strip() if self.heading.is_visible() else ""
        return title_text

    def get_table_headers(self) -> List[str]:
        """Extract all column header text dynamically from DOM table thead."""
        headers = [th.inner_text().strip() for th in self.header_cells.all()]
        logger.info("Extracted %d UI Table Headers: %s", len(headers), headers)
        return headers

    def extract_row_to_json(self, row_locator: Locator, headers: List[str]) -> Dict[str, Any]:
        """Extract cell text from row locator and convert into a JSON dictionary."""
        cells = row_locator.locator("td").all()
        cell_values = [cell.inner_text().strip() for cell in cells]
        row_json = TableJsonParser.convert_row_to_json(headers, cell_values)

        if "userName" in row_json and "User Name" not in row_json:
            row_json["User Name"] = str(row_json["userName"]).strip()

        return row_json

    def extract_table_to_json(self) -> List[Dict[str, Any]]:
        """Extract all tbody rows dynamically into a list of JSON dictionaries."""
        headers = self.get_table_headers()
        rows_json = []

        for row in self.body_rows.all():
            if row.locator("td").count() < 2:
                continue
            row_text = row.inner_text().strip()
            if "GRAND TOTAL" in row_text.upper():
                continue
            if len(row_text) > 0:
                rows_json.append(self.extract_row_to_json(row, headers))

        logger.info("Extracted %d user rows from Creation Report DOM", len(rows_json))
        return rows_json

    def extract_grand_total_json(self) -> Dict[str, Any]:
        """Extract Grand Total row from tfoot (or footer row) into JSON dictionary."""
        headers = self.get_table_headers()
        if self.footer_row.count() > 0:
            footer_text = self.footer_row.first.inner_text().strip()
            if "GRAND TOTAL" in footer_text.upper() or "TOTAL" in footer_text.upper():
                grand_total_json = self.extract_row_to_json(self.footer_row.first, headers)
                logger.info("Extracted Grand Total JSON: %s", grand_total_json)
                return grand_total_json
        return {}

    def search_by_name(self, name: str):
        """Type name into the search input and wait for table update."""
        self.search_input.fill(name)
        self.page.wait_for_timeout(1200)

    def clear_search(self):
        """Clear the search input and wait for table update."""
        self.search_input.fill("")
        self.page.wait_for_timeout(1200)

    def select_user_status(self, value: str):
        """Select user status dropdown ('Active', 'Inactive', or 'All')."""
        self.user_status_select.select_option(value)
        self.page.wait_for_timeout(1200)

    def get_user_status_options(self) -> List[str]:
        """Return available option values from the User Status dropdown."""
        return self.user_status_select.locator("option").evaluate_all(
            "els => els.map(e => e.value)"
        )

    def open_filter_popover(self):
        """Open the Filter popover dialog."""
        self.filter_btn.click()
        self.filter_popover.wait_for(state="visible", timeout=5000)

    def get_filter_categories(self) -> List[str]:
        """Return radio category values inside Filter popover."""
        return self.filter_popover.locator("input[type='radio']").evaluate_all(
            "els => els.map(e => e.value)"
        )

    def select_filter_category(self, category: str):
        """Select a radio category inside Filter popover."""
        self.filter_popover.locator(f"div:has(> p:text-is('{category}')) label, label:has(input[value='{category}'])").first.click()
        self.page.wait_for_timeout(400)

    def apply_filter_items(self, item_names: List[str], search_text: str = ""):
        """Select items inside the active Filter category and click Apply."""
        if search_text:
            self.filter_search_input.fill(search_text)
            self.page.wait_for_timeout(400)
        for name in item_names:
            self.filter_popover.locator(f"p:text-is('{name}')").first.click()
            self.page.wait_for_timeout(200)
        self.filter_apply_btn.click()
        self.page.wait_for_timeout(1200)

    def reset_filter(self):
        """Open Filter if needed and click Reset."""
        if not self.filter_popover.is_visible():
            self.open_filter_popover()
        self.filter_reset_btn.click()
        self.page.wait_for_timeout(1200)

    def open_sort_popover(self):
        """Open Sort By popover."""
        self.sort_by_btn.click()
        self.sort_popover.wait_for(state="visible", timeout=5000)

    def get_sort_options(self) -> List[str]:
        """Return all sort option labels from Sort By popover."""
        return [
            p.inner_text().strip()
            for p in self.sort_popover.locator("p.chakra-text").all()
            if p.inner_text().strip() and p.inner_text().strip() != "Sort By"
        ]

    def select_sort_option(self, option_text: str):
        """Open Sort By popover if closed and select the given sort option."""
        if not self.sort_popover.is_visible():
            self.open_sort_popover()
        self.sort_popover.locator(f"p:text-is('{option_text}')").first.click()
        self.page.wait_for_timeout(1200)

    def open_columns_popover(self):
        """Open Show / Hide Columns popover."""
        self.columns_btn.click()
        self.columns_popover.wait_for(state="visible", timeout=5000)

    def get_columns_button_text(self) -> str:
        """Return current button text like 'Columns (15/15)'."""
        return (self.columns_btn.inner_text() or "").strip()

    def get_available_column_names(self) -> List[str]:
        """Return all column checkbox labels inside Show / Hide Columns popover."""
        if not self.columns_popover.is_visible():
            self.open_columns_popover()
        return [p.inner_text().strip() for p in self.columns_popover.locator("label p").all() if p.inner_text().strip()]

    def toggle_column(self, column_name: str, should_be_checked: bool):
        """Check or uncheck a column checkbox inside Show / Hide Columns popover."""
        if not self.columns_popover.is_visible():
            self.open_columns_popover()
        label = self.columns_popover.locator(f"label:has(p:text-is('{column_name}'))").first
        checkbox = label.locator("input[type='checkbox']").first
        if checkbox.is_checked() != should_be_checked:
            label.click()
            self.page.wait_for_timeout(200)

    def select_all_columns(self):
        """Click 'Select all' inside Show / Hide Columns popover."""
        if not self.columns_popover.is_visible():
            self.open_columns_popover()
        self.columns_popover.locator("button:has-text('Select all')").click()
        self.page.wait_for_timeout(300)

    def clear_all_columns(self):
        """Click 'Clear all' inside Show / Hide Columns popover."""
        if not self.columns_popover.is_visible():
            self.open_columns_popover()
        self.columns_popover.locator("button:has-text('Clear all')").click()
        self.page.wait_for_timeout(300)

    def close_columns_popover(self):
        """Close the Show / Hide Columns popover."""
        if self.columns_popover.is_visible():
            self.columns_popover.locator("button[aria-label='Close']").click()
            self.page.wait_for_timeout(200)

    def select_date_range(self, from_date: Any, to_date: Any) -> str:
        """Select a date range using DatePickerHelper calendar controls without hanging on networkidle."""
        from_y, from_m, from_d = DatePickerHelper.parse_date(from_date)
        to_y, to_m, to_d = DatePickerHelper.parse_date(to_date)

        self.date_range_input.scroll_into_view_if_needed()
        cal = self.page.locator("div.react-datepicker__month-container, div.react-datepicker").first
        self.page.evaluate("if (document.activeElement) document.activeElement.blur()")
        self.page.wait_for_timeout(200)
        if not cal.is_visible():
            self.date_range_input.click()
            self.page.wait_for_timeout(300)
        cal.wait_for(state="visible", timeout=10000)

        DatePickerHelper._select_year_and_month(self.page, from_y, from_m)
        DatePickerHelper._click_day(self.page, from_d)
        self.page.wait_for_timeout(300)

        DatePickerHelper._select_year_and_month(self.page, to_y, to_m)
        DatePickerHelper._click_day(self.page, to_d)
        self.page.wait_for_timeout(1200)

        return (self.date_range_input.input_value() or self.date_range_input.text_content() or "").strip()

    def get_pagination_text(self) -> str:
        """Return pagination label text."""
        if self.pagination_info.is_visible():
            return (self.pagination_info.inner_text() or "").strip()
        return ""

    def select_page_size(self, size: str):
        """Select pagination page size ('50', '100', '200', '500')."""
        self.page_size_select.select_option(size)
        self.page.wait_for_timeout(1000)

    def click_export_and_download(self):
        """Click Export button and return Playwright Download object."""
        with self.page.expect_download(timeout=20000) as download_info:
            self.export_btn.click()
        return download_info.value
