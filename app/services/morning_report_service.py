"""
MORNING REPORT SERVICE — Autonomous Daily Briefing
==================================================
Generates comprehensive morning reports including:
- Goal status analysis
- Conversation patterns from yesterday
- Learnings/improvements from self-learning service
- Stats and insights

Triggers on first login of the day or manual request.
"""

import json
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger("J.A.R.V.I.S")


class MorningReportService:
    """
    Autonomous morning report generator.
    - Tracks first login of the day
    - Generates comprehensive daily briefings
    - Sends via Telegram and saves to file
    """

    def __init__(
        self,
        goal_service,
        memory_service,
        self_learning_service,
        long_term_memory,
        telegram_service,
        database_dir: Path,
        context_awareness_service=None,
        reminder_service=None,
    ):
        self.goal_service = goal_service
        self.memory_service = memory_service
        self.self_learning = self_learning_service
        self.long_term_memory = long_term_memory
        self.telegram_service = telegram_service
        self.context_awareness = context_awareness_service
        self.reminder_service = reminder_service
        self._database_dir = database_dir
        self._findings_dir = database_dir / "findings"
        
        self._last_report_date: Optional[str] = None
        self._state_file = database_dir / "morning_report_state.json"
        self._load_state()
        
        self._findings_dir.mkdir(parents=True, exist_ok=True)

    def _load_state(self):
        if self._state_file.exists():
            try:
                with open(self._state_file, "r", encoding="utf-8") as f:
                    state = json.load(f)
                    self._last_report_date = state.get("last_report_date")
            except Exception as e:
                logger.warning("Failed to load morning report state: %s", e)
        logger.info("MorningReportService initialized (last report: %s)", self._last_report_date)

    def _save_state(self):
        try:
            self._database_dir.mkdir(parents=True, exist_ok=True)
            with open(self._state_file, "w", encoding="utf-8") as f:
                json.dump({"last_report_date": self._last_report_date}, f)
        except Exception as e:
            logger.error("Failed to save morning report state: %s", e)

    def _add_context_topic(self, report: Dict):
        """Add morning report to context awareness so the agent knows about it."""
        if not self.context_awareness:
            return
        
        try:
            goals = report.get("goals", {})
            goal_count = goals.get("total_active", 0)
            overdue_count = len(goals.get("overdue", []))
            
            conv = report.get("yesterday_conversations", {})
            conv_count = conv.get("conversation_count", 0)
            
            topic_text = f"Morning report sent: {goal_count} active goals, {overdue_count} overdue, {conv_count} conversations yesterday"
            
            self.context_awareness.add_topic("system", topic_text)
            logger.info("Added morning report to context awareness")
        except Exception as e:
            logger.warning("Failed to add context topic: %s", e)

    def is_first_login_today(self) -> bool:
        """Check if this is the first login of the day."""
        today = datetime.now().strftime("%Y-%m-%d")
        if self._last_report_date != today:
            return True
        return False

    def check_and_send_morning_report(self, force: bool = False) -> bool:
        """
        Check if first login of day and send morning report.
        Returns True if report was sent.
        """
        today = datetime.now().strftime("%Y-%m-%d")
        
        if not force and not self.is_first_login_today():
            logger.debug("Not first login today, skipping morning report")
            return False
        
        logger.info("Generating morning report for %s...", today)
        try:
            report = self.generate_full_report()
            
            markdown_path = self._findings_dir / f"morning_report_{today.replace('-', '')}.md"
            self._save_report_to_file(report, markdown_path)
            
            telegram_msg = self._generate_telegram_summary(report)
            if self.telegram_service:
                self.telegram_service.send_message(telegram_msg)
            
            self._last_report_date = today
            self._save_state()
            
            self._add_context_topic(report)
            
            logger.info("Morning report sent successfully")
            return True
            
        except Exception as e:
            logger.error("Failed to generate/send morning report: %s", e)
            return False

    def generate_full_report(self) -> Dict:
        """Generate comprehensive morning report."""
        now = datetime.now()
        yesterday = now - timedelta(days=1)
        
        report = {
            "date": now.strftime("%Y-%m-%d"),
            "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            "goals": self._analyze_goals(),
            "yesterday_conversations": self._analyze_yesterday_conversations(yesterday),
            "learnings": self._analyze_learnings(yesterday),
            "stats": self._analyze_stats(yesterday),
            "mood": self.memory_service.get_current_mood() if self.memory_service else "unknown",
            "patterns": self._analyze_patterns(),
            "smart_reminders": self._analyze_smart_reminders(),
            "overnight": self._analyze_overnight_run(),
        }
        
        return report

    def _analyze_goals(self) -> Dict:
        """Analyze current goal status."""
        try:
            active_goals = self.goal_service.list_goals(status="active")
            overdue = [g for g in active_goals if g.get("is_overdue")]
            on_track = [g for g in active_goals if not g.get("is_overdue") and g.get("progress", 0) < 50]
            near_deadline = [g for g in active_goals if g.get("days_remaining") is not None 
                           and 0 < g.get("days_remaining", 999) <= 7]
            high_urgency = sorted(active_goals, key=lambda g: g.get("urgency_score", 0), reverse=True)[:5]
            
            return {
                "total_active": len(active_goals),
                "overdue": overdue,
                "near_deadline": near_deadline,
                "high_urgency": high_urgency,
                "all_active": active_goals,
                "summary": self.goal_service.get_active_goals_summary() if self.goal_service else ""
            }
        except Exception as e:
            logger.error("Error analyzing goals: %s", e)
            return {"error": str(e)}

    def _analyze_yesterday_conversations(self, yesterday: datetime) -> Dict:
        """Analyze conversation patterns from yesterday."""
        try:
            if not self.long_term_memory:
                return {"error": "Long-term memory not available"}
            
            yesterday_start = yesterday.replace(hour=0, minute=0, second=0)
            yesterday_end = yesterday.replace(hour=23, minute=59, second=59)
            
            start_ts = yesterday_start.timestamp()
            end_ts = yesterday_end.timestamp()
            
            episodes = self.long_term_memory._episodes
            yesterday_episodes = [
                e for e in episodes 
                if start_ts <= e.timestamp <= end_ts
            ]
            
            total_messages = sum(e.message_count for e in yesterday_episodes)
            
            all_topics = []
            all_moods = []
            for e in yesterday_episodes:
                all_topics.extend(e.topics)
                all_moods.append(e.mood)
            
            from collections import Counter
            topic_counts = Counter(all_topics)
            mood_counts = Counter(all_moods)
            
            return {
                "conversation_count": len(yesterday_episodes),
                "total_messages": total_messages,
                "top_topics": topic_counts.most_common(5),
                "mood_breakdown": dict(mood_counts),
                "episodes": [
                    {
                        "summary": e.summary,
                        "time": e.time_str,
                        "topics": e.topics,
                        "mood": e.mood
                    }
                    for e in yesterday_episodes[:5]
                ]
            }
        except Exception as e:
            logger.error("Error analyzing yesterday conversations: %s", e)
            return {"error": str(e)}

    def _analyze_learnings(self, yesterday: datetime) -> Dict:
        """Analyze what Jarvis learned yesterday."""
        try:
            if not self.self_learning:
                return {"error": "Self-learning service not available"}
            
            journal = self.self_learning._journal
            yesterday_start = yesterday.replace(hour=0, minute=0, second=0)
            yesterday_ts = yesterday_start.timestamp()
            
            yesterday_learnings = [
                entry for entry in journal 
                if self._learning_entry_timestamp(entry) >= yesterday_ts
            ]
            
            facts_extracted = len(yesterday_learnings)
            
            categories = Counter(entry.get("category", "unknown") for entry in yesterday_learnings)
            
            return {
                "new_learnings_count": facts_extracted,
                "categories": dict(categories),
                "recent_learnings": yesterday_learnings[-5:] if yesterday_learnings else []
            }
        except Exception as e:
            logger.error("Error analyzing learnings: %s", e)
            return {"error": str(e)}

    def _learning_entry_timestamp(self, entry: Dict) -> float:
        """Normalize self-learning journal timestamps across legacy and current formats."""
        raw = entry.get("timestamp")
        if isinstance(raw, (int, float)):
            return float(raw)
        extracted_at = entry.get("extracted_at")
        if isinstance(extracted_at, str) and extracted_at:
            try:
                dt = datetime.fromisoformat(extracted_at)
                if dt.tzinfo is None:
                    return dt.timestamp()
                return dt.astimezone(timezone.utc).timestamp()
            except Exception:
                return 0.0
        return 0.0

    def _analyze_patterns(self) -> Dict:
        """Pattern + inactivity analysis for proactive intelligence."""
        try:
            if not self.context_awareness:
                return {"error": "Context awareness not available"}
            if hasattr(self.context_awareness, "get_pattern_insights"):
                return self.context_awareness.get_pattern_insights()
            return {"error": "Pattern insights method not available"}
        except Exception as e:
            logger.error("Error analyzing patterns: %s", e)
            return {"error": str(e)}

    def _analyze_smart_reminders(self) -> Dict:
        """Summary of pending smart reminders (system-generated reminders)."""
        try:
            if not self.reminder_service:
                return {"total_pending": 0, "smart_pending": 0, "next_smart": []}
            pending = self.reminder_service.get_all()
            smart = [r for r in pending if r.get("smart_key")]
            return {
                "total_pending": len(pending),
                "smart_pending": len(smart),
                "next_smart": smart[:5],
            }
        except Exception as e:
            logger.error("Error analyzing reminders: %s", e)
            return {"error": str(e)}

    def _analyze_stats(self, yesterday: datetime) -> Dict:
        """Analyze general stats for yesterday."""
        try:
            stats = {
                "date": yesterday.strftime("%Y-%m-%d"),
            }
            
            if self.long_term_memory:
                yesterday_start = yesterday.replace(hour=0, minute=0, second=0).timestamp()
                yesterday_end = yesterday.replace(hour=23, minute=59, second=59).timestamp()
                
                episodes = self.long_term_memory._episodes
                yesterday_episodes = [
                    e for e in episodes 
                    if yesterday_start <= e.timestamp <= yesterday_end
                ]
                
                stats["conversations_yesterday"] = len(yesterday_episodes)
                stats["messages_yesterday"] = sum(e.message_count for e in yesterday_episodes)
            
            return stats
        except Exception as e:
            logger.error("Error analyzing stats: %s", e)
            return {"error": str(e)}

    def _analyze_overnight_run(self) -> Dict:
        """Load the latest overnight self-improvement summary if present."""
        try:
            overnight_dir = self._database_dir / "overnight_runs"
            reports = sorted(overnight_dir.glob("*/report.json"), reverse=True)
            if not reports:
                return {"available": False}
            latest = json.loads(reports[0].read_text(encoding="utf-8"))
            return {
                "available": True,
                "run_id": latest.get("run_id"),
                "status": latest.get("status"),
                "summary": latest.get("summary", ""),
                "applied_changes": latest.get("applied_changes", []),
                "baseline_failed": latest.get("baseline_validation", {}).get("failed", 0),
                "candidate_failed": latest.get("validation_after", {}).get("failed", 0),
                "completed_at": latest.get("completed_at"),
            }
        except Exception as e:
            logger.error("Error analyzing overnight run: %s", e)
            return {"available": False, "error": str(e)}

    def _generate_telegram_summary(self, report: Dict) -> str:
        """Generate a concise Telegram-friendly summary."""
        lines = [
            "☀️ <b>Good Morning!</b>",
            "",
            "<b>📋 MORNING BRIEFING</b>",
            f"<i>Generated: {report['generated_at']}</i>",
            "",
        ]
        
        goals = report.get("goals", {})
        if goals.get("total_active", 0) > 0:
            lines.append(f"<b>🎯 GOALS</b>")
            lines.append(f"• Active: {goals['total_active']}")
            if goals.get("high_urgency"):
                top = goals["high_urgency"][0]
                lines.append(
                    f"• Highest urgency: {top.get('title', 'Unknown')} "
                    f"({top.get('urgency_score', 0)}/100)"
                )
            
            if goals.get("overdue"):
                lines.append(f"⚠️ Overdue: {len(goals['overdue'])}")
                for g in goals["overdue"][:3]:
                    lines.append(f"  - {g['title']}")
            
            if goals.get("near_deadline"):
                lines.append(f"⏰ Near deadline (7 days): {len(goals['near_deadline'])}")
                for g in goals["near_deadline"][:3]:
                    days = g.get("days_remaining", "?")
                    lines.append(f"  - {g['title']} ({days}d)")
            lines.append("")

        patterns = report.get("patterns", {})
        if patterns and not patterns.get("error"):
            lines.append("<b>🧭 PATTERN INTELLIGENCE</b>")
            fav = patterns.get("favorite_period")
            if fav:
                lines.append(f"• Favorite time: {str(fav).replace('_', ' ')}")
            gap = patterns.get("last_interaction_hours")
            if gap is not None:
                lines.append(f"• Inactivity gap: {gap}h")
            avg = patterns.get("avg_msgs_per_active_day")
            if avg is not None:
                lines.append(f"• Avg msgs/day: {avg}")
            lines.append("")

        smart = report.get("smart_reminders", {})
        if smart and not smart.get("error"):
            lines.append("<b>⏰ SMART REMINDERS</b>")
            lines.append(f"• Pending reminders: {smart.get('total_pending', 0)}")
            lines.append(f"• Smart reminders: {smart.get('smart_pending', 0)}")
            lines.append("")

        overnight = report.get("overnight", {})
        if overnight.get("available"):
            lines.append("<b>🌙 OVERNIGHT SELF-IMPROVEMENT</b>")
            lines.append(f"• Status: {overnight.get('status', 'unknown')}")
            lines.append(f"• Applied changes: {len(overnight.get('applied_changes', []))}")
            lines.append(f"• Baseline failed: {overnight.get('baseline_failed', 0)}")
            lines.append(f"• Candidate failed: {overnight.get('candidate_failed', 0)}")
            if overnight.get("summary"):
                lines.append(f"• {overnight.get('summary')}")
            lines.append("")
        
        conv = report.get("yesterday_conversations", {})
        if conv.get("conversation_count", 0) > 0:
            lines.append(f"<b>💬 YESTERDAY</b>")
            lines.append(f"• Conversations: {conv['conversation_count']}")
            lines.append(f"• Messages: {conv.get('total_messages', 0)}")
            
            if conv.get("top_topics"):
                topics = [t[0] for t in conv["top_topics"][:3]]
                lines.append(f"• Topics: {', '.join(topics)}")
            lines.append("")
        
        learnings = report.get("learnings", {})
        if learnings.get("new_learnings_count", 0) > 0:
            lines.append(f"<b>🧠 LEARNINGS</b>")
            lines.append(f"• New facts learned: {learnings['new_learnings_count']}")
            if learnings.get("categories"):
                cats = ", ".join(f"{k}({v})" for k, v in list(learnings["categories"].items())[:3])
                lines.append(f"• Categories: {cats}")
            lines.append("")
        
        lines.append("<i>Full report saved to database.</i>")
        
        return "\n".join(lines)

    def _save_report_to_file(self, report: Dict, path: Path):
        """Save detailed report to markdown file."""
        try:
            lines = [
                f"# Morning Report - {report['date']}",
                "",
                f"<i>Generated: {report['generated_at']}</i>",
                "",
                "---",
                "",
            ]
            
            goals = report.get("goals", {})
            lines.extend([
                "## 🎯 Goal Status",
                "",
                f"**Total Active Goals:** {goals.get('total_active', 0)}",
                "",
            ])
            
            if goals.get("overdue"):
                lines.append("### ⚠️ Overdue")
                for g in goals["overdue"]:
                    days = g.get("days_remaining", 0)
                    lines.append(f"- **{g['title']}** (overdue by {abs(days)} days)")
                    if g.get("description"):
                        lines.append(f"  - {g['description']}")
                lines.append("")
            
            if goals.get("near_deadline"):
                lines.append("### ⏰ Near Deadline (7 days)")
                for g in goals["near_deadline"]:
                    days = g.get("days_remaining", "?")
                    lines.append(f"- **{g['title']}** ({days} days remaining)")
                lines.append("")
            
            if goals.get("all_active"):
                lines.append("### All Active Goals")
                for g in goals["all_active"]:
                    progress = g.get("progress", 0)
                    status = "✅" if progress >= 100 else "📌"
                    days = g.get("days_remaining")
                    deadline = f" (due in {days}d)" if days else ""
                    urgency = g.get("urgency_score")
                    urgency_note = f" | urgency {urgency}/100" if urgency is not None else ""
                    lines.append(f"- {status} {g['title']} — {progress}%{deadline}{urgency_note}")
                lines.append("")
            
            lines.extend(["---", ""])
            
            conv = report.get("yesterday_conversations", {})
            if conv.get("conversation_count", 0) > 0:
                lines.extend([
                    "## 💬 Yesterday's Conversations",
                    "",
                    f"**Conversations:** {conv['conversation_count']}",
                    f"**Messages:** {conv.get('total_messages', 0)}",
                    "",
                ])
                
                if conv.get("top_topics"):
                    lines.append("### Top Topics")
                    for topic, count in conv["top_topics"][:5]:
                        lines.append(f"- {topic} ({count})")
                    lines.append("")
                
                if conv.get("episodes"):
                    lines.append("### Conversation Highlights")
                    for ep in conv["episodes"]:
                        lines.append(f"**{ep['time']}** — {ep['summary']}")
                        if ep.get("topics"):
                            lines.append(f"   Topics: {', '.join(ep['topics'])}")
                    lines.append("")
            
            lines.extend(["---", ""])
            
            learnings = report.get("learnings", {})
            if learnings.get("new_learnings_count", 0) > 0:
                lines.extend([
                    "## 🧠 What I Learned Yesterday",
                    "",
                    f"**New facts extracted:** {learnings['new_learnings_count']}",
                    "",
                ])
                
                if learnings.get("categories"):
                    lines.append("### By Category")
                    for cat, count in learnings["categories"].items():
                        lines.append(f"- {cat}: {count}")
                    lines.append("")

            patterns = report.get("patterns", {})
            if patterns and not patterns.get("error"):
                lines.extend(["---", "", "## 🧭 Pattern Intelligence", ""])
                if patterns.get("favorite_period"):
                    lines.append(f"- Favorite period: {str(patterns.get('favorite_period')).replace('_', ' ')}")
                if patterns.get("last_interaction_hours") is not None:
                    lines.append(f"- Inactivity gap: {patterns.get('last_interaction_hours')}h")
                if patterns.get("avg_msgs_per_active_day") is not None:
                    lines.append(f"- Avg messages per active day: {patterns.get('avg_msgs_per_active_day')}")
                if patterns.get("top_periods"):
                    lines.append("- Top periods:")
                    for p in patterns["top_periods"]:
                        lines.append(f"  - {p.get('period')}: {p.get('count')} ({round(p.get('ratio', 0)*100)}%)")
                lines.append("")

            smart = report.get("smart_reminders", {})
            if smart and not smart.get("error"):
                lines.extend(["---", "", "## ⏰ Smart Reminders", ""])
                lines.append(f"- Total pending: {smart.get('total_pending', 0)}")
                lines.append(f"- Smart pending: {smart.get('smart_pending', 0)}")
                for r in smart.get("next_smart", [])[:5]:
                    lines.append(f"  - {r.get('message', '')} @ {r.get('scheduled_at', '')}")
                lines.append("")

            overnight = report.get("overnight", {})
            if overnight.get("available"):
                lines.extend(["---", "", "## 🌙 Overnight Self-Improvement", ""])
                lines.append(f"- Run ID: {overnight.get('run_id', '')}")
                lines.append(f"- Status: {overnight.get('status', 'unknown')}")
                lines.append(f"- Applied changes: {len(overnight.get('applied_changes', []))}")
                lines.append(f"- Baseline failed: {overnight.get('baseline_failed', 0)}")
                lines.append(f"- Candidate failed: {overnight.get('candidate_failed', 0)}")
                if overnight.get("summary"):
                    lines.append(f"- Summary: {overnight.get('summary')}")
                for change in overnight.get("applied_changes", [])[:5]:
                    lines.append(f"  - {change.get('file_path', '')}: {change.get('goal', '')}")
                lines.append("")
                
                if learnings.get("recent_learnings"):
                    lines.append("### Recent Learnings")
                    for entry in learnings["recent_learnings"]:
                        fact = entry.get("fact", entry.get("text", ""))
                        cat = entry.get("category", "unknown")
                        lines.append(f"- [{cat}] {fact}")
                    lines.append("")
            
            stats = report.get("stats", {})
            if stats:
                lines.extend(["---", "", "## 📊 Statistics", ""])
                for key, value in stats.items():
                    if key != "date":
                        lines.append(f"- {key}: {value}")
                lines.append("")
            
            mood = report.get("mood", "unknown")
            lines.extend(["---", "", f"## 💡 Jarvis State", "", f"Current mood: **{mood}**", ""])
            
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            
            logger.info("Morning report saved to %s", path)
            
        except Exception as e:
            logger.error("Failed to save report to file: %s", e)
            raise

    def send_manual_report(self) -> bool:
        """Manually trigger a morning report."""
        return self.check_and_send_morning_report(force=True)
