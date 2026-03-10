"""
Reminder Service
================
Stores and fires scheduled reminders.

- Natural language time parsing (no extra deps): "in 10 minutes", "at 7pm",
  "tomorrow at 9am", "every day at 8am", ISO strings.
- Background daemon thread fires reminders and queues them for the frontend.
- Persists to database/reminders.json so reminders survive server restarts.
"""

import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")


def _normalize_datetime(value: datetime) -> datetime:
    """
    Convert offset-aware datetimes to local naive datetimes so scheduler comparisons
    stay consistent with datetime.now().
    """
    if value.tzinfo is None or value.utcoffset() is None:
        return value
    return value.astimezone().replace(tzinfo=None)

# ──────────────────────────────────────────────────────────────────
# Natural-language time parser
# ──────────────────────────────────────────────────────────────────
_UNIT_SECONDS = {
    "second": 1, "seconds": 1, "sec": 1, "secs": 1,
    "minute": 60, "minutes": 60, "min": 60, "mins": 60,
    "hour": 3600, "hours": 3600, "hr": 3600, "hrs": 3600,
    "day": 86400, "days": 86400,
    "week": 604800, "weeks": 604800,
}
_REPEAT_ALIASES = {
    "daily": "daily", "every day": "daily", "each day": "daily",
    "hourly": "hourly", "every hour": "hourly",
    "weekly": "weekly", "every week": "weekly",
}

# Pattern: "every N minutes/hours/days" → repeat interval in seconds
_EVERY_N_PATTERN = re.compile(r"every\s+(\d+(?:\.\d+)?)\s+(\w+)")
_WEEKDAY_INDEX = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def parse_reminder_time(when: str) -> tuple[Optional[datetime], Optional[str]]:
    """
    Parse a natural-language or ISO time string.

    Returns (scheduled_at: datetime | None, repeat: str | None).
    repeat can be "daily", "hourly", "weekly", "every_Xs" (custom interval), or None.

    Examples:
        "in 10 minutes"            → (now+10m, None)
        "at 7pm"                   → (today 19:00, None)
        "tomorrow at 9am"          → (tomorrow 09:00, None)
        "every day at 8am"         → (today/tomorrow 08:00, "daily")
        "every hour"               → (now+1h, "hourly")
        "every 30 minutes"         → (now+30m, "every_1800s")
        "every 2 hours"            → (now+2h, "every_7200s")
        "2026-03-01T08:00"         → (datetime(...), None)
    """
    w = when.strip().lower()
    now = datetime.now()
    repeat = None

    # Parse "Start: ... End: ..." style outputs from parse_datetime tool.
    m_start = re.search(r"start\s*:\s*([0-9t:\-\.z\+\s]+)", w, re.IGNORECASE)
    if m_start:
        w = m_start.group(1).strip()

    # "every N unit" — custom repeating interval (check BEFORE _REPEAT_ALIASES)
    m_every = _EVERY_N_PATTERN.match(w) 
    if m_every:
        amount = float(m_every.group(1))
        unit = m_every.group(2).lower()
        secs = _UNIT_SECONDS.get(unit)
        if secs:
            interval_secs = int(amount * secs)
            repeat = f"every_{interval_secs}s"
            return _normalize_datetime(now + timedelta(seconds=interval_secs)), repeat

    # Detect named repeat prefix (daily / hourly / weekly)
    for phrase, rep in _REPEAT_ALIASES.items():
        if phrase in w:
            repeat = rep
            w = w.replace(phrase, "").strip()
            break

    # Weekday support:
    # - "every monday at 9am" => weekly repeat
    # - "monday at 9am" => one-time next Monday
    weekday_in_text = None
    for day_name in _WEEKDAY_INDEX:
        if day_name in w:
            weekday_in_text = day_name
            break
    if weekday_in_text and repeat is None and when.strip().lower().startswith("every "):
        repeat = "weekly"

    # "in N unit" or "N unit from now" or "after N unit"
    m = re.match(r"(?:in\s+)?(\d+(?:\.\d+)?)\s+(\w+?)(?:\s+from\s+now|\s+later)?$", w)
    if not m:
        m = re.match(r"after\s+(\d+(?:\.\d+)?)\s+(\w+)", w)
    if m:
        amount = float(m.group(1))
        unit = m.group(2).lower()
        secs = _UNIT_SECONDS.get(unit)
        if secs:
            return _normalize_datetime(now + timedelta(seconds=amount * secs)), repeat

    # "at HH:MM" or "at H:MMam/pm" or "at Ham/pm"
    m = re.search(r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", w)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        meridiem = m.group(3)
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0

        base = now
        if weekday_in_text:
            day_target = _WEEKDAY_INDEX[weekday_in_text]
            days_ahead = (day_target - now.weekday()) % 7
            base = now + timedelta(days=days_ahead)
        elif "tomorrow" in w:
            base = now + timedelta(days=1)

        target = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if weekday_in_text:
            if target <= now:
                target += timedelta(days=7)
        # If the time has already passed today (and no "tomorrow"), schedule for tomorrow
        elif target <= now and "tomorrow" not in w and repeat is None:
            target += timedelta(days=1)
        return _normalize_datetime(target), repeat

    # Bare "HH:MM" or "H:MM" with optional am/pm (no "at" prefix needed)
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", w)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2))
        meridiem = m.group(3)
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        base = now
        if weekday_in_text:
            day_target = _WEEKDAY_INDEX[weekday_in_text]
            days_ahead = (day_target - now.weekday()) % 7
            base = now + timedelta(days=days_ahead)
        elif "tomorrow" in w:
            base = now + timedelta(days=1)
        target = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if weekday_in_text:
            if target <= now:
                target += timedelta(days=7)
        elif target <= now and "tomorrow" not in w and repeat is None:
            target += timedelta(days=1)
        return _normalize_datetime(target), repeat

    # ISO / datetime string e.g. "2026-03-01 09:00"
    if w.endswith("z"):
        try:
            return _normalize_datetime(datetime.fromisoformat(w.replace("z", "+00:00"))), repeat
        except ValueError:
            pass
    try:
        # Supports "2026-03-01T08:00:00+00:00" and similar offset forms.
        return _normalize_datetime(datetime.fromisoformat(w)), repeat
    except ValueError:
        pass

    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return _normalize_datetime(datetime.strptime(w, fmt)), repeat
        except ValueError:
            pass

    # Weekday phrases (e.g. "monday 9am", "every monday at 9am")
    if weekday_in_text:
        day_target = _WEEKDAY_INDEX[weekday_in_text]
        m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", w)
        hour, minute = 9, 0
        if m:
            hour = int(m.group(1))
            minute = int(m.group(2) or 0)
            meridiem = m.group(3)
            if meridiem == "pm" and hour != 12:
                hour += 12
            elif meridiem == "am" and hour == 12:
                hour = 0

        days_ahead = (day_target - now.weekday()) % 7
        target = (now + timedelta(days=days_ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=7)
        return _normalize_datetime(target), repeat

    # Bare relative: "tomorrow" with no time → tomorrow at 09:00
    if "tomorrow" in w:
        return _normalize_datetime((now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)), repeat

    return None, repeat


# ──────────────────────────────────────────────────────────────────
# Reminder data model
# ──────────────────────────────────────────────────────────────────
class Reminder:
    __slots__ = ("id", "message", "scheduled_at", "repeat", "created_at", "status", "smart_key")

    def __init__(
        self,
        message: str,
        scheduled_at: datetime,
        repeat: Optional[str] = None,
        rid: Optional[str] = None,
        smart_key: Optional[str] = None,
    ):
        self.id           = rid or str(uuid.uuid4())[:8]
        self.message      = message
        self.scheduled_at = _normalize_datetime(scheduled_at)
        self.repeat       = repeat          # "daily" | "hourly" | "weekly" | None
        self.created_at   = _normalize_datetime(datetime.now())
        self.status       = "pending"       # "pending" | "fired"
        self.smart_key    = smart_key or ""

    def to_dict(self) -> dict:
        return {
            "id":           self.id,
            "message":      self.message,
            "scheduled_at": self.scheduled_at.isoformat(),
            "repeat":       self.repeat,
            "created_at":   self.created_at.isoformat(),
            "status":       self.status,
            "smart_key":    self.smart_key,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Reminder":
        if "message" not in d or "scheduled_at" not in d:
            raise ValueError(f"Reminder missing required keys: {d}")
        r = cls(
            message      = d["message"],
            scheduled_at = _normalize_datetime(datetime.fromisoformat(d["scheduled_at"])),
            repeat       = d.get("repeat"),
            rid          = d.get("id", str(uuid.uuid4())[:8]),
            smart_key    = d.get("smart_key", ""),
        )
        r.created_at = _normalize_datetime(datetime.fromisoformat(d.get("created_at", datetime.now().isoformat())))
        r.status     = d.get("status", "pending")
        return r


# ──────────────────────────────────────────────────────────────────
# Service
# ──────────────────────────────────────────────────────────────────
class ReminderService:
    """Thread-safe reminder scheduler with disk persistence."""

    CHECK_INTERVAL = 20  # seconds between scheduler ticks

    def __init__(self, persist_path: Path, telegram_service=None):
        self._path    = persist_path
        self._lock    = threading.Lock()
        self._reminders: Dict[str, Reminder] = {}
        self._fired_queue: List[dict] = []   # Reminders waiting to be delivered to frontend
        self.telegram_service = telegram_service
        self._load()
        self._start_scheduler()

    # ── Public API ────────────────────────────────────────────────

    def add(self, message: str, when_str: str) -> dict:
        """
        Create a new reminder.  `when_str` is natural language or ISO.
        Returns the reminder dict or an error dict.
        """
        scheduled_at, repeat = parse_reminder_time(when_str)
        if scheduled_at is None:
            return {"ok": False, "error": f"Could not parse time: '{when_str}'"}

        r = Reminder(message=message, scheduled_at=scheduled_at, repeat=repeat)
        with self._lock:
            self._reminders[r.id] = r
        self._save()
        logger.info("Reminder created: [%s] '%s' at %s (repeat=%s)", r.id, message, scheduled_at, repeat)
        return {"ok": True, "reminder": r.to_dict()}

    def add_smart(self, message: str, when_str: str, smart_key: str) -> dict:
        """
        Add a deduplicated system-generated reminder.
        If a pending reminder with same smart_key exists, returns existing reminder.
        """
        key = (smart_key or "").strip().lower()
        if not key:
            return self.add(message, when_str)

        with self._lock:
            for r in self._reminders.values():
                if r.status == "pending" and (r.smart_key or "").strip().lower() == key:
                    return {"ok": True, "reminder": r.to_dict(), "deduped": True}

        scheduled_at, repeat = parse_reminder_time(when_str)
        if scheduled_at is None:
            return {"ok": False, "error": f"Could not parse time: '{when_str}'"}

        r = Reminder(message=message, scheduled_at=scheduled_at, repeat=repeat, smart_key=key)
        with self._lock:
            self._reminders[r.id] = r
        self._save()
        logger.info("Smart reminder created: [%s] key=%s at %s", r.id, key, scheduled_at)
        return {"ok": True, "reminder": r.to_dict(), "deduped": False}

    def get_all(self) -> List[dict]:
        with self._lock:
            return sorted(
                [r.to_dict() for r in self._reminders.values() if r.status == "pending"],
                key=lambda x: x["scheduled_at"],
            )

    def delete(self, rid: str) -> bool:
        with self._lock:
            if rid in self._reminders:
                del self._reminders[rid]
                self._save()
                return True
        return False

    def pop_fired(self) -> List[dict]:
        """Return and clear any reminders that have fired since the last poll."""
        with self._lock:
            fired = list(self._fired_queue)
            self._fired_queue.clear()
        return fired

    # ── Scheduler ─────────────────────────────────────────────────

    def _start_scheduler(self):
        self._scheduler_thread = threading.Thread(target=self._run_scheduler, daemon=True, name="ReminderScheduler")
        self._scheduler_thread.start()
        logger.info("ReminderScheduler started (interval=%ds)", self.CHECK_INTERVAL)

    def _run_scheduler(self):
        while True:
            try:
                self._tick()
            except Exception as exc:
                logger.warning("ReminderScheduler tick error: %s", exc)
            time.sleep(self.CHECK_INTERVAL)

    def _tick(self):
        now = datetime.now()
        to_reschedule = []

        with self._lock:
            for r in list(self._reminders.values()):
                if r.status != "pending":
                    continue
                if r.scheduled_at <= now:
                    logger.info("Reminder fired: [%s] '%s'", r.id, r.message)
                    self._fired_queue.append(r.to_dict())
                    
                    if self.telegram_service:
                        telegram_msg = f"⏰ <b>REMINDER</b>\n\n{r.message}"
                        self.telegram_service.send_message(telegram_msg)
                    
                    if r.repeat:
                        to_reschedule.append(r)
                    else:
                        r.status = "fired"

        # Reschedule repeating reminders outside the lock
        for r in to_reschedule:
            if r.repeat and r.repeat.startswith("every_") and r.repeat.endswith("s"):
                try:
                    secs = int(r.repeat[6:-1])
                    delta = timedelta(seconds=secs)
                except ValueError:
                    delta = timedelta(days=1)
            else:
                delta = {"daily": timedelta(days=1), "hourly": timedelta(hours=1), "weekly": timedelta(weeks=1)}.get(r.repeat, timedelta(days=1))
            with self._lock:
                r.scheduled_at = r.scheduled_at + delta
                # Avoid scheduling in the past after a long downtime
                while r.scheduled_at <= datetime.now():
                    r.scheduled_at += delta

        if to_reschedule or any(r.status == "fired" for r in self._reminders.values()):
            self._save()

    # ── Persistence ───────────────────────────────────────────────

    def _save(self):
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump([r.to_dict() for r in self._reminders.values()], f, indent=2)
        except Exception as exc:
            logger.warning("ReminderService save failed: %s", exc)

    def _load(self):
        if not self._path.exists():
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            loaded = 0
            for d in data:
                r = Reminder.from_dict(d)
                # Drop old non-repeating fired reminders; keep pending and repeating
                if r.status == "fired" and not r.repeat:
                    continue
                self._reminders[r.id] = r
                loaded += 1
            logger.info("ReminderService loaded %d reminder(s)", loaded)
        except Exception as exc:
            logger.warning("ReminderService load failed: %s", exc)
