"""
history_manager.py - Manage history of generated tweets to ensure uniqueness.
"""

import json
import logging
import difflib
from pathlib import Path
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

class HistoryManager:
    def __init__(self, history_file_name: str = "tweet_history.json", max_history: int = 50):
        self.history_file_name = history_file_name
        self.max_history = max_history
        self.history_file = self._resolve_history_path()
        self.data = self._load_history()

    def _resolve_history_path(self) -> Path:
        candidates = [
            Path(__file__).parent.parent / self.history_file_name,
            Path(self.history_file_name),
            Path(__file__).parent / self.history_file_name,
        ]
        for path in candidates:
            if path.exists():
                return path
        return Path(__file__).parent.parent / self.history_file_name

    def _load_history(self) -> dict:
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    content = json.load(f)
                    if isinstance(content, list):
                        return {"tweets": content, "used_seed_indices": []}
                    return content
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"Failed to load history file: {e}")
        return {"tweets": [], "used_seed_indices": []}

    def save_history(self):
        try:
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
        except OSError as e:
            logger.error(f"Failed to save history file: {e}")

    def add_entry(self, topic: str, tweet_text: str, seed_index: int = None):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "topic": topic,
            "tweet_text": tweet_text
        }
        self.data["tweets"].insert(0, entry)
        self.data["tweets"] = self.data["tweets"][:self.max_history]

        if seed_index is not None:
            if "used_seed_indices" not in self.data:
                self.data["used_seed_indices"] = []
            if seed_index not in self.data["used_seed_indices"]:
                self.data["used_seed_indices"].append(seed_index)

        self.save_history()

    def get_used_seed_indices(self) -> list[int]:
        return self.data.get("used_seed_indices", [])

    def is_too_similar(self, new_text: str, threshold: float = 0.7) -> bool:
        new_text_clean = new_text.split("Follow for")[0].strip().lower()
        for entry in self.data["tweets"][:20]:
            old_text_clean = entry["tweet_text"].split("Follow for")[0].strip().lower()
            ratio = difflib.SequenceMatcher(None, new_text_clean, old_text_clean).ratio()
            if ratio > threshold:
                logger.warning(f"Similarity match found ({ratio:.2f}): {old_text_clean[:50]}...")
                return True
        return False

    def is_recent_topic(self, topic: str, lookback: int = 15) -> bool:
        recent_topics = [h["topic"].lower() for h in self.data["tweets"][:lookback]]
        return topic.lower() in recent_topics

    def get_recent_tweets(self, count: int = 5) -> list[str]:
        return [h["tweet_text"] for h in self.data["tweets"][:count]]
