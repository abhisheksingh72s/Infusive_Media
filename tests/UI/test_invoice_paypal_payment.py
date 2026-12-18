import logging
import os
import re
import pytest
from playwright.sync_api import Page, expect

from pages.invoice_page import InvoicePage

logger = logging.getLogger(__name__)


def _get_paypal_sandbox_credentials() -> tuple[str, str]:
    email = os.getenv("PAYPAL_SANDBOX_EMAIL")
    password = os.getenv("PAYPAL_SANDBOX_PASSWORD")
    if not email or not password:
        pytest.skip("PAYPAL_SANDBOX_EMAIL and PAYPAL_SANDBOX_PASSWORD must be configured in .env")
    return email, password


def _find_first_verified_pending_invoice(invoice_page: InvoicePage) -> dict:
    """Return row dict for the first Pending invoice that exposes a 'Payment link' button."""
    invoice_page.filter_by_status_tab("Pending")
    invoice_page.page.wait_for_timeout(1200)
    rows = invoice_page.get_table_rows()
    total = rows.count()
    for idx in range(total):
        row = rows.nth(idx)
        pay_btn = row.locator("button[aria-label='Payment link'], button[title='Payment link']").first
        if pay_btn.count() > 0:
            data = invoice_page.get_invoice_row_data(idx)
            if data.get("invoice_no"):
                return data
    pytest.skip("No Pending + Verified invoice with an active 'Payment link' action found on Stage.")


def _assert_no_captcha(paypal_page: Page) -> None:
    """Stop immediately without bypassing if PayPal serves an interactive anti-bot challenge."""
    challenge = (
        paypal_page.locator("iframe[title*='reCAPTCHA'], iframe[src*='recaptcha'], [id*='captcha']")
        .or_(paypal_page.get_by_text(re.compile(r"verify you are human|security challenge", re.I)))
        .first
    )
    if challenge.count() > 0 and challenge.is_visible():
        pytest.fail(f"BLOCKED: PayPal Sandbox presented a CAPTCHA/human-verification challenge at {paypal_page.url}")


def _complete_paypal_sandbox_checkout(paypal_page: Page, email: str, password: str) -> None:
    """Sign into PayPal Sandbox buyer checkout UI and confirm payment up to Thank You redirect."""
    paypal_page.wait_for_load_state("domcontentloaded", timeout=30_000)
    paypal_page.wait_for_timeout(2000)
    _assert_no_captcha(paypal_page)

    # Dismiss PayPal cookie banner if present
    accept_cookies = paypal_page.locator("#acceptAllButton, button:has-text('Accept Cookies')").first
    if accept_cookies.count() > 0 and accept_cookies.is_visible():
        accept_cookies.click()
        paypal_page.wait_for_timeout(500)

    # On PayPal Checkout guest/card chooser page ("Have a PayPal account? -> Log In"),
    # click 'Log In' FIRST before touching email inputs (guest card form also has an email input).
    login_btn = paypal_page.get_by_role("button", name="Log In").or_(
        paypal_page.get_by_role("link", name="Log In")
    ).first
    if login_btn.count() > 0 and login_btn.is_visible():
        logger.info("Clicking PayPal 'Log In' button...")
        login_btn.click()
        paypal_page.wait_for_timeout(2000)

    email_inp = paypal_page.locator("#email, input[name='login_email'], input[type='email']").first
    email_inp.wait_for(state="visible", timeout=20_000)
    logger.info("Filling PayPal Sandbox buyer email...")
    email_inp.fill(email)
    next_btn = paypal_page.locator("#btnNext, button[name='btnNext']").first
    if next_btn.count() > 0 and next_btn.is_visible():
        next_btn.click()
        paypal_page.wait_for_timeout(1500)

    _assert_no_captcha(paypal_page)
    pwd_inp = paypal_page.locator("#password, input[name='login_password'], input[type='password']").first
    pwd_inp.wait_for(state="visible", timeout=20_000)
    logger.info("Filling PayPal Sandbox password and signing in...")
    pwd_inp.fill(password)
    submit_login = paypal_page.locator("#btnLogin, button[name='btnLogin'], button[type='submit']").first
    submit_login.click()
    paypal_page.wait_for_timeout(3500)

    _assert_no_captcha(paypal_page)

    # Confirm payment on PayPal review page ("Continue to Review Order" / "Complete Purchase" / "Pay Now")
    for step in range(3):
        if "paypal-thank-you-page" in paypal_page.url:
            return
        pay_btn = paypal_page.locator(
            "#payment-submit-btn, button[data-testid='submit-button-initial'], button:has-text('Complete Purchase'), button:has-text('Pay Now'), button:has-text('Continue to Review Order')"
        ).first
        try:
            pay_btn.wait_for(state="visible", timeout=20_000)
        except Exception:
            break
        btn_label = pay_btn.inner_text().strip()
        logger.info(f"Clicking PayPal checkout button (step {step + 1}): {btn_label!r} at {paypal_page.url}")
        pay_btn.click()
        paypal_page.wait_for_timeout(3500)
        if "paypal-thank-you-page" in paypal_page.url:
            return

    logger.info(f"PayPal final URL before thank-you wait: {paypal_page.url}")
    try:
        paypal_page.wait_for_url("**/paypal-thank-you-page**", timeout=45_000)
    except Exception:
        os.makedirs("reports/invoice_paypal_payment/screenshot", exist_ok=True)
        paypal_page.screenshot(path="reports/invoice_paypal_payment/screenshot/paypal_popup_state.png", full_page=True)
        logger.error(f"PayPal popup stalled at URL={paypal_page.url}; body snippet={paypal_page.locator('body').inner_text()[:400]!r}")
        raise


@pytest.mark.ui
def test_paypal_payment_link_generation_for_verified_invoice(logged_in_page: Page):
    """
    Verify that opening 'Payment link' on a Verified Pending invoice and clicking 'Pay Now'
    calls POST /api/PayPal/generate-link and opens PayPal Sandbox checkout.
    """
    invoice_page = InvoicePage(logged_in_page)
    invoice_page.go_to_invoices()

    target = _find_first_verified_pending_invoice(invoice_page)
    inv_no = target["invoice_no"].split()[0].strip()
    logger.info(f"Testing PayPal link generation for invoice: {inv_no}")

    modal_info = invoice_page.open_payment_link_modal(inv_no)
    assert inv_no in modal_info["modal_text"]

    with logged_in_page.expect_response(
        lambda r: "paypal/generate-link" in r.url.lower() and r.request.method == "POST",
        timeout=25_000,
    ) as gen_resp_info:
        popup = invoice_page.click_pay_now_and_capture_popup()

    gen_resp = gen_resp_info.value
    assert gen_resp.status == 200, f"PayPal/generate-link failed: {gen_resp.status} {gen_resp.text()}"
    payload = gen_resp.json()
    assert payload.get("success") is True
    assert payload.get("invoiceNumber") == inv_no
    assert "sandbox.paypal.com/checkoutnow" in (payload.get("paymentLink") or "")
    assert "paypal.com" in popup.url.lower()
    popup.close()


@pytest.mark.ui
def test_paypal_sandbox_end_to_end_payment(logged_in_page: Page):
    """
    Complete an end-to-end PayPal Sandbox invoice payment from /invoice-list-page ->
    PayPal Sandbox buyer login & purchase -> /paypal-thank-you-page -> Paid invoice sync.
    """
    sandbox_email, sandbox_password = _get_paypal_sandbox_credentials()

    invoice_page = InvoicePage(logged_in_page)
    invoice_page.go_to_invoices()

    target = _find_first_verified_pending_invoice(invoice_page)
    inv_no = target["invoice_no"].split()[0].strip()
    logger.info(f"Starting PayPal Sandbox payment E2E for invoice: {inv_no} ({target.get('amount_usd')})")

    invoice_page.open_payment_link_modal(inv_no)
    popup = invoice_page.click_pay_now_and_capture_popup()

    _complete_paypal_sandbox_checkout(popup, sandbox_email, sandbox_password)

    expect(popup.get_by_text("Thank You for Your Payment!")).to_be_visible(timeout=15_000)
    expect(popup.get_by_text("Payment Successful")).to_be_visible(timeout=15_000)
    expect(popup.get_by_text(inv_no)).to_be_visible(timeout=15_000)
    popup.close()

    # Reload /invoice-list-page and verify the paid invoice status synced
    invoice_page.go_to_invoices()
    invoice_page.filter_by_status_tab("Paid")
    invoice_page.search_invoices(inv_no)
    row = invoice_page.find_invoice_row_by_number(inv_no)
    assert row is not None, f"Invoice '{inv_no}' did not transition to Paid tab after PayPal payment."
