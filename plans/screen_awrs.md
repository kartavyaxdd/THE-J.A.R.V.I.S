# 🖥️ Screen Awareness MVP: Phase 1 To-Do List

### 1. Core Services (The Foundation) ✅
- [x] **Create screen_service.py**: A new service to handle low-level OS calls.
- [x] **Implement take_screenshot**: Use the verified PowerShell bridge to save a silent screenshot to `tmp/screenshots/current_screen.png`.
- [x] **Implement get_active_window**: Add a PowerShell script to fetch the current focused Process Name and Window Title (e.g., Code.exe | long_term_memory.py).

### 2. Agent Tools (Connecting to Jarvis) ✅
- [x] **Create AnalyzeScreenTool**:
    - [x] Triggers take_screenshot.
    - [x] Sends the image to the existing VisionService.
    - [x] Returns a detailed description of what is visible.
- [x] **Create GetActiveWindowTool**: Returns the current focused app name.
- [x] **Register Tools**: Add these to `create_core_tools` in `core_tools.py`.

### 3. Proactive "Jarvis Mode" (The "Insane Teaser" Part) ✅
- [x] **Create ScreenPollingJob**: Add a background job to `proactive_service.py` that checks the active window every 30-60 seconds.
- [x] **Implement Delta Detection**: Only trigger a comment if the active window changes (e.g., switching from Chrome to VS Code).
- [x] **Template context-aware nudges**:
    - [x] If Window == "VS Code" → "You're editing the [Module Name] again."
    - [x] If Window == "Youtube.com" → "Taking a break, or researching?"

### 4. Frontend & Commands ✅
- [x] **Add Command Trigger**: Enable the voice/text command "What's on my screen?".
- [x] **UI Feedback**: Show a small camera/screen icon in the Chat UI when Jarvis is "looking" at the screen.
