import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import requests
from utilities.api import base_api

logger = logging.getLogger(__name__)


class TaskInsightsApiClient:
    """
    API Client for Task Insights Dashboard (/api/TaskManagement/analytics)
    and underlying TaskManagementTask / TaskWorkLog endpoints.
    Defaults to Stage unless target_env='prod' is explicitly requested.
    """

    def __init__(self, user: str = "admin", target_env: str = "stg"):
        self.user = user
        self.target_env = (target_env or "stg").lower()
        if self.target_env in ("prod", "production"):
            self.base_url = base_api.PROD_BASE_API_URL.rstrip("/")
        else:
            self.base_url = base_api.STG_BASE_API_URL.rstrip("/")

    def get_headers(self) -> Dict[str, str]:
        token = base_api.get_token(user=self.user, base_url=self.base_url)
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def fetch_analytics(
        self,
        from_iso: Optional[str] = None,
        to_iso: Optional[str] = None,
        days: int = 30,
        project_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Fetch GET /api/TaskManagement/analytics?from=...&to=... with optional projectId/userId."""
        if not from_iso or not to_iso:
            now_utc = datetime.now(timezone.utc)
            to_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now_utc.microsecond // 1000:03d}Z"
            start_utc = now_utc - timedelta(days=days - 1)
            from_iso = start_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{start_utc.microsecond // 1000:03d}Z"

        url = f"{self.base_url}/TaskManagement/analytics"
        params: Dict[str, Any] = {"from": from_iso, "to": to_iso}
        if project_id is not None:
            params["projectId"] = project_id
        if user_id is not None:
            params["userId"] = user_id

        logger.info("Fetching TaskManagement analytics from API: %s params=%s", url, params)
        res = requests.get(url, headers=self.get_headers(), params=params, timeout=20)
        res.raise_for_status()
        return res.json()

    def fetch_from_captured_url(self, full_url: str) -> Dict[str, Any]:
        """Re-fetch exact analytics URL captured from UI network call using API auth token."""
        logger.info("Re-fetching exact TaskManagement analytics URL: %s", full_url)
        res = requests.get(full_url, headers=self.get_headers(), timeout=20)
        res.raise_for_status()
        return res.json()

    def fetch_tasks(self, time_zone: str = "Asia/Calcutta") -> List[Dict[str, Any]]:
        """Fetch all tasks from GET /api/TaskManagement."""
        url = f"{self.base_url}/TaskManagement"
        params = {"search": "", "filter": "{}", "timeZone": time_zone}
        res = requests.get(url, headers=self.get_headers(), params=params, timeout=20)
        res.raise_for_status()
        return res.json().get("data", [])

    def fetch_all_worklogs(self, expected_min_count: int = 0) -> List[Dict[str, Any]]:
        """
        Fetch individual TaskWorkLog records from GET /api/TaskManagement/{id}.
        Scans sequentially until at least expected_min_count logs are retrieved
        and 5 consecutive misses occur.
        """
        logs: List[Dict[str, Any]] = []
        headers = self.get_headers()
        consecutive_misses = 0
        idx = 1
        max_scan = max(expected_min_count + 20, 30)

        while idx <= max_scan:
            url = f"{self.base_url}/TaskManagement/{idx}"
            res = requests.get(url, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json().get("data")
                if data and isinstance(data, dict) and "taskManagementTaskId" in data:
                    logs.append(data)
                    consecutive_misses = 0
                else:
                    consecutive_misses += 1
            else:
                consecutive_misses += 1

            if len(logs) >= expected_min_count and consecutive_misses >= 5:
                break
            idx += 1

        return logs
