import csv
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
import pytest
from pages.lead_creation_report_page import LeadCreationReportPage
from utilities.api.report_api_client import ReportApiClient
from utilities.api.report_validator import LeadReportValidator
from utilities.table_json_parser import TableJsonParser, EXPECTED_HEADERS

logger = logging.getLogger(__name__)


def _extract_raw_dom_matrix(rp: LeadCreationReportPage):
    """Extract raw UI headers, body rows (excluding Grand Total), and Grand Total row as string lists."""
    headers = rp.get_table_headers()
    body_rows = []
    for tr in rp.body_rows.all():
        tds = [td.inner_text().strip() for td in tr.locator("td").all()]
        if len(tds) < 2:
            continue
        if any("GRAND TOTAL" in c.upper() for c in tds):
            continue
        body_rows.append(tds)

    gt_row = []
    if rp.footer_row.count() > 0:
        gt_row = [td.inner_text().strip() for td in rp.footer_row.first.locator("td").all()]
    return headers, body_rows, gt_row


def _assert_creation_grand_total_matches_rows(headers, body_rows, gt_row):
    """Pure UI assertion: Grand Total row equals column-by-column sum of visible UI body rows."""
    if len(body_rows) == 0 and len(headers) == 0 and len(gt_row) == 0:
        # Creation Report hides thead & tfoot when 0 rows match (empty state)
        return
    assert len(gt_row) == len(headers), f"Grand Total col count {len(gt_row)} != headers {len(headers)}"
    assert any("GRAND TOTAL" in c.upper() for c in gt_row), f"Grand Total label missing in footer: {gt_row}"

    for col_idx, h_name in enumerate(headers):
        h_upper = h_name.strip().upper()
        if h_upper in {"S.NO", "S.NO.", "USER NAME"}:
            continue
        col_sum = sum(int(r[col_idx].replace(",", "")) for r in body_rows if r[col_idx].replace(",", "").isdigit())
        gt_val = int(gt_row[col_idx].replace(",", "")) if gt_row[col_idx].replace(",", "").isdigit() else 0
        assert col_sum == gt_val, (
            f"Grand Total mismatch for column '{h_name}': sum of UI rows={col_sum}, Grand Total={gt_val}"
        )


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


def _assert_creation_export_matches_ui_table(rp: LeadCreationReportPage, exported_rows: list):
    """
    Assert exported file headers, user rows, and Grand Total strictly match visible UI table
    plus the Creation Report 'Target' column at index 2 (after S.No & User Name).
    """
    ui_headers, ui_body, ui_gt = _extract_raw_dom_matrix(rp)
    expected_export_headers = ui_headers[:2] + ["Target"] + ui_headers[2:]

    assert len(exported_rows) == len(ui_body) + 2, (
        f"Exported row count mismatch! Expected {len(ui_body) + 2}, got {len(exported_rows)}"
    )
    assert [h.upper() for h in exported_rows[0]] == [h.upper() for h in expected_export_headers], (
        f"Exported headers mismatch! Expected={expected_export_headers}, Export={exported_rows[0]}"
    )

    for r_idx, ui_row in enumerate(ui_body, start=1):
        exp_row = exported_rows[r_idx]
        assert len(exp_row) == len(expected_export_headers), f"Row {r_idx} col count mismatch: {exp_row}"
        assert str(exp_row[0]) == str(ui_row[0]), f"Row {r_idx} S.No mismatch: UI={ui_row[0]}, Export={exp_row[0]}"
        assert str(exp_row[1]) == str(ui_row[1]), f"Row {r_idx} User Name mismatch: UI={ui_row[1]}, Export={exp_row[1]}"
        assert exp_row[2].replace(",", "").isdigit(), f"Row {r_idx} Target should be numeric, got '{exp_row[2]}'"
        for c_idx in range(2, len(ui_headers)):
            assert str(exp_row[c_idx + 1]) == str(ui_row[c_idx]), (
                f"Export cell mismatch at row {r_idx} col '{ui_headers[c_idx]}': UI={ui_row[c_idx]}, Export={exp_row[c_idx + 1]}"
            )

    exp_gt = exported_rows[-1]
    assert "GRAND TOTAL" in exp_gt[1].upper(), f"Expected Grand Total in last export row, got {exp_gt}"
    assert exp_gt[2].replace(",", "").isdigit(), f"Grand Total Target should be numeric, got '{exp_gt[2]}'"
    for c_idx in range(2, len(ui_headers)):
        assert str(exp_gt[c_idx + 1]) == str(ui_gt[c_idx]), (
            f"Export Grand Total mismatch for '{ui_headers[c_idx]}': UI={ui_gt[c_idx]}, Export={exp_gt[c_idx + 1]}"
        )


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("TeamLead1@mailinator.com")
class TestLeadCreationReport:
    """UI Test Suite for Lead Creation Report DOM vs API Validation."""

    def test_lead_creation_report_dom_vs_api_validation(self, logged_in_page, playwright):
        """
        Scenario:
        1. Login as TeamLead1 user.
        2. Navigate to Report -> Creation Report.
        3. Capture API JSON response via Playwright APIRequestContext.
        4. Extract report table directly from DOM.
        5. Convert DOM table data into JSON.
        6. Compare API JSON with DOM JSON dynamically using required block logging format.
        """
        logger.info("==================================================================")
        logger.info("Starting Test: Lead Creation Report DOM vs API Validation")
        logger.info("==================================================================")

        # 1. Capture API response
        api_context = playwright.request.new_context()
        api_client = ReportApiClient(api_context=api_context)

        logger.info("Step 1: Capturing PresalesReportFilter API response...")
        api_records = api_client.get_normalized_api_records(user="admin")
        assert len(api_records) > 0, "Captured API response is empty!"
        logger.info("Captured %d API records successfully", len(api_records))

        # 2. Extract DOM data
        logger.info("Step 2: Navigating to Lead Creation Report page on UI...")
        report_page = LeadCreationReportPage(logged_in_page)
        report_page.navigate()

        logger.info("Step 3: Validating Column Headers from DOM...")
        dom_headers = report_page.get_table_headers()
        assert len(dom_headers) > 0, "No table headers found on DOM!"
        TableJsonParser.validate_headers(dom_headers, EXPECTED_HEADERS)

        logger.info("Step 4: Extracting DOM table rows into JSON structure...")
        dom_user_rows = report_page.extract_table_to_json()
        dom_grand_total = report_page.extract_grand_total_json()

        assert len(dom_user_rows) > 0, "No rows extracted from DOM table body!"
        logger.info("Extracted %d user rows from DOM", len(dom_user_rows))

        # 3. Dynamic API vs DOM Comparison
        logger.info("Step 5: Comparing API JSON vs DOM JSON dynamically...")
        is_success, mismatches = LeadReportValidator.validate_api_vs_dom(
            dom_user_rows=dom_user_rows,
            dom_grand_total=dom_grand_total,
            api_records=api_records
        )

        api_context.dispose()

        # 4. Strict Assertions
        assert is_success, (
            f"API vs DOM Validation failed with {len(mismatches)} mismatch(es):\n"
            + "\n".join(f" - {err}" for err in mismatches)
        )

        logger.info("==================================================================")
        logger.info("PASSED: Lead Creation Report DOM vs API Validation Successful!")
        logger.info("==================================================================")


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_layout_headers_and_grand_total(logged_in_page):
    """
    TC-CR-01 (Pure UI): Verify Lead Creation Report loads via UI (/creation-report),
    toolbar controls & Columns (13/13) headers render, S.No is sequential, and
    Grand Total equals the column sum of all visible rows.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    assert rp.heading.is_visible(), "Creation Report heading should be visible"
    assert rp.search_input.is_visible(), "Search input should be visible"
    assert rp.user_status_select.is_visible(), "User status dropdown should be visible"
    assert rp.date_range_input.is_visible(), "Date Range input should be visible"
    assert rp.filter_btn.is_visible(), "Filter button should be visible"
    assert rp.sort_by_btn.is_visible(), "Sort By button should be visible"
    assert rp.columns_btn.is_visible(), "Columns button should be visible"
    assert rp.export_btn.is_visible(), "Export button should be visible"
    assert "13/13" in rp.get_columns_button_text(), f"Expected 'Columns (13/13)', got '{rp.get_columns_button_text()}'"

    headers, body_rows, gt_row = _extract_raw_dom_matrix(rp)
    assert len(headers) == 15, f"Expected 15 headers (S.No, User Name + 13 metrics), got {len(headers)}: {headers}"
    assert len(body_rows) > 0, "Creation Report should have at least 1 user row"

    for idx, row in enumerate(body_rows, start=1):
        assert int(row[0]) == idx, f"Expected S.No={idx}, got {row[0]}"
        assert row[1].strip() != "", f"Row {idx} has blank User Name"

    _assert_creation_grand_total_matches_rows(headers, body_rows, gt_row)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_search_by_name(logged_in_page):
    """
    TC-CR-02 (Pure UI): Verify Search filters Creation Report rows, updates Grand Total,
    handles no-match search cleanly, and restores full list on clear.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    headers, initial_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(initial_rows) > 1
    target_user = next(
        (r[1] for r in initial_rows if r[2].isdigit() and int(r[2]) > 0),
        initial_rows[0][1],
    )

    rp.search_by_name(target_user)
    _, filtered_rows, gt_filtered = _extract_raw_dom_matrix(rp)
    assert len(filtered_rows) >= 1
    assert all(target_user.lower() in r[1].lower() for r in filtered_rows)
    _assert_creation_grand_total_matches_rows(headers, filtered_rows, gt_filtered)

    rp.search_by_name("NoSuchUserXYZ999")
    empty_headers, empty_rows, gt_empty = _extract_raw_dom_matrix(rp)
    assert len(empty_rows) == 0
    _assert_creation_grand_total_matches_rows(empty_headers, empty_rows, gt_empty)

    rp.clear_search()
    _, restored_rows, gt_restored = _extract_raw_dom_matrix(rp)
    assert len(restored_rows) == len(initial_rows)
    _assert_creation_grand_total_matches_rows(headers, restored_rows, gt_restored)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_user_status_dropdown(logged_in_page):
    """
    TC-CR-03 (Pure UI): Verify User Status dropdown ('Active', 'Inactive', 'All')
    updates table rows and keeps Grand Total consistent.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    options = rp.get_user_status_options()
    assert options == ["Active", "Inactive", "All"], f"Unexpected status options: {options}"

    headers, active_rows, _ = _extract_raw_dom_matrix(rp)
    rp.select_user_status("Inactive")
    in_headers, inactive_rows, gt_inactive = _extract_raw_dom_matrix(rp)
    _assert_creation_grand_total_matches_rows(in_headers, inactive_rows, gt_inactive)

    rp.select_user_status("All")
    _, all_rows, gt_all = _extract_raw_dom_matrix(rp)
    assert len(all_rows) >= len(active_rows)
    _assert_creation_grand_total_matches_rows(headers, all_rows, gt_all)

    rp.select_user_status("Active")
    _, restored_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(restored_rows) == len(active_rows)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_filter_popover_and_reset(logged_in_page):
    """
    TC-CR-04 (Pure UI): Verify Filter popover categories, applying a user filter,
    Grand Total update, and Reset restoring all rows.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    headers, initial_rows, _ = _extract_raw_dom_matrix(rp)
    target_user = next(
        (r[1] for r in initial_rows if r[2].isdigit() and int(r[2]) > 0),
        initial_rows[0][1],
    )

    rp.open_filter_popover()
    categories = rp.get_filter_categories()
    assert len(categories) >= 2, f"Expected multiple filter categories, got {categories}"
    default_cat = categories[0]
    for cat in categories[1:3]:
        rp.select_filter_category(cat)
    rp.select_filter_category(default_cat)

    rp.apply_filter_items([target_user], search_text=target_user)
    _, filtered_rows, gt_filtered = _extract_raw_dom_matrix(rp)
    assert len(filtered_rows) >= 1
    assert all(r[1] == target_user for r in filtered_rows)
    _assert_creation_grand_total_matches_rows(headers, filtered_rows, gt_filtered)

    rp.reset_filter()
    _, restored_rows, gt_restored = _extract_raw_dom_matrix(rp)
    assert len(restored_rows) == len(initial_rows)
    _assert_creation_grand_total_matches_rows(headers, restored_rows, gt_restored)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_sort_by_options(logged_in_page):
    """
    TC-CR-05 (Pure UI): Verify Sort By popover options and table ordering for
    'User Name (Z-A)', 'Highest Total Leads' (if present), and 'User Name (A-Z)'.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    rp.open_sort_popover()
    options = rp.get_sort_options()
    assert "User Name (A-Z)" in options and "User Name (Z-A)" in options, f"Missing name sorts in {options}"

    rp.select_sort_option("User Name (Z-A)")
    assert "User Name (Z-A)" in rp.sort_by_btn.inner_text()
    _, za_rows, _ = _extract_raw_dom_matrix(rp)
    za_names = [r[1].casefold() for r in za_rows]
    assert za_names == sorted(za_names, reverse=True), f"Z-A sort failed: {za_names}"

    highest_opt = next((o for o in options if "Highest Total" in o or "Highest Created" in o), None)
    if highest_opt:
        rp.select_sort_option(highest_opt)
        _, high_rows, _ = _extract_raw_dom_matrix(rp)
        totals = [int(r[2].replace(",", "")) for r in high_rows]
        assert totals == sorted(totals, reverse=True), f"{highest_opt} sort failed: {totals}"

    rp.select_sort_option("User Name (A-Z)")
    _, az_rows, _ = _extract_raw_dom_matrix(rp)
    az_names = [r[1].casefold() for r in az_rows]
    assert az_names == sorted(az_names), f"A-Z sort failed: {az_names}"


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_columns_show_hide(logged_in_page):
    """
    TC-CR-06 (Pure UI): Verify Columns (13/13) toggle hides/shows individual columns,
    Clear all yields Columns (0/13) with ['S.No', 'User Name'], and Select all restores 13/13.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    assert "13/13" in rp.get_columns_button_text()
    rp.open_columns_popover()
    col_names = rp.get_available_column_names()
    assert len(col_names) == 13, f"Expected 13 column checkboxes, got {len(col_names)}: {col_names}"

    rp.toggle_column(col_names[2], should_be_checked=False)
    rp.toggle_column(col_names[4], should_be_checked=False)
    rp.close_columns_popover()
    assert "11/13" in rp.get_columns_button_text()
    headers_after = rp.get_table_headers()
    assert len(headers_after) == 13
    assert col_names[2].upper() not in [h.upper() for h in headers_after]
    assert col_names[4].upper() not in [h.upper() for h in headers_after]

    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/13" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == ["S.NO", "USER NAME"]

    rp.select_all_columns()
    rp.close_columns_popover()
    assert "13/13" in rp.get_columns_button_text()
    assert len(rp.get_table_headers()) == 15


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_date_range_filter(logged_in_page):
    """
    TC-CR-07 (Pure UI): Verify Date Range picker filters Creation Report counts to 0
    for an out-of-range window (2025-01-01 -> 2025-01-10) and updates Grand Total.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    selected = rp.select_date_range("2025-01-01", "2025-01-10")
    assert "01/01/2025" in selected and "10/01/2025" in selected

    headers, rows, gt_row = _extract_raw_dom_matrix(rp)
    for row in rows:
        for c_idx in range(2, len(headers)):
            assert int(row[c_idx].replace(",", "")) == 0, (
                f"Expected 0 for out-of-range dates, got {row[1]} -> {headers[c_idx]}={row[c_idx]}"
            )
    _assert_creation_grand_total_matches_rows(headers, rows, gt_row)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_pagination_and_export(logged_in_page, tmp_path):
    """
    TC-CR-08 (Pure UI): Verify page size selector (50/100/200/500), Prev/Next disabled state,
    and full 13/13 Export file matching UI table.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    size_options = rp.page_size_select.locator("option").evaluate_all("els => els.map(e => e.value)")
    assert size_options == ["50", "100", "200", "500"], f"Unexpected page size options: {size_options}"
    rp.select_page_size("100")
    assert rp.page_size_select.input_value() == "100"
    rp.select_page_size("50")
    assert rp.page_size_select.input_value() == "50"

    dl = rp.click_export_and_download()
    out_file = tmp_path / dl.suggested_filename
    dl.save_as(str(out_file))
    assert out_file.exists() and out_file.stat().st_size > 0
    _assert_creation_export_matches_ui_table(rp, _read_exported_rows(out_file))


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_selected_columns_match_exported_file(logged_in_page, tmp_path):
    """
    TC-CR-09 (Pure UI): Verify Columns (13/13) selection strictly controls exported CSV/XLSX:
      1. Unchecking 4 columns -> Columns (9/13) -> UI & Export match exact 11 headers & cell data
      2. Clear all -> Select 2 columns -> Columns (2/13) -> UI & Export match exact 4 headers & data
      3. Select all -> Uncheck & re-check 1 column (12/13 -> 13/13) -> restores full order in Export
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    rp.open_columns_popover()
    all_cols = rp.get_available_column_names()
    assert len(all_cols) == 13

    # 1. Partial uncheck (9/13)
    for col in all_cols[-4:]:
        rp.toggle_column(col, should_be_checked=False)
    rp.close_columns_popover()
    assert "9/13" in rp.get_columns_button_text()

    dl1 = rp.click_export_and_download()
    f1 = tmp_path / ("cr_partial_" + dl1.suggested_filename)
    dl1.save_as(str(f1))
    _assert_creation_export_matches_ui_table(rp, _read_exported_rows(f1))

    # 2. Clear all -> Select 2 columns (2/13)
    rp.clear_all_columns()
    rp.toggle_column(all_cols[0], should_be_checked=True)
    rp.toggle_column(all_cols[-1], should_be_checked=True)
    rp.close_columns_popover()
    assert "2/13" in rp.get_columns_button_text()

    dl2 = rp.click_export_and_download()
    f2 = tmp_path / ("cr_two_" + dl2.suggested_filename)
    dl2.save_as(str(f2))
    _assert_creation_export_matches_ui_table(rp, _read_exported_rows(f2))

    # 3. Select all -> uncheck & re-check first column (12/13 -> 13/13)
    rp.select_all_columns()
    rp.toggle_column(all_cols[0], should_be_checked=False)
    assert "12/13" in rp.get_columns_button_text()
    rp.toggle_column(all_cols[0], should_be_checked=True)
    rp.close_columns_popover()
    assert "13/13" in rp.get_columns_button_text()

    dl3 = rp.click_export_and_download()
    f3 = tmp_path / ("cr_all_" + dl3.suggested_filename)
    dl3.save_as(str(f3))
    _assert_creation_export_matches_ui_table(rp, _read_exported_rows(f3))


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_search_plus_column_selection_export(logged_in_page, tmp_path):
    """
    TC-CR-10 (Pure UI): Verify combining Search + Column selection (Columns 3/13)
    exports ONLY the filtered user row(s) and ONLY the selected columns.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    _, initial_rows, _ = _extract_raw_dom_matrix(rp)
    target_user = next(
        (r[1] for r in initial_rows if r[2].isdigit() and int(r[2]) > 0),
        initial_rows[0][1],
    )

    rp.search_by_name(target_user)
    rp.open_columns_popover ()
    all_cols = rp.get_available_column_names()
    rp.clear_all_columns()
    for col in all_cols[:3]:
        rp.toggle_column(col, should_be_checked=True)
    rp.close_columns_popover()
    assert "3/13" in rp.get_columns_button_text()

    

    dl = rp.click_export_and_download()
    f_out = tmp_path / ("cr_filtered_" + dl.suggested_filename)
    dl.save_as(str(f_out))
    _assert_creation_export_matches_ui_table(rp, _read_exported_rows(f_out))


@pytest.mark.ui
@pytest.mark.bug
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_clear_all_columns_export_toast_bug(logged_in_page):
    """
    TC-CR-11 [BUG REPRODUCTION]: When all 13 metric columns are unchecked ('Clear all' -> Columns 0/13)
    and user clicks 'Export', verify whether a warning toast appears with non-empty message text.
    """
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/13" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == ["S.NO", "USER NAME"]

    rp.export_btn.click()
    toast = logged_in_page.locator("div.chakra-alert[data-status='warning']").first
    toast.wait_for(state="visible", timeout=5000)

    toast_text = (toast.inner_text() or "").strip()
    assert len(toast_text) > 0, (
        "UI BUG DETECTED on Creation Report: Clicking 'Export' with 'Columns (0/13)' shows a blank/empty "
        f"warning toast banner with no message text! innerHTML={toast.inner_html()}"
    )


@pytest.mark.ui
@pytest.mark.bug
@pytest.mark.login_as("Admin@infusive.com")
def test_creation_report_ui_toolbar_no_clipping_at_1440px(logged_in_page):
    """
    TC-CR-12 [BUG REPRODUCTION - 1440px]: Verify toolbar controls ('Columns', 'Export',
    'Sort By') and inputs ('Select Date Range') stay within 1440px viewport without clipping.
    """
    logged_in_page.set_viewport_size({"width": 1440, "height": 900})
    rp = LeadCreationReportPage(logged_in_page)
    rp.navigate()

    ui_bugs = []
    for label, loc in [
        ("Columns", rp.columns_btn),
        ("Export", rp.export_btn),
        ("Sort By", rp.sort_by_btn),
    ]:
        box = loc.bounding_box()
        if box and box["x"] + box["width"] > 1440:
            ui_bugs.append(
                f"'{label}' overflows 1440px viewport right edge (left={box['x']:.1f}, right={box['x'] + box['width']:.1f})"
            )

    date_overflow = rp.date_range_input.evaluate(
        "el => el.scrollWidth > el.clientWidth + 1 ? {scrollW: el.scrollWidth, clientW: el.clientWidth} : null"
    )
    if date_overflow:
        ui_bugs.append(f"'Select Date Range' placeholder clipped: {date_overflow}")

    assert not ui_bugs, "Detected Creation Report UI bugs at 1440px:\n- " + "\n- ".join(ui_bugs)
