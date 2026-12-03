import logging
import math
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class TaskInsightsValidator:
    """
    Strict hard-assertion validator comparing /api/TaskManagement/analytics payload
    against all rendered sections of Task Insights Dashboard (/taskdashboard).
    """

    @staticmethod
    def _format_daily_label(iso_date: str) -> str:
        """Convert '2026-11-20' -> '20 Nov', '2026-12-01' -> '1 Dec'."""
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
        return f"{dt.day} {dt.strftime('%b')}"

    @staticmethod
    def validate_kpis(
        api_data: Dict[str, Any],
        ui_health: Dict[str, Any],
        ui_kpis: Dict[str, Any],
    ) -> None:
        """Validate Delivery health and all 8 KPI cards (API vs UI)."""
        kpis = api_data.get("kpis", {})

        assert ui_health.get("score") == kpis.get("healthScore"), (
            f"Delivery health score mismatch! API={kpis.get('healthScore')}, UI={ui_health.get('score')}"
        )

        if kpis.get("forecastDays") is None and kpis.get("completedTasks", 0) == 0:
            assert "no forecast" in ui_health.get("forecast", "").lower(), (
                f"Expected 'no forecast' message when forecastDays=null, got: {ui_health.get('forecast')}"
            )

        assert ui_kpis["totalTasks"] == kpis.get("totalTasks"), (
            f"Total tasks mismatch! API={kpis.get('totalTasks')}, UI={ui_kpis['totalTasks']}"
        )
        assert ui_kpis["completedTasks"] == kpis.get("completedTasks"), (
            f"Completed tasks mismatch! API={kpis.get('completedTasks')}, UI={ui_kpis['completedTasks']}"
        )
        assert abs(ui_kpis["completedDelta"] - float(kpis.get("completedDelta", 0))) < 0.01, (
            f"Completed delta mismatch! API={kpis.get('completedDelta')}, UI={ui_kpis['completedDelta']}"
        )
        assert abs(ui_kpis["loggedHours"] - float(kpis.get("loggedHours", 0))) < 0.01, (
            f"Logged hours mismatch! API={kpis.get('loggedHours')}, UI={ui_kpis['loggedHours']}"
        )
        assert abs(ui_kpis["loggedHoursDelta"] - float(kpis.get("loggedHoursDelta", 0))) < 0.01, (
            f"Logged hours delta mismatch! API={kpis.get('loggedHoursDelta')}, UI={ui_kpis['loggedHoursDelta']}"
        )
        assert ui_kpis["overdueTasks"] == kpis.get("overdueTasks"), (
            f"Overdue tasks mismatch! API={kpis.get('overdueTasks')}, UI={ui_kpis['overdueTasks']}"
        )
        assert abs(ui_kpis["estimateAccuracy"] - float(kpis.get("estimateAccuracy", 0))) < 0.01, (
            f"Estimate accuracy mismatch! API={kpis.get('estimateAccuracy')}, UI={ui_kpis['estimateAccuracy']}"
        )
        assert ui_kpis["activeTasks"] == kpis.get("activeTasks"), (
            f"In progress tasks mismatch! API={kpis.get('activeTasks')}, UI={ui_kpis['activeTasks']}"
        )
        assert ui_kpis["pendingApprovals"] == kpis.get("pendingApprovals"), (
            f"Awaiting approval mismatch! API={kpis.get('pendingApprovals')}, UI={ui_kpis['pendingApprovals']}"
        )
        assert abs(ui_kpis["completionRate"] - float(kpis.get("completionRate", 0))) < 0.01, (
            f"Completion rate mismatch! API={kpis.get('completionRate')}, UI={ui_kpis['completionRate']}"
        )
        assert abs(ui_kpis["velocityPerDay"] - float(kpis.get("velocityPerDay", 0))) < 0.01, (
            f"Velocity mismatch! API={kpis.get('velocityPerDay')}, UI={ui_kpis['velocityPerDay']}"
        )
        logger.info("[PASS] KPIs & Delivery Health matched API 100%%")

    @staticmethod
    def validate_delivery_health_formula(
        api_data: Dict[str, Any],
        total_logs: int = None,
        approved_logs: int = None,
    ) -> None:
        """
        Verify the 5-step TaskAnalyticsService Delivery Health calculation:
          1. CompletionRate = (CompletedTasks / TotalTasks * 100) if TotalTasks > 0 else 0
          2. OverdueRate    = (OverdueTasks / TotalTasks * 100) if TotalTasks > 0 else 0
          3. EstimateAccuracy (from API kpis.estimateAccuracy)
          4. ApprovalRate   = (ApprovedLogs / TotalLogs * 100) if TotalLogs > 0 else 0
          5. HealthScore    = round((CompletionRate * 0.40) + ((100 - OverdueRate) * 0.25)
                                    + (EstimateAccuracy * 0.20) + (ApprovalRate * 0.15))
        """
        kpis = api_data.get("kpis", {})
        total_tasks = int(kpis.get("totalTasks", 0))
        completed_tasks = int(kpis.get("completedTasks", 0))
        overdue_tasks = int(kpis.get("overdueTasks", 0))
        estimate_accuracy = float(kpis.get("estimateAccuracy", 0))
        reported_completion_rate = float(kpis.get("completionRate", 0))
        reported_health_score = int(kpis.get("healthScore", 0))

        calc_completion_rate = (completed_tasks / total_tasks * 100.0) if total_tasks > 0 else 0.0
        calc_overdue_rate = (overdue_tasks / total_tasks * 100.0) if total_tasks > 0 else 0.0

        assert abs(reported_completion_rate - round(calc_completion_rate, 1)) <= 0.1, (
            f"CompletionRate formula mismatch! Expected={calc_completion_rate:.2f}, API={reported_completion_rate}"
        )

        base_score = (
            (calc_completion_rate * 0.40)
            + ((100.0 - calc_overdue_rate) * 0.25)
            + (estimate_accuracy * 0.20)
        )

        if total_logs is not None and approved_logs is not None:
            approval_rate = (approved_logs / total_logs * 100.0) if total_logs > 0 else 100.0
            expected_health = int(Decimal(str(base_score + (approval_rate * 0.15))).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))
            assert reported_health_score == expected_health, (
                f"Delivery Health formula mismatch! Expected={expected_health} "
                f"(Completion={calc_completion_rate:.1f}%, Overdue={calc_overdue_rate:.1f}%, "
                f"EstAcc={estimate_accuracy:.1f}%, Approval={approval_rate:.1f}%), API={reported_health_score}"
            )
            logger.info(
                "[PASS] Delivery Health exact formula verified: %d (Base=%.2f + Approval=%.2f)",
                reported_health_score,
                base_score,
                approval_rate * 0.15,
            )
        else:
            min_possible = round(base_score)
            max_possible = round(base_score + 15.0)
            assert min_possible <= reported_health_score <= max_possible, (
                f"Delivery Health out of formula bounds [{min_possible}, {max_possible}]! API={reported_health_score}"
            )
            logger.info(
                "[PASS] Delivery Health formula bounds verified: %d within [%d, %d]",
                reported_health_score,
                min_possible,
                max_possible,
            )

    @classmethod
    def validate_daily_chart(
        cls,
        api_data: Dict[str, Any],
        ui_daily_tooltips: Dict[str, Dict[str, float]],
    ) -> None:
        """Validate Hours over time daily series tooltips against API daily array."""
        api_daily = api_data.get("daily", [])
        assert len(ui_daily_tooltips) > 0, "No tooltips captured from 'Hours over time' Recharts SVG!"

        matched_days = 0
        for entry in api_daily:
            label = cls._format_daily_label(entry["date"])
            if label in ui_daily_tooltips:
                ui_pt = ui_daily_tooltips[label]
                assert abs(ui_pt["hours"] - float(entry["hours"])) < 0.01, (
                    f"Chart Logged Hours mismatch on {label}: API={entry['hours']}, UI={ui_pt['hours']}"
                )
                assert abs(ui_pt["approvedHours"] - float(entry["approvedHours"])) < 0.01, (
                    f"Chart Approved Hours mismatch on {label}: API={entry['approvedHours']}, UI={ui_pt['approvedHours']}"
                )
                matched_days += 1

        # Ensure every non-zero day in API was verified in UI tooltips
        non_zero_labels = [
            cls._format_daily_label(e["date"])
            for e in api_daily
            if float(e.get("hours", 0)) > 0 or float(e.get("approvedHours", 0)) > 0
        ]
        for nz_label in non_zero_labels:
            assert nz_label in ui_daily_tooltips, (
                f"Non-zero API day '{nz_label}' was not observed in UI chart tooltips! Captured: {list(ui_daily_tooltips.keys())}"
            )

        assert matched_days == len(api_daily), (
            f"Matched {matched_days}/{len(api_daily)} daily points in chart tooltips. "
            f"Missing: {[cls._format_daily_label(e['date']) for e in api_daily if cls._format_daily_label(e['date']) not in ui_daily_tooltips]}"
        )
        logger.info("[PASS] Hours over time daily chart matched all %d days", matched_days)

    @staticmethod
    def validate_insights(
        api_data: Dict[str, Any],
        ui_insights: List[Dict[str, str]],
    ) -> None:
        """Validate Insights panel titles and messages against API insights array."""
        api_insights = api_data.get("insights", [])
        assert len(ui_insights) == len(api_insights), (
            f"Insights count mismatch! API={len(api_insights)}, UI={len(ui_insights)}"
        )
        for idx, (api_item, ui_item) in enumerate(zip(api_insights, ui_insights)):
            assert ui_item["title"] == api_item["title"].strip(), (
                f"Insight #{idx + 1} title mismatch! API='{api_item['title']}', UI='{ui_item['title']}'"
            )
            assert ui_item["message"] == api_item["message"].strip(), (
                f"Insight #{idx + 1} message mismatch! API='{api_item['message']}', UI='{ui_item['message']}'"
            )
        logger.info("[PASS] All %d Insights matched API", len(api_insights))

    @staticmethod
    def validate_status_and_priority(
        api_data: Dict[str, Any],
        ui_status: Dict[str, Any],
        ui_priority: List[Dict[str, Any]],
    ) -> None:
        """Validate Tasks by status donut and Effort by priority bars."""
        api_statuses = api_data.get("status", [])
        expected_total = sum(int(s.get("value", 0)) for s in api_statuses)
        assert ui_status["total"] == expected_total, (
            f"Tasks by status total mismatch! API={expected_total}, UI={ui_status['total']}"
        )
        assert ui_status["statuses"] == [
            {"name": s["name"], "value": int(s["value"])} for s in api_statuses
        ], f"Tasks by status breakdown mismatch! API={api_statuses}, UI={ui_status['statuses']}"

        api_priority = api_data.get("priority", [])
        assert len(ui_priority) == len(api_priority), (
            f"Effort by priority count mismatch! API={len(api_priority)}, UI={len(ui_priority)}"
        )
        for api_p, ui_p in zip(api_priority, ui_priority):
            assert ui_p["name"] == api_p["name"], (
                f"Priority name mismatch! API={api_p['name']}, UI={ui_p['name']}"
            )
            assert abs(ui_p["hours"] - float(api_p["hours"])) < 0.01, (
                f"Priority '{api_p['name']}' hours mismatch! API={api_p['hours']}, UI={ui_p['hours']}"
            )
        logger.info("[PASS] Tasks by status and Effort by priority matched API")

    @staticmethod
    def validate_projects(
        api_data: Dict[str, Any],
        ui_projects: List[Dict[str, Any]],
    ) -> None:
        """Validate every project row in Project progress against API projects array."""
        api_projects = api_data.get("projects", [])
        assert len(ui_projects) == len(api_projects), (
            f"Projects count mismatch! API={len(api_projects)}, UI={len(ui_projects)}"
        )
        for api_proj, ui_proj in zip(api_projects, ui_projects):
            assert ui_proj["name"] == api_proj["name"].strip(), (
                f"Project name mismatch! API='{api_proj['name']}', UI='{ui_proj['name']}'"
            )
            assert ui_proj["completed"] == int(api_proj["completed"]), (
                f"Project '{api_proj['name']}' completed mismatch! API={api_proj['completed']}, UI={ui_proj['completed']}"
            )
            assert ui_proj["tasks"] == int(api_proj["tasks"]), (
                f"Project '{api_proj['name']}' tasks mismatch! API={api_proj['tasks']}, UI={ui_proj['tasks']}"
            )
            assert abs(ui_proj["progress"] - float(api_proj["progress"])) < 0.01, (
                f"Project '{api_proj['name']}' progress mismatch! API={api_proj['progress']}, UI={ui_proj['progress']}"
            )
            assert abs(ui_proj["loggedHours"] - float(api_proj["loggedHours"])) < 0.01, (
                f"Project '{api_proj['name']}' loggedHours mismatch! API={api_proj['loggedHours']}, UI={ui_proj['loggedHours']}"
            )
            assert abs(ui_proj["estimatedHours"] - float(api_proj["estimatedHours"])) < 0.01, (
                f"Project '{api_proj['name']}' estimatedHours mismatch! API={api_proj['estimatedHours']}, UI={ui_proj['estimatedHours']}"
            )
        logger.info("[PASS] All %d Project progress rows matched API", len(api_projects))

    @staticmethod
    def validate_team(
        api_data: Dict[str, Any],
        ui_team: List[Dict[str, Any]],
    ) -> None:
        """Validate every team member row in Team workload against API team array."""
        api_team = api_data.get("team", [])
        assert len(ui_team) == len(api_team), (
            f"Team workload count mismatch! API={len(api_team)}, UI={len(ui_team)}"
        )
        for idx, (api_m, ui_m) in enumerate(zip(api_team, ui_team), start=1):
            assert ui_m["rank"] == idx, f"Expected rank {idx}, got {ui_m['rank']}"
            assert ui_m["name"] == api_m["name"].strip(), (
                f"Team member name mismatch! API='{api_m['name']}', UI='{ui_m['name']}'"
            )
            assert abs(ui_m["hours"] - float(api_m["hours"])) < 0.01, (
                f"Team member '{api_m['name']}' hours mismatch! API={api_m['hours']}, UI={ui_m['hours']}"
            )
            assert ui_m["completed"] == int(api_m["completed"]), (
                f"Team member '{api_m['name']}' completed mismatch! API={api_m['completed']}, UI={ui_m['completed']}"
            )
            assert ui_m["tasks"] == int(api_m["tasks"]), (
                f"Team member '{api_m['name']}' tasks mismatch! API={api_m['tasks']}, UI={ui_m['tasks']}"
            )
            assert abs(ui_m["approvalRate"] - float(api_m["approvalRate"])) < 0.01, (
                f"Team member '{api_m['name']}' approvalRate mismatch! API={api_m['approvalRate']}, UI={ui_m['approvalRate']}"
            )
            assert ui_m["overdue"] == int(api_m["overdue"]), (
                f"Team member '{api_m['name']}' overdue mismatch! API={api_m['overdue']}, UI={ui_m['overdue']}"
            )
        logger.info("[PASS] All %d Team workload rows matched API", len(api_team))

    @classmethod
    def validate_all(
        cls,
        api_data: Dict[str, Any],
        ui_health: Dict[str, Any],
        ui_kpis: Dict[str, Any],
        ui_daily_tooltips: Dict[str, Dict[str, float]],
        ui_insights: List[Dict[str, str]],
        ui_status: Dict[str, Any],
        ui_priority: List[Dict[str, Any]],
        ui_projects: List[Dict[str, Any]],
        ui_team: List[Dict[str, Any]],
    ) -> None:
        """Run full end-to-end validation across all sections of Task Insights Dashboard."""
        cls.validate_kpis(api_data, ui_health, ui_kpis)
        cls.validate_daily_chart(api_data, ui_daily_tooltips)
        cls.validate_insights(api_data, ui_insights)
        cls.validate_status_and_priority(api_data, ui_status, ui_priority)
        cls.validate_projects(api_data, ui_projects)
        cls.validate_team(api_data, ui_team)

    @staticmethod
    def validate_work_rhythm(
        api_data: Dict[str, Any],
        ui_rhythm: Dict[str, int],
    ) -> None:
        """Validate Work rhythm heatmap square count and active-day coloring against API daily[] array."""
        daily = api_data.get("daily", [])
        expected_total = len(daily)
        expected_active = sum(1 for d in daily if float(d.get("hours", 0)) > 0)

        assert ui_rhythm.get("total") == expected_total, (
            f"Work rhythm square count mismatch! API days={expected_total}, UI squares={ui_rhythm.get('total')}"
        )
        assert ui_rhythm.get("active") == expected_active, (
            f"Work rhythm active days mismatch! API non-zero days={expected_active}, UI active={ui_rhythm.get('active')}"
        )
        logger.info("[PASS] Work rhythm heatmap verified (%d total squares, %d active)", expected_total, expected_active)

    @staticmethod
    def is_done_status(status_name: Optional[str]) -> bool:
        """Mirror C# TaskAnalyticsService.IsDone(string? s)."""
        if not status_name or not status_name.strip():
            return False
        low = status_name.lower()
        return any(k in low for k in ("complete", "done", "closed", "approved"))

    @classmethod
    def validate_analytics_against_raw_data(
        cls,
        api_data: Dict[str, Any],
        all_tasks: List[Dict[str, Any]],
        all_worklogs: List[Dict[str, Any]],
        from_date: date,
        to_date: date,
        project_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> Dict[str, int]:
        """
        Independently compute every TaskAnalyticsService metric from raw TaskManagementTask
        and TaskWorkLog records using the backend specification and assert exact parity
        with /api/TaskManagement/analytics. Returns {'total_logs': ..., 'approved_logs': ...}.
        """
        days = (to_date - from_date).days + 1
        prev_from = from_date - timedelta(days=days)
        today_utc = datetime.now(timezone.utc).date()

        def _parse_d(val: Optional[str]) -> Optional[date]:
            if not val:
                return None
            return datetime.fromisoformat(val.replace("Z", "+00:00")).date()

        # Filter tasks matching active, TaskDate in [prev_from, to_date], optional projectId/userId
        scoped_tasks = []
        for t in all_tasks:
            if not t.get("isActive", True):
                continue
            td = _parse_d(t.get("taskDate"))
            if not td or td < prev_from or td > to_date:
                continue
            if project_id is not None and t.get("projectId") != project_id:
                continue
            elif user_id is not None and t.get("assignedToId") != user_id:
                continue
            scoped_tasks.append({**t, "_td": td})

        cur_tasks = [t for t in scoped_tasks if from_date <= t["_td"] <= to_date]
        prev_tasks = [t for t in scoped_tasks if prev_from <= t["_td"] < from_date]
        all_task_ids = {t["id"] for t in scoped_tasks}
        cur_task_ids = {t["id"] for t in cur_tasks}

        # Filter active worklogs belonging to scoped tasks & WorkDate in [prev_from, to_date]
        scoped_logs = []
        for l in all_worklogs:
            if not l.get("isActive", True):
                continue
            if l.get("taskManagementTaskId") not in all_task_ids:
                continue
            wd = _parse_d(l.get("workDate"))
            if not wd or wd < prev_from or wd > to_date:
                continue
            hrs = float(l.get("durationHours") or 0.0)
            app_status = l.get("approvalStatus")
            scoped_logs.append({
                **l,
                "_wd": wd,
                "_hrs": hrs,
                "_approved": app_status == 2,
                "_pending": app_status == 1,
            })

        cur_logs = [l for l in scoped_logs if from_date <= l["_wd"] <= to_date and l["taskManagementTaskId"] in cur_task_ids]
        prev_logs = [l for l in scoped_logs if prev_from <= l["_wd"] < from_date]

        # Wait: backend logQ filters taskIds across [prev_from, to_date] and WorkDate in [from_date, to_date]
        cur_period_logs = [l for l in scoped_logs if from_date <= l["_wd"] <= to_date]

        hours_by_task: Dict[int, float] = {}
        for l in cur_period_logs:
            tid = l["taskManagementTaskId"]
            hours_by_task[tid] = hours_by_task.get(tid, 0.0) + l["_hrs"]

        total_tasks = len(cur_tasks)
        completed = sum(1 for t in cur_tasks if cls.is_done_status(t.get("statusName")))
        overdue = sum(1 for t in cur_tasks if not cls.is_done_status(t.get("statusName")) and t["_td"] < today_utc)
        active = total_tasks - completed - overdue

        completion_rate = 0.0 if total_tasks == 0 else (completed * 100.0 / total_tasks)
        overdue_rate = 0.0 if total_tasks == 0 else (overdue * 100.0 / total_tasks)

        logged_hours = sum(l["_hrs"] for l in cur_period_logs)
        prev_hours = sum(l["_hrs"] for l in prev_logs)
        prev_completed = sum(1 for t in prev_tasks if cls.is_done_status(t.get("statusName")))

        acc_tasks = [t for t in cur_tasks if (t.get("estimatedHours") or 0) > 0 and t["id"] in hours_by_task]
        if not acc_tasks:
            accuracy = 100.0
        else:
            accuracy = sum(
                min(float(t["estimatedHours"]), hours_by_task[t["id"]])
                / max(float(t["estimatedHours"]), hours_by_task[t["id"]])
                * 100.0
                for t in acc_tasks
            ) / len(acc_tasks)

        pending_approvals = sum(1 for l in cur_period_logs if l["_pending"])
        approved_logs_count = sum(1 for l in cur_period_logs if l["_approved"])
        total_logs_count = len(cur_period_logs)
        approval_rate = 100.0 if total_logs_count == 0 else (approved_logs_count * 100.0 / total_logs_count)

        raw_health = (
            0.40 * completion_rate
            + 0.25 * (100.0 - overdue_rate)
            + 0.20 * accuracy
            + 0.15 * approval_rate
        )
        expected_health = max(0, min(100, int(round(raw_health))))

        velocity = completed / float(days)
        remaining = total_tasks - completed
        expected_forecast = math.ceil(remaining / velocity) if (velocity > 0 and remaining > 0) else (0 if remaining == 0 else None)

        kpis = api_data.get("kpis", {})
        expected_logged_1dp = float(Decimal(str(round(logged_hours, 4))).quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN))
        assert kpis["totalTasks"] == total_tasks, f"Raw TotalTasks={total_tasks}, API={kpis['totalTasks']}"
        assert kpis["completedTasks"] == completed, f"Raw Completed={completed}, API={kpis['completedTasks']}"
        assert kpis["overdueTasks"] == overdue, f"Raw Overdue={overdue}, API={kpis['overdueTasks']}"
        assert kpis["activeTasks"] == active, f"Raw Active={active}, API={kpis['activeTasks']}"
        assert abs(kpis["loggedHours"] - expected_logged_1dp) <= 0.01, (
            f"Raw LoggedHours={logged_hours} (1dp={expected_logged_1dp}), API={kpis['loggedHours']}"
        )
        assert kpis["pendingApprovals"] == pending_approvals, (
            f"Raw PendingApprovals={pending_approvals}, API={kpis['pendingApprovals']}"
        )
        assert abs(kpis["estimateAccuracy"] - round(accuracy, 1)) <= 0.1, (
            f"Raw EstimateAccuracy={accuracy}, API={kpis['estimateAccuracy']}"
        )
        assert kpis["healthScore"] == expected_health, (
            f"Raw HealthScore={expected_health} (raw={raw_health:.3f}), API={kpis['healthScore']}"
        )
        assert kpis["forecastDays"] == expected_forecast, (
            f"Raw ForecastDays={expected_forecast}, API={kpis['forecastDays']}"
        )
        assert len(api_data.get("daily", [])) == days, (
            f"Expected {days} daily entries, got {len(api_data.get('daily', []))}"
        )
        assert len(api_data.get("projects", [])) <= 6, "Projects exceeded max 6 limit!"
        assert len(api_data.get("team", [])) <= 8, "Team exceeded max 8 limit!"
        assert len(api_data.get("insights", [])) <= 7, "Insights exceeded max 7 limit!"

        # Validate daily hours & approvedHours day by day
        for i in range(days):
            d_obj = from_date + timedelta(days=i)
            d_str = d_obj.strftime("%Y-%m-%d")
            day_logs = [l for l in cur_period_logs if l["_wd"] == d_obj]
            exp_h = round(sum(l["_hrs"] for l in day_logs), 2)
            exp_app_h = round(sum(l["_hrs"] for l in day_logs if l["_approved"]), 2)
            api_day = api_data["daily"][i]
            assert api_day["date"] == d_str, f"Day {i} date mismatch: expected {d_str}, got {api_day['date']}"
            assert abs(api_day["hours"] - exp_h) < 0.02, f"Day {d_str} hours={api_day['hours']} != raw {exp_h}"
            assert abs(api_day["approvedHours"] - exp_app_h) < 0.02, (
                f"Day {d_str} approvedHours={api_day['approvedHours']} != raw {exp_app_h}"
            )

        # Validate status counts sum == totalTasks
        assert sum(s["value"] for s in api_data.get("status", [])) == total_tasks, "Status sum != totalTasks"
        # Validate priority counts sum == totalTasks
        assert sum(p["tasks"] for p in api_data.get("priority", [])) == total_tasks, "Priority tasks sum != totalTasks"

        logger.info(
            "[PASS] Raw DB Parity Verified (Total=%d, Active=%d, Overdue=%d, Logs=%d, Approved=%d, Health=%d)",
            total_tasks, active, overdue, total_logs_count, approved_logs_count, expected_health,
        )
        return {"total_logs": total_logs_count, "approved_logs": approved_logs_count}
