# Jarvis Proactive Assistant Plan

## Summary
Make Jarvis proactively check emails/calendar and assist without waiting to be asked.

---

## Phase 1: Tool Context & Utility Bridge ✅ DONE

**What's done:**
- Tool history tracking (last 10 per session)
- Utility tools: parse_datetime, extract_emails, extract_urls, summarize_text, etc.
- LLM sees tool history in context
- Date parsing: "tomorrow 2pm" → ISO format

**Files:**
- `app/services/tool_history_service.py`
- `app/tools/utility_tools.py`
- `app/agents/nodes.py` (updated prompts)

---

## Phase 2: Gmail + Calendar Integration ✅ DONE

**What's done:**
- Gmail: read_inbox, search_emails, send_email, get_unread, get_important
- Calendar: get_events, create_event, check_availability
- Tool chaining: web_search → email, parse_datetime → calendar → email

**Files:**
- `app/tools/google_tools.py`
- `app/connectors/examples/google_connectors.py`

---

## Phase 3: Proactive Context in Chat ✅ DONE

**What's done:**
- LLM now sees calendar/email context before responding
- "You have 6 meetings tomorrow" - LLM can mention this
- "2 important unread emails" - LLM can mention this

**Implementation:**
- Added `get_email_calendar_context()` to ProactiveService
- Injected into chat flow via `additional_context`

**Files:**
- `app/services/proactive_service.py` - Added email/calendar methods
- `app/services/agent_service.py` - Injects proactive context

---

## Phase 4: Periodic Background Check ✅ DONE

**What it does:**
- Automatically checks emails/calendar every 2 hours (configurable)
- Runs in background, even when user not chatting
- Notifies via Telegram if important items found

**Implementation:**
- Created `BackgroundCheckService` in `app/services/background_check_service.py`
- Runs every 120 minutes (2 hours)
- Checks Gmail for important unread emails
- Checks Calendar for busy days (>5 meetings tomorrow)
- Sends Telegram notification with summary

**Config:**
```env
# Built-in, runs every 2 hours by default
```

**Endpoints:**
- `GET /debug/background-check/status` - Check status
- `POST /debug/background-check/trigger` - Run check manually

**Example notification:**
> "🔔 Jarvis Update:
> 
> 📧 2 important unread email(s):
>   • Project Update
>   • Meeting Request
> 
> 📅 Tomorrow is busy: 6 meetings:
>   • Team Standup
>   • Code Review
> 
> Need help with anything?"

**Files:**
- `app/services/background_check_service.py` - NEW
- `app/main.py` - Initialize and start service

---

## Phase 5: Email Follow-up Tools ✅ DONE

**What it does:**
- Check for unresponded emails
- Check for important emails
- Check for urgent emails (ASAP, urgent, etc.)
- Draft email replies using LLM

**Tools added:**
1. `check_unresponded_emails` - Check unread emails
2. `check_important_emails` - Check important label
3. `check_urgent_emails` - Check urgent keywords
4. `draft_email_reply` - LLM generates draft reply

**Prompts:**
- "Check if I have important emails I haven't responded to"
- "Find urgent emails"
- "Draft a reply to the last email"

**Files:**
- `app/tools/email_tools.py` - NEW

---

## Phase 6: Auto-Draft Replies ✅ DONE

**What it does:**
- Draft email replies using LLM
- Save as pending draft for user approval
- User says "send it" → approve_draft → sends email
- User says "discard" → discard_draft → cancels

**Tools added:**
1. `draft_email_reply` - Generate draft, save for approval
2. `approve_draft` - Send the pending draft
3. `discard_draft` - Cancel pending draft

**Flow:**
```
User: "Draft reply to John's email"
→ draft_email_reply tool
→ Shows draft
→ "To send, say 'send it'"

User: "send it"
→ approve_draft tool  
→ Email sent!
```

**Files:**
- `app/services/email_draft_manager.py` - NEW
- `app/tools/email_tools.py` - Added draft tools

---

## Implementation Order (Remaining)

1. Background Check Service - Run on boot, check every 2 hours, notify via Telegram
2. Email Follow-up Tools - On-demand checks for unresponded emails
3. Auto-Draft Replies - LLM generates, user approves, send

---

## Config Options (.env)
```env
# Background Check
BACKGROUND_CHECK_ENABLED=true
BACKGROUND_CHECK_INTERVAL_MINUTES=120

# Email
EMAIL_NOTIFY_IMPORTANT=true
EMAIL_NOTIFY_UNRESPONDED=true

# Calendar  
CALENDAR_NOTIFY_OVERBOOKED=true
CALENDAR_BUSY_THRESHOLD=5
```

---

## Files to Create (Remaining)

1. `app/services/background_check_service.py` - NEW
2. `app/tools/email_tools.py` - NEW (draft_reply, check_followups)
3. `config.py` - Add BACKGROUND_CHECK settings
