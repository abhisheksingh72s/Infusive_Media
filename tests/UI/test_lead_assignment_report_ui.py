import csv
import logging
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
import pytest
from pages.lead_assignment_report_page import (
    EXPECTED_ASSIGNMENT_HEADERS,
    LeadAssignmentReportPage,
)
from utilities.custom_logger import FormattedQALogger

logger = logging.getLogger(__name__)


def _read_exported_rows(file_path: Path) -> list:
    """Read all rows (header + data + grand total) from an exported .csv or .xlsx file."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
            return [[cell.strip() for cell in row] for row in csv.reader(f) if any(c.strip() for c in row)]
    if suffix in {".xlsx", ".xlsm"}:
        ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with zipfile.ZipFile(file_path, "r") as zf:
            shared = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root_s = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root_s.findall("main:si", ns):
                    shared.append("".join(t.text or "" for t in si.iterfind(".//main:t", ns)))
            sheet_name = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))[0]
            root_ws = ET.fromstring(zf.read(sheet_name))
            rows = []
            for row in root_ws.findall(".//main:sheetData/main:row", ns):
                vals = []
                for cell in row.findall("main:c", ns):
                    t_attr = cell.attrib.get("t", "")
                    val_el = cell.find("main:v", ns)
                    inline_el = cell.find("main:is/main:t", ns)
                    if inline_el is not None and inline_el.text is not None:
                        vals.append(inline_el.text.strip())
                    elif val_el is not None and val_el.text is not None:
                        vals.append(shared[int(val_el.text)].strip() if t_attr == "s" else val_el.text.strip())
                if any(vals):
                    rows.append(vals)
            return rows
    return []


def _read_exported_headers(file_path: Path) -> list:
    """Read column headers from an exported .csv or .xlsx file using Python stdlib."""
    rows = _read_exported_rows(file_path)
    return [col.strip() for col in rows[0] if col.strip()] if rows else []


def _assert_export_matches_ui_table(rp: LeadAssignmentReportPage, exported_rows: list):
    """Assert exported CSV/XLSX headers, user rows, and Grand Total strictly match visible UI table."""
    ui_headers = rp.get_table_headers()
    ui_rows = rp.extract_table_to_json()
    ui_gt = rp.extract_grand_total_json()

    assert len(exported_rows) == len(ui_rows) + 2, (
        f"Exported row count mismatch! Expected {len(ui_rows) + 2} (header + {len(ui_rows)} users + Grand Total), got {len(exported_rows)}"
    )
    assert exported_rows[0] == ui_headers, (
        f"Exported header order/names mismatch! UI={ui_headers}, Export={exported_rows[0]}"
    )

    from pages.lead_assignment_report_page import HEADER_KEY_MAP
    for r_idx, ui_row in enumerate(ui_rows, start=1):
        exp_row = exported_rows[r_idx]
        assert len(exp_row) == len(ui_headers), f"Row {r_idx} column count mismatch: {exp_row}"
        for c_idx, h_name in enumerate(ui_headers):
            key = HEADER_KEY_MAP.get(h_name, h_name.lower())
            assert str(exp_row[c_idx]) == str(ui_row[key]), (
                f"Export cell mismatch at row {r_idx} col '{h_name}': UI={ui_row[key]}, Export={exp_row[c_idx]}"
            )

    exp_gt = exported_rows[-1]
    assert "Grand Total" in exp_gt[1], f"Expected Grand Total in last export row, got {exp_gt}"
    for c_idx, h_name in enumerate(ui_headers):
        key = HEADER_KEY_MAP.get(h_name, h_name.lower())
        if key == "sNo" or key == "userName":
            continue
        assert str(exp_gt[c_idx]) == str(ui_gt[key]), (
            f"Export Grand Total mismatch for '{h_name}': UI={ui_gt[key]}, Export={exp_gt[c_idx]}"
        )

METRIC_KEYS = [
    "createdLeads",
    "accepted",
    "notAccepted",
    "rejected",
    "assigned",
    "contacted",
    "requirementGathering",
    "proposalShared",
    "negotiation",
    "decisionPending",
    "won",
    "lost",
    "notInterested",
]


def _assert_grand_total_matches_rows(rows, grand_total):
    """Pure UI DOM assertion: Grand Total footer must equal column sum of visible rows."""
    for key in METRIC_KEYS:
        row_sum = sum(int(r.get(key, 0)) for r in rows)
        gt_val = int(grand_total.get(key, 0))
        assert row_sum == gt_val, (
            f"Grand Total mismatch for '{key}': sum of UI rows={row_sum}, Grand Total={gt_val}"
        )


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_layout_headers_and_grand_total(logged_in_page):
    """
    TC-AR-01 (Pure UI): Verify Lead Assignment Report page loads via UI navigation,
    all toolbar controls & 15 column headers render, S.No is sequential, and
    Grand Total row equals the sum of all visible rows.
    """
    qa = FormattedQALogger()
    qa.print_header(
        test_case="TC-AR-01: Lead Assignment Report UI Layout, Headers & Grand Total",
        module="Report - Assignment Report",
        browser="Chromium",
        env="STAGE",
    )

    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    assert rp.heading.is_visible(), "Heading 'Lead Assignment Report' should be visible"
    assert rp.search_input.is_visible(), "Search by name input should be visible"
    assert rp.user_status_select.is_visible(), "User status dropdown should be visible"
    assert rp.date_range_input.is_visible(), "Date Range picker input should be visible"
    assert rp.filter_btn.is_visible(), "Filter button should be visible"
    assert rp.sort_by_btn.is_visible(), "Sort By button should be visible"
    assert rp.columns_btn.is_visible(), "Columns toggle button should be visible"
    assert rp.export_btn.is_visible(), "Export button should be visible"

    headers = rp.get_table_headers()
    assert headers == EXPECTED_ASSIGNMENT_HEADERS, (
        f"Header mismatch! Expected {EXPECTED_ASSIGNMENT_HEADERS}, got {headers}"
    )

    rows = rp.extract_table_to_json()
    assert len(rows) > 0, "Lead Assignment Report table should have at least 1 user row"
    for idx, row in enumerate(rows, start=1):
        assert row["sNo"] == idx, f"Expected S.No={idx}, got {row['sNo']}"
        assert row["userName"].strip() != "", f"Row {idx} has blank User Name"
        for key in METRIC_KEYS:
            assert row[key] >= 0, f"Row {idx} ({row['userName']}) has negative '{key}': {row[key]}"

    grand_total = rp.extract_grand_total_json()
    assert "Grand Total" in grand_total.get("userName", ""), "Grand Total footer row missing"
    _assert_grand_total_matches_rows(rows, grand_total)

    pagination_txt = rp.get_pagination_text()
    assert f"of {len(rows)} records" in pagination_txt or "Showing 1-" in pagination_txt, (
        f"Unexpected pagination label: '{pagination_txt}'"
    )
    qa.log_step(1, 1, "Verified layout, 15 headers, sequential S.No & Grand Total sum on UI", "PASS")


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_search_by_name(logged_in_page):
    """
    TC-AR-02 (Pure UI): Verify 'Search by name' filters table rows, updates Grand Total
    and pagination count, handles no-match search cleanly, and restores on clear.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    initial_rows = rp.extract_table_to_json()
    assert len(initial_rows) > 1, "Need multiple rows to verify search filtering"
    target_user = next(
        (r["userName"] for r in initial_rows if r["createdLeads"] > 0),
        initial_rows[0]["userName"],
    )

    # Search for existing user
    rp.search_by_name(target_user)
    filtered_rows = rp.extract_table_to_json()
    assert len(filtered_rows) >= 1, f"Search for '{target_user}' returned 0 rows"
    assert all(target_user.lower() in r["userName"].lower() for r in filtered_rows), (
        f"Unrelated rows returned for '{target_user}': {[r['userName'] for r in filtered_rows]}"
    )
    _assert_grand_total_matches_rows(filtered_rows, rp.extract_grand_total_json())

    # Search for non-existent user
    rp.search_by_name("NoSuchUserXYZ999")
    empty_rows = rp.extract_table_to_json()
    assert len(empty_rows) == 0, f"Expected 0 rows for invalid search, got {len(empty_rows)}"
    _assert_grand_total_matches_rows(empty_rows, rp.extract_grand_total_json())

    # Clear search restores full list
    rp.clear_search()
    restored_rows = rp.extract_table_to_json()
    assert len(restored_rows) == len(initial_rows), (
        f"Expected {len(initial_rows)} rows after clearing search, got {len(restored_rows)}"
    )
    _assert_grand_total_matches_rows(restored_rows, rp.extract_grand_total_json())


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_user_status_dropdown(logged_in_page):
    """
    TC-AR-03 (Pure UI): Verify User Status dropdown ('Active', 'Inactive', 'All')
    switches table dataset and preserves Grand Total consistency.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    options = rp.get_user_status_options()
    assert options == ["Active", "Inactive", "All"], f"Unexpected status options: {options}"

    active_rows = rp.extract_table_to_json()
    assert rp.user_status_select.input_value() == "Active"

    rp.select_user_status("Inactive")
    inactive_rows = rp.extract_table_to_json()
    _assert_grand_total_matches_rows(inactive_rows, rp.extract_grand_total_json())

    rp.select_user_status("All")
    all_rows = rp.extract_table_to_json()
    assert len(all_rows) >= len(active_rows), (
        f"'All' users ({len(all_rows)}) should be >= 'Active' users ({len(active_rows)})"
    )
    _assert_grand_total_matches_rows(all_rows, rp.extract_grand_total_json())

    rp.select_user_status("Active")
    restored_rows = rp.extract_table_to_json()
    assert len(restored_rows) == len(active_rows)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_filter_popover_and_reset(logged_in_page):
    """
    TC-AR-04 (Pure UI): Verify Filter popover categories ('Assign To', 'Created By',
    'Source Filter', 'Department', 'Team'), multi-select Apply, and Reset restore.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    initial_rows = rp.extract_table_to_json()
    target_user = next(
        (r["userName"] for r in initial_rows if r["createdLeads"] > 0),
        initial_rows[0]["userName"],
    )

    rp.open_filter_popover()
    for category in ["Assign To", "Created By", "Source Filter", "Department", "Team"]:
        assert rp.filter_popover.locator(f"p:text-is('{category}')").is_visible(), (
            f"Filter category '{category}' missing in Filter popover"
        )

    # Switch through categories to verify interactive radio selection works
    rp.select_filter_category("Created By")
    rp.select_filter_category("Source Filter")
    rp.select_filter_category("Assign To")

    # Apply Assign To filter for a single user
    rp.apply_filter_items([target_user], search_text=target_user)
    filtered_rows = rp.extract_table_to_json()
    assert len(filtered_rows) >= 1
    assert all(r["userName"] == target_user for r in filtered_rows), (
        f"Expected only '{target_user}', got {[r['userName'] for r in filtered_rows]}"
    )
    _assert_grand_total_matches_rows(filtered_rows, rp.extract_grand_total_json())

    # Reset filter restores all rows
    rp.reset_filter()
    restored_rows = rp.extract_table_to_json()
    assert len(restored_rows) == len(initial_rows), (
        f"Expected {len(initial_rows)} rows after Reset, got {len(restored_rows)}"
    )
    _assert_grand_total_matches_rows(restored_rows, rp.extract_grand_total_json())


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_sort_by_options(logged_in_page):
    """
    TC-AR-05 (Pure UI): Verify Sort By popover options and table ordering for
    'User Name (A-Z)', 'User Name (Z-A)', and 'Highest Total Leads'.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    rp.open_sort_popover()
    options = rp.get_sort_options()
    expected_options = [
        "User Name (A-Z)",
        "User Name (Z-A)",
        "Highest Total Leads",
        "Highest Assigned",
        "Lowest Assigned",
        "Highest Accepted",
        "Highest Pending",
        "Highest Rejected",
        "Highest Contacted",
        "Highest Qualified",
        "Highest Won",
        "Highest Lost",
    ]
    for opt in expected_options:
        assert opt in options, f"Missing Sort By option '{opt}' in {options}"

    # Sort Z-A
    rp.select_sort_option("User Name (Z-A)")
    assert "User Name (Z-A)" in rp.sort_by_btn.inner_text()
    za_names = [r["userName"].casefold() for r in rp.extract_table_to_json()]
    assert za_names == sorted(za_names, reverse=True), f"Z-A sort failed: {za_names}"

    # Sort Highest Total Leads
    rp.select_sort_option("Highest Total Leads")
    assert "Highest Total Leads" in rp.sort_by_btn.inner_text()
    totals = [r["createdLeads"] for r in rp.extract_table_to_json()]
    assert totals == sorted(totals, reverse=True), f"Highest Total Leads sort failed: {totals}"

    # Restore A-Z
    rp.select_sort_option("User Name (A-Z)")
    assert "User Name (A-Z)" in rp.sort_by_btn.inner_text()
    az_names = [r["userName"].casefold() for r in rp.extract_table_to_json()]
    assert az_names == sorted(az_names), f"A-Z sort failed: {az_names}"


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_columns_show_hide(logged_in_page):
    """
    TC-AR-06 (Pure UI): Verify 'Columns (13/13)' Show/Hide popover toggles individual
    table columns, updates badge count, Clear all hides all metrics, and Select all restores.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    assert "13/13" in rp.get_columns_button_text(), (
        f"Expected 'Columns (13/13)', got '{rp.get_columns_button_text()}'"
    )

    rp.open_columns_popover()
    rp.toggle_column("Rejected", should_be_checked=False)
    rp.toggle_column("Lost", should_be_checked=False)
    rp.close_columns_popover()

    assert "11/13" in rp.get_columns_button_text(), (
        f"Expected 'Columns (11/13)', got '{rp.get_columns_button_text()}'"
    )
    headers_after_hide = rp.get_table_headers()
    assert "Rejected" not in headers_after_hide
    assert "Lost" not in headers_after_hide
    assert len(headers_after_hide) == 13

    # Clear all -> only S.No & User Name remain
    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == ["S.No", "User Name"]

    # Select all -> all 15 headers restore
    rp.select_all_columns()
    rp.close_columns_popover()
    assert "13/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == EXPECTED_ASSIGNMENT_HEADERS


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_date_range_filter(logged_in_page):
    """
    TC-AR-07 (Pure UI): Verify Date Range picker filters Assignment Report lead counts
    to 0 for an out-of-range past window and keeps Grand Total accurate.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    selected = rp.select_date_range("2025-01-01", "2025-01-10")
    assert "01/01/2025" in selected and "10/01/2025" in selected, (
        f"Unexpected Date Range input value: '{selected}'"
    )
    logged_in_page.wait_for_timeout(1200)

    filtered_rows = rp.extract_table_to_json()
    for row in filtered_rows:
        for key in METRIC_KEYS:
            assert row[key] == 0, (
                f"Expected 0 for out-of-range dates, got {row['userName']} -> {key}={row[key]}"
            )
    _assert_grand_total_matches_rows(filtered_rows, rp.extract_grand_total_json())


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_pagination_and_export(logged_in_page, tmp_path):
    """
    TC-AR-08 (Pure UI): Verify pagination controls (page size selector 50/100/200/500,
    Prev/Next disabled state on single page) and Export file download with all columns.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    # Check page size dropdown options and switch
    size_options = rp.page_size_select.locator("option").evaluate_all("els => els.map(e => e.value)")
    assert size_options == ["50", "100", "200", "500"], f"Unexpected page size options: {size_options}"

    rp.select_page_size("100")
    assert rp.page_size_select.input_value() == "100"
    rp.select_page_size("50")
    assert rp.page_size_select.input_value() == "50"

    # Prev/Next disabled when all rows fit on page 1
    assert rp.prev_page_btn.get_attribute("aria-disabled") == "true"
    assert rp.next_page_btn.get_attribute("aria-disabled") == "true"

    # Export download check
    download = rp.click_export_and_download()
    suggested = download.suggested_filename
    out_file = tmp_path / suggested
    download.save_as(str(out_file))
    assert out_file.exists() and out_file.stat().st_size > 0, (
        f"Exported file '{suggested}' was empty or missing!"
    )
    assert Path(suggested).suffix.lower() in {".csv", ".xlsx", ".xls"}, (
        f"Unexpected export file extension: '{suggested}'"
    )
    exported_headers = _read_exported_headers(out_file)
    assert len(exported_headers) >= 13, f"Expected exported headers, got: {exported_headers}"


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_selected_columns_match_exported_file(logged_in_page, tmp_path):
    """
    TC-AR-09 (Pure UI): Verify Show / Hide Columns + Export parity for partial & restored columns:
      1. Unchecking 4 columns -> Columns (9/13) -> UI & Export match exact 11 columns & cell data
      2. Clear all -> Select only 2 columns (Total Leads, Won) -> Columns (2/13) -> UI & Export match exact 4 columns
      3. Select all -> Uncheck & re-check Total Leads -> Columns (12/13) -> (13/13) restores column order in Export
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    # 1. Partial uncheck (9/13) -> Export & cell-by-cell verify
    hidden_cols = ["Accepted", "Rejected", "Lost", "Not Interested"]
    rp.open_columns_popover()
    for col in hidden_cols:
        rp.toggle_column(col, should_be_checked=False)
    rp.close_columns_popover()
    assert "9/13" in rp.get_columns_button_text()

    dl1 = rp.click_export_and_download()
    f1 = tmp_path / ("partial_" + dl1.suggested_filename)
    dl1.save_as(str(f1))
    _assert_export_matches_ui_table(rp, _read_exported_rows(f1))

    # 2. Clear all -> Select only 2 columns (Total Leads, Won) -> Columns (2/13) -> Export & verify exact values
    rp.clear_all_columns()
    rp.toggle_column("Total Leads", should_be_checked=True)
    rp.toggle_column("Won", should_be_checked=True)
    rp.close_columns_popover()
    assert "2/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == ["S.No", "User Name", "Total Leads", "Won"]

    dl2 = rp.click_export_and_download()
    f2 = tmp_path / ("two_cols_" + dl2.suggested_filename)
    dl2.save_as(str(f2))
    _assert_export_matches_ui_table(rp, _read_exported_rows(f2))

    # 3. Select all (13/13), then uncheck & re-check Total Leads -> verify exact order in Export
    rp.select_all_columns()
    rp.toggle_column("Total Leads", should_be_checked=False)
    assert "12/13" in rp.get_columns_button_text()
    rp.toggle_column("Total Leads", should_be_checked=True)
    rp.close_columns_popover()
    assert "13/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == EXPECTED_ASSIGNMENT_HEADERS

    dl3 = rp.click_export_and_download()
    f3 = tmp_path / ("all_cols_" + dl3.suggested_filename)
    dl3.save_as(str(f3))
    _assert_export_matches_ui_table(rp, _read_exported_rows(f3))


@pytest.mark.ui
@pytest.mark.bug
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_clear_all_columns_export_toast_bug(logged_in_page):
    """
    TC-AR-11 [BUG REPRODUCTION]: When all 13 metric columns are unchecked ('Clear all' -> Columns 0/13)
    and user clicks 'Export', the warning toast displayed in top-right must contain a clear
    validation message (currently fails because the Chakra warning toast renders empty text).
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == ["S.No", "User Name"]

    rp.export_btn.click()
    toast = logged_in_page.locator("div.chakra-alert[data-status='warning']").first
    toast.wait_for(state="visible", timeout=5000)

    toast_text = (toast.inner_text() or "").strip()
    assert len(toast_text) > 0, (
        "UI BUG DETECTED: Clicking 'Export' with 'Columns (0/13)' shows a blank/empty "
        f"warning toast banner with no message text! innerHTML={toast.inner_html()}"
    )


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_assignment_report_ui_search_plus_column_selection_export(logged_in_page, tmp_path):
    """
    TC-AR-10 (Pure UI): Verify combining Search ('BDM 1') + Column selection (Columns 3/13)
    exports ONLY the filtered user row(s) and ONLY the selected columns.
    """
    rp = LeadAssignmentReportPage(logged_in_page)
    rp.navigate()

    rp.search_by_name("BDM 1")
    rp.clear_all_columns()
    rp.toggle_column("Total Leads", should_be_checked=True)
    rp.toggle_column("Accepted", should_be_checked=True)
    rp.toggle_column("Won", should_be_checked=True)
    rp.close_columns_popover()

    assert "3/13" in rp.get_columns_button_text()
    assert rp.get_table_headers() == ["S.No", "User Name", "Total Leads", "Accepted", "Won"]

    dl = rp.click_export_and_download()
    f_out = tmp_path / ("filtered_" + dl.suggested_filename)
    dl.save_as(str(f_out))
    exported_rows = _read_exported_rows(f_out)
    _assert_export_matches_ui_table(rp, exported_rows)
