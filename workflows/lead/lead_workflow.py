"""
Lead Workflow Module
====================
Thin orchestrator for Pre-Sales lead creation (UI/API) and BDM conversion to 'Won'.
Allocation priority: Country -> Source -> Lead Pool (Unassigned).
"""

import logging
import os
import urllib.parse
from faker import Faker
from playwright.sync_api import Page

from pages.company_page import CompanyPage
from pages.lead_page import CreatedLeadPage, DynamicTable, LeadPoolPage, MyLeadsPage
from pages.login_page import LoginPage

logger = logging.getLogger(__name__)
BASE_API = "https://infusive-back.jobvritta.com/api"
COUNTRIES = [
    ("United States", "+1"),
    ("United Kingdom", "+44"),
    ("Canada", "+1"),
    ("India", "+91"),
    ("Singapore", "+65"),
]


class LeadWorkflow:
    def __init__(self, page: Page):
        self.page = page
        self.login_page = LoginPage(page)
        self.company_page = CompanyPage(page)
        self.lead_pool_page = LeadPoolPage(page)
        self.created_lead_page = CreatedLeadPage(page)
        self.my_leads_page = MyLeadsPage(page)

    def _find_active_member(self, list_url: str, list_key: str, member_path: str, rule: str) -> dict | None:
        res = self.page.request.get(list_url)
        if res.status != 200:
            return None
        items = res.json().get(list_key, [])
        if not items:
            return None
        item_id = items[0].get("id")
        mem_res = self.page.request.get(f"{BASE_API}/{member_path}/{item_id}/assigned-members")
        if mem_res.status != 200:
            return None
        active = [m for m in mem_res.json().get("assignedMembers", []) if m.get("status") is True]
        if not active:
            return None
        chosen = active[0]
        logger.info(f"Allocation Engine: Matched {rule} rule -> {chosen.get('name')} ({chosen.get('email')})")
        return {"name": chosen.get("name"), "email": chosen.get("email"), "rule": rule}

    def resolve_lead_allocation(self, country: str = "United States", source: str = None) -> dict:
        """Evaluate allocation priority: Country -> Source -> Lead Pool."""
        logger.info(f"Resolving allocation for country='{country}', source='{source}'...")
        try:
            hit = self._find_active_member(
                f"{BASE_API}/Country?skip=0&limit=10&text={urllib.parse.quote(country)}",
                "countries",
                "Country",
                "country",
            )
            if hit:
                return hit
        except Exception as e:
            logger.warning(f"Allocation Country check failed: {e}")

        if source:
            try:
                hit = self._find_active_member(
                    f"{BASE_API}/Source?skip=0&limit=10&search={urllib.parse.quote(source)}",
                    "source",
                    "Source",
                    "source",
                )
                if hit:
                    return hit
            except Exception as e:
                logger.warning(f"Allocation Source check failed: {e}")

        return {"name": None, "email": None, "rule": "lead_pool"}

    def get_user_credentials(self, search_query: str = None) -> tuple[str, str]:
        """Resolve user credentials from .env USER_* entries, /api/User, or Admin fallback."""
        search_clean = (search_query or "").strip().lower()
        logger.info(f"Querying credentials for '{search_clean}'...")

        for i in range(1, 35):
            for fmt in (f"{i:02d}", str(i)):
                env_name = os.getenv(f"USER_{fmt}_FULL_NAME", "").lower()
                env_email = os.getenv(f"USER_{fmt}_EMAIL", "")
                env_role = os.getenv(f"USER_{fmt}_ROLE", "").lower()
                env_pass = os.getenv(f"USER_{fmt}_PASSWORD")
                matched = (search_clean in env_name or search_clean in env_email.lower()) if search_clean else ("bdm" in env_role)
                if matched and env_email and env_pass:
                    return env_email, env_pass

        try:
            res = self.page.request.get(f"{BASE_API}/User?skip=0&limit=50&search={urllib.parse.quote(search_query or '')}")
            if res.status == 200:
                users = res.json().get("users", [])
                for u in users:
                    if (search_clean in u.get("name", "").lower() or search_clean in u.get("email", "").lower()) and u.get("password"):
                        return u["email"], u["password"]
                for u in users:
                    if "BDM" in [r.get("name") for r in u.get("roles", [])] and u.get("password"):
                        return u["email"], u["password"]
        except Exception as e:
            logger.warning(f"Error querying /api/User: {e}")

        admin_email, admin_pass = os.getenv("EMAIL"), os.getenv("PASSWORD")
        if admin_email and admin_pass:
            return admin_email, admin_pass
        raise ValueError(f"No credentials configured for '{search_query}'.")

    def create_lead_via_api(
        self,
        company_name: str,
        country: str = "United States",
        country_code: str = "+1",
        country_id: int = 231,
        email: str = None,
        phone: str = None,
        service_ids: list[int] = None,
        source_id: int = 2,
    ) -> dict:
        """Fast-path API lead creation: addUpdateCompany -> addUpdatepoc."""
        import requests
        from utilities.api import base_api

        fk = Faker()
        comp_email = email or fk.company_email()
        comp_phone = phone or fk.numerify("98########")
        services = service_ids or [3, 2]

        token = base_api.get_token(user="admin")
        if not token:
            r = requests.post(
                f"{BASE_API}/user/login",
                json={"email": os.getenv("USER_11_EMAIL") or os.getenv("EMAIL"), "password": os.getenv("USER_11_PASSWORD") or os.getenv("PASSWORD")},
                timeout=10,
            )
            token = r.json().get("token")
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

        r1 = requests.post(
            f"{BASE_API}/Company/addUpdateCompany",
            json={
                "ServiceInterestedInIds": services,
                "agencyPocId": None,
                "cityId": 0,
                "companyEmail": comp_email,
                "companyName": company_name,
                "companyPhone": comp_phone,
                "countryId": country_id,
                "industrytypeId": 2,
                "notesResponse": f"<p>Onboarded client for {country}</p>",
                "phoneCountryCode": country_code,
                "postalZipCode": "",
                "socialLinks": [],
                "sourceId": source_id,
                "stateId": 0,
                "websiteUrl": f"https://{fk.domain_name()}",
            },
            headers=headers,
            timeout=15,
        )
        assert r1.status_code == 200, f"Stepper 1 failed ({r1.status_code}): {r1.text}"
        comp_id = r1.json().get("companyId")

        poc_phone = fk.numerify("97########")
        r2 = requests.post(
            f"{BASE_API}/CompanyPoc/addUpdatepoc",
            json=[{
                "alternativeEmail": None,
                "alternativePhone": None,
                "companyId": comp_id,
                "countryId": country_id,
                "designationId": 2,
                "email": fk.company_email(),
                "linkedinUrl": "",
                "name": fk.name(),
                "phoneCountryCode": country_code,
                "phoneNumber": poc_phone,
                "whatsapp": poc_phone,
            }],
            headers=headers,
            timeout=15,
        )
        assert r2.status_code == 200, f"Stepper 2 failed ({r2.status_code}): {r2.text}"

        assigned_to = self.resolve_lead_allocation(country=country).get("name")
        return {"company_name": company_name, "email": comp_email, "phone": comp_phone, "assigned_to": assigned_to, "company_id": comp_id}

    def create_quick_lead(
        self,
        company_name: str = None,
        country: str = None,
        country_code: str = None,
        email: str = None,
        phone: str = None,
        service: str = None,
        presales_email: str = None,
        presales_password: str = None,
    ) -> dict:
        """Log in as Pre-Sales, create a Faker Quick Lead, and capture assigned BDM."""
        fk = Faker()
        if not country or not country_code:
            chosen_country, chosen_code = fk.random_element(elements=COUNTRIES)
            country, country_code = country or chosen_country, country_code or chosen_code
        company_name = company_name or fk.company()
        email = email or fk.company_email()
        phone = phone or fk.numerify("98########")

        presales_email = presales_email or os.getenv("USER_11_EMAIL") or os.getenv("EMAIL")
        presales_pass = presales_password or os.getenv("USER_11_PASSWORD") or os.getenv("PASSWORD")
        if not presales_email or not presales_pass:
            raise ValueError("Pre-Sales credentials not set in environment.")

        logger.info(f"Creating Quick Lead for '{company_name}' ({country}, {country_code})...")
        self.login_page.logout()
        self.login_page.login(presales_email, presales_pass)
        self.login_page.wait_for_dashboard()

        self.company_page.go_to_company()
        self.company_page.click_add_quick_lead()
        self.company_page.fill_quick_lead_form(name=company_name, email=email, phone=phone, country=country, country_code=country_code, service=service)
        self.company_page.click_save_quick_lead()

        assigned_to, lead_id = None, None
        try:
            self.created_lead_page.go_to_created_lead()
            self.page.reload(wait_until="domcontentloaded")
            lead_id, assigned_to = self.created_lead_page.find_lead_and_capture_assigned_bdm(phone, company_name=company_name)
        except Exception as e:
            logger.warning(f"Created Lead capture warning: {e}")

        if not assigned_to:
            assigned_to = self.resolve_lead_allocation(country=country).get("name")

        logger.info(f"Lead Created: company='{company_name}', assigned_to='{assigned_to or 'Unassigned'}'")
        return {"company_name": company_name, "email": email, "phone": phone, "assigned_to": assigned_to, "lead_id": lead_id}

    def mark_lead_won(self, company_name: str, assigned_to: str = None) -> str:
        """Assign (if needed), accept in /my-leads, and convert lead status to 'Won'."""
        if not assigned_to:
            admin_email, admin_pass = os.getenv("EMAIL"), os.getenv("PASSWORD")
            if not admin_email or not admin_pass:
                raise ValueError("Admin credentials must be defined in environment.")
            self.login_page.logout()
            self.login_page.login(admin_email, admin_pass)
            self.login_page.wait_for_dashboard()
            self.lead_pool_page.reassign_lead(company_name, bdm_name="BDM 1")
            assigned_to = "BDM 1"

        bdm_email, bdm_pass = self.get_user_credentials(assigned_to)
        self.login_page.logout()
        self.login_page.login(bdm_email, bdm_pass)
        self.login_page.wait_for_dashboard()

        self.my_leads_page.go_to_my_leads()
        table = DynamicTable(self.page)
        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        self.my_leads_page.accept_lead_if_assigned(row)

        row = table.find_row(column="COMPANY", value=company_name, match_partial=True)
        status_cell = row.get_cell("LEAD STATUS")
        status_cell.scroll_into_view_if_needed()
        status_cell.click()

        status_modal = self.page.get_by_role("dialog").filter(has_text="Update Status").or_(
            self.page.get_by_role("dialog")
        ).first
        status_modal.wait_for(state="visible", timeout=10000)
        status_modal.get_by_role("combobox").select_option(label="Won")

        desc_field = status_modal.locator("textarea")
        if desc_field.is_visible():
            desc_field.fill("Lead converted to Won via LeadWorkflow.")
        status_modal.get_by_role("button", name="Update").click()

        toast = self.page.locator("[role='status'], [role='alert']").first
        try:
            toast.wait_for(state="visible", timeout=5000)
            logger.info(f"Status update toast: '{toast.inner_text().strip()}'")
            toast.wait_for(state="hidden", timeout=8000)
        except Exception:
            pass

        status_modal.wait_for(state="hidden", timeout=15000)

        search_box = self.page.get_by_placeholder("Search")
        if search_box.count() > 0 and search_box.first.is_visible():
            search_box.first.fill(company_name)
            self.page.keyboard.press("Enter")

        current_status = DynamicTable(self.page).find_row(column="COMPANY", value=company_name, match_partial=True).get_value("LEAD STATUS").strip()
        assert "won" in current_status.lower(), f"Expected Lead Status 'Won' in table, got '{current_status}'"
        return "Won"
