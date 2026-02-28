 Design a full-screen "Live Call" overlay for a dark-themed AI assistant called J.A.R.V.I.S. The app's design language is glassmorphism with a deep navy/black background (#050510), purple accent (#7C6AEF), teal secondary (#4ECDC4), and soft white text (93% opacity). Font: Inter or SF Pro.
>
> Screen: Active Call (mobile-first, 390px wide, also show desktop 1440px variant)
>
> Top Section — Identity + Status
> - Centered circular avatar (80px) with a gradient fill (purple → teal) containing "J" monogram
> - Animated concentric pulse rings around the avatar that change color by state:
> - Listening = purple pulse (slow, breathing rhythm)
> - Thinking/Processing = amber pulse (medium speed)
> - Speaking = teal pulse (fast, energetic)
> - Below avatar: "J.A.R.V.I.S" in 18px semibold, letter-spacing 2px
> - Subtitle: "Live Call" in 13px, 50% opacity white
> - Call timer: "02:34" in monospace, purple accent color
> - Small status pill/badge showing current state: "Listening..." / "Thinking..." / "Speaking..." with a colored dot matching the pulse
>
> Middle Section — Thinking Steps (collapsible)
> - When the AI is reasoning through a complex question, show a compact collapsible card titled "Thinking..." with a brain/sparkle icon
> - Inside: a vertical stepper/timeline with 3-5 steps, each showing:
> - A small step number circle (12px)
> - Step title in 12px semibold (e.g. "Clarifying the question")
> - Optional: 1-line content in 11px, 60% opacity
> - Confidence dot: green/yellow/red
> - The card should have a glass background (rgba white 3%, 1px border at 6% opacity), rounded 16px
> - When not thinking, this section is hidden (smooth height animation)
> - This card should NOT dominate the screen — keep it compact, max 160px height with scroll
>
> Middle Section — Conversation Transcript
> - A scrollable area (flex-grow) showing the conversation in a chat-bubble style:
> - User messages: right-aligned, purple tint background (15% opacity), rounded 12px
> - Jarvis messages: left-aligned, teal tint background (8% opacity), rounded 12px
> - Activity messages (tool usage like "Searching the web...", "Setting reminder..."): centered, amber dashed border, italic, 11px, very subtle
> - Messages should be compact (12-13px font, tight padding 6px 12px)
> - Auto-scrolls to bottom
> - Glass container with 1px border, rounded 16px
> - Max height ~40% of viewport, scrollable
>
> Bottom Section — Controls
> - Primary: Large red circular "End Call" button (64px), with phone-hangup icon, red glow shadow
> - Secondary row (smaller, 40px icons, glass background):
> - Mute/unmute mic toggle
> - Speaker on/off toggle
> - Expand/collapse transcript toggle
> - The controls sit on a subtle glass bar at the bottom
>
> States to show:
> 1. "Listening" — pulse rings active (purple), status says "Listening...", transcript visible
> 2. "Thinking" — thinking card expanded with stepper animation, amber pulse, status says "Reasoning..."
> 3. "Speaking" — teal pulse, waveform visualization around avatar (optional), Jarvis message appearing
> 4. "Tool in progress" — activity bubble visible ("Setting reminder for 5pm..."), amber spinner
>
> Visual details:
> - Everything uses backdrop-filter: blur(24px) glassmorphism
> - Subtle gradient mesh or noise texture on the background
> - Transitions between states should feel smooth (300ms ease)
> - The overall vibe: like a premium phone call screen (think iOS call UI meets sci-fi HUD)
> - Dark, minimal, elegant — NOT cluttered
>
> Deliverables: High-fidelity frames for mobile (390x844) and desktop (1440x900), all 4 states, light interaction annotations.