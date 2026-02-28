"""
GOAL TRACKING SYSTEM — Persistent Goals, Milestones, Progress
==============================================================
"I want to learn Python by June" → Jarvis creates a goal with milestones,
tracks progress, nudges you proactively, and adjusts the plan.

Features:
  - Create goals with title, description, deadline, milestones
  - Track progress (0-100%) with milestone completion
  - Jarvis can create/update goals via the agent pipeline
  - Proactive nudges when goals are falling behind
  - Available as a tool in tool_executor for natural language goal management
"""

import json
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("J.A.R.V.I.S")


class Milestone:
    def __init__(self, **kw):
        self.id: str          = kw.get("id", str(uuid.uuid4())[:8])
        self.title: str       = kw.get("title", "")
        self.done: bool       = kw.get("done", False)
        self.completed_at: Optional[float] = kw.get("completed_at", None)

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "done": self.done,
                "completed_at": self.completed_at}

    @classmethod
    def from_dict(cls, d: dict) -> "Milestone":
        return cls(**d)


class Goal:
    def __init__(self, **kw):
        self.id: str            = kw.get("id", str(uuid.uuid4())[:8])
        self.title: str         = kw.get("title", "")
        self.description: str   = kw.get("description", "")
        self.created_at: float  = kw.get("created_at", time.time())
        self.deadline: Optional[str] = kw.get("deadline", None)  # "YYYY-MM-DD" or None
        self.status: str        = kw.get("status", "active")  # active, completed, abandoned
        self.progress: int      = kw.get("progress", 0)  # 0-100
        self.milestones: List[Milestone] = [
            Milestone.from_dict(m) if isinstance(m, dict) else m
            for m in kw.get("milestones", [])
        ]
        self.notes: List[Dict]  = kw.get("notes", [])  # [{text, timestamp}]
        self.last_nudge: float  = kw.get("last_nudge", 0)
        self.last_progress_at: float = kw.get("last_progress_at", self.created_at)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "description": self.description,
            "created_at": self.created_at, "deadline": self.deadline,
            "status": self.status, "progress": self.progress,
            "milestones": [m.to_dict() for m in self.milestones],
            "notes": self.notes, "last_nudge": self.last_nudge,
            "last_progress_at": self.last_progress_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Goal":
        return cls(**d)

    def recalc_progress(self):
        if not self.milestones:
            return
        previous = self.progress
        done = sum(1 for m in self.milestones if m.done)
        self.progress = int((done / len(self.milestones)) * 100)
        if self.progress > previous:
            self.last_progress_at = time.time()
        if self.progress >= 100:
            self.status = "completed"

    @property
    def days_remaining(self) -> Optional[int]:
        if not self.deadline:
            return None
        try:
            dl = datetime.strptime(self.deadline, "%Y-%m-%d")
            return (dl - datetime.now()).days
        except Exception:
            return None

    @property
    def is_overdue(self) -> bool:
        remaining = self.days_remaining
        return remaining is not None and remaining < 0 and self.status == "active"

    @property
    def urgency_score(self) -> int:
        """
        0-100 urgency score.
        Higher = more urgent follow-up (deadline risk, low progress, stagnation).
        """
        if self.status != "active":
            return 0

        score = 0.0
        remaining = self.days_remaining
        now_ts = time.time()
        age_days = max(0, int((now_ts - self.created_at) / 86400))
        stagnation_days = max(0, int((now_ts - (self.last_progress_at or self.created_at)) / 86400))

        # Deadline pressure
        if self.is_overdue:
            overdue_days = abs(remaining or 0)
            score += 100 + min(60, overdue_days * 8)
        elif remaining is not None:
            if remaining <= 1:
                score += 90
            elif remaining <= 3:
                score += 75
            elif remaining <= 7:
                score += 60
            elif remaining <= 14:
                score += 40
            elif remaining <= 30:
                score += 20

        # Lower progress increases urgency
        score += (100 - max(0, min(100, self.progress))) * 0.35

        # Older goals with little progress need attention
        if age_days > 7 and self.progress < 60:
            score += min(20, (age_days - 7) * 1.5)

        # Stagnation: no progress update for days
        if stagnation_days > 3 and self.progress < 100:
            score += min(25, (stagnation_days - 3) * 4)

        return int(max(0, min(100, round(score))))

    @property
    def urgency_label(self) -> str:
        score = self.urgency_score
        if score >= 80:
            return "critical"
        if score >= 60:
            return "high"
        if score >= 35:
            return "medium"
        return "low"


class GoalService:
    """Persistent goal management with milestones and progress tracking."""

    def __init__(self, soul_data_dir: Path):
        self._dir = soul_data_dir
        self._file = soul_data_dir / "goals.json"
        self._goals: List[Goal] = []
        self._load()
        logger.info("GoalService loaded (%d goals)", len(self._goals))

    def _load(self):
        if self._file.exists():
            try:
                with open(self._file, "r", encoding="utf-8") as f:
                    self._goals = [Goal.from_dict(g) for g in json.load(f)]
                return
            except Exception as e:
                logger.warning("Failed to load goals: %s", e)
        self._goals = []

    def _save(self):
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            with open(self._file, "w", encoding="utf-8") as f:
                json.dump([g.to_dict() for g in self._goals], f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error("Failed to save goals: %s", e)

    # ── CRUD ───────────────────────────────────────────────────────────

    def create_goal(
        self,
        title: str,
        description: str = "",
        deadline: Optional[str] = None,
        milestones: Optional[List[str]] = None,
    ) -> Goal:
        goal = Goal(
            title=title.strip(),
            description=description.strip(),
            deadline=deadline,
            milestones=[Milestone(title=m.strip()) for m in (milestones or [])],
        )
        self._goals.append(goal)
        self._save()
        logger.info("Created goal: %s (%d milestones)", title, len(goal.milestones))
        return goal

    def update_goal(self, goal_id: str, **updates) -> Optional[Goal]:
        goal = self._find(goal_id)
        if not goal:
            return None
        for key in ("title", "description", "deadline", "status", "progress"):
            if key in updates:
                setattr(goal, key, updates[key])
        if "milestones" in updates and isinstance(updates["milestones"], list):
            goal.milestones = [
                Milestone(title=m) if isinstance(m, str) else Milestone.from_dict(m)
                for m in updates["milestones"]
            ]
        goal.recalc_progress()
        self._save()
        return goal

    def delete_goal(self, goal_id: str) -> bool:
        before = len(self._goals)
        self._goals = [g for g in self._goals if g.id != goal_id]
        if len(self._goals) < before:
            self._save()
            return True
        return False

    def complete_milestone(self, goal_id: str, milestone_id: str) -> Optional[Goal]:
        goal = self._find(goal_id)
        if not goal:
            return None
        for m in goal.milestones:
            if m.id == milestone_id:
                m.done = True
                m.completed_at = time.time()
                break
        goal.recalc_progress()
        self._save()
        return goal

    def add_note(self, goal_id: str, text: str) -> Optional[Goal]:
        goal = self._find(goal_id)
        if not goal:
            return None
        goal.notes.append({"text": text.strip(), "timestamp": time.time()})
        if len(goal.notes) > 50:
            goal.notes = goal.notes[-50:]
        self._save()
        return goal

    def complete_milestone_by_title(self, goal_id: str, milestone_title: str) -> Optional[Goal]:
        """Fuzzy-match a milestone by title and mark it done."""
        goal = self._find(goal_id)
        if not goal:
            return None
        needle = milestone_title.lower().strip()
        for m in goal.milestones:
            if m.done:
                continue
            if needle in m.title.lower() or m.title.lower() in needle:
                m.done = True
                m.completed_at = time.time()
                goal.recalc_progress()
                self._save()
                logger.info("Auto-completed milestone '%s' on goal '%s' (%d%%)",
                            m.title, goal.title, goal.progress)
                return goal
        return None

    def detect_goal_updates(self, text: str) -> List[Dict]:
        """Scan text for references to active goals/milestones. Returns update actions."""
        active = [g for g in self._goals if g.status == "active"]
        if not active:
            return []
        updates = []
        text_lower = text.lower()
        for g in active:
            for m in g.milestones:
                if m.done:
                    continue
                words = [w for w in m.title.lower().split() if len(w) > 3]
                if not words:
                    continue
                match_count = sum(1 for w in words if w in text_lower)
                if match_count >= max(1, len(words) // 2):
                    updates.append({
                        "goal_id": g.id, "goal_title": g.title,
                        "milestone_id": m.id, "milestone_title": m.title,
                    })
        return updates

    # ── Queries ────────────────────────────────────────────────────────

    def list_goals(self, status: Optional[str] = None) -> List[Dict]:
        goals = self._goals
        if status:
            goals = [g for g in goals if g.status == status]
        return [self._enrich(g) for g in goals]

    def get_goal(self, goal_id: str) -> Optional[Dict]:
        goal = self._find(goal_id)
        return self._enrich(goal) if goal else None

    def get_active_goals_summary(self) -> str:
        """Context string for the LLM prompt — active goals at a glance."""
        active = [g for g in self._goals if g.status == "active"]
        if not active:
            return ""
        lines = ["Active goals:"]
        for g in active:
            remaining = g.days_remaining
            deadline_str = f" (due {g.deadline}, {remaining}d left)" if remaining is not None else ""
            status_icon = "⚠️" if g.is_overdue else "📌"
            lines.append(f"  {status_icon} {g.title} — {g.progress}% done{deadline_str}")
        return "\n".join(lines)

    def get_goals_needing_nudge(self, cooldown_hours: int = 24) -> List[Goal]:
        """Return active goals that haven't been nudged recently and need attention."""
        now = time.time()
        cooldown_sec = cooldown_hours * 3600
        results = []
        for g in self._goals:
            if g.status != "active":
                continue
            if now - g.last_nudge < cooldown_sec:
                continue
            if g.urgency_score >= 45:
                results.append(g)
        results.sort(key=lambda x: x.urgency_score, reverse=True)
        return results

    def mark_nudged(self, goal_id: str):
        goal = self._find(goal_id)
        if goal:
            goal.last_nudge = time.time()
            self._save()

    # ── Helpers ─────────────────────────────────────────────────────────

    def _find(self, goal_id: str) -> Optional[Goal]:
        for g in self._goals:
            if g.id == goal_id:
                return g
        return None

    @staticmethod
    def _enrich(goal: Goal) -> Dict:
        d = goal.to_dict()
        d["days_remaining"] = goal.days_remaining
        d["is_overdue"] = goal.is_overdue
        d["urgency_score"] = goal.urgency_score
        d["urgency_label"] = goal.urgency_label
        d["stagnation_days"] = max(0, int((time.time() - (goal.last_progress_at or goal.created_at)) / 86400))
        d["created_human"] = datetime.fromtimestamp(goal.created_at).strftime("%b %d, %Y")
        return d
