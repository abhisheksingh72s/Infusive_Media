import logging
import os
import re
from typing import Any, Dict, List, Optional
from playwright.sync_api import Page, Locator, Response
from utilities.datepicker_helper import DatePickerHelper

logger = logging.getLogger(__name__)

# Standard UI Column Headers for Lead Assignment Report
EXPECTED_ASSIGNMENT_HEADERS = [
    "S.No",
    "User Name",
    "Total Leads",
    "Accepted",
    "Not Accepted",
    "Rejected",
    "Assigned",
    "Contacted",
    "Requirement Gathering",
    "Proposal Shared",
    "Negotiation",
    "Decision Pending",
    "Won",
    "Lost",
    "Not Interested"
]

HEADER_KEY_MAP = {
    "S.No": "sNo",
    "User Name": "userName",
    "Total Leads": "createdLeads",
    "Created Leads": "createdLeads",
    "Accepted": "accepted",
    "Not Accepted": "notAccepted",
    "Rejected": "rejected",
    "Assigned": "assigned",
    "Contacted": "contacted",
    "Requirement Gathering": "requirementGathering",
    "Proposal Shared": "proposalShared",
    "Negotiation": "negotiation",
    "Decision Pending": "decisionPending",
    "Won": "won",
    "Lost": "lost",
    "Not Interested": "notInterested",
}


class LeadAssignmentReportPage:
    """Page Object Model for the Lead Assignment Report page with dynamic DOM extraction."""

    def __init__(self, page: Page):
        self.page = page
        env_url = os.getenv("BASE_URL") or "https://infusive-front.jobvritta.com/login"
        clean_base = env_url.replace("/login", "").rstrip("/")
        self.report_url = f"{clean_base}/assign-report"

        # Captured API response holder
        self.captured_api_payloads: List[Dict[str, Any]] = []

        # Locators based on Chakra UI DOM
        self.heading: Locator = page.locator("p:has-text('Lead Assignment Report')")
        self.search_input: Locator = page.locator("input[placeholder='Search by name']")
        self.user_status_select: Locator = page.locator("select.chakra-select").first
        self.date_range_input: Locator = page.locator("input[placeholder='Select Date Range']")

        # Filter Popover Locators
        self.filter_btn: Locator = page.locator("button:has-text('Filter')").first
        self.filter_popover: Locator = page.locator("section[role='dialog']:has(button:has-text('Apply'))").first
        self.filter_search_input: Locator = self.filter_popover.locator("input").last
        self.filter_reset_btn: Locator = self.filter_popover.locator("button:has-text('Reset')")
        self.filter_apply_btn: Locator = self.filter_popover.locator("button:has-text('Apply')")

        # Sort By & Columns & Export Locators
        self.sort_by_btn: Locator = page.locator("p:has-text('Sort By') + button").first
        self.sort_popover: Locator = page.locator("section[role='dialog']:has-text('User Name (Z-A)')").first
        self.columns_btn: Locator = page.locator("button:has-text('Columns (')").first
        self.columns_popover: Locator = page.locator("section[role='dialog']:has-text('Show / Hide Columns')").first
        self.export_btn: Locator = page.locator("button:has-text('Export')").first

        # Table Locators
        self.table: Locator = page.locator("table.chakra-table").first
        self.header_cells: Locator = page.locator("thead.table_header tr th")
        self.body_rows: Locator = page.locator("tbody tr")
        self.grand_total_row: Locator = page.locator("tfoot tr:has-text('Grand Total'), tbody tr:has-text('Grand Total')")

        # Pagination Locators
        self.pagination_info: Locator = page.locator("p:has-text('Showing')")
        self.page_size_select: Locator = page.locator("select.chakra-select").last
        self.prev_page_btn: Locator = page.locator("ul.pagination li.previous a").first
        self.next_page_btn: Locator = page.locator("ul.pagination li.next a").first

    def attach_network_listener(self):
        """Listen to incoming network responses to capture report API payloads."""
        def handle_response(response: Response):
            if "/api/" in response.url.lower():
                logger.info("API RESPONSE CAPTURED: %s [%d] %s", response.request.method, response.status, response.url)
                if response.status == 200:
                    try:
                        data = response.json()
                        self.captured_api_payloads.append({
                            "url": response.url,
                            "method": response.request.method,
                            "data": data
                        })
                    except Exception:
                        pass
        self.page.on("response", handle_response)

    def navigate(self):
        """Navigate to Lead Assignment Report page via sidebar or direct URL."""
        logger.info("Navigating to Lead Assignment Report at %s...", self.report_url)
        
        self.attach_network_listener()

        # Try clicking sidebar Report menu -> Assignment Report (/assign-report)
        try:
            report_menu = self.page.locator("a:has-text('Report')").first
            if report_menu.is_visible(timeout=3000):
                report_menu.click()
                self.page.wait_for_timeout(500)
                assign_sub = self.page.locator("a[href='/assign-report'], a:has-text('Assignment Report')").first
                if assign_sub.is_visible(timeout=2000):
                    assign_sub.click()
                else:
                    self.page.goto(self.report_url, wait_until="domcontentloaded")
            else:
                self.page.goto(self.report_url, wait_until="domcontentloaded")
        except Exception:
            self.page.goto(self.report_url, wait_until="domcontentloaded")

        self.heading.wait_for(state="visible", timeout=15000)
        self.table.wait_for(state="visible", timeout=15000)
        self.page.wait_for_timeout(1200)
        logger.info("Lead Assignment Report loaded successfully at %s", self.page.url)

    def get_table_headers(self) -> List[str]:
        """Extract clean text of all table headers from DOM."""
        headers = []
        count = self.header_cells.count()
        for idx in range(count):
            txt = (self.header_cells.nth(idx).text_content() or "").strip()
            headers.append(txt)
        logger.info("Extracted %d headers from DOM: %s", len(headers), headers)
        return headers

    def extract_table_to_json(self) -> List[Dict[str, Any]]:
        """
        Extract all user rows from the DOM table into structured JSON dictionaries.
        Excludes the Grand Total row.
        """
        headers = self.get_table_headers()
        rows_data = []
        total_rows = self.body_rows.count()

        for idx in range(total_rows):
            row = self.body_rows.nth(idx)
            row_text = row.text_content() or ""
            
            # Skip Grand Total row
            if "Grand Total" in row_text:
                continue

            cells = row.locator("td")
            cell_count = cells.count()
            if cell_count < 2:
                continue

            row_dict = {}
            for col_idx in range(min(len(headers), cell_count)):
                header_name = headers[col_idx]
                key = HEADER_KEY_MAP.get(header_name, header_name.lower())
                cell_text = (cells.nth(col_idx).text_content() or "").strip()

                # Cast numeric columns to integer
                if key in ["sNo", "createdLeads", "accepted", "notAccepted", "rejected",
                            "assigned", "contacted", "requirementGathering", "proposalShared",
                            "negotiation", "decisionPending", "won", "lost", "notInterested"]:
                    try:
                        row_dict[key] = int(cell_text.replace(",", ""))
                    except (ValueError, TypeError):
                        row_dict[key] = 0
                else:
                    row_dict[key] = cell_text

            rows_data.append(row_dict)

        logger.info("Extracted %d user rows from DOM table body.", len(rows_data))
        return rows_data

    def extract_grand_total_json(self) -> Dict[str, Any]:
        """Extract and parse the '📊 Grand Total' row from DOM."""
        headers = self.get_table_headers()
        total_dict = {"userName": "Grand Total"}

        if not self.grand_total_row.is_visible():
            logger.warning("Grand Total row not visible directly, searching in body rows...")
            row = self.page.locator("tbody tr").last
        else:
            row = self.grand_total_row.first

        cells = row.locator("td")
        cell_count = cells.count()

        for col_idx in range(min(len(headers), cell_count)):
            header_name = headers[col_idx]
            key = HEADER_KEY_MAP.get(header_name, header_name.lower())
            cell_text = (cells.nth(col_idx).text_content() or "").strip()

            if key in ["createdLeads", "accepted", "notAccepted", "rejected",
                        "assigned", "contacted", "requirementGathering", "proposalShared",
                        "negotiation", "decisionPending", "won", "lost", "notInterested"]:
                try:
                    total_dict[key] = int(cell_text.replace(",", ""))
                except (ValueError, TypeError):
                    total_dict[key] = 0
            elif key == "userName":
                total_dict[key] = cell_text

        logger.info("Extracted Grand Total from DOM: %s", total_dict)
        return total_dict

    def search_by_name(self, name: str):
        """Type name into the search bar and wait for UI table refresh."""
        self.search_input.fill(name)
        self.page.wait_for_timeout(1200)

    def clear_search(self):
        """Clear the search input and wait for UI table refresh."""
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

    def select_filter_category(self, category: str):
        """Select a radio category inside Filter popover (e.g. 'Assign To', 'Created By', 'Source Filter', 'Department', 'Team')."""
        self.filter_popover.locator(f"div:has(> p:text-is('{category}')) label, label:has(input[value='{category}'])").first.click()
        self.page.wait_for_timeout(400)

    def apply_filter_items(self, item_names: List[str], search_text: str = ""):
        """Select items inside the currently active Filter category and click Apply."""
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
        """Return current button text like 'Columns (13/13)'."""
        return (self.columns_btn.inner_text() or "").strip()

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

    def select_page_size(self, size: str):
        """Select pagination page size ('50', '100', '200', '500')."""
        self.page_size_select.select_option(size)
        self.page.wait_for_timeout(1000)

    def click_export_and_download(self):
        """Click Export button and return Playwright Download object."""
        with self.page.expect_download(timeout=20000) as download_info:
            self.export_btn.click()
        return download_info.value

    def get_pagination_text(self) -> str:
        """Return the pagination label, e.g., 'Showing 1-10 of 10 records'."""
        if self.pagination_info.is_visible():
            return (self.pagination_info.text_content() or "").strip()
        return ""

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

    def get_captured_report_data(self) -> Optional[List[Dict[str, Any]]]:
        """Return the extracted backend API rows captured during page load."""
        for item in self.captured_api_payloads:
            logger.info("Inspecting captured API call: %s %s", item.get("method"), item.get("url"))
            payload = item.get("data")
            if isinstance(payload, dict):
                if "data" in payload and isinstance(payload["data"], list):
                    return payload["data"]
            elif isinstance(payload, list):
                return payload
        return None
