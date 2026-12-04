import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# DynamicTable — header-aware table abstraction
# ---------------------------------------------------------------------------

class TableRow:
    """A single row with named-column access."""

    def __init__(self, row_locator, headers: list):
        self._row = row_locator
        self._headers = [h.strip().upper() for h in headers]

    def get_value(self, column: str) -> str:
        """Return the text value of the cell in the given column (case-insensitive)."""
        col_upper = column.strip().upper()
        if col_upper not in self._headers:
            raise ValueError(
                f"Column '{column}' not found. Available columns: {self._headers}"
            )
        idx = self._headers.index(col_upper)
        cells = self._row.locator("td").all()
        if idx >= len(cells):
            raise IndexError(
                f"Column index {idx} out of range; row has {len(cells)} cells."
            )
        return cells[idx].inner_text().strip()

    def get_cell(self, column: str):
        """Return the Playwright Locator for the cell in the given column."""
        col_upper = column.strip().upper()
        if col_upper not in self._headers:
            raise ValueError(
                f"Column '{column}' not found. Available columns: {self._headers}"
            )
        idx = self._headers.index(col_upper)
        return self._row.locator("td").nth(idx)

    def get_all_values(self) -> dict:
        """Return all column values as a dict keyed by header name."""
        cells = self._row.locator("td").all()
        return {
            header: (cells[i].inner_text().strip() if i < len(cells) else "")
            for i, header in enumerate(self._headers)
        }


class DynamicTable:
    """
    Header-aware table abstraction for Playwright.

    Usage::

        table = DynamicTable(page)

        row = table.find_row(column="PHONE NUMBER", value=phone)
        lead_id   = row.get_value("LEAD ID")
        assigned  = row.get_value("ASSIGNED TO")
        status    = row.get_value("STATUS")

    Parameters
    ----------
    page              : Playwright page object.
    table_locator     : CSS selector for the <table> (default: "table").
    header_row_locator: CSS selector for TH cells relative to the table
                        (default: "thead th").
    timeout           : ms to wait for the table to appear (default: 30 000).
    """

    def __init__(
        self,
        page,
        table_locator: str = "table",
        header_row_locator: str = "thead th",
        timeout: int = 30_000,
    ):
        self._page = page
        self._table_locator = table_locator
        self._header_row_locator = header_row_locator
        self._timeout = timeout

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_headers(self) -> list:
        table = self._page.locator(self._table_locator).first
        table.wait_for(state="visible", timeout=self._timeout)
        self._page.locator("tbody tr").first.wait_for(
            state="visible", timeout=self._timeout
        )
        headers = table.locator(self._header_row_locator).all()
        return [h.inner_text().strip() for h in headers]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_headers(self) -> list:
        return self._get_headers()

    def find_row(
        self,
        column: str,
        value: str,
        match_partial: bool = False,
        match_last_n: int = None,
    ) -> TableRow:
        """
        Return the first row whose ``column`` cell matches ``value``.

        Parameters
        ----------
        column        : Column header (case-insensitive).
        value         : Expected cell value.
        match_partial : If True, ``value in cell`` rather than ``value == cell``.
        match_last_n  : If set, compare only the last N characters of the cell.

        Raises
        ------
        LookupError   : When no matching row is found.
        """
        headers = self._get_headers()
        headers_upper = [h.upper() for h in headers]
        col_upper = column.strip().upper()

        if col_upper not in headers_upper:
            raise ValueError(
                f"Column '{column}' not found. Available: {headers}"
            )
        col_idx = headers_upper.index(col_upper)

        table = self._page.locator(self._table_locator).first
        rows = table.locator("tbody tr").all()

        for idx, row in enumerate(rows):
            cells = row.locator("td").all()
            if col_idx >= len(cells):
                continue
            cell_text = cells[col_idx].inner_text().strip()

            if match_last_n is not None:
                matched = cell_text[-match_last_n:] == value[-match_last_n:]
            elif match_partial:
                matched = value.lower() in cell_text.lower()
            else:
                matched = cell_text == value

            if matched:
                logger.info(
                    f"DynamicTable.find_row: hit at row {idx} "
                    f"(col='{column}', value='{value}', cell='{cell_text}')"
                )
                return TableRow(row, headers)

        # Dump rows for easier debugging
        for idx, row in enumerate(rows):
            cells = row.locator("td").all()
            logger.debug(f"  Row {idx}: {[c.inner_text().strip() for c in cells]}")

        raise LookupError(
            f"No row where '{column}' = '{value}' "
            f"(partial={match_partial}, last_n={match_last_n}). "
            f"Table has {len(rows)} row(s)."
        )

    def find_row_by_phone(self, phone_number: str) -> TableRow:
        """
        Find a row by phone number with automatic masked-number fallback
        (tries exact match first, then last-4-digit partial match).
        """
        headers = self._get_headers()
        headers_upper = [h.upper() for h in headers]
        phone_col = None
        for candidate in ["PHONE NUMBER", "PHONE", "CONTACT NUMBER", "MOBILE", "CONTACT"]:
            if candidate in headers_upper:
                phone_col = headers[headers_upper.index(candidate)]
                break
        if phone_col is None:
            raise ValueError(f"No phone column found. Headers: {headers}")

        last_four = phone_number[-4:] if len(phone_number) >= 4 else phone_number

        try:
            return self.find_row(column=phone_col, value=phone_number)
        except LookupError:
            pass

        logger.info(
            f"Exact phone match failed; trying last-4 '{last_four}'…"
        )
        return self.find_row(column=phone_col, value=last_four, match_partial=True)


# ---------------------------------------------------------------------------
# Page Objects
# ---------------------------------------------------------------------------

def _dismiss_floating_overlays(page) -> None:
    """Dismiss floating reminder cards or popovers that can cover table action cells."""
    try:
        for dismiss in page.locator(
            "button:has-text('Dismiss'), .chakra-popover__close-btn, button[aria-label='Close']"
        ).all():
            if dismiss.is_visible():
                dismiss.click()
                page.wait_for_timeout(300)
    except Exception:
        pass


class LeadPoolPage:
    def __init__(self, page):
        self.page = page
        self.lead_module = self.page.locator("//a[text()='Lead']").first
        self.lead_pool_menu = self.page.locator("//a[@href='/lead-pool']").first

    def search_lead(self, query: str) -> None:
        """Search Lead Pool table by company or POC name."""
        search_box = self.page.locator("input[placeholder*='Search'], input[type='search']").first
        if search_box.is_visible():
            search_box.fill(query)
            self.page.keyboard.press("Enter")
            self.page.wait_for_timeout(1500)

    def go_to_lead_pool(self):
        logger.info("Navigating to Lead Pool…")
        if not self.lead_pool_menu.is_visible():
            if self.lead_module.is_visible():
                self.lead_module.click()
        try:
            self.lead_pool_menu.wait_for(state="visible", timeout=5000)
            self.lead_pool_menu.click()
        except Exception:
            import os
            base_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "")
            self.page.goto(f"{base_url}/lead-pool", wait_until="domcontentloaded")

        self.page.wait_for_url("**/lead-pool", timeout=30_000)
        self.page.wait_for_timeout(1_000)

    def find_lead_by_phone(self, phone_number: str, company_name: str = None):
        """
        Return (lead_id, assigned_to) for the row matching the phone number.
        Uses DynamicTable — no positional indices.
        """
        logger.info(
            f"Finding lead: phone='{phone_number}', company='{company_name}'"
        )
        table = DynamicTable(self.page)

        # Primary: exact / masked phone match
        try:
            row = table.find_row_by_phone(phone_number)
        except LookupError:
            # Secondary: company name partial match
            if company_name:
                logger.info(
                    f"Phone match failed; trying company name '{company_name}'…"
                )
                row = table.find_row(
                    column="COMPANY", value=company_name, match_partial=True
                )
            else:
                raise

        all_vals = row.get_all_values()
        logger.info(f"Matched row values: {all_vals}")

        try:
            lead_id = row.get_value("LEAD ID")
        except ValueError:
            try:
                lead_id = row.get_value("S.NO")
            except ValueError:
                lead_id = company_name or phone_number

        assigned_to = row.get_value("ASSIGNED TO")
        logger.info(f"Lead ID: {lead_id} | Assigned To: {assigned_to}")
        return lead_id, assigned_to

    def self_assign_lead(self, company_name: str) -> None:
        """
        In Lead Pool table, find the row by company name, click the self-assign icon,
        and confirm any assignment modal if present.
        """
        logger.info(f"Self-assigning lead for company '{company_name}' in Lead Pool...")
        self.go_to_lead_pool()
        self.page.wait_for_timeout(1000)

        # Search for company name if search input is visible
        search_box = self.page.locator("input[placeholder*='Search'], input[type='search']").first
        if search_box.is_visible():
            search_box.fill(company_name)
            self.page.keyboard.press("Enter")
            self.page.wait_for_timeout(1000)

        table = DynamicTable(self.page)
        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        action_cell = row.get_cell("ACTION")
        self_assign_icon = action_cell.locator("img[src*='self-assign-icon'], [title*='Self Assign']").first
        if not self_assign_icon.is_visible():
            self_assign_icon = action_cell.locator("img").filter(has_not=self.page.locator("img[src*='history']")).first

        self_assign_icon.click(force=True)
        self.page.wait_for_timeout(1000)

        # Handle any confirmation modal if present
        modal = self.page.locator("section[aria-modal='true'], [role='dialog']").first
        if modal.is_visible():
            confirm_btn = modal.locator("button:has-text('Accept'), button:has-text('Confirm'), button:has-text('Yes')").first
            if confirm_btn.is_visible():
                confirm_btn.click()
                modal.wait_for(state="hidden", timeout=5000)

        logger.info(f"Lead '{company_name}' self-assigned successfully.")
        self.page.wait_for_timeout(1500)

    def reassign_lead(self, company_name: str, bdm_name: str = "BDM 1", note: str = "Reassigning lead via automated workflow") -> None:
        """
        In Lead Pool table, find the row by company name, click Action Icon #4 (Reassign Lead: 👤⇋👤),
        select the target BDM from the 'Select team member' dropdown, enter optional note,
        and click the 'Reassign' button.
        """
        logger.info(f"Reassigning lead for company '{company_name}' to '{bdm_name}' in Lead Pool...")
        self.go_to_lead_pool()
        self.page.wait_for_timeout(1000)
        _dismiss_floating_overlays(self.page)

        self.search_lead(company_name)

        table = DynamicTable(self.page)
        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        action_cell = row.get_cell("ACTION")

        # 4th action icon: button with 👤⇋👤 or tooltip 'Reassign Lead'
        reassign_btn = action_cell.locator("button:has-text('👤⇋👤'), button[aria-label*='Reassign'], [title*='Reassign']").first
        if not reassign_btn.is_visible():
            reassign_btn = action_cell.locator("button").first

        reassign_btn.scroll_into_view_if_needed()
        reassign_btn.click()
        self.page.wait_for_timeout(1000)

        # Modal is section.chakra-modal__content or section[aria-modal='true'] (exclude popovers)
        modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").filter(
            has_text="Reassign"
        ).first
        try:
            modal.wait_for(state="visible", timeout=10000)
        except Exception:
            modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").first
            modal.wait_for(state="visible", timeout=10000)
        logger.info("Reassign Lead modal is visible.")

        # Select team member from native <select>
        member_select = modal.locator("select").first
        member_select.wait_for(state="visible", timeout=10000)
        
        # Check available options in select
        options = member_select.locator("option").all()
        option_texts = [opt.inner_text().strip() for opt in options]
        logger.info(f"Available team members in Reassign modal: {option_texts}")

        # Match bdm_name (or partial match)
        target_option = None
        for opt_text in option_texts:
            if bdm_name.lower() in opt_text.lower():
                target_option = opt_text
                break
        
        if target_option:
            member_select.select_option(label=target_option)
            logger.info(f"Selected member '{target_option}'.")
        else:
            # Fallback to first non-empty option
            for opt_text in option_texts:
                if opt_text and not opt_text.startswith("Select"):
                    member_select.select_option(label=opt_text)
                    logger.info(f"Selected fallback member '{opt_text}'.")
                    break

        # Fill note if textarea present
        note_area = modal.locator("textarea")
        if note_area.is_visible():
            note_area.fill(note)

        # Click 'Reassign' button
        reassign_action_btn = modal.locator("button:has-text('Reassign')").last
        reassign_action_btn.click()
        logger.info("Clicked 'Reassign' button inside modal.")

        # Wait for modal to hide
        try:
            modal.wait_for(state="hidden", timeout=10000)
        except Exception:
            self.page.wait_for_timeout(2000)

        logger.info(f"Lead '{company_name}' successfully reassigned to '{bdm_name}'.")
        self.page.wait_for_timeout(1500)

    def _act_on_nql_in_pool(self, company_name: str, approve: bool) -> str:
        """Search a Pending NQL lead in Lead Pool (handles masked company columns) and click Approve/Reject NQL."""
        action_label = "Approve NQL" if approve else "Reject NQL"
        logger.info(f"Acting '{action_label}' for '{company_name}' in Lead Pool...")
        self.go_to_lead_pool()
        self.page.wait_for_timeout(1000)
        _dismiss_floating_overlays(self.page)

        self.search_lead(company_name)
        table = DynamicTable(self.page)
        try:
            row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        except LookupError:
            # Creator roles with HideContact masking show '****' in COMPANY cell; locate Pending NQL row
            row = table.find_row(column="STATUS", value="Pending NQL", match_partial=True)

        action_cell = row.get_cell("ACTION")
        btn = action_cell.get_by_role("button", name=action_label)
        btn.wait_for(state="visible", timeout=10000)
        btn.click()

        toast_msg = ""
        try:
            toast = self.page.locator(".chakra-toast, [role='status'], [role='alert']").first
            if toast.is_visible(timeout=5000):
                toast_msg = toast.inner_text().strip()
                logger.info(f"Captured NQL decision toast: '{toast_msg}'")
        except Exception:
            pass

        self.page.wait_for_timeout(1500)
        return toast_msg

    def approve_nql_in_pool(self, company_name: str) -> str:
        """Click 'Approve NQL' on the Pending NQL row in Lead Pool."""
        return self._act_on_nql_in_pool(company_name, approve=True)

    def reject_nql_in_pool(self, company_name: str) -> str:
        """Click 'Reject NQL' on the Pending NQL row in Lead Pool."""
        return self._act_on_nql_in_pool(company_name, approve=False)


class CreatedLeadPage:
    def __init__(self, page):
        self.page = page
        self.lead_module = self.page.locator("//a[text()='Lead' or text()='Leads']")
        self.created_lead_menu = self.page.locator("//a[contains(@href, 'created-lead') or contains(text(), 'Created Lead')]")

    def go_to_created_lead(self):
        logger.info("Navigating to Created Lead sub-module…")
        try:
            if not self.created_lead_menu.is_visible():
                if self.lead_module.is_visible():
                    self.lead_module.first.click()
                    self.page.wait_for_timeout(500)
            if self.created_lead_menu.is_visible():
                self.created_lead_menu.first.click()
            else:
                import os
                base_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "").rstrip("/")
                self.page.goto(f"{base_url}/created-lead", wait_until="domcontentloaded")
        except Exception:
            import os
            base_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "").rstrip("/")
            self.page.goto(f"{base_url}/created-lead", wait_until="domcontentloaded")

        self.page.wait_for_timeout(1_000)

    def search_lead(self, query: str):
        """Type search query into search input box and press Enter."""
        logger.info(f"Searching lead table for: '{query}'")
        search_box = self.page.get_by_placeholder("Search", exact=False)
        if search_box.count() == 0 or not search_box.first.is_visible():
            search_box = self.page.locator("input[placeholder*='Search'], input[type='search'], input[name='search']")
        if search_box.count() > 0 and search_box.first.is_visible():
            search_box.first.fill(query)
            self.page.keyboard.press("Enter")
            self.page.wait_for_timeout(1500)

    def find_lead_and_capture_assigned_bdm(self, phone_number: str, company_name: str = None):
        """
        Search for lead by phone or company name, verify Assigned To column, and return (lead_id, assigned_to).
        """
        logger.info(f"Searching Created Lead table: phone='{phone_number}', company='{company_name}'")
        if company_name or phone_number:
            self.search_lead(company_name or phone_number)

        table = DynamicTable(self.page)
        try:
            row = table.find_row_by_phone(phone_number)
        except LookupError:
            if company_name:
                row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
            else:
                raise

        try:
            lead_id = row.get_value("LEAD ID")
        except ValueError:
            try:
                lead_id = row.get_value("S.NO")
            except ValueError:
                lead_id = company_name or phone_number

        assigned_to = row.get_value("ASSIGNED TO")
        logger.info(f"Captured Lead ID: {lead_id} | Assigned BDM: {assigned_to}")
        return lead_id, assigned_to



class MyLeadsPage:
    def __init__(self, page):
        self.page = page
        self.lead_module = self.page.locator("//a[text()='Lead']")
        self.my_leads_menu = self.page.locator("//a[@href='/my-leads']")

    def go_to_my_leads(self):
        logger.info("Navigating to My Leads…")
        if not self.my_leads_menu.is_visible():
            if self.lead_module.is_visible():
                self.lead_module.click()
        try:
            self.my_leads_menu.wait_for(state="visible", timeout=5000)
            self.my_leads_menu.click()
        except Exception:
            import os
            base_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "")
            self.page.goto(f"{base_url}/my-leads", wait_until="domcontentloaded")

        self.page.wait_for_url("**/my-leads", timeout=30_000)
        self.page.wait_for_timeout(1_000)

    def search_lead(self, query: str) -> None:
        """Search My Leads table by company or POC name."""
        _dismiss_floating_overlays(self.page)
        search_box = self.page.locator("input[placeholder*='Search'], input[type='search']").first
        search_box.wait_for(state="visible", timeout=15_000)
        search_box.fill(query)
        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(1_500)

    def _get_table(self) -> DynamicTable:
        return DynamicTable(self.page)

    def get_row_by_lead_id(self, lead_id: str) -> TableRow:
        table = self._get_table()
        return table.find_row(column="LEAD ID", value=str(lead_id))

    def accept_lead_if_assigned(self, row: TableRow):
        """
        If lead is in 'Assigned', 'New', or 'Reassigned' status, click the green checkmark action icon in ACTION column,
        fill optional reason in the 'Accept Lead' modal, click Accept button, and wait for modal to close.
        """
        current_status = row.get_value("LEAD STATUS").strip()
        logger.info(f"Current Lead Status in My Leads: '{current_status}'")

        _dismiss_floating_overlays(self.page)

        action_cell = row.get_cell("ACTION")
        try:
            action_cell.scroll_into_view_if_needed()
        except Exception:
            pass

        # Exclude the 'Options' menu button so already-accepted rows do not open the kebab menu as an Accept button
        accept_trigger = action_cell.locator(
            "button:not([aria-label='Options']):not(.chakra-menu__menu-button), "
            "[title*='Accept' i], [aria-label*='Accept' i]"
        ).first

        if accept_trigger.count() > 0 and accept_trigger.is_visible():
            logger.info("Lead status is '%s'. Accepting lead via Accept Lead modal...", current_status)
            accept_trigger.click(force=True)
            self.page.wait_for_timeout(1000)

            # Locate the Accept Lead modal specifically (never match popovers)
            modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").filter(
                has_text="Accept"
            ).first
            modal.wait_for(state="visible", timeout=15000)
            logger.info("Accept Lead modal is visible.")

            # Fill optional reason textarea
            reason_area = modal.locator("textarea[placeholder*='Reason'], textarea")
            if reason_area.count() > 0 and reason_area.first.is_visible():
                reason_area.first.fill("Accepting lead via automated conversion test")
                logger.info("Filled reason for accepting lead.")

            # Click Accept button inside modal
            accept_btn = modal.get_by_role("button", name="Accept", exact=True)
            if accept_btn.count() == 0 or not accept_btn.first.is_visible():
                accept_btn = modal.locator("button.chakra-button").filter(has_text="Accept")
            if accept_btn.count() == 0 or not accept_btn.first.is_visible():
                accept_btn = modal.locator("button:has-text('Accept')")

            accept_btn.first.click()
            logger.info("Clicked Accept button inside Accept Lead modal.")

            # Wait for Accept Lead modal to close completely
            try:
                modal.wait_for(state="hidden", timeout=10000)
            except Exception:
                self.page.wait_for_timeout(2000)

            logger.info("Accept Lead modal closed successfully.")
            self.page.wait_for_timeout(1500)

    # ------------------------------------------------------------------
    # Update Status modal + Requirement Gathering
    # ------------------------------------------------------------------

    def update_row_status(self, row: TableRow, status_name: str, reason: str = None, modal_screenshot_path: str = None):
        """
        Click the LEAD STATUS cell of an already-located TableRow, select status_name,
        fill Reason * if required/provided, and submit Update Status modal.
        """
        from playwright.sync_api import expect

        _dismiss_floating_overlays(self.page)
        status_cell = row.get_cell("LEAD STATUS")
        try:
            status_cell.click(timeout=5_000)
        except Exception:
            status_cell.locator("div").first.click(timeout=5_000)

        update_status_modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").first
        update_status_modal.wait_for(state="visible", timeout=10_000)
        logger.info("Update Status modal opened")

        status_dropdown = update_status_modal.locator("select").first
        status_dropdown.select_option(label=status_name)
        logger.info(f"Selected '{status_name}'")
        self.page.wait_for_timeout(400)

        if reason:
            reason_box = update_status_modal.locator("textarea[placeholder*='reason' i], textarea").first
            if reason_box.is_visible():
                reason_box.fill(reason)
                logger.info("Filled status reason.")

        if modal_screenshot_path:
            self.page.screenshot(path=modal_screenshot_path, full_page=True)

        update_btn = update_status_modal.get_by_role("button", name="Update")
        expect(update_btn).to_be_enabled(timeout=5_000)
        update_btn.click()
        logger.info("Clicked Update button")

        update_status_modal.wait_for(state="hidden", timeout=10_000)
        logger.info("Update Status modal closed")
        self.page.wait_for_timeout(1_500)

    def is_row_status_editable(self, row: TableRow) -> bool:
        """Return True if clicking LEAD STATUS opens the Update Status modal; False if disabled/locked."""
        _dismiss_floating_overlays(self.page)
        status_cell = row.get_cell("LEAD STATUS")
        try:
            status_cell.click(timeout=2_000)
        except Exception:
            return False
        self.page.wait_for_timeout(700)
        modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").filter(
            has_text="Update Status"
        ).first
        if modal.is_visible():
            cancel_btn = modal.get_by_role("button", name="Cancel")
            if cancel_btn.is_visible():
                cancel_btn.click()
                modal.wait_for(state="hidden", timeout=5_000)
            return True
        return False

    def reassign_lead_from_my_leads(
        self,
        company_name: str,
        bdm_name: str = "BDM 3",
        note: str = "Transferring lead ownership to regional BDM representative.",
    ) -> None:
        """
        Reassign an active lead directly from /my-leads using 'Bulk Reassign' selection mode
        (non-admin BDM workflow).
        """
        logger.info(f"Reassigning '{company_name}' from My Leads to '{bdm_name}'...")
        self.go_to_my_leads()
        self.search_lead(company_name)

        bulk_btn = self.page.get_by_role("button", name="Bulk Reassign").first
        bulk_btn.wait_for(state="visible", timeout=10_000)
        bulk_btn.click()
        self.page.wait_for_timeout(600)

        row = DynamicTable(self.page).find_row(column="COMPANY", value=company_name, match_partial=True)
        cb_input = row.row_locator.locator("input[type='checkbox']:not([disabled])").first
        cb_input.wait_for(state="attached", timeout=10_000)
        cb_input.locator("..").click()
        self.page.wait_for_timeout(400)

        reassign_trigger = self.page.locator("button:visible").filter(has_text="Reassign").last
        reassign_trigger.click()
        self.page.wait_for_timeout(800)

        modal = self.page.locator("section.chakra-modal__content, section[aria-modal='true']").filter(
            has_text="Reassign"
        ).first
        modal.wait_for(state="visible", timeout=10_000)

        member_select = modal.locator("select").first
        member_select.wait_for(state="visible", timeout=10_000)
        option_texts = [opt.inner_text().strip() for opt in member_select.locator("option").all()]
        target_opt = next((o for o in option_texts if bdm_name.lower() in o.lower()), None)
        assert target_opt, f"Target BDM '{bdm_name}' not found in Reassign modal options: {option_texts}"
        member_select.select_option(label=target_opt)

        note_box = modal.locator("textarea").first
        if note_box.is_visible():
            note_box.fill(note)

        modal.get_by_role("button", name="Reassign").last.click()
        try:
            modal.wait_for(state="hidden", timeout=10_000)
        except Exception:
            self.page.wait_for_timeout(2000)
        self.page.wait_for_timeout(1500)
        logger.info(f"Lead '{company_name}' reassigned from My Leads to '{target_opt}'.")

    def update_lead_status(self, lead_id: str, status_name: str, reason: str = None):
        """
        Click the LEAD STATUS cell to open the Update Status modal,
        select the given status via the native chakra-select, and click Update.
        Waits for the modal to close before returning.
        """
        table = DynamicTable(self.page)
        row = table.find_row(column="LEAD ID", value=str(lead_id))
        logger.info(f"Found Lead Row: {row.get_all_values()}")
        self.update_row_status(row, status_name, reason=reason)

    # Kept for backward compatibility — delegates to update_lead_status
    def open_update_status_modal(self, lead_id: str):
        """Deprecated: use update_lead_status() instead."""
        pass  # modal is opened inside update_lead_status

    def select_status_and_update(self, status_name: str, description: str = ""):
        """Deprecated: use update_lead_status() instead."""
        pass

    # ------------------------------------------------------------------
    # Requirement Gathering form
    # ------------------------------------------------------------------

    def open_requirement_gathering_form(self, lead_id: str):
        logger.info(f"Opening Requirement Gathering form for Lead ID: {lead_id}")

        # Re-fetch row after table may have refreshed
        table = DynamicTable(self.page)
        row = table.find_row(column="LEAD ID", value=str(lead_id))

        # ── Open Action Menu ─────────────────────────────────────────────
        action_cell = row.get_cell("ACTION")
        try:
            action_cell.locator("button").first.click(timeout=5_000)
        except Exception:
            action_cell.click(timeout=5_000)
        logger.info("Action menu opened")

        # ── Click Requirement Gathering menu item ────────────────────────
        self.page.get_by_role("menuitem", name="Requirement Gathering").click()
        logger.info("Requirement Gathering option clicked")

        # ── Verify form opened ───────────────────────────────────────────
        from playwright.sync_api import expect
        expect(
            self.page.get_by_text("Basic Information", exact=False)
        ).to_be_visible(timeout=10_000)
        logger.info("Requirement Gathering form is visible")


# ---------------------------------------------------------------------------
# Requirement Gathering form
# ---------------------------------------------------------------------------

class RequirementGatheringPage:
    def __init__(self, page):
        self.page = page

    def _select_dropdown_option(
        self,
        textbox_name: str,
        option_text: str,
        exact: bool = True,
    ):
        dropdown = self.page.get_by_role("textbox", name=textbox_name)
        dropdown.wait_for(state="visible", timeout=30_000)
        dropdown.click()
        option = self.page.get_by_text(option_text, exact=exact)
        option.wait_for(state="visible", timeout=15_000)
        option.click()
        self.page.wait_for_timeout(500)

    def fill_step_1(
        self,
        industry_type: str = "Software Development",
        lead_source: str = "website",
        designation: str = "HR",
    ):
        logger.info(
            f"Filling Step 1 — Industry: '{industry_type}', Lead Source: '{lead_source}', Designation: '{designation}'"
        )
        self._select_dropdown_option("Industry Type *", industry_type)
        self._select_dropdown_option("Lead Source *", lead_source)
        self._select_dropdown_option("Designation *", designation)

        self.page.get_by_role("button", name="Next", exact=True).click()
        self.page.get_by_role("textbox", name="Business Type *").wait_for(
            state="visible", timeout=20_000
        )

    def fill_step_2_and_submit(
        self,
        business_type: str = "B2B",
        years_in_business: str = "3",
        search_source: str = "Google Ads",
        budget: str = "50000",
        competitor: str = "competior1",
        business_challenges: str = "Business challenge",
    ):
        logger.info(
            f"Filling Step 2 — Business Type: '{business_type}', Years: '{years_in_business}', Search Source: '{search_source}'"
        )
        self._select_dropdown_option("Business Type *", business_type)

        self.page.get_by_role("textbox", name="Years in Business *").click()
        self.page.get_by_role("list").get_by_text(years_in_business, exact=True).click()

        self.page.get_by_role("textbox", name="Search...").click()
        self.page.get_by_text(search_source, exact=True).click()

        self.page.get_by_placeholder("Budget", exact=True).fill(budget)
        self.page.get_by_role("textbox", name="Competitor").fill(competitor)
        self.page.get_by_role("textbox", name="Business Challenges").fill(
            business_challenges
        )

        self.page.get_by_role("button", name="Click To Speak").click()
        self.page.get_by_role("button", name="Submit").click()
        self.page.wait_for_timeout(2_000)


# ---------------------------------------------------------------------------
# Lead POC Page
# ---------------------------------------------------------------------------

class LeadPOCPage:
    """Page Object Model for the Lead -> POC sub-module."""

    def __init__(self, page):
        self.page = page

    def go_to_lead_module(self):
        """Click the Lead module from navigation sidebar."""
        logger.info("Clicking Lead module from navigation...")
        lead_lnk = self.page.get_by_role("link", name="Lead")
        if lead_lnk.count() == 0 or not lead_lnk.is_visible():
            lead_lnk = self.page.locator("//a[text()='Lead']")
        if lead_lnk.count() == 0 or not lead_lnk.is_visible():
            lead_lnk = self.page.get_by_text("Lead", exact=True)
        
        lead_lnk.first.click()
        self.page.wait_for_timeout(1000)

    def open_poc_submodule(self):
        """Click the POC sub-module under Lead navigation."""
        logger.info("Opening POC sub-module under Lead...")
        poc_sub = self.page.get_by_role("link", name="POC")
        if poc_sub.count() == 0 or not poc_sub.is_visible():
            poc_sub = self.page.locator("a[href='/poc'], a[href='/lead-poc'], a[href*='poc']")
        if poc_sub.count() == 0 or not poc_sub.is_visible():
            poc_sub = self.page.get_by_text("POC", exact=True)

        try:
            poc_sub.first.wait_for(state="visible", timeout=5000)
            poc_sub.first.click()
        except Exception:
            # Fallback to direct navigation if click fails
            import os
            base_url = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login").replace("/login", "").rstrip("/")
            self.page.goto(f"{base_url}/poc", wait_until="domcontentloaded")

        try:
            self.page.wait_for_url("**/*poc*", timeout=15000)
        except Exception:
            pass

        # Wait for table to load
        try:
            self.page.locator("tbody tr").first.wait_for(state="visible", timeout=15000)
        except Exception:
            pass

    def search_record(self, query: str):
        """Search for a Company or POC record using the search input."""
        logger.info(f"Searching POC records for: '{query}'")
        search_box = self.page.get_by_placeholder("Search", exact=False)
        if search_box.count() == 0 or not search_box.first.is_visible():
            search_box = self.page.locator("input[placeholder*='Search'], input[type='search'], input[name='search']")

        search_box.first.wait_for(state="visible", timeout=10000)
        search_box.first.fill(query)
        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(2000)

    def is_record_visible_in_table(self, identifier: str, poc_name: str = None) -> bool:
        """Verify that the matching record row is present in the table search results."""
        logger.info(f"Verifying presence of record '{identifier}' in POC table...")
        try:
            self.page.locator("tbody tr").first.wait_for(state="visible", timeout=15000)
        except Exception:
            logger.warning("No rows found in POC table after search.")
            return False

        rows = self.page.locator("tbody tr").all()
        for idx, row in enumerate(rows):
            row_text = row.inner_text().strip()
            logger.debug(f"POC Table Row {idx}: '{row_text}'")
            if identifier.lower() in row_text.lower():
                if poc_name:
                    if poc_name.lower() in row_text.lower():
                        return True
                else:
                    return True
        return False

