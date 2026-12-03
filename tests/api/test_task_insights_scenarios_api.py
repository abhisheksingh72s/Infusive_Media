import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
import pytest
from utilities.api.task_insights_api_client import TaskInsightsApiClient
from utilities.api.task_insights_validator import TaskInsightsValidator

logger = logging.getLogger(__name__)


def _iso_window(days: int):
    now_utc = datetime.now(timezone.utc)
    to_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now_utc.microsecond // 1000:03d}Z"
    from_utc = now_utc - timedelta(days=days - 1)
    from_iso = from_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{from_utc.microsecond // 1000:03d}Z"
    return from_iso, to_iso, from_utc.date(), now_utc.date()


@pytest.mark.api
@pytest.mark.regression
@pytest.mark.parametrize("days", [7, 30, 90])
def test_task_insights_raw_db_parity_across_ranges(target_env, days):
    """
    Verify /api/TaskManagement/analytics against raw TaskManagementTask & TaskWorkLog
    records across 7D, 30D, and 90D windows using the exact C# TaskAnalyticsService rules.
    """
    client = TaskInsightsApiClient(user="admin", target_env=target_env)
    tasks = client.fetch_tasks()
    expected_min_logs = sum(int(t.get("workLogCount", 0)) for t in tasks)
    worklogs = client.fetch_all_worklogs(expected_min_count=expected_min_logs)

    from_iso, to_iso, from_d, to_d = _iso_window(days)
    analytics = client.fetch_analytics(from_iso=from_iso, to_iso=to_iso)

    log_counts = TaskInsightsValidator.validate_analytics_against_raw_data(
        api_data=analytics,
        all_tasks=tasks,
        all_worklogs=worklogs,
        from_date=from_d,
        to_date=to_d,
    )
    TaskInsightsValidator.validate_delivery_health_formula(
        api_data=analytics,
        total_logs=log_counts["total_logs"],
        approved_logs=log_counts["approved_logs"],
    )

    # Insight rule checks on live data
    insights = analytics.get("insights", [])
    assert len(insights) <= 7
    kpis = analytics["kpis"]
    if kpis["overdueTasks"] > 0:
        overdue_titles = [i for i in insights if "overdue" in i["title"].lower()]
        assert overdue_titles, "Expected overdue insight when overdueTasks > 0"
        expected_sev = "critical" if (kpis["overdueTasks"] / kpis["totalTasks"]) > 0.25 else "warning"
        assert overdue_titles[0]["severity"] == expected_sev
    if kpis["pendingApprovals"] > 0:
        pending_ins = [i for i in insights if "waiting for approval" in i["title"].lower()]
        assert pending_ins, "Expected pending approval insight when pendingApprovals > 0"
        assert pending_ins[0]["severity"] == ("warning" if kpis["pendingApprovals"] > 10 else "info")


@pytest.mark.api
@pytest.mark.regression
def test_task_insights_empty_date_range_behavior(target_env):
    """
    Verify behavior when no tasks exist in the selected range:
    totalTasks=0, estimateAccuracy=100, forecastDays=0, healthScore=60,
    all daily entries 0, and 'No tasks in this range' info insight.
    """
    client = TaskInsightsApiClient(user="admin", target_env=target_env)
    analytics = client.fetch_analytics(
        from_iso="2026-09-01T00:00:00.000Z",
        to_iso="2026-09-15T00:00:00.000Z",
    )

    kpis = analytics["kpis"]
    assert kpis["totalTasks"] == 0
    assert kpis["completedTasks"] == 0
    assert kpis["overdueTasks"] == 0
    assert kpis["activeTasks"] == 0
    assert kpis["completionRate"] == 0
    assert kpis["loggedHours"] == 0
    assert kpis["estimateAccuracy"] == 100
    assert kpis["pendingApprovals"] == 0
    assert kpis["healthScore"] == 60
    assert kpis["velocityPerDay"] == 0
    assert kpis["forecastDays"] == 0

    assert len(analytics["daily"]) == 15
    assert all(d["hours"] == 0 and d["approvedHours"] == 0 for d in analytics["daily"])
    assert analytics["status"] == []
    assert analytics["priority"] == []
    assert analytics["projects"] == []
    assert analytics["team"] == []
    assert len(analytics["insights"]) == 1
    assert analytics["insights"][0]["severity"] == "info"
    assert analytics["insights"][0]["title"] == "No tasks in this range"


@pytest.mark.api
@pytest.mark.regression
@pytest.mark.parametrize("project_id", [4, 9, 14, 13])
def test_task_insights_project_id_filter(target_env, project_id):
    """
    Verify projectId filtering on /api/TaskManagement/analytics scopes tasks,
    work logs, KPIs, projects, and team strictly to the requested project.
    """
    client = TaskInsightsApiClient(user="admin", target_env=target_env)
    tasks = client.fetch_tasks()
    worklogs = client.fetch_all_worklogs(expected_min_count=sum(int(t.get("workLogCount", 0)) for t in tasks))

    from_iso, to_iso, from_d, to_d = _iso_window(30)
    analytics = client.fetch_analytics(from_iso=from_iso, to_iso=to_iso, project_id=project_id)

    log_counts = TaskInsightsValidator.validate_analytics_against_raw_data(
        api_data=analytics,
        all_tasks=tasks,
        all_worklogs=worklogs,
        from_date=from_d,
        to_date=to_d,
        project_id=project_id,
    )
    TaskInsightsValidator.validate_delivery_health_formula(
        api_data=analytics,
        total_logs=log_counts["total_logs"],
        approved_logs=log_counts["approved_logs"],
    )
    assert all(p["projectId"] == project_id for p in analytics.get("projects", []))


@pytest.mark.api
@pytest.mark.regression
@pytest.mark.parametrize("user_id", [4, 13, 5, 7])
def test_task_insights_employee_user_id_filter(target_env, user_id):
    """
    Verify userId filtering on /api/TaskManagement/analytics scopes tasks,
    work logs, KPIs, projects, and team strictly to the assigned employee.
    """
    client = TaskInsightsApiClient(user="admin", target_env=target_env)
    tasks = client.fetch_tasks()
    worklogs = client.fetch_all_worklogs(expected_min_count=sum(int(t.get("workLogCount", 0)) for t in tasks))

    from_iso, to_iso, from_d, to_d = _iso_window(30)
    analytics = client.fetch_analytics(from_iso=from_iso, to_iso=to_iso, user_id=user_id)

    log_counts = TaskInsightsValidator.validate_analytics_against_raw_data(
        api_data=analytics,
        all_tasks=tasks,
        all_worklogs=worklogs,
        from_date=from_d,
        to_date=to_d,
        user_id=user_id,
    )
    TaskInsightsValidator.validate_delivery_health_formula(
        api_data=analytics,
        total_logs=log_counts["total_logs"],
        approved_logs=log_counts["approved_logs"],
    )
    assert all(m["userId"] == user_id for m in analytics.get("team", []))
