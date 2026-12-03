import csv
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from pages.source_wise_report_page import SourceWiseReportPage

logger = logging.getLogger(__name__)

EXPECTED_SOURCE_UI_HEADERS = [
    "SOURCE",
    "TOTAL LEADS",
    "ACCEPTED",
    "NOT ACCEPTED",
    "REJECTED",
    "ASSIGNED",
    "CONTACTED",
    "REQUIREMENT GATHERING",
    "PROPOSAL SHARED",
    "NEGOTIATION",
    "DECISION PENDING",
    "WON",
    "LOST",
    "NOT INTERESTED",
    "DUPLICATE",
    "UNASSIGNED",
]

EXPECTED_SOURCE_COLUMN_TOGGLES = [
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
    "Not Interested",
    "Duplicate",
    "Unassigned",
]


def _extract_raw_dom_matrix(rp: SourceWiseReportPage):
    """Extract raw UI headers, body rows (excluding Grand Total), and Grand Total row as string lists."""
    headers = rp.get_table_headers()
    body_rows = []
    for tr in rp.body_rows.all():
        tds = [td.inner_text().strip() for td in tr.locator("td").all()]
        if len(tds) < 1:
            continue
        if any("GRAND TOTAL" in c.upper() for c in tds):
            continue
        body_rows.append(tds)

    gt_row = []
    if rp.footer_row.count() > 0:
        gt_row = [td.inner_text().strip() for td in rp.footer_row.first.locator("td").all()]
    return headers, body_rows, gt_row


def _assert_source_grand_total_matches_rows(headers, body_rows, gt_row):
    """Pure UI assertion: Grand Total row equals column-by-column sum of visible UI body rows."""
    if len(body_rows) == 0 and len(headers) == 0 and len(gt_row) == 0:
        return
    assert len(gt_row) == len(headers), f"Grand Total col count {len(gt_row)} != headers {len(headers)}"
    assert any("GRAND TOTAL" in c.upper() for c in gt_row), f"Grand Total label missing in footer: {gt_row}"

    for col_idx, h_name in enumerate(headers):
        if h_name.strip().upper() == "SOURCE":
            continue
        col_sum = sum(
            int(r[col_idx].replace(",", ""))
            for r in body_rows
            if r[col_idx].replace(",", "").isdigit()
        )
        gt_val = int(gt_row[col_idx].replace(",", "")) if gt_row[col_idx].replace(",", "").isdigit() else 0
        assert col_sum == gt_val, (
            f"Grand Total mismatch for column '{h_name}': sum of UI rows={col_sum}, Grand Total={gt_val}"
        )


def _read_exported_rows(file_path: Path) -> list:
    """Read all non-empty rows (header + data + grand total) from an exported .csv or .xlsx file."""
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
            return [[cell.strip() for cell in row] for row in csv.reader(f) if any(c.strip() for c in row)]
    if suffix in {".xlsx", ".xlsm"}:
        ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        with zipfile.ZipFile(file_path, "r") as zf:
            shared = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.findall("main:si", ns):
                    shared.append("".join(t.text or "" for t in si.findall(".//main:t", ns)))
            sheet_name = next(
                (n for n in sorted(zf.namelist()) if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")),
                None,
            )
            assert sheet_name is not None, f"No worksheet XML found in {file_path.name}"
            sroot = ET.fromstring(zf.read(sheet_name))
            parsed_rows = []
            for row in sroot.findall(".//main:sheetData/main:row", ns):
                vals = []
                for c in row.findall("main:c", ns):
                    ctype = c.attrib.get("t", "")
                    if ctype == "inlineStr":
                        val = "".join(t.text or "" for t in c.findall(".//main:t", ns))
                    else:
                        v = c.find("main:v", ns)
                        raw = v.text if v is not None and v.text is not None else ""
                        val = shared[int(raw)] if (ctype == "s" and raw.isdigit() and int(raw) < len(shared)) else raw
                    vals.append(val.strip())
                if any(vals):
                    parsed_rows.append(vals)
            return parsed_rows
    raise AssertionError(f"Unsupported export file format: {file_path.name}")


def _assert_source_export_matches_ui_table(rp: SourceWiseReportPage, exported_rows: list):
    """
    Assert exported file headers, source rows, and Grand Total strictly match visible UI table
    with Source Wise Export prepending sequential 'S.No' at index 0.
    """
    ui_headers, ui_body, ui_gt = _extract_raw_dom_matrix(rp)
    expected_export_headers = ["S.No"] + ui_headers

    assert len(exported_rows) == len(ui_body) + 2, (
        f"Exported row count mismatch! Expected {len(ui_body) + 2} (header + {len(ui_body)} rows + GT), got {len(exported_rows)}"
    )
    assert [h.upper() for h in exported_rows[0]] == [h.upper() for h in expected_export_headers], (
        f"Exported headers mismatch! Expected={expected_export_headers}, Export={exported_rows[0]}"
    )

    for r_idx, ui_row in enumerate(ui_body, start=1):
        exp_row = exported_rows[r_idx]
        assert len(exp_row) == len(expected_export_headers), f"Row {r_idx} col count mismatch: {exp_row}"
        assert exp_row[0] == str(r_idx), f"Row {r_idx} S.No mismatch: expected '{r_idx}', got '{exp_row[0]}'"
        for c_idx in range(len(ui_headers)):
            assert str(exp_row[c_idx + 1]) == str(ui_row[c_idx]), (
                f"Export cell mismatch at row {r_idx} col '{ui_headers[c_idx]}': UI={ui_row[c_idx]}, Export={exp_row[c_idx + 1]}"
            )

    exp_gt = exported_rows[-1]
    assert len(exp_gt) == len(expected_export_headers), f"Export GT col count mismatch: {exp_gt}"
    assert "GRAND TOTAL" in exp_gt[1].upper(), f"Expected Grand Total in export last row col 1, got {exp_gt}"
    for c_idx in range(1, len(ui_headers)):
        assert str(exp_gt[c_idx + 1]) == str(ui_gt[c_idx]), (
            f"Export Grand Total mismatch for '{ui_headers[c_idx]}': UI={ui_gt[c_idx]}, Export={exp_gt[c_idx + 1]}"
        )


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_layout_headers_and_grand_total(logged_in_page):
    """
    TC-SW-01 (Pure UI): Verify Source Wise Report loads (/source-wise-report),
    toolbar controls & Columns (15/15) render, all 16 UI headers appear, and
    Grand Total row equals the column-by-column sum of visible source rows.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    assert rp.heading.is_visible(), "Source Wise Report heading should be visible"
    assert rp.search_input.is_visible(), "Search by source input should be visible"
    assert rp.date_range_input.is_visible(), "Date Range input should be visible"
    assert rp.filter_btn.is_visible(), "Filter button should be visible"
    assert rp.columns_btn.is_visible(), "Columns button should be visible"
    assert rp.export_btn.is_visible(), "Export button should be visible"
    assert "15/15" in rp.get_columns_button_text(), f"Expected 'Columns (15/15)', got '{rp.get_columns_button_text()}'"

    headers, body_rows, gt_row = _extract_raw_dom_matrix(rp)
    assert [h.upper() for h in headers] == EXPECTED_SOURCE_UI_HEADERS, f"Headers mismatch: {headers}"
    assert len(body_rows) > 0, "Source Wise Report should display at least 1 source row"
    assert all(row[0].strip() != "" for row in body_rows), "Every source row must have a non-empty Source name"

    _assert_source_grand_total_matches_rows(headers, body_rows, gt_row)


@pytest.mark.ui
@pytest.mark.bug
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_search_by_source_bug(logged_in_page):
    """
    TC-SW-02 [BUG REPRODUCTION]: Verify typing into 'Search by source' filters table rows
    to matching sources and handles non-matching queries.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    _, initial_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(initial_rows) > 1
    target_source = initial_rows[0][0]

    rp.search_by_source(target_source)
    _, filtered_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(filtered_rows) < len(initial_rows) and all(
        target_source.lower() in r[0].lower() for r in filtered_rows
    ), (
        f"UI BUG DETECTED on Source Wise Report: Typing '{target_source}' into 'Search by source' "
        f"did not filter table rows (still showing {len(filtered_rows)}/{len(initial_rows)} sources)!"
    )


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_filter_popover_apply_and_reset(logged_in_page):
    """
    TC-SW-03 (Pure UI): Verify Filter popover categories ('Source Filter', 'Department'),
    searching & applying specific sources, Grand Total recalculation, and Reset restoration.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    headers, initial_rows, _ = _extract_raw_dom_matrix(rp)
    target_source = next(
        (r[0] for r in initial_rows if r[1].isdigit() and int(r[1]) > 0),
        initial_rows[0][0],
    )

    rp.open_filter_popover()
    categories = rp.get_filter_categories()
    assert "Source Filter" in categories and "Department" in categories, f"Unexpected filter categories: {categories}"
    rp.select_filter_category("Department")
    rp.select_filter_category("Source Filter")

    rp.apply_filter_items([target_source], search_text=target_source)
    _, filtered_rows, gt_filtered = _extract_raw_dom_matrix(rp)
    assert len(filtered_rows) == 1, f"Expected 1 filtered row for '{target_source}', got {len(filtered_rows)}"
    assert filtered_rows[0][0].casefold() == target_source.casefold()
    _assert_source_grand_total_matches_rows(headers, filtered_rows, gt_filtered)

    rp.reset_filter()
    _, restored_rows, gt_restored = _extract_raw_dom_matrix(rp)
    assert len(restored_rows) == len(initial_rows)
    _assert_source_grand_total_matches_rows(headers, restored_rows, gt_restored)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_columns_show_hide(logged_in_page):
    """
    TC-SW-04 (Pure UI): Verify 'Columns (15/15)' Show / Hide Columns popover:
    individual toggle, 'Clear all' (0/15 leaves only SOURCE), and 'Select all' (15/15).
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    available_cols = rp.get_available_column_names()
    assert available_cols == EXPECTED_SOURCE_COLUMN_TOGGLES, f"Column toggles mismatch: {available_cols}"

    # Uncheck 'Accepted' and 'Assigned' -> 13/15
    rp.toggle_column("Accepted", False)
    rp.toggle_column("Assigned", False)
    rp.close_columns_popover()
    assert "13/15" in rp.get_columns_button_text()

    headers_13 = [h.upper() for h in rp.get_table_headers()]
    assert headers_13[0] == "SOURCE"
    assert "ACCEPTED" not in headers_13 and "ASSIGNED" not in headers_13
    assert "NOT ACCEPTED" in headers_13 and "UNASSIGNED" in headers_13
    assert len(headers_13) == 14

    # Clear all -> 0/15
    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/15" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == ["SOURCE"]

    # Select all -> 15/15
    rp.select_all_columns()
    rp.close_columns_popover()
    assert "15/15" in rp.get_columns_button_text()
    headers_restored = [h.upper() for h in rp.get_table_headers()]
    assert headers_restored == EXPECTED_SOURCE_UI_HEADERS


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_date_range_filter(logged_in_page):
    """
    TC-SW-05 (Pure UI): Verify Date Range picker filters Source Wise metrics
    and maintains mathematical Grand Total parity across visible source rows.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    headers, initial_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(initial_rows) > 0

    range_str = rp.select_date_range("2026-09-01", "2026-09-15")
    assert "01/09/2026" in range_str and "15/09/2026" in range_str, f"Unexpected Date Range value: '{range_str}'"

    f_headers, filtered_rows, gt_filtered = _extract_raw_dom_matrix(rp)
    assert f_headers == headers
    _assert_source_grand_total_matches_rows(f_headers, filtered_rows, gt_filtered)

    active_range_str = rp.select_date_range("2026-09-16", "2026-09-29")
    assert "16/09/2026" in active_range_str and "29/09/2026" in active_range_str
    a_headers, active_rows, gt_active = _extract_raw_dom_matrix(rp)
    _assert_source_grand_total_matches_rows(a_headers, active_rows, gt_active)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_pagination_and_export(logged_in_page, tmp_path):
    """
    TC-SW-06 (Pure UI): Verify pagination controls ('Showing ... records', page size dropdown)
    and default Export (15/15 columns -> 'S.No', 'Source' + 15 metrics matching UI table & Grand Total).
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    pag_text = rp.get_pagination_text()
    assert re.search(r"Showing\s+1-\d+\s+of\s+\d+\s+records", pag_text), f"Unexpected pagination text: '{pag_text}'"

    options = rp.get_page_size_options()
    assert options == ["50", "100", "200", "500"], f"Unexpected page size options: {options}"

    rp.select_page_size("100")
    _, body_rows, _ = _extract_raw_dom_matrix(rp)
    assert f"of {len(body_rows)} records" in rp.get_pagination_text()
    rp.select_page_size("50")

    exported_file = rp.click_export_and_download(tmp_path)
    assert exported_file.exists() and exported_file.stat().st_size > 0
    exported_rows = _read_exported_rows(exported_file)
    _assert_source_export_matches_ui_table(rp, exported_rows)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_selected_columns_match_exported_file(logged_in_page, tmp_path):
    """
    TC-SW-07 (Pure UI - CORE REQUIREMENT):
    Verify checking/unchecking columns in 'Columns (15/15)' controls BOTH:
      1) Columns displayed in the Source Wise UI table
      2) Columns & values included in the downloaded Export file (plus sequential 'S.No')
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    # Case A: Uncheck 4 columns -> Columns (11/15)
    for col in ["Lost", "Not Interested", "Duplicate", "Unassigned"]:
        rp.toggle_column(col, False)
    rp.close_columns_popover()
    assert "11/15" in rp.get_columns_button_text()

    dir_a = tmp_path / "case_11_of_15"
    dir_a.mkdir()
    file_a = rp.click_export_and_download(dir_a)
    _assert_source_export_matches_ui_table(rp, _read_exported_rows(file_a))

    # Case B: Clear all and pick only 3 metrics -> Columns (3/15)
    rp.clear_all_columns()
    for col in ["Total Leads", "Accepted", "Won"]:
        rp.toggle_column(col, True)
    rp.close_columns_popover()
    assert "3/15" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == ["SOURCE", "TOTAL LEADS", "ACCEPTED", "WON"]

    dir_b = tmp_path / "case_3_of_15"
    dir_b.mkdir()
    file_b = rp.click_export_and_download(dir_b)
    _assert_source_export_matches_ui_table(rp, _read_exported_rows(file_b))

    # Case C: Select all -> Columns (15/15)
    rp.select_all_columns()
    rp.close_columns_popover()
    assert "15/15" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == EXPECTED_SOURCE_UI_HEADERS

    dir_c = tmp_path / "case_15_of_15"
    dir_c.mkdir()
    file_c = rp.click_export_and_download(dir_c)
    _assert_source_export_matches_ui_table(rp, _read_exported_rows(file_c))


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_filter_plus_column_selection_export(logged_in_page, tmp_path):
    """
    TC-SW-08 (Pure UI): Combine Source Filter ('Facebook', 'Linkedin') + Column selection
    (Columns 3/15: 'Total Leads', 'Accepted', 'Not Accepted') and assert Exported file
    contains ONLY those filtered source rows, selected columns, and recalculated Grand Total.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    _, initial_rows, _ = _extract_raw_dom_matrix(rp)
    assert len(initial_rows) >= 2
    selected_sources = [initial_rows[0][0], initial_rows[1][0]]

    rp.apply_filter_items(selected_sources)
    rp.clear_all_columns()
    for col in ["Total Leads", "Accepted", "Not Accepted"]:
        rp.toggle_column(col, True)
    rp.close_columns_popover()
    assert "3/15" in rp.get_columns_button_text()

    headers, filtered_rows, gt_row = _extract_raw_dom_matrix(rp)
    assert len(filtered_rows) == 2
    assert {r[0] for r in filtered_rows} == set(selected_sources)
    assert [h.upper() for h in headers] == ["SOURCE", "TOTAL LEADS", "ACCEPTED", "NOT ACCEPTED"]
    _assert_source_grand_total_matches_rows(headers, filtered_rows, gt_row)

    exported_file = rp.click_export_and_download(tmp_path)
    _assert_source_export_matches_ui_table(rp, _read_exported_rows(exported_file))


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_lead_details_modal_drilldown(logged_in_page):
    """
    TC-SW-09 (Pure UI): Click a non-zero source Total Leads cell to open the Lead Details Modal,
    verify table rows render, toggle 'Source Wise' / 'User Wise' view modes, and close cleanly.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    _, body_rows, _ = _extract_raw_dom_matrix(rp)
    active_source = next(
        (r[0] for r in body_rows if len(r) > 1 and r[1].isdigit() and int(r[1]) > 0),
        None,
    )
    assert active_source is not None, "Expected at least one source with Total Leads > 0 to open modal"

    rp.open_lead_details_modal(active_source, metric_col_index=1)
    assert rp.modal_content.is_visible(), "Lead Details modal should be visible"

    user_wise_rows = rp.extract_modal_table_to_json()
    assert len(user_wise_rows) > 0, f"Expected User Wise modal rows for source '{active_source}'"

    rp.select_modal_view_mode("sourceWise")
    source_wise_rows = rp.extract_modal_table_to_json()
    assert len(source_wise_rows) > 0, f"Expected Source Wise modal rows for source '{active_source}'"

    rp.close_modal()
    assert not rp.modal_content.is_visible(), "Lead Details modal should close cleanly"


@pytest.mark.ui
@pytest.mark.bug
@pytest.mark.login_as("Admin@infusive.com")
def test_source_wise_report_ui_clear_all_columns_export_toast_bug(logged_in_page):
    """
    TC-SW-10 [BUG REPRODUCTION]: Uncheck all 15 columns ('Clear all' -> Columns 0/15)
    and click 'Export' -> verify whether the warning toast displays a non-empty message.
    """
    rp = SourceWiseReportPage(logged_in_page)
    rp.navigate()

    rp.clear_all_columns()
    rp.close_columns_popover()
    assert "0/15" in rp.get_columns_button_text()
    assert [h.upper() for h in rp.get_table_headers()] == ["SOURCE"]

    rp.export_btn.click()
    toast = logged_in_page.locator("div.chakra-alert[data-status='warning']").first
    toast.wait_for(state="visible", timeout=5000)

    toast_text = (toast.inner_text() or "").strip()
    assert len(toast_text) > 0, (
        "UI BUG DETECTED on Source Wise Report: Clicking 'Export' with 'Columns (0/15)' shows a blank/empty "
        f"warning toast banner with no message text! innerHTML={toast.inner_html()}"
    )
