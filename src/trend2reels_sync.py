"""
trend2reels_sync.py - best-effort sync from GitHub cron runs to Trend2Reels tables.

This keeps GitHub Actions as the single publisher while exposing run data in
the Trend2Reels dashboard via Supabase tables.
"""

import logging
import os
import re
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)


def extract_hashtags(tweet_text: str) -> List[str]:
    """Extract unique hashtags from tweet text without '#' prefix."""
    tags = re.findall(r"#([A-Za-z0-9_]+)", tweet_text or "")
    seen = set()
    unique_tags: List[str] = []
    for tag in tags:
        lowered = tag.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        unique_tags.append(tag)
    return unique_tags


class Trend2ReelsSync:
    """Best-effort writer to Supabase REST API (no-op when env is missing)."""

    def __init__(self) -> None:
        self.supabase_url = (
            os.environ.get("SUPABASE_URL", "").strip()
            or os.environ.get("VITE_SUPABASE_URL", "").strip()
        ).rstrip("/")
        self.service_role_key = (
            os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
            or os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
        )
        timeout_raw = os.environ.get("SUPABASE_SYNC_TIMEOUT_SECONDS", "").strip()
        self.timeout_seconds = float(timeout_raw) if timeout_raw else 10.0
        self.enabled = bool(self.supabase_url and self.service_role_key)

        # Read HANDLE_ID from env for scoping inserts
        self.handle_id = os.environ.get("HANDLE_ID", "").strip() or None

        if not self.enabled:
            logger.info(
                "Trend2Reels sync disabled (SUPABASE_URL and/or SUPABASE_SERVICE_ROLE_KEY missing)."
            )
        else:
            logger.info("Trend2Reels sync enabled.")

    def _headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Prefer": "return=minimal",
        }

    def _insert(self, table: str, payload: Dict[str, Any]) -> bool:
        if not self.enabled:
            return False

        # Add handle_id scoping if available
        if self.handle_id and "handle_id" not in payload:
            payload["handle_id"] = self.handle_id

        url = f"{self.supabase_url}/rest/v1/{table}"
        try:
            response = requests.post(
                url,
                headers=self._headers(),
                json=payload,
                timeout=self.timeout_seconds,
            )
            if response.status_code >= 300:
                logger.warning(
                    "Trend2Reels sync insert failed for table '%s': HTTP %s %s",
                    table,
                    response.status_code,
                    response.text[:300],
                )
                return False
            return True
        except requests.RequestException as exc:
            logger.warning("Trend2Reels sync request failed for table '%s': %s", table, exc)
            return False

    def record_tweet(
        self,
        *,
        tweet_text: str,
        status: str,
        source: str = "automation",
        topic: Optional[str] = None,
        hashtags: Optional[List[str]] = None,
        scheduled_for: Optional[str] = None,
        posted_at: Optional[str] = None,
        twitter_tweet_id: Optional[str] = None,
        twitter_url: Optional[str] = None,
        error_message: Optional[str] = None,
        ai_prompt: Optional[str] = None,
    ) -> bool:
        payload: Dict[str, Any] = {
            "tweet_text": tweet_text or "(empty)",
            "status": status,
            "source": source,
            "topic": topic,
            "hashtags": hashtags or [],
            "scheduled_for": scheduled_for,
            "posted_at": posted_at,
            "twitter_tweet_id": twitter_tweet_id,
            "twitter_url": twitter_url,
            "error_message": error_message,
            "ai_prompt": ai_prompt,
        }
        return self._insert("twitter_tweets", payload)

    def record_log(
        self,
        *,
        level: str,
        source: str,
        message: str,
        details_json: Optional[Dict[str, Any]] = None,
        stack_trace: Optional[str] = None,
    ) -> bool:
        payload: Dict[str, Any] = {
            "level": level,
            "source": source,
            "message": message,
            "details_json": details_json,
            "stack_trace": stack_trace,
        }
        return self._insert("twitter_logs", payload)

    _SETTING_COLUMN_MAP: Dict[str, str] = {
        "ai_provider": "ai_model",
        "ai_model": "ai_model",
        "tweets_per_day": "tweets_per_day",
        "auto_publish_enabled": "auto_publish_enabled",
        "scheduler_enabled": "scheduler_enabled",
        "max_tweet_length": "max_tweet_length",
        "thread_enabled": "thread_enabled",
        "brand_voice": "brand_voice",
        "timezone": "timezone",
        "target_audience": "target_audience",
    }

    def get_setting(self, key: str, default: str = "") -> str:
        if not self.enabled:
            return default

        column = self._SETTING_COLUMN_MAP.get(key)
        if column is None:
            logger.warning("Unknown setting key '%s' — no column mapping exists.", key)
            return default

        url = f"{self.supabase_url}/rest/v1/twitter_settings"
        params = {"select": column, "limit": "1"}
        headers = self._headers()
        headers["Prefer"] = "return=representation"

        try:
            response = requests.get(
                url, headers=headers, params=params, timeout=self.timeout_seconds
            )
            if response.status_code == 200:
                rows = response.json()
                if rows:
                    value = rows[0].get(column)
                    if value is not None:
                        return str(value)
            else:
                logger.warning(
                    "Failed to read setting '%s': HTTP %s", key, response.status_code
                )
        except requests.RequestException as exc:
            logger.warning("Failed to read setting '%s': %s", key, exc)

        return default

    def record_api_status(
        self,
        *,
        endpoint: str,
        status: str,
        response_time_ms: Optional[int] = None,
        error_message: Optional[str] = None,
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> bool:
        payload: Dict[str, Any] = {
            "endpoint": endpoint,
            "status": status,
            "response_time_ms": response_time_ms,
            "error_message": error_message,
            "metadata_json": metadata_json,
        }
        return self._insert("twitter_api_status", payload)
