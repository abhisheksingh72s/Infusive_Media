import logging
import os
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class TaskInsightsDashboardPage:
    """
    Page Object Model for Task Insights Dashboard (/taskdashboard).
    Extracts KPI cards, Delivery Health, Hours over time Recharts tooltips,
    Insights, Tasks by status, Effort by priority, Project progress, and Team workload.
    """

    def __init__(self, page):
        self.page = page
        base = os.getenv("BASE_URL", "https://infusive-front.jobvritta.com/login")
        self.base_url = base.replace("/login", "").rstrip("/")
        self.target_url = f"{self.base_url}/taskdashboard"

        self.page_heading = self.page.locator("text=Task progress").first
        self.scroll_container_js = """() => {
            return Array.from(document.querySelectorAll('div, main')).filter(el => {
                const st = getComputedStyle(el);
                return (st.overflowY === 'auto' || st.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 50;
            }).sort((a, b) => b.scrollHeight - a.scrollHeight)[0] || null;
        }"""

    def go_to_task_insights(self) -> None:
        """Navigate to Task Insights Dashboard via sidebar or direct URL and wait for render."""
        if "/taskdashboard" not in self.page.url:
            direct_link = self.page.locator("a[href='/taskdashboard']").first
            if not direct_link.is_visible(timeout=1000):
                task_menu = self.page.locator("a", has_text="Task").first
                if task_menu.is_visible(timeout=3000):
                    task_menu.click()
                    self.page.wait_for_timeout(500)
            if direct_link.is_visible(timeout=2000):
                direct_link.click()
            else:
                self.page.goto(self.target_url, wait_until="domcontentloaded")

        self.page_heading.wait_for(state="visible", timeout=20000)
        self.page.locator("text=Delivery health").first.wait_for(state="visible", timeout=15000)
        # Allow Recharts entry animation and data panels to settle
        self.page.wait_for_timeout(2000)

    def select_range_and_capture_analytics(self, range_label: str) -> Optional[Dict[str, Any]]:
        """
        Click a range pill ('7D', '30D', or '90D') and capture the resulting
        GET /api/TaskManagement/analytics response URL and JSON body.
        """
        btn = self.page.get_by_role("button", name=range_label, exact=True)
        if not btn.is_visible(timeout=2000):
            btn = self.page.locator(f"button:has-text('{range_label}')").first

        with self.page.expect_response(
            lambda res: "/api/taskmanagement/analytics" in res.url.lower() and res.status == 200,
            timeout=20000,
        ) as resp_info:
            btn.click()

        res = resp_info.value
        self.page.wait_for_timeout(1500)
        return {"url": res.url, "status": res.status, "body": res.json()}

    def _scroll_top(self, offset: int = 0) -> None:
        self.page.evaluate(
            f"""(offset) => {{
                const fn = {self.scroll_container_js};
                const el = fn();
                if (el) el.scrollTop = offset;
                else window.scrollTo(0, offset);
            }}""",
            offset,
        )
        self.page.wait_for_timeout(300)

    def _get_body_lines(self) -> List[str]:
        raw = self.page.inner_text("body")
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def get_delivery_health(self) -> Dict[str, Any]:
        """Extract Delivery health score, badge status, and forecast text."""
        lines = self._get_body_lines()
        score = None
        status = ""
        forecast = ""

        for idx, line in enumerate(lines):
            if line == "Delivery health":
                window = lines[idx : idx + 8]
                for w_idx, val in enumerate(window):
                    if val.isdigit() and w_idx + 1 < len(window) and "out of 100" in window[w_idx + 1].lower():
                        score = int(val)
                        if w_idx + 2 < len(window):
                            status = window[w_idx + 2]
                        if w_idx + 3 < len(window):
                            forecast = window[w_idx + 3]
                        break
                break

        return {"score": score, "status": status, "forecast": forecast}

    def get_kpi_cards(self) -> Dict[str, Any]:
        """Extract all 8 KPI cards rendered alongside Delivery health."""
        lines = self._get_body_lines()

        def _section(title: str, span: int = 6) -> List[str]:
            for idx, line in enumerate(lines):
                if line == title:
                    return lines[idx + 1 : idx + 1 + span]
            return []

        def _num(text: str) -> float:
            m = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
            return float(m.group(0)) if m else 0.0

        def _delta(text: str) -> float:
            val = _num(text)
            if "↘" in text or "↓" in text:
                return -abs(val)
            return val

        def _is_card_delta_negative(title: str) -> bool:
            return bool(self.page.evaluate("""(cardTitle) => {
                const label = Array.from(document.querySelectorAll('p')).find(
                    p => p.innerText && p.innerText.trim() === cardTitle
                );
                if (!label || !label.parentElement || !label.parentElement.parentElement) return false;
                const card = label.parentElement.parentElement;
                const poly = card.querySelector('polyline');
                const polys = Array.from(card.querySelectorAll('polyline')).map(pl => pl.getAttribute('points') || '');
                return polys.some(pts => pts.trim() === '17 7 17 17 7 17');
            }""", title))

        completed_sec = _section("Completed", 5)
        completed_val = int(_num(completed_sec[0])) if completed_sec else 0
        total_val = int(_num(completed_sec[1])) if len(completed_sec) > 1 else 0
        completed_delta = _delta(completed_sec[2]) if len(completed_sec) > 2 else 0.0
        if _is_card_delta_negative("Completed"):
            completed_delta = -abs(completed_delta)

        hours_sec = _section("Hours logged", 5)
        logged_hours = _num(hours_sec[0]) if hours_sec else 0.0
        logged_delta = 0.0
        for item in hours_sec[1:]:
            if "%" in item:
                logged_delta = _delta(item)
                break
        if _is_card_delta_negative("Hours logged"):
            logged_delta = -abs(logged_delta)

        overdue_sec = _section("Overdue", 3)
        overdue_tasks = int(_num(overdue_sec[0])) if overdue_sec else 0

        acc_sec = _section("Estimate accuracy", 3)
        estimate_accuracy = _num(acc_sec[0]) if acc_sec else 0.0

        in_prog_sec = _section("In progress", 3)
        active_tasks = int(_num(in_prog_sec[0])) if in_prog_sec else 0

        awaiting_sec = _section("Awaiting approval", 3)
        pending_approvals = int(_num(awaiting_sec[0])) if awaiting_sec else 0

        comp_rate_sec = _section("Completion rate", 3)
        completion_rate = _num(comp_rate_sec[0]) if comp_rate_sec else 0.0

        vel_sec = _section("Velocity", 3)
        velocity = _num(vel_sec[0]) if vel_sec else 0.0

        return {
            "completedTasks": completed_val,
            "totalTasks": total_val,
            "completedDelta": completed_delta,
            "loggedHours": logged_hours,
            "loggedHoursDelta": logged_delta,
            "overdueTasks": overdue_tasks,
            "estimateAccuracy": estimate_accuracy,
            "activeTasks": active_tasks,
            "pendingApprovals": pending_approvals,
            "completionRate": completion_rate,
            "velocityPerDay": velocity,
        }

    def get_hours_over_time_tooltips(self, steps: int = 30) -> Dict[str, Dict[str, float]]:
        """
        Hover across the 'Hours over time' Recharts SVG to read daily tooltips.
        Returns mapping keyed by date label (e.g. '20 Nov' -> {'logged': 16.02, 'approved': 16.02}).
        """
        self._scroll_top(250)
        svg_box = self.page.evaluate("""() => {
            const heading = Array.from(document.querySelectorAll('*'))
                .find(el => el.innerText && el.innerText.trim() === 'Hours over time');
            if (!heading) return null;
            let p = heading.parentElement;
            for (let i = 0; i < 5 && p; i++) {
                const svg = p.querySelector('svg');
                if (svg && svg.getBoundingClientRect().width > 200) {
                    const r = svg.getBoundingClientRect();
                    return { left: r.left, top: r.top, width: r.width, height: r.height };
                }
                p = p.parentElement;
            }
            return null;
        }""")
        if not svg_box:
            return {}

        collected: Dict[str, Dict[str, float]] = {}
        start_x = svg_box["left"] + 40
        end_x = svg_box["left"] + svg_box["width"] - 20
        y = svg_box["top"] + svg_box["height"] / 2.0

        sample_count = max(steps, 10)
        for i in range(sample_count):
            x = start_x + (end_x - start_x) * (i / (sample_count - 1))
            self.page.mouse.move(x, y)
            self.page.wait_for_timeout(100)

            tip_text = self.page.evaluate("""() => {
                const els = Array.from(document.querySelectorAll('div')).filter(el => {
                    const st = getComputedStyle(el);
                    const t = (el.innerText || '').trim();
                    return st.position === 'absolute'
                        && t.includes('Logged')
                        && t.includes('Approved')
                        && t.length < 160;
                });
                return els.length ? els[0].innerText.trim() : '';
            }""")
            if not tip_text:
                continue

            parts = [p.strip() for p in tip_text.splitlines() if p.strip()]
            if not parts:
                continue
            date_label = parts[0]
            logged_match = re.search(r"Logged\s*([0-9]+(?:\.[0-9]+)?)h", " ".join(parts))
            approved_match = re.search(r"Approved\s*([0-9]+(?:\.[0-9]+)?)h", " ".join(parts))
            if logged_match and approved_match:
                collected[date_label] = {
                    "hours": float(logged_match.group(1)),
                    "approvedHours": float(approved_match.group(1)),
                }

        return collected

    def get_insights(self) -> List[Dict[str, str]]:
        """Extract all insight cards (title + message) from the Insights panel."""
        lines = self._get_body_lines()
        start_idx = None
        end_idx = len(lines)
        for idx, line in enumerate(lines):
            if line == "Insights":
                start_idx = idx
            elif start_idx is not None and line == "Tasks by status":
                end_idx = idx
                break

        if start_idx is None:
            return []

        slice_lines = [
            l for l in lines[start_idx + 1 : end_idx]
            if l not in {"Generated from your task and work-log data", "AI"}
        ]
        insights: List[Dict[str, str]] = []
        for i in range(0, len(slice_lines) - 1, 2):
            insights.append({"title": slice_lines[i], "message": slice_lines[i + 1]})
        return insights

    def get_tasks_by_status(self) -> Dict[str, Any]:
        """Extract Tasks by status donut total and per-status counts."""
        lines = self._get_body_lines()
        start_idx = None
        end_idx = len(lines)
        for idx, line in enumerate(lines):
            if line == "Tasks by status":
                start_idx = idx
            elif start_idx is not None and line == "Effort by priority":
                end_idx = idx
                break

        if start_idx is None:
            return {"total": 0, "statuses": []}

        sec = [l for l in lines[start_idx + 1 : end_idx] if l != "Where work currently sits"]
        total = int(sec[0]) if sec and sec[0].isdigit() else 0
        statuses = []
        idx = 2 if len(sec) > 2 and sec[1].lower() == "tasks" else 1
        while idx + 1 < len(sec):
            if sec[idx + 1].isdigit():
                statuses.append({"name": sec[idx], "value": int(sec[idx + 1])})
                idx += 2
            else:
                idx += 1
        return {"total": total, "statuses": statuses}

    def get_effort_by_priority(self) -> List[Dict[str, Any]]:
        """Extract Effort by priority rows (name and hours)."""
        lines = self._get_body_lines()
        start_idx = None
        end_idx = len(lines)
        for idx, line in enumerate(lines):
            if line == "Effort by priority":
                start_idx = idx
            elif start_idx is not None and line == "Work rhythm":
                end_idx = idx
                break

        if start_idx is None:
            return []

        sec = [l for l in lines[start_idx + 1 : end_idx] if l != "Hours logged against each priority"]
        items: List[Dict[str, Any]] = []
        for i in range(0, len(sec) - 1, 2):
            m = re.search(r"([0-9]+(?:\.[0-9]+)?)h", sec[i + 1])
            items.append({"name": sec[i], "hours": float(m.group(1)) if m else 0.0})
        return items

    def get_project_progress(self) -> List[Dict[str, Any]]:
        """Extract all rows from the Project progress card."""
        lines = self._get_body_lines()
        start_idx = None
        end_idx = len(lines)
        for idx, line in enumerate(lines):
            if line == "Project progress":
                start_idx = idx
            elif start_idx is not None and line == "Team workload":
                end_idx = idx
                break

        if start_idx is None:
            return []

        sec = [l for l in lines[start_idx + 1 : end_idx] if l != "Completion and hours against estimate"]
        projects: List[Dict[str, Any]] = []
        # Each project renders 4 lines:
        # <name>, '<completed>/<tasks> tasks', '<progress>% complete', '<logged>h of <estimated>h estimated'
        i = 0
        while i + 3 < len(sec):
            name = sec[i]
            tasks_m = re.match(r"(\d+)/(\d+)\s+tasks?", sec[i + 1])
            prog_m = re.match(r"(\d+(?:\.\d+)?)%\s+complete", sec[i + 2])
            hrs_m = re.match(r"([0-9]+(?:\.[0-9]+)?)h\s+of\s+([0-9]+(?:\.[0-9]+)?)h\s+estimated", sec[i + 3])
            if tasks_m and prog_m and hrs_m:
                projects.append({
                    "name": name,
                    "completed": int(tasks_m.group(1)),
                    "tasks": int(tasks_m.group(2)),
                    "progress": float(prog_m.group(1)),
                    "loggedHours": float(hrs_m.group(1)),
                    "estimatedHours": float(hrs_m.group(2)),
                })
                i += 4
            else:
                i += 1
        return projects

    def get_team_workload(self) -> List[Dict[str, Any]]:
        """Extract all member rows from the Team workload card."""
        lines = self._get_body_lines()
        start_idx = None
        for idx, line in enumerate(lines):
            if line == "Team workload":
                start_idx = idx
                break

        if start_idx is None:
            return []

        sec = [l for l in lines[start_idx + 1 :] if l != "Ranked by hours logged"]
        team: List[Dict[str, Any]] = []
        # Pattern per member:
        # <rank>, <initials>, <name>, <hours>h, '<completed>/<tasks> done, <approvalRate>% logs approved', optional '<overdue> overdue'
        i = 0
        while i + 4 < len(sec):
            if sec[i].isdigit() and re.match(r"^[0-9]+(?:\.[0-9]+)?h$", sec[i + 3]):
                rank = int(sec[i])
                name = sec[i + 2]
                hours = float(sec[i + 3].rstrip("h"))
                summary_line = sec[i + 4]
                done_m = re.search(r"(\d+)/(\d+)\s+done", summary_line)
                app_m = re.search(r"(\d+(?:\.\d+)?)%\s+logs\s+approved", summary_line)
                overdue = 0
                step = 5
                if i + 5 < len(sec):
                    ov_m = re.match(r"(\d+)\s+overdue", sec[i + 5])
                    if ov_m:
                        overdue = int(ov_m.group(1))
                        step = 6
                team.append({
                    "rank": rank,
                    "name": name,
                    "hours": hours,
                    "completed": int(done_m.group(1)) if done_m else 0,
                    "tasks": int(done_m.group(2)) if done_m else 0,
                    "approvalRate": float(app_m.group(1)) if app_m else 0.0,
                    "overdue": overdue,
                })
                i += step
            else:
                i += 1
        return team

    def get_work_rhythm_cells(self) -> Dict[str, int]:
        """
        Inspect the 'Work rhythm' calendar heatmap squares.
        Returns counts of total day cells, active cells (non-neutral color), and inactive cells.
        """
        self._scroll_top(450)
        return self.page.evaluate("""() => {
            const heading = Array.from(document.querySelectorAll('p, div, h2, h3'))
                .find(el => el.innerText && el.innerText.trim() === 'Work rhythm');
            if (!heading) return {total: 0, active: 0, inactive: 0};
            let card = heading.parentElement;
            for (let i = 0; i < 4 && card; i++) {
                if (card.innerText && card.innerText.includes('Less') && card.innerText.includes('More')) break;
                card = card.parentElement;
            }
            if (!card) return {total: 0, active: 0, inactive: 0};
            // Heatmap day squares are 16x16 (legend swatches are 12x12)
            const squares = Array.from(card.querySelectorAll('div')).filter(el => {
                const r = el.getBoundingClientRect();
                const bg = getComputedStyle(el).backgroundColor;
                return r.width >= 14 && r.width <= 20 && r.height >= 14 && r.height <= 20
                    && bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent';
            });
            let active = 0;
            let inactive = 0;
            for (const sq of squares) {
                const bg = getComputedStyle(sq).backgroundColor;
                if (bg === 'rgb(244, 244, 246)' || bg === 'rgb(237, 242, 247)') {
                    inactive += 1;
                } else {
                    active += 1;
                }
            }
            return {total: squares.length, active, inactive};
        }""")

    def is_text_visible(self, text: str, timeout: int = 1500) -> bool:
        """Check whether exact or matching text is currently visible on the dashboard."""
        try:
            return self.page.locator(f"text={text}").first.is_visible(timeout=timeout)
        except Exception:
            return False
