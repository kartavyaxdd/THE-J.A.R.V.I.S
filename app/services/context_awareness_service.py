"""
CONTEXT AWARENESS SERVICE — Deep Situational Intelligence
==========================================================
PURPOSE:
  Jarvis understands WHEN, HOW, and WHY you're talking to him.
  He knows if it's late at night, how long since you last chatted,
  your typical patterns, and can reference past conversation topics.

HOW IT WORKS:
  1. Tracks time-of-day patterns (when does user typically chat?)
  2. Monitors interaction frequency and gaps
  3. Remembers last conversation topic for natural continuity
  4. Provides situational context to the system prompt
"""

import json
import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")

# Time-of-day classifications
TIME_PERIODS = {
    "early_morning": (5, 8, "It's early morning. The user might be starting their day."),
    "morning": (8, 12, "It's morning. Productive time."),
    "afternoon": (12, 17, "It's afternoon."),
    "evening": (17, 21, "It's evening. The user might be winding down."),
    "night": (21, 24, "It's nighttime. The user might be working late or relaxing."),
    "late_night": (0, 5, "It's very late. The user should probably get some rest."),
}


class ContextAwarenessService:
    """
    Tracks interaction patterns, time awareness, and conversation continuity.
    Provides rich situational context for the LLM.
    """

    def __init__(self, soul_data_dir: Path):
        self._soul_dir = soul_data_dir
        self._patterns_file = soul_data_dir / "learned_patterns.json"
        self._patterns: Dict = {}
        self._load()

    # ──────────────────────────────────────────────────────────────────────
    # PERSISTENCE
    # ──────────────────────────────────────────────────────────────────────

    def _load(self) -> None:
        if self._patterns_file.exists():
            try:
                with open(self._patterns_file, "r", encoding="utf-8") as f:
                    self._patterns = json.load(f)
                    return
            except Exception as e:
                logger.warning("Failed to load patterns, resetting: %s", e)

        self._patterns = {
            "interaction_times": [],        # Timestamps of interactions
            "time_distribution": {          # Count per time period
                "early_morning": 0,
                "morning": 0,
                "afternoon": 0,
                "evening": 0,
                "night": 0,
                "late_night": 0,
            },
            "daily_counts": {},             # {date_str: count}
            "last_topics": [],              # Recent conversation topics/summaries
            "session_count": 0,
            "longest_gap_hours": 0,
            "total_messages_today": 0,
            "today_date": None,
        }
        self._save()

    def _save(self) -> None:
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._patterns_file, "w", encoding="utf-8") as f:
                json.dump(self._patterns, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save patterns: %s", e)

    # ──────────────────────────────────────────────────────────────────────
    # INTERACTION TRACKING
    # ──────────────────────────────────────────────────────────────────────

    def update_interaction_patterns(self, user_message: str) -> Dict:
        """
        Record a new interaction and update all patterns.
        Called after each user message.
        """
        now = datetime.now()
        now_utc = datetime.now(timezone.utc)
        now_iso = now_utc.isoformat()
        today_str = now.strftime("%Y-%m-%d")
        hour = now.hour

        # Track interaction time
        times = self._patterns.get("interaction_times", [])
        times.append(now_iso)
        # Keep last 200 timestamps
        self._patterns["interaction_times"] = times[-200:]

        # Update time distribution
        period = self._get_time_period(hour)
        dist = self._patterns.get("time_distribution", {})
        dist[period] = dist.get(period, 0) + 1
        self._patterns["time_distribution"] = dist

        # Update daily count
        if self._patterns.get("today_date") != today_str:
            self._patterns["today_date"] = today_str
            self._patterns["total_messages_today"] = 0
        self._patterns["total_messages_today"] = self._patterns.get("total_messages_today", 0) + 1

        daily = self._patterns.get("daily_counts", {})
        daily[today_str] = daily.get(today_str, 0) + 1
        # Keep last 90 days
        if len(daily) > 90:
            sorted_dates = sorted(daily.keys())
            for old_date in sorted_dates[:-90]:
                del daily[old_date]
        self._patterns["daily_counts"] = daily

        # Calculate gap since last interaction
        gap_hours = 0
        if len(times) >= 2:
            try:
                prev_time = datetime.fromisoformat(times[-2])
                if prev_time.tzinfo is None:
                    prev_time = prev_time.replace(tzinfo=timezone.utc)
                gap = now_utc - prev_time
                gap_hours = gap.total_seconds() / 3600
                if gap_hours > self._patterns.get("longest_gap_hours", 0):
                    self._patterns["longest_gap_hours"] = round(gap_hours, 1)
            except Exception:
                pass

        # Track topic (simple: first 80 chars of message)
        topic_summary = user_message[:80].strip()
        if topic_summary:
            topics = self._patterns.get("last_topics", [])
            topics.append({
                "topic": topic_summary,
                "timestamp": now_iso,
            })
            self._patterns["last_topics"] = topics[-20:]

        self._patterns["session_count"] = self._patterns.get("session_count", 0) + 1
        self._save()

        return {
            "time_period": period,
            "messages_today": self._patterns["total_messages_today"],
            "gap_hours": round(gap_hours, 1),
        }

    # ──────────────────────────────────────────────────────────────────────
    # TIME HELPERS
    # ──────────────────────────────────────────────────────────────────────

    @staticmethod
    def _get_time_period(hour: int) -> str:
        for period, (start, end, _) in TIME_PERIODS.items():
            if start <= hour < end:
                return period
        return "night"

    def _get_time_description(self, hour: int) -> str:
        for period, (start, end, desc) in TIME_PERIODS.items():
            if start <= hour < end:
                return desc
        return "It's nighttime."

    def get_favorite_time(self) -> Optional[str]:
        """Return the time period when user most frequently interacts."""
        dist = self._patterns.get("time_distribution", {})
        if not dist:
            return None
        best = max(dist, key=dist.get)
        return best if dist.get(best, 0) > 0 else None

    # ──────────────────────────────────────────────────────────────────────
    # ACCESSORS
    # ──────────────────────────────────────────────────────────────────────

    def get_last_interaction_gap(self) -> Optional[float]:
        """Return hours since last interaction, or None if no prior interaction."""
        times = self._patterns.get("interaction_times", [])
        if len(times) < 2:
            return None
        try:
            prev = datetime.fromisoformat(times[-2])
            if prev.tzinfo is None:
                prev = prev.replace(tzinfo=timezone.utc)
            gap = datetime.now(timezone.utc) - prev
            return round(gap.total_seconds() / 3600, 1)
        except Exception:
            return None

    def get_messages_today(self) -> int:
        today = datetime.now().strftime("%Y-%m-%d")
        if self._patterns.get("today_date") != today:
            return 0
        return self._patterns.get("total_messages_today", 0)

    def get_last_topics(self, limit: int = 5) -> List[Dict]:
        return self._patterns.get("last_topics", [])[-limit:]

    def add_topic(self, source: str, topic_text: str):
        """Add a topic to the conversation history for context continuity."""
        topics = self._patterns.get("last_topics", [])
        topics.append({
            "source": source,
            "topic": topic_text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self._patterns["last_topics"] = topics[-20:]
        self._save()

    def get_full_state(self) -> Dict:
        return dict(self._patterns)

    def get_pattern_insights(self) -> Dict:
        """
        Return summarized behavior insights used by proactive intelligence and morning reports.
        """
        now_utc = datetime.now(timezone.utc)
        times = self._patterns.get("interaction_times", [])
        time_dist = self._patterns.get("time_distribution", {})
        daily_counts = self._patterns.get("daily_counts", {})

        total_sessions = sum(time_dist.values()) or 0
        sorted_periods = sorted(time_dist.items(), key=lambda kv: kv[1], reverse=True)
        top_periods = [
            {
                "period": p,
                "count": c,
                "ratio": round(c / total_sessions, 3) if total_sessions else 0.0,
            }
            for p, c in sorted_periods if c > 0
        ][:3]

        last_interaction_hours = None
        if times:
            try:
                last_ts = datetime.fromisoformat(times[-1])
                if last_ts.tzinfo is None:
                    last_ts = last_ts.replace(tzinfo=timezone.utc)
                last_interaction_hours = round((now_utc - last_ts).total_seconds() / 3600, 2)
            except Exception:
                last_interaction_hours = None

        daily_vals = list(daily_counts.values())
        avg_msgs_per_active_day = round(sum(daily_vals) / len(daily_vals), 2) if daily_vals else 0.0

        return {
            "total_sessions": total_sessions,
            "top_periods": top_periods,
            "favorite_period": top_periods[0]["period"] if top_periods else None,
            "last_interaction_hours": last_interaction_hours,
            "messages_today": self.get_messages_today(),
            "avg_msgs_per_active_day": avg_msgs_per_active_day,
            "longest_gap_hours": self._patterns.get("longest_gap_hours", 0),
            "session_count": self._patterns.get("session_count", 0),
        }

    # ──────────────────────────────────────────────────────────────────────
    # PROMPT CONTEXT — injected into LLM system prompt
    # ──────────────────────────────────────────────────────────────────────

    def get_situational_context(self) -> str:
        """
        Generate situational context string for the system prompt.
        Combines time awareness, frequency, gaps, and topic continuity.
        """
        now = datetime.now()
        parts = []

        # Time awareness
        time_desc = self._get_time_description(now.hour)
        parts.append(time_desc)

        # Interaction gap
        gap = self.get_last_interaction_gap()
        if gap is not None:
            if gap < 0.1:
                parts.append("The user is actively chatting right now.")
            elif gap < 1:
                parts.append(f"The user was here {int(gap * 60)} minutes ago.")
            elif gap < 24:
                parts.append(f"It's been about {int(gap)} hours since the last conversation.")
            elif gap < 48:
                parts.append("It's been about a day since you last spoke.")
            else:
                days = int(gap / 24)
                parts.append(f"It's been {days} days since you last spoke. Welcome them back warmly.")

        # Messages today
        msg_today = self.get_messages_today()
        if msg_today > 10:
            parts.append(f"Busy day! This is message #{msg_today} today.")
        elif msg_today > 5:
            parts.append(f"Having a good chat session — {msg_today} messages today so far.")

        # Last topic for continuity
        last_topics = self.get_last_topics(2)
        if last_topics:
            last = last_topics[-1]
            topic_text = last.get("topic", "")
            if topic_text:
                parts.append(f"Recent topic of conversation: \"{topic_text}\"")

        # Favorite time pattern
        fav_time = self.get_favorite_time()
        if fav_time:
            current_period = self._get_time_period(now.hour)
            if current_period != fav_time:
                parts.append(f"Note: The user usually chats during {fav_time.replace('_', ' ')} but is here at an unusual time.")

        return " ".join(parts)
