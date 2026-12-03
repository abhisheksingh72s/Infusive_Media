import json
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
import pytest
from pages.task_insights_dashboard_page import TaskInsightsDashboardPage
from utilities.api.task_insights_api_client import TaskInsightsApiClient
from utilities.api.task_insights_validator import TaskInsightsValidator
from utilities.custom_logger import FormattedQALogger

logger = logging.getLogger(__name__)


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_task_insights_dashboard_30d_api_vs_ui_validation(logged_in_page, target_env):
    """
    End-to-End validation of Task Insights Dashboard (/taskdashboard) against
    GET /api/TaskManagement/analytics (default 30D range) AND raw Task/WorkLog records:
      - Delivery Health (with exact 5-step formula) & 8 KPI Cards
      - Hours Over Time daily Recharts tooltips & Work Rhythm heatmap
      - Insights panel
      - Tasks by Status donut & Effort by Priority bars
      - Project Progress rows & Team Workload rows
    """
    qa = FormattedQALogger()
    qa.print_header(
        test_case="Task Insights Dashboard (30D) - API, Raw DB & UI Validation",
        module="Task Insights Dashboard",
        browser="Chromium",
        env=target_env.upper(),
    )

    page = logged_in_page
    dashboard = TaskInsightsDashboardPage(page)
    api_client = TaskInsightsApiClient(user="admin", target_env=target_env)
    total_steps = 6

    # Step 1: Navigate to Task Insights Dashboard and capture live analytics API call
    with page.expect_response(
        lambda res: "/api/taskmanagement/analytics" in res.url.lower() and res.status == 200,
        timeout=25000,
    ) as resp_info:
        dashboard.go_to_task_insights()

    captured_res = resp_info.value
    captured_url = captured_res.url
    ui_api_payload = captured_res.json()

    direct_api_payload = api_client.fetch_from_captured_url(captured_url)
    assert direct_api_payload == ui_api_payload, (
        "Direct API response differed from UI-intercepted /api/TaskManagement/analytics payload!"
    )
    qa.log_step(1, total_steps, "Captured & verified live /api/TaskManagement/analytics payload", "PASS", {
        "Endpoint": captured_url,
        "Daily Points": len(direct_api_payload.get("daily", [])),
    })

    # Step 2: Audit analytics response against raw TaskManagementTask & TaskWorkLog records
    qs = parse_qs(urlparse(captured_url).query)
    from_d = datetime.fromisoformat(qs["from"][0].replace("Z", "+00:00")).date()
    to_d = datetime.fromisoformat(qs["to"][0].replace("Z", "+00:00")).date()
    raw_tasks = api_client.fetch_tasks()
    raw_logs = api_client.fetch_all_worklogs(expected_min_count=sum(int(t.get("workLogCount", 0)) for t in raw_tasks))
    log_counts = TaskInsightsValidator.validate_analytics_against_raw_data(
        api_data=direct_api_payload,
        all_tasks=raw_tasks,
        all_worklogs=raw_logs,
        from_date=from_d,
        to_date=to_d,
    )
    qa.log_step(2, total_steps, "Verified raw Task/WorkLog DB parity with analytics API", "PASS", {
        "Tasks": len(raw_tasks),
        "Total Logs": log_counts["total_logs"],
        "Approved Logs": log_counts["approved_logs"],
    })

    # Step 3: Extract UI DOM sections & Work rhythm heatmap
    ui_health = dashboard.get_delivery_health()
    ui_kpis = dashboard.get_kpi_cards()
    ui_insights = dashboard.get_insights()
    ui_status = dashboard.get_tasks_by_status()
    ui_priority = dashboard.get_effort_by_priority()
    ui_projects = dashboard.get_project_progress()
    ui_team = dashboard.get_team_workload()
    ui_rhythm = dashboard.get_work_rhythm_cells()
    qa.log_step(3, total_steps, "Extracted DOM cards, insights, status, priority, projects, team & rhythm", "PASS", {
        "Projects": len(ui_projects),
        "Team Members": len(ui_team),
        "Rhythm Squares": ui_rhythm["total"],
    })

    # Step 4: Hover Hours over time chart to capture all daily tooltips
    daily_count = len(direct_api_payload.get("daily", []))
    ui_daily_tooltips = dashboard.get_hours_over_time_tooltips(steps=max(daily_count, 30))
    qa.log_step(4, total_steps, "Extracted Hours over time daily chart tooltips", "PASS", {
        "Captured Days": len(ui_daily_tooltips),
    })

    # Step 5: Validate KPIs, exact Delivery Health formula, Daily Chart, and Work Rhythm
    TaskInsightsValidator.validate_kpis(direct_api_payload, ui_health, ui_kpis)
    TaskInsightsValidator.validate_delivery_health_formula(
        direct_api_payload,
        total_logs=log_counts["total_logs"],
        approved_logs=log_counts["approved_logs"],
    )
    TaskInsightsValidator.validate_daily_chart(direct_api_payload, ui_daily_tooltips)
    TaskInsightsValidator.validate_work_rhythm(direct_api_payload, ui_rhythm)
    qa.log_step(5, total_steps, "Validated KPIs, Health Formula, Daily Chart & Work Rhythm", "PASS")

    # Step 6: Validate Insights, Status, Priority, Projects, and Team Workload
    TaskInsightsValidator.validate_insights(direct_api_payload, ui_insights)
    TaskInsightsValidator.validate_status_and_priority(direct_api_payload, ui_status, ui_priority)
    TaskInsightsValidator.validate_projects(direct_api_payload, ui_projects)
    TaskInsightsValidator.validate_team(direct_api_payload, ui_team)
    qa.log_step(6, total_steps, "Validated Insights, Status, Priority, Projects & Team Workload", "PASS")


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_task_insights_dashboard_range_switching_api_vs_ui(logged_in_page, target_env):
    """
    Validate switching time-range pills (7D -> 90D -> 30D) triggers
    /api/TaskManagement/analytics with the matching window and keeps UI KPIs,
    Delivery Health formula, Work Rhythm, Insights, Status, Priority, Projects, and Team in sync.
    """
    qa = FormattedQALogger()
    qa.print_header(
        test_case="Task Insights Dashboard (7D / 90D / 30D) Range Switching - API vs UI",
        module="Task Insights Dashboard",
        browser="Chromium",
        env=target_env.upper(),
    )

    page = logged_in_page
    dashboard = TaskInsightsDashboardPage(page)
    api_client = TaskInsightsApiClient(user="admin", target_env=target_env)
    raw_tasks = api_client.fetch_tasks()
    raw_logs = api_client.fetch_all_worklogs(expected_min_count=sum(int(t.get("workLogCount", 0)) for t in raw_tasks))

    dashboard.go_to_task_insights()

    ranges = [("7D", 7), ("90D", 90), ("30D", 30)]
    for idx, (label, expected_days) in enumerate(ranges, start=1):
        captured = dashboard.select_range_and_capture_analytics(label)
        api_data = captured["body"]
        actual_days = len(api_data.get("daily", []))
        assert actual_days == expected_days, (
            f"Range '{label}' returned {actual_days} daily entries, expected {expected_days}!"
        )

        qs = parse_qs(urlparse(captured["url"]).query)
        from_d = datetime.fromisoformat(qs["from"][0].replace("Z", "+00:00")).date()
        to_d = datetime.fromisoformat(qs["to"][0].replace("Z", "+00:00")).date()
        log_counts = TaskInsightsValidator.validate_analytics_against_raw_data(
            api_data=api_data,
            all_tasks=raw_tasks,
            all_worklogs=raw_logs,
            from_date=from_d,
            to_date=to_d,
        )

        ui_health = dashboard.get_delivery_health()
        ui_kpis = dashboard.get_kpi_cards()
        ui_insights = dashboard.get_insights()
        ui_status = dashboard.get_tasks_by_status()
        ui_priority = dashboard.get_effort_by_priority()
        ui_projects = dashboard.get_project_progress()
        ui_team = dashboard.get_team_workload()
        ui_rhythm = dashboard.get_work_rhythm_cells()

        TaskInsightsValidator.validate_kpis(api_data, ui_health, ui_kpis)
        TaskInsightsValidator.validate_delivery_health_formula(
            api_data,
            total_logs=log_counts["total_logs"],
            approved_logs=log_counts["approved_logs"],
        )
        TaskInsightsValidator.validate_work_rhythm(api_data, ui_rhythm)
        TaskInsightsValidator.validate_insights(api_data, ui_insights)
        TaskInsightsValidator.validate_status_and_priority(api_data, ui_status, ui_priority)
        TaskInsightsValidator.validate_projects(api_data, ui_projects)
        TaskInsightsValidator.validate_team(api_data, ui_team)

        qa.log_step(idx, len(ranges), f"Validated '{label}' range API ({actual_days}d), raw DB & UI", "PASS")


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_task_insights_ui_error_state_and_retry_recovery(logged_in_page):
    """
    Frontend Resilience Scenario (Section 6C):
    Simulate /api/TaskManagement/analytics failure on initial load, verify
    'Couldn't load task analytics' error card & 'Try Again' button appear,
    then unroute and click 'Try Again' to confirm recovery against live Stage API.
    """
    page = logged_in_page
    dashboard = TaskInsightsDashboardPage(page)

    fail_once = {"done": False}

    def _fail_first_analytics(route):
        if not fail_once["done"]:
            fail_once["done"] = True
            route.fulfill(status=500, content_type="application/json", body=json.dumps({"message": "Simulated 500"}))
        else:
            route.continue_()

    page.route("**/api/TaskManagement/analytics**", _fail_first_analytics)

    page.goto(dashboard.target_url, wait_until="domcontentloaded")
    error_heading = page.locator("text=Couldn't load task analytics").first
    error_heading.wait_for(state="visible", timeout=15000)
    try_again_btn = page.get_by_role("button", name="Try Again")
    assert try_again_btn.is_visible(), "'Try Again' button should be visible on error state"

    with page.expect_response(
        lambda res: "/api/taskmanagement/analytics" in res.url.lower() and res.status == 200,
        timeout=20000,
    ):
        try_again_btn.click()

    page.locator("text=Delivery health").first.wait_for(state="visible", timeout=15000)
    assert not error_heading.is_visible(), "Error banner should disappear after successful retry"


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_task_insights_ui_client_view_masking(logged_in_page):
    """
    Frontend Client Dashboard Scenario (Section 7):
    Verify that when API returns isClient=true (with internal fields zeroed/empty),
    React UI hides Team workload, Estimate accuracy, Awaiting approval, and internal
    estimated hours while displaying client-visible tasks, status, priority, and progress.
    """
    page = logged_in_page
    dashboard = TaskInsightsDashboardPage(page)

    today = datetime.now(timezone.utc).date()
    daily = [
        {"date": (today - timedelta(days=29 - i)).strftime("%Y-%m-%d"), "hours": 0, "approvedHours": 0}
        for i in range(30)
    ]
    daily[-1] = {"date": today.strftime("%Y-%m-%d"), "hours": 8.0, "approvedHours": 8.0}

    client_payload = {
        "isClient": True,
        "kpis": {
            "totalTasks": 3,
            "completedTasks": 2,
            "overdueTasks": 0,
            "activeTasks": 1,
            "completionRate": 66.7,
            "loggedHours": 16,
            "loggedHoursDelta": 25,
            "completedDelta": 50,
            "estimateAccuracy": 0,
            "pendingApprovals": 0,
            "healthScore": 87,
            "velocityPerDay": 0.1,
            "forecastDays": 10,
        },
        "daily": daily,
        "status": [{"name": "Completed", "value": 2}, {"name": "To Do", "value": 1}],
        "priority": [{"name": "High", "tasks": 3, "hours": 16.0}],
        "projects": [
            {
                "projectId": 4,
                "name": "Client Portal Project",
                "tasks": 3,
                "completed": 2,
                "progress": 66.7,
                "estimatedHours": 0,
                "loggedHours": 16.0,
            }
        ],
        "team": [],
        "insights": [
            {"severity": "positive", "title": "Work is on track", "message": "Delivery health is strong."}
        ],
    }

    page.route(
        "**/api/TaskManagement/analytics**",
        lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(client_payload)),
    )

    page.goto(dashboard.target_url, wait_until="domcontentloaded")
    page.locator("text=Delivery health").first.wait_for(state="visible", timeout=15000)
    page.wait_for_timeout(1200)

    # Visible sections for Client
    assert dashboard.is_text_visible("Completed")
    assert dashboard.is_text_visible("Hours logged")
    assert dashboard.is_text_visible("Overdue")
    assert dashboard.is_text_visible("Tasks by status")
    assert dashboard.is_text_visible("Effort by priority")
    assert dashboard.is_text_visible("Project progress")
    assert dashboard.is_text_visible("Client Portal Project")

    # Hidden internal sections for Client
    assert not dashboard.is_text_visible("Team workload", timeout=800), "Team workload must be hidden for client"
    assert not dashboard.is_text_visible("Estimate accuracy", timeout=800), "Estimate accuracy must be hidden for client"
    assert not dashboard.is_text_visible("Awaiting approval", timeout=800), "Awaiting approval must be hidden for client"


@pytest.mark.ui
@pytest.mark.regression
@pytest.mark.login_as("Admin@infusive.com")
def test_task_insights_ui_completed_forecast_and_overbudget_rendering(logged_in_page):
    """
    Frontend Edge-Case Rendering Scenario (Sections 3.13, 4E, 5.3, 5.7, 5.9):
    Verify UI rendering when completedTasks > 0, forecastDays > 0,
    estimateAccuracy = 77.8%, and loggedHours > 1.2 * estimatedHours (over budget).
    """
    page = logged_in_page
    dashboard = TaskInsightsDashboardPage(page)

    today = datetime.now(timezone.utc).date()
    daily = [
        {"date": (today - timedelta(days=29 - i)).strftime("%Y-%m-%d"), "hours": 2.0, "approvedHours": 2.0}
        for i in range(30)
    ]

    payload = {
        "isClient": False,
        "kpis": {
            "totalTasks": 10,
            "completedTasks": 8,
            "overdueTasks": 1,
            "activeTasks": 1,
            "completionRate": 80,
            "loggedHours": 130,
            "loggedHoursDelta": 20,
            "completedDelta": 50,
            "estimateAccuracy": 77.8,
            "pendingApprovals": 2,
            "healthScore": 83,
            "velocityPerDay": 0.5,
            "forecastDays": 4,
        },
        "daily": daily,
        "status": [
            {"name": "Completed", "value": 8},
            {"name": "In Progress", "value": 1},
            {"name": "To Do", "value": 1},
        ],
        "priority": [
            {"name": "High", "tasks": 6, "hours": 80.0},
            {"name": "Medium", "tasks": 4, "hours": 50.0},
        ],
        "projects": [
            {
                "projectId": 4,
                "name": "Over Budget Project",
                "tasks": 10,
                "completed": 8,
                "progress": 80.0,
                "estimatedHours": 100.0,
                "loggedHours": 130.0,
            }
        ],
        "team": [
            {
                "userId": 4,
                "name": "BDM 1",
                "tasks": 10,
                "completed": 8,
                "overdue": 1,
                "hours": 130.0,
                "approvalRate": 80.0,
            }
        ],
        "insights": [
            {
                "severity": "critical",
                "title": "Over Budget Project exceeded estimate",
                "message": "130h logged against 100h estimated.",
            },
            {
                "severity": "positive",
                "title": "BDM 1 leading on completion",
                "message": "Completed 8 of 10 tasks.",
            },
        ],
    }

    page.route(
        "**/api/TaskManagement/analytics**",
        lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(payload)),
    )

    page.goto(dashboard.target_url, wait_until="domcontentloaded")
    page.locator("text=Delivery health").first.wait_for(state="visible", timeout=15000)
    page.wait_for_timeout(1200)

    ui_health = dashboard.get_delivery_health()
    ui_kpis = dashboard.get_kpi_cards()
    ui_projects = dashboard.get_project_progress()
    ui_insights = dashboard.get_insights()
    ui_team = dashboard.get_team_workload()

    TaskInsightsValidator.validate_kpis(payload, ui_health, ui_kpis)
    TaskInsightsValidator.validate_projects(payload, ui_projects)
    TaskInsightsValidator.validate_insights(payload, ui_insights)
    TaskInsightsValidator.validate_team(payload, ui_team)
    assert "4" in ui_health.get("forecast", ""), f"Expected forecastDays=4 in forecast text, got: {ui_health.get('forecast')}"
