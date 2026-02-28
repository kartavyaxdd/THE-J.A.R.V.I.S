Figma Prompt — Complete J.A.R.V.I.S UI Description (for redesign/renovation)

I have an existing AI assistant called J.A.R.V.I.S (Just A Rather Very Intelligent System). I want you to renovate and redesign the entire UI while keeping the same features and layout structure. Here is a detailed description of every screen, component, and interaction in the current app. Use this as a functional spec — keep all the features but make it look 10x better.

---

DESIGN LANGUAGE
- Theme: Dark glassmorphism
- Background: Near-black (#050510)
- Glass panels: rgba(10, 10, 28, 0.72) with 1px borders at 6% white opacity, backdrop-filter blur
- Primary accent: Purple (#7C6AEF) with glow (35% opacity)
- Secondary accent: Teal (#4ECDC4)
- Text: White at 93% opacity (primary), 50% (dim), 28% (muted)
- Danger: #FF6B6B, Success: #51CF66, Warning: #FCC419
- Font: Poppins (300/400/500/600/700 weights)
- Border radius: 16px (large), 10px (medium), 6px (small)
- Transitions: 250ms cubic-bezier(0.4, 0, 0.2, 1)

---

SCREEN 1: PIN LOCK SCREEN
Full-screen overlay on the dark background. Centered glass card (320px wide):
- "J.A.R.V.I.S" logo text with purple→teal gradient
- "Enter PIN to continue" subtitle in muted text
- 4 dot indicators that fill purple with glow when a digit is entered
- Error text line (red, appears on wrong PIN with shake animation)
- 3×4 number pad grid (1-9, backspace, 0, checkmark submit). Keys are glass buttons with press scale animation. Submit key has purple tint.

---

SCREEN 2: MAIN APP (3-tab layout)
The main app has: a fixed header, a switchable content area (3 views), a fixed input bar at bottom, and a mobile bottom nav.

Header bar (60px, glass panel, full width):
- Left: "J.A.R.V.I.S" logo + "Just A Rather Very Intelligent System" tagline
- Center: 3 view tabs with a sliding indicator pill — Chat (chat bubble icon), Graph (network icon), Activity (pulse/heartbeat icon). Active tab has the pill behind it.
- Right: Status badge (green dot + "Online"/"Offline"), Search results toggle (magnifier icon, hidden by default), Chat history button (book icon), Settings button (gear icon), New Chat button (+ icon)

---

TAB 1: CHAT VIEW

Sub-header row:
- Export/download button (arrow-down icon, low opacity)
- Mode switch pill: General (chat icon) | Realtime (globe icon) with sliding indicator. General = standard LLM chat, Realtime = live web search + LLM.

Chat area (scrollable, flex-grow):
- Welcome screen (shown when no messages): Centered diamond/layers icon (48px), greeting "Good evening." (dynamic by time of day), "How may I assist you today?" subtitle, 4 quick-action chips ("What can you do?", "Open YouTube", "Fun fact", "Play music")
- Messages: User messages right-aligned with purple-tinted glass background. Assistant messages left-aligned with subtle glass background. Messages support full markdown rendering (code blocks, bold, lists, links). Each message has a copy button on hover. Assistant messages can show "thinking" steps (collapsible chain-of-thought cards with step title, content, confidence dot). Activity indicators appear inline ("Searching the web...", "Running code...", "Setting reminder..." etc.) with tool icons and spinners.

Input bar (fixed bottom, glass panel):
- Attachment preview row (shows image thumbnail when attached, hidden by default)
- Textarea that auto-grows (placeholder: "Ask Jarvis anything...", max 32000 chars)
- Action buttons row (right side of textarea): Attach image (paperclip), Mic (microphone — toggles voice input, shows stop-square when recording), Live Call (phone icon — opens full-duplex voice call overlay), TTS toggle (speaker icon — toggles text-to-speech on responses), Send (paper plane)
- Meta row below: Mode label ("General Mode" / "Realtime Mode"), token counter (tokens + cost, hidden by default), character count

---

TAB 2: KNOWLEDGE GRAPH VIEW
- Glass toolbar: "Knowledge Graph" title, stats ("X nodes · Y edges"), zoom in/out/refresh buttons
- Full-viewport SVG container with interactive force-directed graph visualization. Nodes are circles with labels, edges are lines. Tooltip appears on hover.

---

TAB 3: ACTIVITY / SOUL STATE VIEW
Scrollable column of glass cards:

1. Token Usage & Cost card: Two-column layout — "This Session" vs "All Time". Each shows: big token count number, cost in dollars, request count. Below: per-model breakdown bars.

2. Soul State card: Mood label (e.g. "curious", "warm"), Intensity bar (horizontal fill bar), Bond bar (horizontal fill bar with teal color), Meta row showing relationship level ("brand_new"/"acquaintance"/"trusted_friend") and interaction count.

3. Personality Traits card: Dynamic list of traits with values, rendered as labeled progress bars.

4. Recent Learnings card: List of facts Jarvis has learned about the user, each as a small text item.

5. Reminders card: Header with title + "Add" button. Expandable form: message input, when input (natural language like "in 10 minutes", "at 7pm"), Save/Cancel buttons. List of pending reminders with delete buttons.

6. Goals card: Header with title + count badge + "Add" button. Expandable form: title, description, deadline (date picker), milestones (comma-separated), Save/Cancel. Goal list showing each goal with progress bar, milestone checkboxes, notes section.

7. Automation Skills card: Header with title + count + Add/Refresh buttons. Search/filter input. Expandable form: name, description, PowerShell command textarea, tags input, Save/Cancel. Skill list as compact cards with name, description, edit/delete/run buttons.

8. Activity Log card: Scrollable log of recent system activities (tool calls, errors, background tasks).

---

SIDEBARS (slide in from right, glass panels)

Chat History sidebar: Header ("Conversations" + close X), Device filter tabs (for multi-device support, hidden when only one device), Search input, Scrollable list of past conversations (title + date + preview). "View other devices" strip at bottom with lock icon (requires secret code to unlock). Code entry modal: password input, error text, Cancel/Unlock buttons.

Search Results sidebar: Header ("Live search" + close X), Query display, Answer display, List of source results with links.

Settings panel: Header ("Settings" + close X), Scrollable sections:
- Voice & Audio: TTS Voice dropdown (12 voices), Sentences read aloud slider (1-10)
- AI Model: Primary model dropdown, Fast model dropdown, Response style dropdown (Concise/Balanced/Detailed)
- Appearance: Accent color picker, Font size dropdown (S/M/L)
- Chat: Context turns slider (2-30), Welcome chips toggle switch
- Notifications: Reminder sound toggle switch
- Cost Controls: Daily limit $ input, Monthly limit $ input, Today/Month usage progress bars with dollar values, Save button

---

LIVE CALL OVERLAY (full-screen, z-index 9999)
Currently basic — needs the most renovation. Full-screen dark overlay with blur:
- Centered avatar circle (purple→teal gradient, "J" monogram) with animated pulse rings
- "J.A.R.V.I.S" title, "Live Call" subtitle, "00:00" timer in monospace
- State indicator row: colored dot + label ("Listening..." / "Thinking..." / "Speaking...")
- Scrollable conversation transcript (user bubbles right, Jarvis bubbles left, activity messages centered in amber)
- Chain-of-thought "Thinking" cards when reasoning (step titles with confidence)
- Large red circular "End Call" button with phone-hangup icon and red glow

States: Listening (purple pulse), Processing/Thinking (amber pulse), Speaking (teal pulse), Interrupted (stops TTS, back to listening)

---

PC COMMAND AUTH MODAL
Centered glass card over dark overlay: Desktop monitor icon, "PC Command" title, explanation text, preview of the requested command, password code input, error text, Cancel / "Run on PC" button with checkmark icon.

---

MOBILE BOTTOM NAV (hidden on desktop, shown ≤600px):
4 buttons: Chat, Graph, Activity, Settings — each with icon + label. Active state highlighted.

---

BACKGROUND ELEMENT: Animated 3D orb (WebGL canvas) behind the chat area, subtle ambient glow effect.

---

WHAT TO REDESIGN: Renovate everything visually — better spacing, refined glassmorphism, smoother animations, more premium feel. The Live Call overlay especially needs a complete overhaul (currently looks basic/ugly). Keep all functionality and all interactive elements. Think: premium sci-fi AI interface meets modern mobile app (iOS call screen + Arc browser + Linear app vibes). Design for both mobile (390×844) and desktop (1440×900).
