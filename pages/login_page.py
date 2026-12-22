import os


class LoginPage:

    def __init__(self, page):
        self.page = page
        self.url = os.getenv("BASE_URL") or "https://infusive-front.jobvritta.com/login"

    def load(self):
        self.page.set_default_navigation_timeout(60000)
        self.page.goto(self.url, wait_until="domcontentloaded")

    def is_illustration_visible(self):
        return self.page.get_by_role("img", name="Login Illustration").is_visible()

    def enter_email(self, email):
        self.page.get_by_role("textbox", name="Email").fill(email)

    def enter_password(self, password):
        self.page.get_by_role("textbox", name="Password").fill(password)

    def click_login(self):
        self.page.get_by_role("button", name="Login").click()

    def click_remember_me(self):
        self.page.get_by_text("Remember Me").click()

    def click_show_password(self):
        self.page.get_by_role("button", name="Show password").click()

    def is_hide_password_visible(self):
        return self.page.get_by_role("button", name="Hide password").is_visible()

    def wait_for_dashboard(self):
        try:
            if "/dashboard" in self.page.url:
                pass
            else:
                self.page.wait_for_url("**/dashboard*", timeout=15000, wait_until="commit")
        except Exception:
            try:
                self.page.wait_for_url("**/dashboard*", timeout=10000)
            except Exception:
                pass
        self.dismiss_invoice_due_reminder()

    def dismiss_invoice_due_reminder(self, timeout: int = 1500) -> bool:
        """
        Check if the global 'Invoice Due Reminder' notification card is present.
        If present, dismiss it by clicking 'Dismiss' or '✕'.
        Returns True if a card was dismissed, False otherwise.
        """
        try:
            card = self.page.locator("div:has-text('Invoice Due Reminder'):has(button)").first
            if card.is_visible(timeout=timeout):
                # Try clicking 'Dismiss' button first
                dismiss_btn = card.locator("button:has-text('Dismiss'), button.css-i8y1hn").first
                if dismiss_btn.is_visible(timeout=500):
                    dismiss_btn.click()
                    try:
                        card.wait_for(state="hidden", timeout=3000)
                    except Exception:
                        pass
                    return True
                # Try clicking '✕' close button
                close_btn = card.locator("button:has-text('✕'), button.css-1o2np39").first
                if close_btn.is_visible(timeout=500):
                    close_btn.click()
                    try:
                        card.wait_for(state="hidden", timeout=3000)
                    except Exception:
                        pass
                    return True
        except Exception:
            pass
        return False

    def login(self, email, password, remember_me=None):
        self.enter_email(email)
        self.enter_password(password)
        if remember_me:
            self.click_remember_me()
        self.click_login()
        self.dismiss_invoice_due_reminder()

    def logout(self):
        try:
            self.page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
            self.page.context.clear_cookies()
        except Exception:
            pass
        base = self.url if self.url else "https://infusive-front.jobvritta.com/login"
        if not base.endswith("/login"):
            base = base.rstrip("/") + "/login"
        self.page.goto(base, wait_until="domcontentloaded")
        self.page.wait_for_url("**/login", timeout=15000)
        self.page.reload(wait_until="domcontentloaded")
        self.page.wait_for_url("**/login", timeout=15000)
        self.page.get_by_role("textbox", name="Email").wait_for(state="visible", timeout=30000)

    def is_login_rejected(self) -> bool:
        """Verify login attempt is rejected via error toast or message while remaining on login page."""
        self.page.wait_for_timeout(1000)
        if "/login" not in self.page.url:
            return False
        toasts = self.page.locator(".chakra-toast, [role='status'], [role='alert'], .toast, div[class*='toast']").all_inner_texts()
        if any(t.strip() for t in toasts):
            return True
        body_text = self.page.locator("body").inner_text().lower()
        return any(msg in body_text for msg in ["incorrect", "inactive", "failed", "invalid", "disabled", "error"])

