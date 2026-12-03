import logging
import os
import re
from typing import Any, Dict, List, Optional
from playwright.sync_api import Page, Locator, Response
from utilities.datepicker_helper import DatePickerHelper

logger = logging.getLogger(__name__)

# Standard UI Column Headers for Source Wise Report (16 columns)
EXPECTED_SOURCE_WISE_HEADERS = [
    "Source",
    "Created Leads",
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
    "Not Interested",
    "Duplicate",
    "Unassigned"
]

HEADER_KEY_MAP = {
    "Source": "sourceName",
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
    "Duplicate": "duplicate",
    "Unassigned": "unassigned"
}

MODAL_HEADER_KEY_MAP = {
    "S.NO": "sNo",
    "User Name": "userName",
    "Source": "sourceName",
    "Created Leads": "createdLeads",
    "Accepted": "accepted",
    "Not Accepted": "notAccepted",
    "Pending": "pending",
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
    "Duplicate": "duplicate",
    "Unassigned": "unassigned"
}


class SourceWiseReportPage:
    """Page Object Model for the Source Wise Report page with dynamic DOM extraction."""

    def __init__(self, page: Page):
        self.page = page
        env_url = os.getenv("BASE_URL") or "https://infusive-front.jobvritta.com/login"
        clean_base = env_url.replace("/login", "").rstrip("/")
        self.report_url = f"{clean_base}/source-wise-report"

        # Captured API response holder
        self.captured_api_payloads: List[Dict[str, Any]] = []

        # Locators based on Chakra UI DOM
        self.heading: Locator = page.locator("p:has-text('Source Wise Report')").first
        self.search_input: Locator = page.locator("input[placeholder='Search by source']")
        self.date_range_input: Locator = page.locator("input[placeholder='Select Date Range']")

        # Filter Popover Locators
        self.filter_btn: Locator = page.locator("button[aria-controls*='popover-content']:has-text('Filter'), button:has-text('Filter')").first
        self.filter_popover: Locator = page.locator("section[role='dialog']:has(button:has-text('Apply'))").first
        self.filter_search_input: Locator = page.locator("input[placeholder*='Search']")
        self.filter_reset_btn: Locator = page.locator("button:has-text('Reset')")
        self.filter_apply_btn: Locator = page.locator("button:has-text('Apply')")

        # Columns Show/Hide & Export Locators
        self.columns_btn: Locator = page.locator("button:has-text('Columns')").first
        self.columns_popover: Locator = page.locator("section[role='dialog']:has-text('Show / Hide Columns')").first
        self.export_btn: Locator = page.locator("button:has-text('Export')").first

        # Table Locators
        self.table: Locator = page.locator("table.chakra-table").first
        self.header_cells: Locator = page.locator("table thead tr th")
        self.body_rows: Locator = page.locator("table tbody tr")
        self.footer_row: Locator = page.locator("table tfoot tr, table tbody tr:has-text('Grand Total')")
        self.grand_total_row: Locator = self.footer_row

        # Pagination Locators
        self.pagination_info: Locator = page.locator("p:has-text('Showing')")
        self.page_size_select: Locator = page.locator("select.chakra-select").last

        # Modal Drilldown Locators
        self.modal_content: Locator = page.locator("section.chakra-modal__content").first
        self.modal_title: Locator = page.locator("section.chakra-modal__content p.chakra-text").first
        self.radio_source_wise: Locator = page.locator("section.chakra-modal__content label:has-text('Source Wise')").first
        self.radio_user_wise: Locator = page.locator("section.chakra-modal__content label:has-text('User Wise')").first
        self.modal_close_btn: Locator = page.locator("section.chakra-modal__content button.chakra-modal__close-btn").first
        self.modal_header_cells: Locator = page.locator("section.chakra-modal__content thead tr th")
        self.modal_body_rows: Locator = page.locator("section.chakra-modal__content tbody tr")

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
        """Navigate to Source Wise Report page via sidebar or direct URL."""
        logger.info("Navigating to Source Wise Report at %s...", self.report_url)
        if "/login" in self.page.url:
            try:
                self.page.wait_for_url(lambda u: "/login" not in u, timeout=15000)
            except Exception:
                pass

        self.attach_network_listener()

        try:
            report_menu = self.page.locator("a:has-text('Report'), button:has-text('Report'), .nav-item:has-text('Report')").first
            if report_menu.is_visible():
                report_menu.click()
                self.page.wait_for_timeout(500)
                source_sub = self.page.locator("a:has-text('Source Wise Report'), a[href*='source-wise-report']").first
                if source_sub.is_visible():
                    source_sub.click()
                else:
                    self.page.goto(self.report_url, wait_until="domcontentloaded")
            else:
                self.page.goto(self.report_url, wait_until="domcontentloaded")
        except Exception:
            self.page.goto(self.report_url, wait_until="domcontentloaded")

        self.heading.wait_for(state="visible", timeout=20000)
        self.table.wait_for(state="visible", timeout=20000)
        self.page.wait_for_timeout(1000)
        logger.info("Source Wise Report loaded successfully.")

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
        Extract all source rows from the DOM table into structured JSON dictionaries.
        Excludes the Grand Total row.
        """
        headers = self.get_table_headers()
        rows_data = []
        total_rows = self.body_rows.count()

        for idx in range(total_rows):
            row = self.body_rows.nth(idx)
            row_text = row.text_content() or ""
            
            if "Grand Total" in row_text:
                continue

            cells = row.locator("td")
            cell_count = cells.count()
            if cell_count == 0:
                continue

            row_dict = {}
            for col_idx in range(min(len(headers), cell_count)):
                header_name = headers[col_idx]
                key = HEADER_KEY_MAP.get(header_name, header_name.lower())
                cell_text = (cells.nth(col_idx).text_content() or "").strip()

                if key in ["createdLeads", "accepted", "notAccepted", "rejected",
                            "assigned", "contacted", "requirementGathering", "proposalShared",
                            "negotiation", "decisionPending", "won", "lost", "notInterested",
                            "duplicate", "unassigned"]:
                    try:
                        row_dict[key] = int(cell_text.replace(",", ""))
                    except (ValueError, TypeError):
                        row_dict[key] = 0
                else:
                    row_dict[key] = cell_text

            rows_data.append(row_dict)

        logger.info("Extracted %d source rows from DOM table body.", len(rows_data))
        return rows_data

    def extract_grand_total_json(self) -> Dict[str, Any]:
        """Extract and parse the '📊 Grand Total' row from DOM."""
        headers = self.get_table_headers()
        total_dict = {"sourceName": "Grand Total"}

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
                        "negotiation", "decisionPending", "won", "lost", "notInterested",
                        "duplicate", "unassigned"]:
                try:
                    total_dict[key] = int(cell_text.replace(",", ""))
                except (ValueError, TypeError):
                    total_dict[key] = 0
            elif key == "sourceName":
                total_dict[key] = cell_text

        logger.info("Extracted Grand Total from DOM: %s", total_dict)
        return total_dict

    def open_lead_details_modal(self, source_name: str, metric_col_index: int = 1):
        """Click on the count cell for a specific source row to open the Lead Details Modal."""
        logger.info("Opening Lead Details modal for source '%s'...", source_name)
        row = self.page.locator(f"tbody tr:has-text('{source_name}')").first
        cell = row.locator("td").nth(metric_col_index)
        cell.click()
        self.page.wait_for_timeout(1000)
        self.modal_content.wait_for(state="visible", timeout=10000)
        logger.info("Modal opened successfully with title: %s", self.modal_title.text_content())

    def select_modal_view_mode(self, mode: str = "userWise"):
        """Select 'userWise' or 'sourceWise' radio button inside the modal."""
        logger.info("Selecting modal view mode radio: %s", mode)
        if mode.lower() == "userwise":
            self.radio_user_wise.click()
        else:
            self.radio_source_wise.click()
        self.page.wait_for_timeout(1200)

    def get_modal_headers(self) -> List[str]:
        """Extract headers from modal table."""
        headers = []
        count = self.modal_header_cells.count()
        for idx in range(count):
            txt = (self.modal_header_cells.nth(idx).text_content() or "").strip()
            headers.append(txt)
        logger.info("Extracted %d modal headers: %s", len(headers), headers)
        return headers

    def extract_modal_table_to_json(self) -> List[Dict[str, Any]]:
        """Extract all rows from modal table into structured JSON dictionaries."""
        headers = self.get_modal_headers()
        rows_data = []
        total_rows = self.modal_body_rows.count()

        for idx in range(total_rows):
            row = self.modal_body_rows.nth(idx)
            cells = row.locator("td")
            cell_count = cells.count()
            if cell_count == 0:
                continue

            row_dict = {}
            for col_idx in range(min(len(headers), cell_count)):
                header_name = headers[col_idx]
                key = MODAL_HEADER_KEY_MAP.get(header_name, header_name.lower())
                cell_text = (cells.nth(col_idx).text_content() or "").strip()

                if key in ["sNo", "createdLeads", "accepted", "notAccepted", "pending", "rejected",
                            "assigned", "contacted", "requirementGathering", "proposalShared",
                            "negotiation", "decisionPending", "won", "lost", "notInterested",
                            "duplicate", "unassigned"]:
                    try:
                        row_dict[key] = int(cell_text.replace(",", ""))
                    except (ValueError, TypeError):
                        row_dict[key] = 0
                else:
                    row_dict[key] = cell_text

            rows_data.append(row_dict)

        logger.info("Extracted %d rows from modal table.", len(rows_data))
        return rows_data

    def close_modal(self):
        """Close the Lead Details modal."""
        if self.modal_close_btn.is_visible():
            self.modal_close_btn.click()
            self.page.wait_for_timeout(500)
            logger.info("Modal closed successfully.")

    def search_by_source(self, source_name: str):
        """Type source name into the search bar and wait for UI update."""
        self.search_input.click()
        self.search_input.fill("")
        if source_name:
            self.search_input.press_sequentially(source_name, delay=30)
        self.page.wait_for_timeout(1200)

    def clear_search(self):
        """Clear the source search input and wait for UI update."""
        self.search_input.fill("")
        self.page.wait_for_timeout(1200)

    def _active_filter_popover(self) -> Locator:
        """Resolve exact Filter popover dialog via button aria-controls when available."""
        pop_id = self.filter_btn.get_attribute("aria-controls")
        if pop_id:
            return self.page.locator(f"#{pop_id}")
        return self.filter_popover

    def open_filter_popover(self):
        """Open the Filter popover if not already expanded."""
        if self.filter_btn.get_attribute("aria-expanded") != "true":
            self.filter_btn.click()
            self._active_filter_popover().wait_for(state="visible", timeout=5000)

    def close_filter_popover(self):
        """Close the Filter popover if currently expanded."""
        if self.filter_btn.get_attribute("aria-expanded") == "true":
            pop = self._active_filter_popover()
            close_btn = pop.locator("button[aria-label='Close']").first
            if close_btn.is_visible():
                close_btn.click()
            else:
                self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(300)

    def get_filter_categories(self) -> List[str]:
        """Return radio filter category names inside the Filter popover."""
        self.open_filter_popover()
        inputs = self._active_filter_popover().locator("input[type='radio']").all()
        return [inp.get_attribute("value") or "" for inp in inputs if inp.get_attribute("value")]

    def select_filter_category(self, category_name: str):
        """Switch the active filter category radio inside the Filter popover."""
        self.open_filter_popover()
        self._active_filter_popover().locator(
            f"div:has(> label.chakra-radio):has-text('{category_name}')"
        ).first.click()
        self.page.wait_for_timeout(400)

    def apply_filter_items(self, item_names: List[str], search_text: Optional[str] = None):
        """Optionally search inside Filter popover, select exact items, click Apply, and close popover."""
        self.open_filter_popover()
        pop = self._active_filter_popover()
        if search_text is not None:
            search_box = pop.locator("input[placeholder*='Search']").first
            search_box.fill(search_text)
            self.page.wait_for_timeout(400)
        for name in item_names:
            item_p = pop.locator("div.css-1tph1e2 p.chakra-text").filter(
                has_text=re.compile(rf"^{re.escape(name)}$")
            ).first
            item_p.scroll_into_view_if_needed()
            item_p.click()
            self.page.wait_for_timeout(250)
        apply_btn = pop.locator("button:has-text('Apply')").first
        apply_btn.wait_for(state="visible", timeout=5000)
        assert not apply_btn.is_disabled(), f"Apply button stayed disabled after selecting {item_names}"
        apply_btn.click()
        self.page.wait_for_timeout(1500)
        self.close_filter_popover()

    def reset_filter(self):
        """Reset active filters via Filter popover Reset button and close popover."""
        self.open_filter_popover()
        self._active_filter_popover().locator("button:has-text('Reset')").first.click()
        self.page.wait_for_timeout(1500)
        self.close_filter_popover()

    def open_columns_popover(self):
        """Open the Show / Hide Columns popover if not already expanded."""
        if self.columns_btn.get_attribute("aria-expanded") != "true":
            self.columns_btn.click()
            self.columns_popover.wait_for(state="visible", timeout=5000)

    def close_columns_popover(self):
        """Close the Show / Hide Columns popover if currently expanded."""
        if self.columns_btn.get_attribute("aria-expanded") == "true":
            close_btn = self.columns_popover.locator("button[aria-label='Close']").first
            if close_btn.is_visible():
                close_btn.click()
            else:
                self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(300)

    def get_columns_button_text(self) -> str:
        """Return text on Columns button, e.g., 'Columns (15/15)'."""
        return (self.columns_btn.inner_text() or "").strip()

    def get_available_column_names(self) -> List[str]:
        """Return all toggleable column labels listed in Show / Hide Columns popover."""
        self.open_columns_popover()
        return [lbl.inner_text().strip() for lbl in self.columns_popover.locator("label.chakra-checkbox").all()]

    def toggle_column(self, col_label: str, checked: bool):
        """Check or uncheck an exact column checkbox inside Show / Hide Columns."""
        self.open_columns_popover()
        target_cf = col_label.strip().casefold()
        for lbl in self.columns_popover.locator("label.chakra-checkbox").all():
            if lbl.inner_text().strip().casefold() == target_cf:
                inp = lbl.locator("input[type='checkbox']").first
                if inp.is_checked() != checked:
                    lbl.click()
                    self.page.wait_for_timeout(200)
                return
        raise AssertionError(f"Column checkbox '{col_label}' not found in Show / Hide Columns popover")

    def select_all_columns(self):
        """Click 'Select all' inside Show / Hide Columns popover."""
        self.open_columns_popover()
        self.columns_popover.locator("text=Select all").first.click()
        self.page.wait_for_timeout(300)

    def clear_all_columns(self):
        """Click 'Clear all' inside Show / Hide Columns popover."""
        self.open_columns_popover()
        self.columns_popover.locator("text=Clear all").first.click()
        self.page.wait_for_timeout(300)

    def get_pagination_text(self) -> str:
        """Return the pagination label, e.g., 'Showing 1-17 of 17 records'."""
        if self.pagination_info.is_visible():
            return (self.pagination_info.text_content() or "").strip()
        return ""

    def get_page_size_options(self) -> List[str]:
        """Return available page size options from pagination dropdown."""
        return self.page_size_select.locator("option").evaluate_all(
            "els => els.map(e => e.value)"
        )

    def select_page_size(self, size: str):
        """Change pagination page size dropdown ('50', '100', '200', '500')."""
        self.page_size_select.select_option(size)
        self.page.wait_for_timeout(1200)

    def click_export_and_download(self, download_dir) -> Any:
        """Click Export button, await file download, save to download_dir, and return saved Path."""
        with self.page.expect_download(timeout=15000) as dl_info:
            self.export_btn.click()
        download = dl_info.value
        dest = download_dir / download.suggested_filename
        download.save_as(str(dest))
        return dest

    def select_date_range(self, from_date: Any, to_date: Any) -> str:
        """Select a date range using DatePickerHelper calendar controls without networkidle hangs."""
        from_y, from_m, from_d = DatePickerHelper.parse_date(from_date)
        to_y, to_m, to_d = DatePickerHelper.parse_date(to_date)

        calendar_container = self.page.locator("div.react-datepicker__month-container, div.react-datepicker").first
        self.page.evaluate("if (document.activeElement) document.activeElement.blur()")
        self.page.wait_for_timeout(200)
        if not calendar_container.is_visible():
            self.date_range_input.click()
            self.page.wait_for_timeout(300)
        if not calendar_container.is_visible():
            self.date_range_input.click(force=True)
            self.page.wait_for_timeout(300)
        calendar_container.wait_for(state="visible", timeout=10000)

        DatePickerHelper._select_year_and_month(self.page, from_y, from_m)
        DatePickerHelper._click_day(self.page, from_d)
        self.page.wait_for_timeout(300)
        DatePickerHelper._select_year_and_month(self.page, to_y, to_m)
        DatePickerHelper._click_day(self.page, to_d)

        self.page.wait_for_timeout(1500)
        return (self.date_range_input.input_value() or "").strip()
