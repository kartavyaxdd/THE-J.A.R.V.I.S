# J.A.R.V.I.S Frontend - Complete Design Specification

---

## 1. DESIGN SYSTEM

### 1.1 Color Palette

```
BACKGROUND COLORS:
├── #000000 - Pure black (deepest)
├── #050510 - Primary background (space black)
├── #0A0A15 - Card backgrounds
├── #0A0A1A - Elevated surfaces
├── #12121F - Hover states
└── #1A1A2E - Borders

PRIMARY COLORS:
├── #00D4FF - Primary cyan (JARVIS core)
├── #00B8E6 - Primary dark
├── #00E5FF - Primary light
└── rgba(0, 212, 255, 0.1) - Glow effects

SECONDARY COLORS:
├── #7C6AEF - Purple (accent)
├── #6B5AE8 - Purple dark
├── #8B7AF8 - Purple light
└── rgba(124, 106, 239, 0.2) - Glow

TERTIARY COLORS:
├── #4ECDC4 - Teal (success/info)
├── #45B7AA - Teal dark
└── #6EE7DF - Teal light

SEMANTIC COLORS:
├── #4ADE80 - Success green
├── #22C55E - Success dark
├── #F87171 - Error red
├── #EF4444 - Error dark
├── #FBBF24 - Warning amber
├── #F59E0B - Warning dark
├── #3B82F6 - Info blue
└── #60A5FA - Info light

TEXT COLORS:
├── #FFFFFF - Primary text (100%)
├── rgba(255,255,255, 0.87) - Heading text (87%)
├── rgba(255,255,255, 0.80) - Body text (80%)
├── rgba(255,255,255, 0.60) - Secondary text (60%)
├── rgba(255,255,255, 0.40) - Placeholder (40%)
└── rgba(255,255,255, 0.20) - Disabled (20%)
```

### 1.2 Typography

```
FONT FAMILIES:
├── Headings: 'Poppins', sans-serif (weights: 500, 600, 700)
├── Body: 'Inter', sans-serif (weights: 300, 400, 500)
├── Monospace: 'JetBrains Mono', monospace (for code/terminal)
└── Display: 'Orbitron', sans-serif (for JARVIS branding)

FONT SIZES:
├── Display: 48px / 3rem (hero titles)
├── H1: 32px / 2rem
├── H2: 24px / 1.5rem
├── H3: 20px / 1.25rem
├── H4: 18px / 1.125rem
├── Body Large: 16px / 1rem
├── Body: 14px / 0.875rem
├── Small: 12px / 0.75rem
├── Tiny: 10px / 0.625rem
└── Micro: 8px / 0.5rem

LINE HEIGHTS:
├── Tight: 1.2 (headings)
├── Normal: 1.5 (body)
├── Relaxed: 1.75 (long text)
└── Mono: 1.6 (code)

LETTER SPACING:
├── Tight: -0.02em (headings)
├── Normal: 0 (body)
├── Wide: 0.05em (labels)
└── Wider: 0.1em (buttons)
```

### 1.3 Spacing System

```
SPACING SCALE (4px base):
├── 0: 0px
├── 1: 4px
├── 2: 8px
├── 3: 12px
├── 4: 16px
├── 5: 20px
├── 6: 24px
├── 8: 32px
├── 10: 40px
├── 12: 48px
├── 16: 64px
└── 20: 80px

CONTAINER SIZES:
├── Max width: 1440px
├── Content max: 1200px
├── Sidebar: 280px (collapsed: 72px)
├── Card padding: 24px
├── Section gap: 32px
└── Page padding: 24px (mobile: 16px)
```

### 1.4 Visual Effects

```
SHADOWS:
├── Subtle: 0 1px 2px rgba(0,0,0,0.3)
├── Card: 0 4px 20px rgba(0,0,0,0.4)
├── Elevated: 0 8px 32px rgba(0,0,0,0.5)
├── Glow (cyan): 0 0 20px rgba(0,212,255,0.3)
├── Glow (purple): 0 0 20px rgba(124,106,239,0.3)
├── Inset: inset 0 2px 4px rgba(0,0,0,0.3)
└── Button hover: 0 0 30px rgba(0,212,255,0.4)

BORDERS:
├── Default: 1px solid rgba(255,255,255,0.06)
├── Focus: 1px solid rgba(0,212,255,0.5)
├── Active: 1px solid rgba(0,212,255,0.8)
├── Radius small: 6px
├── Radius medium: 10px
├── Radius large: 16px
└── Radius full: 9999px

BACKDROP:
├── Blur: blur(12px)
├── Blur heavy: blur(20px)
├── Overlay: rgba(0,0,0,0.6)
└── Glass: rgba(10,10,26,0.8)
```

### 1.5 Animations

```
TRANSITION TIMINGS:
├── Instant: 100ms (hover)
├── Fast: 150ms (buttons)
├── Normal: 200ms (cards)
├── Slow: 300ms (modals)
└── Page: 400ms (routes)

EASING CURVES:
├── Standard: cubic-bezier(0.4, 0, 0.2, 1)
├── Enter: cubic-bezier(0, 0, 0.2, 1)
├── Exit: cubic-bezier(0.4, 0, 1, 1)
├── Bounce: cubic-bezier(0.68, -0.55, 0.265, 1.55)
└── Smooth: cubic-bezier(0.4, 0, 0.2, 1)

KEY ANIMATIONS:
├── Fade in: opacity 0→1, 200ms
├── Fade out: opacity 1→0, 150ms
├── Slide up: translateY(10px)→0, 200ms
├── Slide down: translateY(-10px)→0, 200ms
├── Scale in: scale(0.95)→1, 200ms
├── Pulse: scale 1→1.05→1, infinite
├── Glow pulse: box-shadow intensity cycle
├── Spin: rotate 0deg→360deg, 1s infinite
├── Wave: opacity wave across elements
└── Typing: cursor blink, 1s infinite
```

---

## 2. LAYOUT STRUCTURE

### 2.1 Application Shell

```
┌────────────────────────────────────────────────────────────────────────┐
│                         STATUS BAR (32px)                              │
│  [JARVIS Icon]  [Connection Status]    [Time]    [System Status]    │
├────────────┬───────────────────────────────────────────────────────────┤
│            │                                                           │
│  SIDEBAR   │                    MAIN CONTENT AREA                      │
│  (280px)   │                                                           │
│            │    ┌─────────────────────────────────────────────────┐   │
│  [Logo]    │    │                   PAGE HEADER                   │   │
│            │    │  [Page Title]              [Actions] [Profile] │   │
│  Navigation│    └─────────────────────────────────────────────────┘   │
│  ─────────│                                                           │
│  • Chat   │    ┌─────────────────────────────────────────────────┐   │
│  • Activity│    │                                                  │   │
│  • Finance │    │                  PAGE CONTENT                     │   │
│  • Monitor │    │                                                  │   │
│  • Workflow│    │                                                  │   │
│  • Settings│    │                                                  │   │
│            │    │                                                  │   │
│  ─────────│    │                                                  │   │
│  Voice    │    │                                                  │   │
│  [🎤]     │    │                                                  │   │
│            │    │                                                  │   │
│   [Volume]      │                                                  │   │
├────────────┴───────────────────────────────────────────────────────────┤
│   MINI STATS    │                                                     │
│   Uptime: 2d    │                                                     │
│   Tokens: 4.2M  │                                                     │
└─────────────────┴─────────────────────────────────────────────────────┘
```

### 2.2 Sidebar

```
┌─────────────────┐
│   LOGO AREA     │
│  ┌───────────┐  │
│  │  ●●●●●●   │  │  <- Animated dots (JARVIS)
│  │   J.A.R.  │  │
│  │   V.I.S   │  │
│  │  ●●●●●●   │  │
│  └───────────┘  │
├─────────────────┤
│   NAV ITEMS     │
│                 │
│  [Icon] Home    │  <- Chat
│  [Icon] Activity│ <- Soul state, stats
│  [Icon] $       │  <- Finance tracking
│  [Icon] 📊      │  <- System monitoring
│  [Icon] ⚡      │  <- Workflows
│  [Icon] ⚙      │  <- Settings
│                 │
├─────────────────┤
│   VOICE MODE    │
│                 │
│   ┌─────────┐   │
│   │   🎤   │   │  <- Large mic button
│   │  Listen │   │
│   │  ing... │   │
│   └─────────┘   │
│                 │
│   [Volume]      │
├─────────────────┤
│   MINI STATS    │
│   Uptime: 2d    │
│   Tokens: 4.2M  │
└─────────────────┘
```

---

## 3. COMPONENTS

### 3.1 GlassCard

```
GlassCard - Primary container component

VARIANTS:
├── Default
│   ├── Background: rgba(10,10,26,0.6)
│   ├── Border: 1px solid rgba(255,255,255,0.06)
│   ├── Blur: backdrop-blur(12px)
│   └── Shadow: 0 4px 20px rgba(0,0,0,0.3)
│
├── Elevated
│   ├── Background: rgba(10,10,26,0.8)
│   ├── Border: 1px solid rgba(0,212,255,0.2)
│   └── Shadow: 0 8px 32px rgba(0,0,0,0.4)
│
├── Interactive (hover)
│   ├── Border: rgba(0,212,255,0.4)
│   ├── Shadow: 0 0 20px rgba(0,212,255,0.2)
│   └── Scale: 1.01
│
└── Selected
    ├── Border: 2px solid #00D4FF
    ├── Glow: 0 0 30px rgba(0,212,255,0.3)
    └── Animation: subtle pulse
```

### 3.2 Button

```
Button - Primary interaction element

VARIANTS:
├── Primary (filled)
│   ├── Default: bg #00D4FF, text #000
│   ├── Hover: bg #00E5FF, glow
│   ├── Active: scale 0.98
│   └── Disabled: opacity 0.4
│
├── Secondary (outline)
│   ├── Default: border #00D4FF, text #00D4FF
│   ├── Hover: bg rgba(0,212,255,0.1)
│   └── Disabled: opacity 0.4
│
├── Ghost
│   ├── Default: text white/80
│   ├── Hover: bg white/5
│   └── Active: bg white/10
│
├── Danger
│   ├── Default: bg #EF4444
│   └── Hover: bg #F87171
│
SIZES:
├── Small: h 32px, px 12px, text 12px
├── Medium: h 40px, px 16px, text 14px
├── Large: h 48px, px 24px, text 16px
└── Icon only: w 40px, h 40px
```

### 3.3 Input Fields

```
Input - Text entry

STATES:
├── Default
│   ├── Background: rgba(255,255,255,0.03)
│   ├── Border: 1px solid rgba(255,255,255,0.06)
│   └── Text: white/80
│
├── Focus
│   ├── Border: 1px solid #00D4FF
│   ├── Glow: 0 0 10px rgba(0,212,255,0.3)
│   └── Label: color #00D4FF
│
├── Error
│   ├── Border: 1px solid #EF4444
│   ├── Icon: error icon
│   └── Helper text: red
│
├── Disabled
│   ├── Background: rgba(255,255,255,0.02)
│   ├── Text: white/40
│   └── Cursor: not-allowed
│
ELEMENTS:
├── Label (above)
├── Prefix icon (left)
├── Input field
├── Suffix icon (right)
└── Helper/error text (below)
```

### 3.4 Modal/Dialog

```
Modal - Overlay dialog

STRUCTURE:
┌─────────────────────────────────────┐
│  [Dimmed Background]                │
│  ┌───────────────────────────────┐  │
│  │  HEADER                        │  │
│  │  [Title]            [Close X] │  │
│  ├───────────────────────────────┤  │
│  │                                │  │
│  │  CONTENT                       │  │
│  │                                │  │
│  │                                │  │
│  ├───────────────────────────────┤  │
│  │  FOOTER                        │  │
│  │  [Cancel]        [Confirm]    │  │
│  └───────────────────────────────┘  │
└─────────────────────────────────────┘

ANIMATIONS:
├── Backdrop: fade in 200ms
├── Container: scale 0.95→1, fade in 200ms
├── Close: reverse animation 150ms
└── Click outside to close
```

### 3.5 Badge/Pill

```
Badge - Status indicators

TYPES:
├── Default
│   └── bg white/10, text white/60
│
├── Primary
│   └── bg cyan/20, text cyan
│
├── Success
│   └── bg green/20, text green
│
├── Warning
│   └── bg amber/20, text amber
│
├── Error
│   └── bg red/20, text red
│
└── Info
    └── bg blue/20, text blue

SIZES:
├── Small: px 6px, py 2px, text 10px
├── Medium: px 8px, py 4px, text 12px
└── Large: px 12px, py 6px, text 14px
```

### 3.6 Progress/Loading

```
ProgressBar - Linear progress

STRUCTURE:
┌────────────────────────────────────┐
│ ████████████░░░░░░░░░░░░░░░░░░░░ │
└────────────────────────────────────┘

VARIANTS:
├── Linear (horizontal bar)
│   ├── Track: bg white/10
│   ├── Fill: gradient cyan→teal
│   └── Animated: shimmer effect
│
├── Circular (spinner)
│   ├── Size: 24px, 32px, 48px
│   ├── Stroke: 3px
│   ├── Color: cyan
│   └── Animation: rotate 360deg
│
└── Skeleton (loading placeholder)
    ├── Animation: shimmer left→right
    ├── Color: white/5 → white/10
    └── Shape: match content
```

### 3.7 Tooltip

```
Tooltip - Hover information

BEHAVIOR:
├── Trigger: hover after 300ms delay
├── Position: top by default (auto-flip)
├── Arrow: small triangle pointing to target
└── Auto-dismiss: mouse leave

STYLE:
├── Background: #1A1A2E
├── Border: 1px solid white/10
├── Text: white/80, 12px
├── Padding: 8px 12px
├── Max width: 250px
└── Shadow: elevated
```

### 3.8 Toast/Notification

```
Toast - Non-blocking notifications

TYPES:
├── Success: green accent, check icon
├── Error: red accent, X icon
├── Warning: amber accent, warning icon
├── Info: cyan accent, info icon
└── Loading: cyan accent, spinner

POSITION:
└── Top-right, stacked (max 3 visible)

ANIMATION:
├── Slide in from right
├── Auto-dismiss after 5s
├── Manual dismiss button
└── Progress bar showing time remaining
```

### 3.9 Avatar

```
Avatar - User representation

SIZES:
├── Tiny: 24px (badges)
├── Small: 32px (list items)
├── Medium: 40px (cards)
├── Large: 64px (profile)
└── XLarge: 96px (hero)

TYPES:
├── Image (actual image)
├── Initials (fallback)
│   └── Background: gradient
└── Icon (no user)
```

### 3.10 Dropdown/Select

```
Dropdown - Selection menu

STRUCTURE:
┌─────────────────────────┐
│  [Selected Value    ▼]  │  <- Trigger
└─────────────────────────┘
         │
         ▼
┌─────────────────────────┐
│  🔍 Search...           │  <- Optional search
├─────────────────────────┤
│  ✓ Option 1             │  <- Selected
│  ○ Option 2             │
│  ○ Option 3             │
│  ─────────────────────  │  <- Divider
│  + Add new              │
└─────────────────────────┘

ANIMATIONS:
├── Open: scale 0.95→1, fade in
├── Close: reverse
├── Select: checkmark animate
└── Hover: background highlight
```

### 3.11 Tabs

```
Tabs - Content switcher

STYLES:
├── Underline (default)
│   ├── Inactive: text white/60
│   ├── Active: text cyan, underline cyan
│   └── Hover: text white/80
│
├── Pills
│   ├── Inactive: bg transparent
│   ├── Active: bg cyan/20, text cyan
│   └── Hover: bg white/5
│
└── Boxed
    ├── Inactive: border white/10
    ├── Active: border cyan, bg cyan/5
    └── Hover: border white/20
```

### 3.12 Table

```
Table - Data display

STRUCTURE:
┌────────────────────────────────────────────────────┐
│  [Search]                    [Filter ▼] [Columns] │
├────────────────────────────────────────────────────┤
│  Col1 ▼  │  Col2 ▼  │  Col3 ▼  │  Col4 ▼          │
├────────────────────────────────────────────────────┤
│  Data    │  Data    │  Data    │  [Actions]       │
│  Data    │  Data    │  Data    │  [Actions]       │
│  Data    │  Data    │  Data    │  [Actions]       │
├────────────────────────────────────────────────────┤
│  ◀ 1 2 3 ... 10 ▶     Showing 1-20 of 200          │
└────────────────────────────────────────────────────┘

FEATURES:
├── Sortable columns (click header)
├── Resizable columns (drag border)
├── Row hover highlight
├── Row selection (checkbox)
├── Expandable rows
├── Sticky header
└── Pagination
```

---

## 4. PAGES

### 4.1 Login/PIN Page

```
┌────────────────────────────────────────────────────┐
│                                                    │
│              ┌────────────────────┐               │
│              │     ● ● ● ●        │               │  <- PIN dots
│              │                    │               │
│              │   [1] [2] [3]      │               │
│              │   [4] [5] [6]      │               │  <- Numpad
│              │   [7] [8] [9]      │               │
│              │       [0] [⌫]     │               │
│              │                    │               │
│              │  [Use Face ID]     │               │  <- Optional
│              └────────────────────┘               │
│                                                    │
│                  J.A.R.V.I.S.                      │
│              ─────────────────                     │
│              Enter your PIN                        │
│                                                    │
└────────────────────────────────────────────────────┘

ANIMATIONS:
├── PIN dots fill with scale bounce
├── Wrong PIN: shake animation, red flash
├── Success: green pulse, slide to home
└── Background: subtle grid animation
```

### 4.2 Chat Page (Main)

```
┌─────────────────────────────────────────────────────────────┐
│  [JARVIS]  J.A.R.V.I.S.                      [Voice] [⚙]  │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                                                      │   │
│  │  [AI Avatar]  Good morning, Sir.                   │   │
│  │                   How may I assist you today?       │   │
│  │                   ── 10:42 AM                       │   │
│  │                                                      │   │
│  ├─────────────────────────────────────────────────────┤   │
│  │                                                      │   │
│  │       Search the web for latest AI news...   [Me]  │   │
│  │       ── 10:43 AM                            │   │
│  │                                         │   │
│  ├─────────────────────────────────────────────────────┤   │
│  │                                                      │   │
│  │  [AI Avatar]  Here's what I found...               │   │
│  │  ┌────────────────────────────────────────────┐     │   │
│  │  │ [Card] AI Breakthrough - Article          │     │   │
│  │  │ [Card] New Model Released - Article        │     │   │
│  │  └────────────────────────────────────────────┘     │   │
│  │                   ── 10:43 AM                       │   │
│  │                                                      │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  ┌────────────────────────────────────────────┐ [Send]      │
│  │ Type your message...                    │    ➤        │
│  └────────────────────────────────────────────┘              │
│  [🎤] [📎] [📷] [⚡]                              [⚙]       │
└─────────────────────────────────────────────────────────────┘

MESSAGE TYPES:
├── Text (basic)
├── Markdown (rendered)
├── Code blocks (syntax highlighted)
├── Images (lightbox on click)
├── Cards (rich previews)
├── Lists (bullet/numbered)
├── Tables
├── Voice message (waveform)
└── System messages (centered, subtle)

INPUT AREA:
├── Text input (auto-expand, max 200px)
├── Attachment button (files)
├── Image capture (camera)
├── Quick actions (Lightning menu)
├── Voice input (hold to record)
└── Send button (Enter to send)

SIDEBAR (collapsible):
├── Conversation list
├── Search conversations
├── New chat button
├── Device selector
└── Export options
```

### 4.3 Activity Page (Soul State)

```
┌─────────────────────────────────────────────────────────────┐
│  Activity                                    [Time Range ▼] │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  SOUL STATE                                          │  │
│  │  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐   │  │
│  │  │    😊       │ │    🧠       │ │    ❤️       │   │  │
│  │  │   Mood      │ │  Personality│ │  Facts      │   │  │
│  │  │  curious    │ │  Depth: 87% │ │    76       │   │  │
│  │  │             │ │  Wit: 72%    │ │  learned    │   │  │
│  │  └─────────────┘ └─────────────┘ └─────────────┘   │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
│  ┌─────────────────────┐  ┌─────────────────────────────┐│
│  │  USAGE STATS        │  │  CONVERSATION INSIGHTS      ││
│  │  ┌───────────────┐  │  │                             ││
│  │  │ ████████ 80%  │  │  │  Most active: Evening     ││
│  │  │ Today: 45K    │  │  │  Topics: Tech, AI         ││
│  │  │ Month: 1.2M   │  │  │  Avg response: 2.3s       ││
│  │  │ Cost: $3.45   │  │  │  Sessions: 156           ││
│  │  └───────────────┘  │  │                             ││
│  └─────────────────────┘  └─────────────────────────────┘│
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  RECENT FACTS LEARNED                               │  │
│  │  ┌────────────────────────────────────────────────┐ │  │
│  │  │ • User prefers dark mode                        │ │  │
│  │  │ • Working on AI project                         │ │  │
│  │  │ • Likes technology news                         │ │  │
│  │  └────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  REMINDERS & GOALS                        [+ Add]   │  │
│  │  ┌────────────────────────────────────────────────┐ │  │
│  │  │ 🔔 Meeting at 3pm                    [Complete] │ │  │
│  │  │ 🎯 Learn Python by Q1                  [Edit]   │ │  │
│  │  └────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 4.4 Finance Page

```
┌─────────────────────────────────────────────────────────────┐
│  Finance                              [+ Add] [📊] [📅]    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  BALANCE OVERVIEW                                    │  │
│  │  ┌────────────┐ ┌────────────┐ ┌────────────┐       │  │
│  │  │  Income    │ │  Expenses  │ │  Balance   │       │  │
│  │  │  +$5,200   │ │  -$2,340   │ │  $2,860    │       │  │
│  │  │  this month│ │  this month│ │  available │       │  │
│  │  └────────────┘ └────────────┘ └────────────┘       │  │
│  │                                                      │  │
│  │       ████████████████████████████████████░░░       │  │
│  │       60% of budget used                           │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
│  ┌─────────────────────────┐ ┌───────────────────────────┐│
│  │  SPENDING BY CATEGORY   │ │  MONTHLY TRENDS          ││
│  │                          │ │                           ││
│  │  Food      ████  35%    │ │      $     $     $        ││
│  │  Transport ██    20%    │ │     /\    /\    /\       ││
│  │  Shopping   ██    18%    │ │    /  \  /  \  /  \      ││
│  │  Bills     █     12%    │ │   Jan  Feb  Mar           ││
│  │  Other     █     15%    │ │                           ││
│  └─────────────────────────┘ └───────────────────────────┘│
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  RECENT TRANSACTIONS                    [Filter ▼]   │  │
│  │  ┌────────────────────────────────────────────────┐ │  │
│  │  │ 🍕 Food     Lunch        -$12.50   Today       │ │  │
│  │  │ 🚕 Transport Uber        -$24.00   Today       │ │  │
│  │  │ 🛒 Shopping Amazon        -$89.99   Yesterday  │ │  │
│  │  │ 💰 Salary   Deposit    +$3,500    Mar 1        │ │  │
│  │  └────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 4.5 Monitoring Page

```
┌─────────────────────────────────────────────────────────────┐
│  System Monitor                                  [Refresh] │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐         │
│  │   CPU   │ │  RAM    │ │  Disk   │ │ Network │         │
│  │  ┌───┐  │ │  ┌───┐  │ │  ┌───┐  │ │  ┌───┐  │         │
│  │  │78%│  │ │  │62%│  │ │  │45%│  │ │  │↑↓ │  │         │
│  │  └───┘  │ │  └───┘  │ │  └───┘  │ │  └───┘  │         │
│  │ ████░░  │ │ ████░░  │ │ ██░░░░  │ │         │         │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘         │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  PROCESSES                                [Search]   │  │
│  │  ┌────────────────────────────────────────────────┐ │  │
│  │  │ Name          │ CPU │ RAM  │ Status            │ │  │
│  │  │ chrome.exe    │ 12% │ 1.2G │ Running           │ │  │
│  │  │ code.exe      │ 8%  │ 2.1G │ Running           │ │  │
│  │  │ node.exe      │ 5%  │ 450M │ Running           │ │  │
│  │  └────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  SYSTEM LOGS                           [Clear] [📥]  │  │
│  │  ┌────────────────────────────────────────────────┐ │  │
│  │  │ 10:45:32  INFO   Service started              │ │  │
│  │  │ 10:45:35  WARN   Memory usage high            │ │  │
│  │  │ 10:46:01  ERROR  Connection timeout           │ │  │
│  │  └────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  QUICK ACTIONS                                       │  │
│  │  [Restart] [Clear Cache] [Reboot] [Screenshot]      │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 4.6 Workflows Page (Visual Builder)

```
┌─────────────────────────────────────────────────────────────┐
│  Workflows                          [+ New] [Import]       │
├────────────┬────────────────────────────────────────────────┤
│  ACTIONS   │                                                │
│            │  ┌──────────────────────────────────────────┐  │
│  [📝] Log  │  │                                          │  │
│  [🔔] Notif│  │           CANVAS AREA                   │  │
│  [🌐] Webh │  │                                          │  │
│  [📧] Email│  │     ┌──────┐                            │  │
│  [⏱️] Delay │  │     │ Log  │────┐                      │  │
│  [⚡] Skill │  │     └──────┘    │                      │  │
│  [🌐] Brow.│  │              ┌───┴────┐                 │  │
│  [💻] Code │  │              │ Notif  │                 │  │
│  [📁] File │  │              └─────────┘                 │  │
│  [🔀] Cond.│  │                                          │  │
│            │  │                                          │  │
│            │  └──────────────────────────────────────────┘  │
│            │                                                │
│            │  [+ Add Step]                                 │
├────────────┴────────────────────────────────────────────────┤
│  CONFIGURATION                   ┌─────────────────────────┐│
│  Step ID: step_1                 │                         ││
│  Name: Send Notification         │   STEP CONFIG FORM      ││
│  Action: notification            │                         ││
│  ─────────────────               │   [Title ]              ││
│  Timeout: 30s                    │   [Message]             ││
│  Retry: ○ Enabled                │   [Priority ▼]         ││
│     Max: 3                        │                         ││
│  ─────────────────               │   [Save]                ││
│  [▶ Test Step]                   │                         ││
└───────────────────────────────────┴─────────────────────────┘
```

### 4.7 Settings Page

```
┌─────────────────────────────────────────────────────────────┐
│  Settings                                                  │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┬────────────────────────────────────────┐ │
│  │ General      │                                        │ │
│  │ Voice        │  GENERAL SETTINGS                      │ │
│  │ Appearance   │  ┌────────────────────────────────┐   │ │
│  │ Security     │  │ Assistant Name                 │   │ │
│  │ Integrations │  │ [J.A.R.V.I.S.              ]   │   │ │
│  │ API Keys     │  └────────────────────────────────┘   │ │
│  │ Privacy      │  ┌────────────────────────────────┐   │ │
│  │ About        │  │ User Title                     │   │ │
│  │              │  │ [Sir                        ]   │   │ │
│  │              │  └────────────────────────────────┘   │ │
│  │              │                                        │ │
│  │              │  Language: English ▼                  │ │
│  │              │  Timezone: IST (UTC+5:30) ▼          │ │
│  │              │                                        │ │
│  │              │  [ ] Auto-start on boot              │ │
│  │              │  [✓] Minimize to tray                │ │
│  │              │  [✓] Show notifications             │ │
│  │              │                                        │ │
│  │              │  [Save Changes]                       │ │
│  └──────────────┴────────────────────────────────────────┘ │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 4.8 Voice Mode Overlay

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│                    ┌─────────────────┐                     │
│                    │                 │                     │
│                    │    ◉ ◉ ◉ ◉     │  <- Voice waveform   │
│                    │                 │                     │
│                    │    Listening   │                     │
│                    │                 │                     │
│                    │  "Tell me the  │  <- Transcription    │
│                    │   weather..."  │                     │
│                    │                 │                     │
│                    └─────────────────┘                     │
│                                                             │
│           [✕ Close]        [🎤 Mute]                      │
│                                                             │
└─────────────────────────────────────────────────────────────┘

STATES:
├── Listening (blue glow, wave animation)
├── Processing (purple pulse, spinner)
├── Speaking (green glow, text appears)
├── Idle (subtle pulse, ready state)
└── Error (red, retry option)
```

---

## 5. KEY INTERACTIONS

### 5.1 Navigation

```
SIDEBAR:
├── Click nav item → page transition (fade + slide)
├── Hover → highlight + tooltip
├── Active → cyan accent bar left
├── Collapse → icon only mode
└── Voice button → voice overlay
```

### 5.2 Chat

```
MESSAGES:
├── Send → message appears bottom, scrolls
├── Receive → slides in from bottom
├── Typing indicator → 3 dots pulse
├── Load more → prepend, maintain scroll
└── Delete → slide out + fade

INPUT:
├── Focus → expand slightly, glow border
├── Enter → send (Shift+Enter for newline)
├── Attach → file picker modal
├── Voice → hold button to record
└── Send → button pulse animation
```

### 5.3 Modals

```
OPEN:
├── Click trigger → backdrop fade in
├── Modal scale up + fade in
├── Focus trap inside modal
└── Body scroll lock

CLOSE:
├── Click outside → reverse animation
├── Press Escape → reverse animation
├── Click X → reverse animation
└── Complete action → success animation then close
```

---

## 6. RESPONSIVE BREAKPOINTS

```
MOBILE: < 640px
├── Sidebar → bottom nav
├── Single column layout
├── Full-width cards
├── Hidden columns in tables
└── Larger touch targets (min 44px)

TABLET: 640px - 1024px
├── Collapsible sidebar
├── 2-column grids
├── Condensed cards
└── Hover states available

DESKTOP: 1024px - 1440px
├── Full sidebar
├── 3-4 column grids
├── All features visible
└── Optimal experience

LARGE: > 1440px
├── Max-width container
├── Centered content
└── Extra padding
```

---

## 7. ICONS

```
ICON SET: Lucide React

ICON SIZES:
├── Tiny: 12px (badges)
├── Small: 16px (inline)
├── Default: 20px (buttons)
├── Medium: 24px (headers)
├── Large: 32px (hero)
└── XLarge: 48px (empty states)

ICON STYLES:
├── Outline (default)
├── Filled (highlights)
├── Duotone (accent + outline)
└── Custom JARVIS-style (future)
```

---

## 8. ACCESSIBILITY

```
REQUIREMENTS:
├── Keyboard navigation (Tab, Enter, Escape)
├── Focus visible (cyan outline)
├── ARIA labels on interactive elements
├── Screen reader announcements for dynamic content
├── Color contrast ratio ≥ 4.5:1
├── Touch targets ≥ 44px
├── Reduced motion option
└── High contrast mode support
```

---

## 9. WORKFLOW BUILDER - DETAILED ACTION BLOCKS

### 9.1 Action Block Types

| Block | Icon | Description | Parameters |
|-------|------|-------------|------------|
| **Log** | Terminal/Console | Log messages to console | message |
| **Notification** | Bell | Send system notifications | title, message, priority |
| **Webhook** | Globe | HTTP POST/GET to external URLs | url, method, headers, body |
| **Email** | Mail | Send emails via Gmail | to, subject, body, attachments |
| **LLM** | Sparkles/Brain | AI call with Groq | prompt, model, temperature, max_tokens |
| **Delay** | Timer | Wait/sleep for X seconds | duration |
| **Run Skill** | Zap | Execute automation skill | skill_name, params |
| **Reminder** | Bell+Clock | Create time-based reminder | title, message, remind_at |
| **Browser Scrape** | Web Spider | Scrape data from URLs | url, selectors, extraction_type |
| **Browser Navigate** | Compass | Navigate browser to URL | url, wait_for |
| **Screenshot** | Camera | Capture webpage screenshot | url, full_page |
| **HTTP Request** | Arrow | Custom HTTP requests | url, method, headers, body, timeout |
| **Shell Command** | Terminal | Execute PowerShell commands | command, timeout, working_dir |
| **Python Code** | Code | Run Python code | code, timeout, globals |
| **File Operation** | Folder | Read/write files | operation, path, content |
| **Condition** | Git Branch | If/else logic | condition_expr, true_steps, false_steps |
| **Switch** | Switch Icon | Multi-branch logic | variable, cases, default |
| **Parallel** | Layers | Run multiple steps together | steps, wait_all |

### 9.2 Node Visual Design

```
┌─────────────────────────────────────┐
│  [Icon]  Step Name             [⚙] │  <- Header (drag handle)
├─────────────────────────────────────┤
│  Action: notification                │  <- Body
│  Status: ✓ Completed                │
│  Duration: 2.3s                      │
├─────────────────────────────────────┤
│  ● ─────────────────────── ●         │  <- Ports (input/output)
└─────────────────────────────────────┘

NODE STATES:
├── Idle: Default cyan border (#00D4FF/30)
├── Hover: Brighter glow, scale 1.02
├── Selected: Full cyan border, glow
├── Running: Pulsing animation, spinner
├── Success: Green checkmark, green glow
├── Error: Red X, red border, error message
└── Disabled: Grayed out, 50% opacity
```

### 9.3 Connection Lines

```
STYLE:
├── Color: #00D4FF (cyan)
├── Width: 2px
├── Style: Animated dashed (moving)
├── Animation: Dash offset cycle (1s)
├── Arrow: 8px triangle at end
└── Hover: Width 3px, brighter glow

CONNECTOR TYPES:
├── Success: #4ADE80 (green)
├── Error: #EF4444 (red)
├── Running: #00D4FF (cyan, animated)
└── Pending: #6B7280 (gray)
```

---

## 10. J.A.R.V.I.S SPECIFIC ELEMENTS

### 10.1 Branding

```
LOGO:
├── Primary: JARVIS hexagon with circuit lines
├── Secondary: Simple "J" with glow
└── Animated dots (6 dots, wave animation)

COLORS:
├── Primary: #00D4FF (Cyan - JARVIS core)
├── Secondary: #7C6AEF (Purple - AI)
└── Accent: #4ECDC4 (Teal - Success)

ANIMATIONS:
├── Logo pulse: subtle glow pulse (3s)
├── Loading dots: sequential wave
├── Voice waveform: real-time audio visualization
└── Connection status: breathing animation
```

### 10.2 Voice Interactions

```
WAKE WORD: "Jarvis" (configurable)

VOICE STATES:
├── Idle: Subtle pulse on mic icon
├── Listening: Blue glow, waveform animating
├── Processing: Purple pulse, spinner
├── Speaking: Green glow, text appearing
├── Error: Red flash, retry option
└── Muted: Gray, crossed out mic

WAVEFORM VISUALIZATION:
├── 5 bars, heights based on audio amplitude
├── Color: gradient cyan → teal
├── Animation: 60fps smooth transitions
└── Style: retro-futuristic
```

### 10.3 System Messages

```
JARVIS STYLE MESSAGES:
├── "Very well, Sir."
├── "At your service."
├── "As you wish."
├── "Processing..."
├── "I've begun the task."
└── "Task complete, Sir."

NOTIFICATIONS:
├── "You have a new email."
├── "I've scheduled a reminder."
├── "The weather today is..."
├── "Your meeting starts in 15 minutes."
└── "I've noticed something interesting..."
```

---

## 11. IMPLEMENTATION NOTES

### 11.1 Tech Stack

```
FRONTEND:
├── React 18+ with TypeScript
├── Vite for build tooling
├── Tailwind CSS for styling
├── React Router for navigation
├── Framer Motion for animations
├── ReactFlow for workflow builder
├── Lucide React for icons
└── Zustand for state management

STYLING APPROACH:
├── CSS variables for theming
├── Tailwind for utility classes
├── Custom GlassCard component
├── Emotion/styled-components for complex components
└── CSS modules for page-specific styles
```

### 11.2 Performance Targets

```
LOAD TIMES:
├── Initial load: < 2s
├── Route transition: < 300ms
├── Modal open: < 100ms
└── Input response: < 50ms

OPTIMIZATIONS:
├── Code splitting per route
├── Image lazy loading
├── Virtual scrolling for lists
├── Memo for expensive computations
├── Debounced inputs
└── Service worker for caching
```

---

*Document Version: 1.0*
*Last Updated: 2026-03-05*
*Project: J.A.R.V.I.S - Personal AI Assistant*
