# Gmail + Calendar Integration (Tier 3)

This document describes the new Google connectors implemented under:

- `app/connectors/examples/google_connectors.py`

## What was added

### GmailConnector

Supported operations:
- Read inbox (`read_inbox`)
- Search emails (`search_emails`)
- Draft email (`draft_email`)
- Send email (`send_email`)
- Thread summarization (`summarize_email_thread`)
- Thread memory linking (`link_thread_memory`)

### GoogleCalendarConnector

Supported operations:
- View upcoming events (`upcoming_events`)
- Check availability (`check_availability`)
- Create event (`create_event`)
- Natural language scheduling parser (`natural_language_schedule`)
- Conflict detection (`detect_conflicts`)

## Setup

Use OAuth2 in `ConnectorConfig.auth_type = AuthType.OAUTH2` and provide auth config:

```python
from app.connectors import ConnectorConfig, AuthType

gmail_config = ConnectorConfig(
    base_url="https://www.googleapis.com",
    auth_type=AuthType.OAUTH2,
    auth_config={
        "client_id": "...",
        "client_secret": "...",
        "token_url": "https://oauth2.googleapis.com/token",
        "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "redirect_uri": "http://localhost:8080/callback",
        "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send",
    },
)
```

For calendar scope, include:
- `https://www.googleapis.com/auth/calendar`

## Use case

"Morning operator assistant":
1. Jarvis checks inbox for unread project emails.
2. Summarizes key thread context.
3. Finds a free 30-minute slot this afternoon.
4. Drafts or sends a response with proposed meeting time.
5. Creates calendar event only if no conflict exists.

## Example usage

```python
from app.connectors import ConnectorConfig, AuthType
from app.connectors.registry import register_connector, execute_action
from app.connectors.examples.google_connectors import GmailConnector, GoogleCalendarConnector

gmail = GmailConnector(ConnectorConfig(
    base_url="https://www.googleapis.com",
    auth_type=AuthType.OAUTH2,
    auth_config={
        "client_id": "...",
        "client_secret": "...",
        "token_url": "https://oauth2.googleapis.com/token",
        "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send",
    },
))

calendar = GoogleCalendarConnector(ConnectorConfig(
    base_url="https://www.googleapis.com",
    auth_type=AuthType.OAUTH2,
    auth_config={
        "client_id": "...",
        "client_secret": "...",
        "token_url": "https://oauth2.googleapis.com/token",
        "scope": "https://www.googleapis.com/auth/calendar",
    },
))

register_connector(gmail)
register_connector(calendar)

# 1) Search email
emails = execute_action("gmail_search_emails", query="from:client subject:timeline", max_results=5)

# 2) Check free slot
free = execute_action(
    "calendar_check_availability",
    start="2026-02-04T14:00:00Z",
    end="2026-02-04T14:30:00Z",
)

# 3) Create event if free
if free.success and free.data.get("available"):
    execute_action(
        "calendar_create_event",
        title="Project Timeline Sync",
        start="2026-02-04T14:00:00Z",
        end="2026-02-04T14:30:00Z",
        description="Auto-scheduled by Jarvis",
    )

# 4) Draft follow-up email
execute_action(
    "gmail_draft_email",
    to="client@example.com",
    subject="Meeting slot confirmation",
    body="Hi, I can do 2:00–2:30 PM UTC tomorrow. Does that work for you?",
)
```
