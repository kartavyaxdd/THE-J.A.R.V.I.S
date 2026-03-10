#!/usr/bin/env python3
"""
Sync ROADMAP.md to your Notion "Roadmap" page.

1. Empties the page (deletes all existing blocks).
2. Appends the full roadmap in a clean, readable layout: callouts, headings,
   to-dos, dividers, and bullet lists.

Setup (one-time):
  1. Go to https://www.notion.so/my-integrations and create an integration.
  2. Copy the "Internal Integration Secret" (starts with secret_ or ntn_).
  3. In Notion, open your Roadmap page. Click ••• → Add connections → select your integration.
  4. Copy the page ID from the URL:
     https://notion.so/YourWorkspace/Roadmap-abc123def456  →  abc123def456
     (strip dashes if your URL has them; Notion accepts both.)
  5. Add to .env:
     NOTION_API_KEY=secret_xxxxxxxxxxxx
     NOTION_ROADMAP_PAGE_ID=abc123def456789...

Run:
  python scripts/notion_roadmap_sync.py

Uses Notion API: https://developers.notion.com/reference
"""

import os
import re
import sys
from pathlib import Path
import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_ROADMAP_PAGE_ID = os.getenv("NOTION_ROADMAP_PAGE_ID")
BASE_URL = "https://api.notion.com/v1"
HEADERS = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28",
}


def rt(text: str, bold: bool = False) -> dict:
    """One rich-text segment."""
    return {
        "type": "text",
        "text": {"content": text[:2000]},  # Notion limit per segment
        "annotations": {"bold": bold, "italic": False, "strikethrough": False, "underline": False, "code": False, "color": "default"},
    }


def block_paragraph(text: str) -> dict:
    return {"type": "paragraph", "paragraph": {"rich_text": [rt(text)]}}


def block_heading1(text: str) -> dict:
    return {"type": "heading_1", "heading_1": {"rich_text": [rt(text)]}}


def block_heading2(text: str) -> dict:
    return {"type": "heading_2", "heading_2": {"rich_text": [rt(text)]}}


def block_heading3(text: str) -> dict:
    return {"type": "heading_3", "heading_3": {"rich_text": [rt(text)]}}


def block_callout(text: str, emoji: str = "💡", color: str = "blue_background") -> dict:
    return {
        "type": "callout",
        "callout": {
            "rich_text": [rt(text)],
            "icon": {"type": "emoji", "emoji": emoji},
            "color": color,
        },
    }


def block_divider() -> dict:
    return {"type": "divider", "divider": {}}


def block_todo(text: str, checked: bool = False) -> dict:
    return {"type": "to_do", "to_do": {"rich_text": [rt(text)], "checked": checked}}


def block_bullet(text: str) -> dict:
    return {"type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [rt(text)]}}


def get_all_block_ids(page_id: str) -> list[str]:
    """Fetch all child block IDs of the page (paginated)."""
    ids = []
    url = f"{BASE_URL}/blocks/{page_id}/children"
    params = {"page_size": 100}
    while True:
        r = requests.get(url, headers=HEADERS, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        for b in data.get("results", []):
            ids.append(b["id"])
        if not data.get("has_more"):
            break
        params["start_cursor"] = data.get("next_cursor", "")
    return ids


def delete_blocks(block_ids: list[str]) -> None:
    """Delete each block (rate-friendly: one at a time)."""
    for bid in block_ids:
        r = requests.delete(f"{BASE_URL}/blocks/{bid}", headers=HEADERS, timeout=10)
        if r.status_code == 404:
            continue
        r.raise_for_status()


def append_blocks(page_id: str, children: list[dict]) -> None:
    """Append blocks in batches of 100 (Notion limit)."""
    for i in range(0, len(children), 100):
        batch = children[i : i + 100]
        r = requests.patch(
            f"{BASE_URL}/blocks/{page_id}/children",
            headers=HEADERS,
            json={"children": batch},
            timeout=30,
        )
        r.raise_for_status()


def build_roadmap_blocks() -> list[dict]:
    """Build the full list of Notion blocks from the roadmap content."""
    blocks = []

    # Title and model strategy callout
    blocks.append(block_heading1("Jarvis 2026 Roadmap — Ordered Growth Plan"))
    blocks.append(
        block_callout(
            "Model strategy: General tasks use Groq (Llama 3.3 70B). "
            "Coding tasks — including code generation, refactoring, self-improvement, OpenClaw delegation, and Developer Brain — use Qwen 3.5 (Ollama/Groq) for code reasoning.",
            "🤖",
            "purple_background",
        )
    )
    blocks.append(block_divider())

    # Overview
    blocks.append(block_heading2("Overview"))
    blocks.append(
        block_paragraph(
            "Foundation → Senses + Messaging → Connections → Actions → Reach → People → Knowledge → Trust → Transcendence. "
            "Progress via checkboxes. Difficulty: S (days) | M (1–2 weeks) | L (weeks–months) | XL (months)."
        )
    )
    blocks.append(block_divider())

    # Model allocation
    blocks.append(block_heading2("Model allocation (Qwen 3.5 for coding)"))
    blocks.append(block_bullet("General chat, soul, memory → Groq Llama 3.3 70B"))
    blocks.append(block_bullet("Coding, refactoring, self-improvement → Qwen 3.5 (Ollama/Groq)"))
    blocks.append(block_bullet("Browser automation, complex code → OpenClaw + Qwen"))
    blocks.append(block_bullet("Overnight self-improvement jobs → Qwen 3.5"))
    blocks.append(block_divider())

    # Tier 1
    blocks.append(block_heading2("Tier 1 — FOUNDATION (Memory + Reasoning)"))
    blocks.append(block_paragraph("Everything else depends on Jarvis remembering and reasoning. Status: Done."))
    blocks.append(block_todo("Long-Term Memory Engine — Episodic + semantic recall, hybrid search, temporal awareness.", True))
    blocks.append(block_todo("Chain-of-Thought Reasoning Engine — Structured thinking steps for complex questions.", True))
    blocks.append(block_todo("Goal Tracking System — Goals, milestones, progress, proactive nudges.", True))
    blocks.append(block_todo("Fact Verification Engine — Multi-source cross-referencing, confidence scores.", True))
    blocks.append(block_todo("Rate Limiting and Cost Controls — Token/cost limits, auto-downgrade.", True))
    blocks.append(block_divider())

    # Tier 2
    blocks.append(block_heading2("Tier 2 — SENSES AND REACH (Multi-Modal + Messaging)"))
    blocks.append(block_paragraph("Jarvis perceives beyond text and is reachable anywhere. Status: In progress."))
    blocks.append(block_todo("Live Call Mode — Full-duplex voice, interrupt, VAD turn-taking.", True))
    blocks.append(block_todo("Telegram / WhatsApp Bot — Full Jarvis in chat apps (e.g. OpenClaw as front-end).", False))
    blocks.append(block_todo("Document Intelligence Hub — Advanced parsing, tables, OCR.", False))
    blocks.append(block_todo("Live Screen Awareness — Screen capture + vision understanding.", False))
    blocks.append(block_todo("Video Understanding — Summaries, Q&A, searchable transcripts.", False))
    blocks.append(block_divider())

    # Tier 3
    blocks.append(block_heading2("Tier 3 — CONNECTIONS (Integrations)"))
    blocks.append(block_paragraph("Senses + memory make integrations useful. Status: Planned. Timeframe: 3–5 months."))
    blocks.append(block_todo("API Connector Framework — Third-party APIs, auth, rate limits.", False))
    blocks.append(block_todo("Email Management — Read, search, send, triage via natural language.", False))
    blocks.append(block_todo("Calendar and Scheduling — Events, availability, reminders.", False))
    blocks.append(block_todo("Finance Tracker — Spending, budgets, privacy-first.", False))
    blocks.append(block_todo("Music and Media Control — Playback, playlists, devices.", False))
    blocks.append(block_todo("Image Generation Integration — DALL·E, Stability, or local.", False))
    blocks.append(block_divider())

    # Tier 4
    blocks.append(block_heading2("Tier 4 — ACTIONS (Automation)"))
    blocks.append(block_paragraph("Workflows chain Tier 3. Status: Planned. Timeframe: 3–5 months."))
    blocks.append(block_todo("Trigger System — Event-based automation (time, webhook, condition).", False))
    blocks.append(block_todo("File System Watcher — React to file/folder changes.", False))
    blocks.append(block_todo("Browser Automation — Delegate to OpenClaw via webhook.", False))
    blocks.append(block_todo("Visual Workflow Builder — Low-code automations.", False))
    blocks.append(block_todo("Smart Home Control — Lights, thermostats, Home Assistant.", False))
    blocks.append(block_divider())

    # Tier 5
    blocks.append(block_heading2("Tier 5 — DEVELOPER BRAIN (Qwen 3.5)"))
    blocks.append(block_paragraph("Code and repo work. Uses Qwen 3.5 for all coding tasks. Status: Planned. Timeframe: 3–6 months."))
    blocks.append(block_todo("Full Codebase Understanding — Index and query whole repos.", False))
    blocks.append(block_todo("Live Code Review — Improvements, bugs, real time. Powered by Qwen 3.5.", False))
    blocks.append(block_todo("Automated Testing — Generate and run tests, coverage.", False))
    blocks.append(block_todo("Multi-Language Support — Python, JS, Go, etc.", False))
    blocks.append(block_todo("Deployment Pipeline — Build, test, deploy via conversation.", False))
    blocks.append(block_callout("Acceleration: Delegate coding/browser to OpenClaw via webhook (Option 1).", "⚡", "yellow_background"))
    blocks.append(block_divider())

    # Tier 6
    blocks.append(block_heading2("Tier 6 — REACH (Platforms)"))
    blocks.append(block_paragraph("Access from everywhere. Status: Planned. Timeframe: 4–6 months."))
    blocks.append(block_todo("Native Desktop App — Electron/Tauri, offline-capable.", False))
    blocks.append(block_todo("Native Mobile App — iOS/Android, push, voice.", False))
    blocks.append(block_todo("Smart TV Interface — Remote/voice.", False))
    blocks.append(block_todo("Wearable Integration — Notifications, quick replies.", False))
    blocks.append(block_todo("Voice Call from Phone — Twilio/VoIP, call Jarvis from any phone.", False))
    blocks.append(block_divider())

    # Tier 7
    blocks.append(block_heading2("Tier 7 — PEOPLE (Social)"))
    blocks.append(block_paragraph("Requires platform reach. Status: Planned. Timeframe: 4–6 months."))
    blocks.append(block_todo("Multi-User Support — Isolated identities, preferences, history.", False))
    blocks.append(block_todo("Contact Intelligence — Contact graph, relationship context.", False))
    blocks.append(block_todo("Emotional Intelligence Upgrade — Sentiment, tone, empathy.", False))
    blocks.append(block_todo("Meeting Assistant — Notes, action items, follow-ups.", False))
    blocks.append(block_todo("Social Media Manager — Draft, schedule, analyze posts.", False))
    blocks.append(block_divider())

    # Tier 8
    blocks.append(block_heading2("Tier 8 — KNOWLEDGE (Learning)"))
    blocks.append(block_paragraph("Builds on memory + document intelligence. Status: Planned. Timeframe: 4–6 months."))
    blocks.append(block_todo("Personal Knowledge Base — Structured notes, semantic search.", False))
    blocks.append(block_todo("Multi-Source RAG — Unified retrieval over docs, web.", False))
    blocks.append(block_todo("News and Trend Intelligence — Curated feeds, summaries.", False))
    blocks.append(block_todo("Learning Path Generator — Learning plans, progress.", False))
    blocks.append(block_todo("Autonomous Research Agent — Deep research, sources, citations.", False))
    blocks.append(block_divider())

    # Tier 9
    blocks.append(block_heading2("Tier 9 — TRUST (Security)"))
    blocks.append(block_paragraph("Secure once features are in place. Status: Planned. Timeframe: 2–4 months."))
    blocks.append(block_todo("End-to-End Encryption — At rest and in transit.", False))
    blocks.append(block_todo("Biometric Authentication — Face/fingerprint.", False))
    blocks.append(block_todo("Audit Trail and Compliance — Log actions, data access.", False))
    blocks.append(block_todo("Automatic Backup and Recovery — Scheduled backups.", False))
    blocks.append(block_todo("Self-Improving Code Pipeline — Safe review/rollout. Qwen 3.5 for review.", False))
    blocks.append(block_todo("Overnight Self-Improvement — Quiet hours: consolidate memory, re-index, morning summary.", False))
    blocks.append(block_divider())

    # Tier 10
    blocks.append(block_heading2("Tier 10 — TRANSCENDENCE"))
    blocks.append(block_paragraph("Endgame. Status: Planned. Timeframe: 6+ months."))
    blocks.append(block_todo("Predictive Actions — Proactive suggestions from patterns.", False))
    blocks.append(block_todo("Agent Swarm — Multiple agents coordinating.", False))
    blocks.append(block_todo("Digital Twin — Persistent model for delegation.", False))
    blocks.append(block_todo("Plugin Marketplace — Third-party skills.", False))
    blocks.append(block_todo("Federated Learning Network — Improve across instances.", False))
    blocks.append(block_divider())

    # Summary
    blocks.append(block_heading2("Summary"))
    blocks.append(block_paragraph("Difficulty: S = days · M = 1–2 weeks · L = weeks–months · XL = months."))
    blocks.append(block_paragraph("Synced from ROADMAP.md via notion_roadmap_sync.py"))

    return blocks


def main() -> int:
    if not NOTION_API_KEY or not NOTION_ROADMAP_PAGE_ID:
        print("Missing NOTION_API_KEY or NOTION_ROADMAP_PAGE_ID in .env")
        print("See script docstring for setup.")
        return 1

    # Normalize page ID (strip dashes if present; Notion accepts with or without)
    page_id = re.sub(r"-", "", NOTION_ROADMAP_PAGE_ID.strip())
    if len(page_id) != 32:
        # Maybe they pasted with dashes; try with dashes
        page_id = NOTION_ROADMAP_PAGE_ID.strip()

    print("Fetching existing blocks...")
    try:
        block_ids = get_all_block_ids(page_id)
    except requests.HTTPError as e:
        if e.response.status_code == 404:
            print("Page not found. Ensure the Roadmap page is shared with your integration (••• → Add connections).")
        else:
            print("Notion API error:", e.response.status_code, e.response.text[:200])
        return 1

    print(f"Found {len(block_ids)} blocks. Clearing page...")
    if block_ids:
        delete_blocks(block_ids)

    print("Building roadmap content...")
    children = build_roadmap_blocks()
    print(f"Appending {len(children)} blocks...")
    append_blocks(page_id, children)
    print("Done. Open your Notion Roadmap page to see the update.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
