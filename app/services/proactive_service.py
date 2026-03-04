"""
PROACTIVE SERVICE - Jarvis speaks first with behavior-aware nudges.

Upgrades included:
- Improved pattern detection (time + weekday consistency + activity stats)
- Inactivity detection with graduated nudge buckets
- Goal urgency-aware proactive nudges
- Smart reminder generation for urgent goals
"""

import json
import logging
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from config import ASSISTANT_NAME

logger = logging.getLogger("J.A.R.V.I.S")

TICK_INTERVAL_SEC = 60 * 60  # 1 hour
MIN_COOLDOWN_SEC = 4 * 3600  # 4 hours
QUIET_HOUR_START = 23
QUIET_HOUR_END = 7
MIN_SESSIONS_REQUIRED = 10
RECENT_ACTIVITY_SEC = 90 * 60
PATTERN_THRESHOLD = 0.20

SCREEN_POLL_INTERVAL_SEC = 60
SCREEN_NUDGE_COOLDOWN_SEC = 1800  # 30 minutes
SCREEN_NUDGE_ENABLED = True

SCREEN_NUDGE_TEMPLATES = {
    "code": [
        "You're in VS Code again. Working on something interesting?",
        "I see you're coding. Need any help?",
        "Looks like you're in the zone with VS Code. Anything I can assist with?",
    ],
    "vscodium": ["You're in VSCodium. Coding project?"],
    "pycharm": ["In PyCharm today. Python project progressing well?"],
    "chrome": ["I see Chrome is open. Researching something?"],
    "msedge": ["You're on Edge. Browsing for information?"],
    "firefox": ["Firefox is up. What are you looking into?"],
    "youtube": [
        "Watching YouTube? Taking a break or learning something new?",
        "I see YouTube. Research or relaxation?",
    ],
    "spotify": [
        "Listening to music. Good choice!",
        "Spotify is playing. Enjoying some tunes?",
    ],
    "discord": ["You're on Discord. Chatting with friends?"],
    "slack": ["Looks like you're keeping up with Slack. Anything important?"],
    "teams": ["Microsoft Teams is active. Meeting coming up?"],
    "zoom": ["I see Zoom. In a meeting?"],
    "notepad": ["You're in Notepad. Quick notes?"],
    "explorer": ["File Explorer is open. Looking for something specific?"],
    "powershell": ["Working in PowerShell. Need help with a command?"],
    "cmd": ["In the command prompt. What are you working on?"],
}


class ProactiveService:
    def __init__(
        self,
        soul_data_dir: Path,
        context_service,
        groq_service,
        goal_service=None,
        screen_service=None,
        reminder_service=None,
        telegram_service=None,
    ):
        self._soul_dir = soul_data_dir
        self._context = context_service
        self._groq = groq_service
        self._goals = goal_service
        self._screen = screen_service
        self._reminders = reminder_service
        self._telegram = telegram_service

        self._state_file = soul_data_dir / "proactive_state.json"
        self._state: Dict = {}

        self._pending: List[Dict] = []
        self._lock = threading.Lock()

        self._running = False
        self._thread: Optional[threading.Thread] = None

        self._last_window_key = ""
        self._last_screen_nudge_ts = 0

        self._load_state()
        logger.info(
            "ProactiveService initialized (tick=%d min, screen=%s)",
            TICK_INTERVAL_SEC // 60,
            "enabled" if screen_service else "disabled",
        )

    def _load_state(self):
        if self._state_file.exists():
            try:
                with open(self._state_file, "r", encoding="utf-8") as f:
                    self._state = json.load(f)
                    return
            except Exception:
                pass
        self._state = {
            "last_triggered_ts": 0,
            "trigger_count": 0,
            "history": [],
            "last_inactivity_nudge_ts": 0,
            "last_inactivity_bucket_h": 0,
        }
        self._save_state()

    def _save_state(self):
        try:
            self._soul_dir.mkdir(parents=True, exist_ok=True)
            with open(self._state_file, "w", encoding="utf-8") as f:
                json.dump(self._state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning("ProactiveService save failed: %s", e)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="proactive-svc")
        self._thread.start()
        logger.info("ProactiveService started")

    def stop(self):
        self._running = False

    def _loop(self):
        for _ in range(12):
            if not self._running:
                return
            time.sleep(5)

        tick_count = 0
        while self._running:
            tick_count += 1

            if SCREEN_NUDGE_ENABLED and self._screen:
                try:
                    self._tick_screen()
                except Exception as e:
                    logger.debug("Proactive screen tick error: %s", e)

            if tick_count % 40 == 0:
                try:
                    self._tick()
                except Exception as e:
                    logger.warning("Proactive tick error: %s", e)
                try:
                    self._tick_goals()
                except Exception as e:
                    logger.debug("Proactive goal tick error: %s", e)

            for _ in range(max(1, SCREEN_POLL_INTERVAL_SEC // 5)):
                if not self._running:
                    return
                time.sleep(5)

    def _tick(self):
        now = datetime.now()
        hour = now.hour

        if hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END:
            return

        elapsed = time.time() - self._state.get("last_triggered_ts", 0)
        if elapsed < MIN_COOLDOWN_SEC:
            return

        inactivity = self._build_inactivity_nudge()
        if inactivity:
            self._deliver(inactivity, now, reason="inactivity")
            return

        patterns = self._context.get_full_state()
        total_sessions = sum(patterns.get("time_distribution", {}).values()) or 0
        if total_sessions < MIN_SESSIONS_REQUIRED:
            return

        interaction_times = patterns.get("interaction_times", [])
        if interaction_times:
            try:
                last_ts = datetime.fromisoformat(interaction_times[-1])
                if last_ts.tzinfo is None:
                    last_ts = last_ts.replace(tzinfo=timezone.utc)
                gap_sec = (datetime.now(timezone.utc) - last_ts).total_seconds()
                if gap_sec < RECENT_ACTIVITY_SEC:
                    return
            except Exception:
                pass

        time_dist = patterns.get("time_distribution", {})
        current_period = self._context._get_time_period(hour)
        period_ratio = time_dist.get(current_period, 0) / total_sessions

        insights = self._context.get_pattern_insights() if hasattr(self._context, "get_pattern_insights") else {}
        behavior = self._detect_behavior_patterns(patterns, insights, now)

        if period_ratio < PATTERN_THRESHOLD and not behavior.get("strong_weekday_pattern"):
            return

        topics_now = self._topics_for_period(patterns.get("last_topics", []), current_period)
        message = self._generate_suggestion(patterns, now, current_period, topics_now, behavior)
        if not message:
            return

        self._deliver(message, now, reason="pattern")

    def _topics_for_period(self, all_topics: List[Dict], target_period: str) -> List[str]:
        from app.services.context_awareness_service import TIME_PERIODS

        start_h, end_h, _ = TIME_PERIODS.get(target_period, (0, 24, ""))
        matching = []
        for entry in all_topics:
            try:
                ts = datetime.fromisoformat(str(entry.get("timestamp", "")))
                h = ts.hour
                if start_h <= h < end_h:
                    matching.append(entry.get("topic", "").strip())
            except Exception:
                continue

        seen, result = set(), []
        for t in reversed(matching):
            key = t[:30].lower()
            if key not in seen:
                seen.add(key)
                result.append(t)
            if len(result) >= 5:
                break
        return result

    def _detect_behavior_patterns(self, patterns: Dict, insights: Dict, now: datetime) -> Dict:
        result: Dict[str, object] = {}
        daily_counts = patterns.get("daily_counts", {}) or {}

        today_wd = now.weekday()
        weekday_total = 0
        weekday_active = 0
        for d, count in daily_counts.items():
            try:
                dt = datetime.strptime(d, "%Y-%m-%d")
                if dt.weekday() == today_wd:
                    weekday_total += 1
                    if count > 0:
                        weekday_active += 1
            except Exception:
                continue
        if weekday_total >= 3:
            ratio = weekday_active / weekday_total
            result["weekday_activity_ratio"] = round(ratio, 2)
            result["strong_weekday_pattern"] = ratio >= 0.65
        else:
            result["strong_weekday_pattern"] = False

        if isinstance(insights, dict):
            if insights.get("favorite_period"):
                result["favorite_period"] = insights.get("favorite_period")
            if insights.get("avg_msgs_per_active_day"):
                result["avg_msgs_per_active_day"] = insights.get("avg_msgs_per_active_day")
        return result

    def _build_inactivity_nudge(self) -> Optional[str]:
        patterns = self._context.get_full_state()
        interaction_times = patterns.get("interaction_times", [])
        if not interaction_times:
            return None

        try:
            last_ts = datetime.fromisoformat(interaction_times[-1])
            if last_ts.tzinfo is None:
                last_ts = last_ts.replace(tzinfo=timezone.utc)
            gap_hours = (datetime.now(timezone.utc) - last_ts).total_seconds() / 3600
        except Exception:
            return None

        bucket = 0
        if gap_hours >= 72:
            bucket = 72
        elif gap_hours >= 48:
            bucket = 48
        elif gap_hours >= 24:
            bucket = 24
        if bucket == 0:
            return None

        last_bucket = int(self._state.get("last_inactivity_bucket_h", 0) or 0)
        last_nudge_ts = float(self._state.get("last_inactivity_nudge_ts", 0) or 0)
        if bucket <= last_bucket and (time.time() - last_nudge_ts) < 24 * 3600:
            return None

        self._state["last_inactivity_nudge_ts"] = time.time()
        self._state["last_inactivity_bucket_h"] = bucket

        days = int(gap_hours // 24)
        if days <= 1:
            return "It has been a little quiet since we last spoke. I can help you pick the next high-impact task for today."
        if days <= 2:
            return "It has been about two days since our last session. I can give you a quick reset plan to regain momentum."
        return "It has been a few days since we checked in. I can generate a concise catch-up with priorities, reminders, and pending goals."

    def _generate_suggestion(self, patterns: Dict, now: datetime, period: str, topics: List[str], behavior: Optional[Dict] = None) -> Optional[str]:
        try:
            time_dist = patterns.get("time_distribution", {})
            total = sum(time_dist.values()) or 1
            top_periods = sorted(time_dist, key=time_dist.get, reverse=True)[:3]
            top_periods_str = ", ".join(
                f"{p.replace('_', ' ')} ({round(time_dist.get(p, 0)/total*100)}%)" for p in top_periods
            )

            topics_str = "\n".join(f"- {t}" for t in topics) if topics else "No strong topic pattern yet."
            day_name = now.strftime("%A")
            time_str = now.strftime("%I:%M %p")
            behavior = behavior or {}
            behavior_block = "\n".join(f"- {k}: {v}" for k, v in behavior.items()) or "- none"

            system = (
                f"You are {ASSISTANT_NAME}, a proactive AI assistant. "
                "You speak first and the user did NOT send a message. "
                "Write one short, friendly, useful opening message based on the user's habits. "
                "Rules: max 2 sentences, no questions, natural tone, not robotic."
            )

            user_prompt = (
                f"Current time: {time_str} on {day_name}.\n"
                f"User's most active periods: {top_periods_str}.\n"
                f"Topics they usually discuss at this time:\n{topics_str}\n\n"
                f"Behavior insights:\n{behavior_block}\n\n"
                "Generate a single proactive check-in or helpful suggestion for now."
            )

            text = self._groq.background_completion(system=system, user=user_prompt, model_task="fast").strip()
            if 5 < len(text) < 300:
                return text
        except Exception as e:
            logger.warning("Proactive generation failed: %s", e)
        return None

    def _deliver(self, message: str, now: datetime, reason: str = "pattern"):
        entry = {"message": message, "timestamp": now.isoformat(), "type": "proactive", "reason": reason}
        with self._lock:
            self._pending.append(entry)

        self._state["last_triggered_ts"] = time.time()
        self._state["trigger_count"] = self._state.get("trigger_count", 0) + 1
        history = self._state.get("history", [])
        history.append({"message": message, "timestamp": now.isoformat(), "reason": reason})
        self._state["history"] = history[-20:]
        self._save_state()

        self._send_telegram(message)

    def _send_telegram(self, message: str):
        if self._telegram:
            try:
                self._telegram.send_message(f"<b>{ASSISTANT_NAME}</b>\n\n{message}")
            except Exception as e:
                logger.warning("Proactive telegram send failed: %s", e)

    def pop_pending(self) -> List[Dict]:
        with self._lock:
            msgs = list(self._pending)
            self._pending.clear()
        return msgs

    def trigger_now(self, reason: str = "manual") -> Optional[str]:
        patterns = self._context.get_full_state()
        now = datetime.now()
        period = self._context._get_time_period(now.hour)
        topics = self._topics_for_period(patterns.get("last_topics", []), period)
        insights = self._context.get_pattern_insights() if hasattr(self._context, "get_pattern_insights") else {}
        behavior = self._detect_behavior_patterns(patterns, insights, now)
        message = self._generate_suggestion(patterns, now, period, topics, behavior)
        if message:
            self._deliver(message, now, reason=reason)
        return message

    def get_history(self) -> List[Dict]:
        return self._state.get("history", [])

    def _tick_goals(self):
        if not self._goals:
            return
        now = datetime.now()
        hour = now.hour
        if hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END:
            return

        goals_to_nudge = self._goals.get_goals_needing_nudge(cooldown_hours=18)
        if not goals_to_nudge:
            return

        for goal in goals_to_nudge[:2]:
            remaining = goal.days_remaining
            urgency = getattr(goal, "urgency_score", 0)

            if goal.is_overdue:
                msg = f"Your goal '{goal.title}' is overdue and currently {goal.progress}% complete. I can help you recover it with a short action plan."
            elif urgency >= 80:
                msg = f"High-priority goal alert: '{goal.title}' is at {goal.progress}% and needs attention soon. I can break the next steps into a quick sprint."
            elif remaining is not None and remaining <= 3:
                msg = f"'{goal.title}' is due in {remaining} day{'s' if remaining != 1 else ''} and is {goal.progress}% complete. Let's lock in the final steps."
            elif remaining is not None and remaining <= 7:
                msg = f"One week left for '{goal.title}' ({goal.progress}% complete). I can map the remaining milestones for you."
            else:
                msg = f"Progress check: '{goal.title}' is currently {goal.progress}% complete. I can suggest the highest-impact next milestone."

            self._deliver(msg, now, reason="goal")
            self._goals.mark_nudged(goal.id)
            self._maybe_create_smart_goal_reminder(goal)
            logger.info("Proactive goal nudge for '%s'", goal.title)

    def _maybe_create_smart_goal_reminder(self, goal):
        if not self._reminders:
            return
        score = getattr(goal, "urgency_score", 0)
        if score < 60:
            return

        now = datetime.now()
        key = f"goal:{goal.id}:{now.strftime('%Y-%m-%d')}"
        when = "in 2 hours" if score >= 85 else ("in 4 hours" if score >= 70 else "tomorrow at 9am")
        message = f"Goal checkpoint: '{goal.title}' is still pending ({goal.progress}%)."
        try:
            self._reminders.add_smart(message, when, smart_key=key)
        except Exception as e:
            logger.debug("Smart reminder creation failed: %s", e)

    def _tick_screen(self):
        if not self._screen:
            return

        now = datetime.now()
        hour = now.hour
        if hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END:
            return

        elapsed = time.time() - self._last_screen_nudge_ts
        if elapsed < SCREEN_NUDGE_COOLDOWN_SEC:
            return

        result = self._screen.get_active_window()
        if result.get("status") != "ok":
            return

        process_name = result.get("process_name", "").lower()
        window_title = result.get("title", "")
        window_key = f"{process_name}|{window_title[:30]}"
        if window_key == self._last_window_key:
            return
        self._last_window_key = window_key

        message = self._get_screen_nudge(process_name)
        if not message:
            return

        self._deliver(message, now, reason="screen")
        self._last_screen_nudge_ts = time.time()

    def _get_screen_nudge(self, process_name: str) -> Optional[str]:
        for key, templates in SCREEN_NUDGE_TEMPLATES.items():
            if key in process_name:
                return random.choice(templates)
        return None

    def get_status(self) -> Dict:
        elapsed = time.time() - self._state.get("last_triggered_ts", 0)
        return {
            "running": self._running,
            "trigger_count": self._state.get("trigger_count", 0),
            "last_triggered_h": round(elapsed / 3600, 1),
            "pending_count": len(self._pending),
            "next_check_min": TICK_INTERVAL_SEC // 60,
            "cooldown_h": MIN_COOLDOWN_SEC // 3600,
            "quiet_hours": f"{QUIET_HOUR_START}:00 - {QUIET_HOUR_END:02d}:00",
            "last_inactivity_bucket_h": self._state.get("last_inactivity_bucket_h", 0),
        }

    def get_intelligence_snapshot(self) -> Dict:
        """
        Consolidated proactive intelligence state for dashboards/API clients:
        - behavior pattern insights
        - inactivity signal
        - urgent goals
        - reminder overview
        """
        now_utc = datetime.now(timezone.utc)

        patterns = {}
        try:
            if hasattr(self._context, "get_pattern_insights"):
                patterns = self._context.get_pattern_insights() or {}
            else:
                patterns = {}
        except Exception as e:
            patterns = {"error": str(e)}

        inactivity_hours = patterns.get("last_interaction_hours")
        inactivity_bucket = 0
        try:
            if inactivity_hours is not None:
                h = float(inactivity_hours)
                if h >= 72:
                    inactivity_bucket = 72
                elif h >= 48:
                    inactivity_bucket = 48
                elif h >= 24:
                    inactivity_bucket = 24
        except Exception:
            inactivity_bucket = 0

        urgent_goals = []
        try:
            if self._goals:
                active = self._goals.list_goals(status="active")
                urgent_goals = sorted(active, key=lambda g: g.get("urgency_score", 0), reverse=True)[:5]
        except Exception as e:
            urgent_goals = [{"error": str(e)}]

        reminders = {"total_pending": 0, "smart_pending": 0, "next_smart": []}
        try:
            if self._reminders:
                pending = self._reminders.get_all()
                smart = [r for r in pending if r.get("smart_key")]
                reminders = {
                    "total_pending": len(pending),
                    "smart_pending": len(smart),
                    "next_smart": smart[:5],
                }
        except Exception as e:
            reminders = {"error": str(e)}

        return {
            "timestamp_utc": now_utc.isoformat(),
            "service_status": self.get_status(),
            "patterns": patterns,
            "inactivity": {
                "hours_since_last_interaction": inactivity_hours,
                "bucket_hours": inactivity_bucket,
                "last_notified_bucket_hours": self._state.get("last_inactivity_bucket_h", 0),
            },
            "urgent_goals": urgent_goals,
            "reminders": reminders,
            "recent_proactive_history": self.get_history()[-10:],
        }

    # =====================================================================
    # EMAIL + CALENDAR PROACTIVE CHECKS
    # =====================================================================
    
    def get_email_calendar_context(self) -> str:
        """
        Get email/calendar context for LLM.
        Call this before generating response to add proactive suggestions.
        """
        context_parts = []
        
        # Check calendar for tomorrow
        try:
            from app.connectors.registry import ConnectorRegistry
            registry = ConnectorRegistry()
            calendar = registry.get("calendar")
            
            if calendar:
                from datetime import datetime, timedelta, timezone
                tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
                tomorrow_start = tomorrow.replace(hour=0, minute=0, second=0)
                tomorrow_end = tomorrow.replace(hour=23, minute=59, second=59)
                
                result = calendar.upcoming_events(
                    calendar_id="primary",
                    time_min=tomorrow_start.isoformat(),
                    time_max=tomorrow_end.isoformat(),
                    max_results=50
                )
                
                if result.success:
                    events = result.data.get("items", []) if result.data else []
                    count = len(events)
                    if count >= 5:
                        context_parts.append(f"- You have {count} meetings tomorrow (busy day!)")
        except Exception as e:
            logger.debug(f"Calendar check failed: {e}")
        
        # Check for important emails
        try:
            registry = ConnectorRegistry()
            gmail = registry.get("gmail")
            
            if gmail:
                result = gmail.search_emails(query="is:important is:unread", max_results=3)
                if result.success:
                    emails = result.data.get("messages", []) if result.data else []
                    count = len(emails)
                    if count >= 1:
                        first = emails[0] if emails else {}
                        subject = first.get("subject", "...")
                        context_parts.append(f"- {count} important unread email(s): '{subject[:50]}...'")
        except Exception as e:
            logger.debug(f"Email check failed: {e}")
        
        if context_parts:
            return "\n=== CONTEXT ===\n" + "\n".join(context_parts) + "\n===============\n"
        return ""
