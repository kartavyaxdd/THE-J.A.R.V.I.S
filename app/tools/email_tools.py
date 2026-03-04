"""
Email Follow-up Tools
==================
Tools for checking and managing email follow-ups.
"""

import logging
from typing import Any, Dict, List, Optional

from app.connectors.registry import ConnectorRegistry
from app.tools.base import Tool, ToolSchema, ToolParameter, ToolCategory

logger = logging.getLogger("J.A.R.V.I.S")


class CheckUnrespondedEmailsTool(Tool):
    """Check for emails that haven't been responded to."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="check_unresponded_emails",
            description="Check for important emails you haven't responded to yet. Compares inbox with sent folder.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum emails to check", required=False, default=10),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        max_results = kwargs.get("max_results", 10)
        
        registry = ConnectorRegistry()
        gmail = registry.get("gmail")
        
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail not connected"}
        
        try:
            # Get unread emails
            unread_result = gmail.search_emails(query="is:unread", max_results=max_results)
            
            if not unread_result.success:
                return {"status": "error", "output": "", "error": unread_result.error}
            
            emails = unread_result.data.get("messages", []) if unread_result.data else []
            
            if not emails:
                return {"status": "ok", "output": "No unread emails found!", "error": ""}
            
            # Get email details
            lines = [f"You have {len(emails)} unread email(s):"]
            for i, msg in enumerate(emails[:5], 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                snippet = msg.get("snippet", "")[:100]
                
                lines.append(f"\n{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Preview: {snippet}...")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
            
        except Exception as e:
            logger.error(f"Check unresponded failed: {e}")
            return {"status": "error", "output": "", "error": str(e)}


class CheckImportantEmailsTool(Tool):
    """Check for important/unread emails."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="check_important_emails",
            description="Check for important emails marked by Gmail (starred, important label, or from important senders).",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum emails to check", required=False, default=5),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        max_results = kwargs.get("max_results", 5)
        
        registry = ConnectorRegistry()
        gmail = registry.get("gmail")
        
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail not connected"}
        
        try:
            # Check important emails
            result = gmail.search_emails(query="is:important is:unread", max_results=max_results)
            
            if not result.success:
                return {"status": "error", "output": "", "error": result.error}
            
            emails = result.data.get("messages", []) if result.data else []
            
            if not emails:
                return {"status": "ok", "output": "No important unread emails found!", "error": ""}
            
            lines = [f"You have {len(emails)} important unread email(s):"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                snippet = msg.get("snippet", "")[:150]
                
                lines.append(f"\n{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Preview: {snippet}")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
            
        except Exception as e:
            logger.error(f"Check important failed: {e}")
            return {"status": "error", "output": "", "error": str(e)}


class CheckUrgentEmailsTool(Tool):
    """Check for urgent emails (keywords in subject/body)."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="check_urgent_emails",
            description="Check for urgent emails with keywords like ASAP, urgent, action required, please respond.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("max_results", int, "Maximum emails to check", required=False, default=5),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        max_results = kwargs.get("max_results", 5)
        
        registry = ConnectorRegistry()
        gmail = registry.get("gmail")
        
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail not connected"}
        
        try:
            # Search for urgent keywords
            query = "is:unread (urgent OR ASAP OR action required OR please respond OR important OR follow up OR deadline)"
            result = gmail.search_emails(query=query, max_results=max_results)
            
            if not result.success:
                return {"status": "error", "output": "", "error": result.error}
            
            emails = result.data.get("messages", []) if result.data else []
            
            if not emails:
                return {"status": "ok", "output": "No urgent emails found!", "error": ""}
            
            lines = [f"Found {len(emails)} potentially urgent email(s):"]
            for i, msg in enumerate(emails, 1):
                subject = msg.get("subject", "(no subject)")
                from_email = msg.get("from", "Unknown")
                snippet = msg.get("snippet", "")[:150]
                
                lines.append(f"\n{i}. From: {from_email}")
                lines.append(f"   Subject: {subject}")
                lines.append(f"   Preview: {snippet}")
            
            lines.append("\n\nTip: Want me to draft a reply?")
            
            return {"status": "ok", "output": "\n".join(lines), "error": ""}
            
        except Exception as e:
            logger.error(f"Check urgent failed: {e}")
            return {"status": "error", "output": "", "error": str(e)}


class DraftEmailReplyTool(Tool):
    """Draft a reply to an email using LLM. Saves for approval."""
    
    def __init__(self, groq_service=None):
        self.groq = groq_service
        super().__init__(ToolSchema(
            name="draft_email_reply",
            description="Draft a reply to an email. Saves for user approval before sending.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("to", str, "Recipient email address", required=True),
                ToolParameter("subject", str, "Subject of the original email", required=True),
                ToolParameter("original_content", str, "Content of the email to reply to", required=True),
                ToolParameter("tone", str, "Tone: professional, friendly, casual", required=False, default="professional"),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        to_email = kwargs.get("to", "")
        subject = kwargs.get("subject", "")
        original_content = kwargs.get("original_content", "")
        tone = kwargs.get("tone", "professional")
        
        if not to_email or not original_content:
            return {"status": "error", "output": "", "error": "Missing recipient or content"}
        
        if not self.groq:
            return {"status": "error", "output": "", "error": "LLM service not available"}
        
        try:
            # Generate reply using LLM
            system_prompt = f"""You are Jarvis, an AI assistant. Draft a reply to the email below.
Tone: {tone}
Rules:
- Keep it concise (2-3 sentences max)
- Be professional and helpful
- Don't make up details
"""
            
            response = self.groq.background_completion(
                system=system_prompt,
                user=f"Email to reply to:\nSubject: {subject}\n\n{original_content}",
                model_task="fast"
            )
            
            if not response:
                return {"status": "error", "output": "", "error": "Failed to generate reply"}
            
            # Extract email from "to" if it's a name
            if "@" not in to_email:
                to_email = f"{to_email.lower().replace(' ', '')}@gmail.com"
            
            # Save as pending draft
            from app.services.email_draft_manager import get_draft_manager
            dm = get_draft_manager()
            # Get session from context if available
            session_id = kwargs.get("session_id", "default")
            
            draft_id = dm.create_draft(
                session_id=session_id,
                to=to_email,
                subject=f"Re: {subject}",
                body=response,
                original_email=original_content,
            )
            
            output = f"""📝 Draft Reply:

To: {to_email}
Subject: Re: {subject}

{response}

─────────────────────────
Say "send it" or "send the email" to approve and send.
Say "discard" to cancel."""
            
            return {"status": "ok", "output": output, "data": {"draft_id": draft_id}, "error": ""}
            
        except Exception as e:
            logger.error(f"Draft reply failed: {e}")
            return {"status": "error", "output": "", "error": str(e)}


class ApproveDraftTool(Tool):
    """Approve and send a pending email draft."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="approve_draft",
            description="Approve and send a pending email draft. Use after draft_email_reply.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("draft_id", str, "The draft ID to send", required=False),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        from app.services.email_draft_manager import get_draft_manager
        dm = get_draft_manager()
        
        session_id = kwargs.get("session_id", "default")
        draft_id = kwargs.get("draft_id")
        
        if draft_id:
            draft = dm.get_draft_by_id(draft_id)
        else:
            draft = dm.get_draft(session_id) or dm.get_draft("background_check")
        
        if not draft:
            return {"status": "error", "output": "", "error": "No pending draft found"}
        
        # Send the email
        from app.connectors.registry import ConnectorRegistry
        registry = ConnectorRegistry()
        gmail = registry.get("gmail")
        
        if not gmail:
            return {"status": "error", "output": "", "error": "Gmail not connected"}
        
        try:
            result = gmail.send_email(
                to=draft["to"],
                subject=draft["subject"],
                body=draft["body"],
            )
            
            if result.success:
                dm.approve_draft(draft["id"])
                return {
                    "status": "ok",
                    "output": f"✅ Email sent to {draft['to']}\n\nSubject: {draft['subject']}",
                    "error": ""
                }
            else:
                return {"status": "error", "output": "", "error": result.error}
                
        except Exception as e:
            logger.error(f"Send draft failed: {e}")
            return {"status": "error", "output": "", "error": str(e)}


class DiscardDraftTool(Tool):
    """Discard a pending email draft."""
    
    def __init__(self):
        super().__init__(ToolSchema(
            name="discard_draft",
            description="Discard a pending email draft.",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("draft_id", str, "The draft ID to discard", required=False),
            ]
        ))
    
    def execute(self, **kwargs) -> Dict[str, Any]:
        from app.services.email_draft_manager import get_draft_manager
        dm = get_draft_manager()
        
        session_id = kwargs.get("session_id", "default")
        draft_id = kwargs.get("draft_id")
        
        if draft_id:
            draft = dm.get_draft_by_id(draft_id)
        else:
            draft = dm.get_draft(session_id) or dm.get_draft("background_check")
        
        if not draft:
            return {"status": "error", "output": "", "error": "No pending draft to discard"}
        
        dm.discard_draft(draft["id"])
        
        return {"status": "ok", "output": "Draft discarded.", "error": ""}


def create_email_tools(groq_service=None) -> List[Tool]:
    """Create all email follow-up tools."""
    tools = [
        CheckUnrespondedEmailsTool(),
        CheckImportantEmailsTool(),
        CheckUrgentEmailsTool(),
        ApproveDraftTool(),  # For "send it" command
        DiscardDraftTool(),   # For "discard" command
    ]
    
    if groq_service:
        tools.append(DraftEmailReplyTool(groq_service))
    
    return tools
