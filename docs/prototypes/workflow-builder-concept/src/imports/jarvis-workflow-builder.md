Create a futuristic AI workflow builder interface for J.A.R.V.I.S. (JARVIS from Iron Man) - A visual node-based automation editor.
---
## DESIGN SYSTEM
**Theme:** Tony Stark's JARVIS AI interface
**Background:** Deep space black (#050510) with subtle animated grid
**Primary Color:** Cyan (#00D4FF) with glow effects
**Secondary Color:** Purple (#7C6AEF)
**Accent:** Teal (#4ECDC4)
**Text:** White (#FFFFFF) with varying opacity (100%, 80%, 60%, 40%)
**Cards:** Glassmorphism with frosted glass effect, subtle borders
**Effects:**
- Neon glow on interactive elements (box-shadow with cyan)
- Animated connection lines between nodes
- Holographic shimmer on hover
- Scan line overlay optional
- Particle effects in background
---
## EXISTING FEATURES TO IMPLEMENT
### 1. ACTION BLOCKS (Draggable Sidebar - Left)
Create these draggable blocks with icons and descriptions:
| Block | Icon | Description |
|-------|------|-------------|
| **Log** | Terminal/Console | Log messages to console |
| **Notification** | Bell | Send system notifications |
| **Webhook** | Globe | HTTP POST/GET to external URLs |
| **Email** | Mail | Send emails via Gmail |
| **LLM** | Sparkles/Brain | AI call with Groq |
| **Delay** | Timer | Wait/sleep for X seconds |
| **Run Skill** | Zap | Execute automation skill |
| **Reminder** | Bell+Clock | Create time-based reminder |
| **Browser Scrape** | Web Spider | Scrape data from URLs |
| **Browser Navigate** | Compass | Navigate browser to URL |
| **Screenshot** | Camera | Capture webpage screenshot |
| **HTTP Request** | Arrow | Custom HTTP requests |
| **Shell Command** | Terminal | Execute PowerShell commands |
| **Python Code** | Code | Run Python code |
| **File Operation** | Folder | Read/write files |
| **Condition** | Git Branch | If/else logic |
| **Switch** | Switch Icon | Multi-branch logic |
| **Parallel** | Layers | Run multiple steps together |
Each block should show:
- Icon with glow effect
- Block name
- Small description on hover
### 2. WORKFLOW CANVAS (Center)
**Canvas Features:**
- Dark grid background (like blueprints)
- Zoom in/out controls
- Pan/drag to move
- Minimap in corner
**Node Design:**
- Rounded rectangle cards (120x80px base)
- Header with action icon + name
- Body shows configured parameters (truncated)
- Status indicator (idle/running/success/error)
- Connection ports (input top, output bottom)
- Drag to connect lines between nodes
**Connection Lines:**
- Animated dashed lines (cyan color)
- Arrow at destination
- Glow effect on hover
### 3. NODE CONFIGURATION PANEL (Right)
When a node is selected, show configuration:
**Common Fields:**
- Step ID (auto-generated, editable)
- Step Name
- Description
- Timeout (seconds)
- Retry on error toggle
  - Max retries (0-5)
  - Initial delay
  - Backoff multiplier
**Action-Specific Fields:**
- Log: message input
- Notification: title, message, priority
- Webhook: URL, method, headers, body
- Email: to, subject, body
- LLM: prompt, model selection
- Delay: duration in seconds
- Browser: URL, selectors
- etc.
### 4. TOP BAR
- Workflow name (editable)
- Save button (cyan glow)
- Run/Execute button (green glow, pulsing)
- Test mode toggle
- Settings gear icon
### 5. BOTTOM PANEL (Collapsible)
**Execution Terminal:**
- Real-time log output
- Timestamp for each line
- Color-coded (info: cyan, success: green, error: red)
- Auto-scroll to bottom
- Clear button
### 6. WORKFLOW LIST VIEW
Alternative view to see all workflows:
**Card Shows:**
- Workflow name + icon
- Description
- Step count badge
- Total runs + success rate
- Last executed timestamp
- Tags as pills
- Quick actions: Run, Edit, Delete, View History
---
## INTERACTION SPECIFICATIONS
### Drag & Drop Flow:
1. Drag block from sidebar
2. Drop onto canvas → creates new node
3. Click node → opens config panel
4. Fill params → auto-save
5. Drag from output port → draw connection line
6. Drop on another node's input port → connect
### Node States:
- **Idle:** Default cyan border
- **Selected:** Brighter glow, thicker border
- **Running:** Pulsing animation, spinner icon
- **Success:** Green checkmark, green glow
- **Error:** Red X icon, red border glow
### Animations:
- Block drag: slight scale up (1.05x), shadow increase
- Node connect: line draws from start to end (300ms)
- Execution: nodes light up sequentially
- Hover: subtle glow pulse
---
## LAYOUT STRUCTURE
┌─────────────────────────────────────────────────────────────────┐
│  JARVIS Logo  Workflow: Morning Routine    Save ▶ Run   │
├────────────┬────────────────────────────────┬─────────────────┤
│            │                                │                 │
│  ACTIONS   │        CANVAS                  │   CONFIG        │
│            │                                │   PANEL         │
│  Log     │    ┌──────┐                   │                 │
│  Notify  │    │ Node │───────┐           │  Step ID:       │
│  Webhook │    └──────┘       │           │  Name:          │
│  Email   │             ┌──────┴──┐        │  Timeout:       │
│  LLM     │             │ Node 2  │        │  Retry:         │
│  Delay   │             └─────────┘        │  Params...    │
│  Skill   │                                │                 │
│  ...       │                                │                 │
│            │                                │                 │
├────────────┴────────────────────────────────┴─────────────────┤
│  Terminal Output                              _ (collapse) │
│  > Starting workflow...                                     │
│  > Step 1: Sending notification... ✓                       │
└─────────────────────────────────────────────────────────────────┘
---
## J.A.R.V.I.S. SPECIFIC DETAILS
**Include in UI:**
- JARVIS logo/watermark in corner
- "Sir" reference in notifications (optional)
- Voice waveform animation during execution
- Loading states with JARVIS-style dots
- Font: Use Orbitron for headers, Inter/Roboto for body
- Hexagon patterns in backgrounds
**Color Palette for JARVIS:**
- Primary: #00D4FF (Cyan)
- Secondary: #7C6AEF (Purple)  
- Success: #4ADE80 (Green)
- Error: #F87171 (Red)
- Warning: #FBBF24 (Amber)
- Background: #050510
- Surface: #0A0A1A
- Border: #1A1A2E
---