# J.A.R.V.I.S Android Client - PRD

## Original Problem Statement
Build a native Android (Kotlin/Jetpack Compose) client for the J.A.R.V.I.S AI assistant FastAPI backend. The app emphasizes:
- Voice-first interface with Porcupine wake word
- Robust security (PIN + Biometric)
- Offline resilience
- Iron Man-style glassmorphism UI

## Architecture
- **Tech Stack**: Kotlin, Jetpack Compose, Material 3, Hilt DI, Room, Retrofit, Ktor WebSockets
- **Min SDK**: 24 (Android 7.0)
- **Target SDK**: 34 (Android 14)
- **Backend**: FastAPI on localhost via ngrok tunnel

## User Personas
1. **Primary User**: Personal J.A.R.V.I.S user accessing assistant from mobile
2. **Power User**: Uses voice commands, wake word, and device integrations

## Core Requirements
- [x] PIN + Biometric authentication
- [x] Real-time chat with streaming responses
- [x] Voice mode with wake word detection
- [x] Offline message queueing
- [x] Room database for chat caching
- [x] Soul state monitoring
- [x] Dark glassmorphism UI

## What's Been Implemented (Jan 2026)
### Phase 1 - Complete Android Project
- 33 Kotlin source files
- Full Gradle build configuration
- Hilt dependency injection
- Retrofit REST API client (all backend endpoints)
- Ktor WebSocket manager
- Room database with DAOs
- DataStore preferences
- 5 ViewModels (Auth, Chat, Voice, Activity, Settings)
- 5 Screens (Auth, Lock, Chat, Voice, Activity, Settings)
- UI components (GlassCard, MarkdownText)
- VoiceService with Porcupine wake word
- SyncWorker for offline queue
- Device utilities (battery, volume, flashlight)
- Complete theme with Iron Man colors

### API Endpoints Integrated
- Auth: status, login, verify, cross-device
- Chat: send, realtime, sessions, history
- Soul: state, learnings, introspection
- Goals, Reminders, Finance (all CRUD)
- Voice: status, WebSocket events
- Settings, Usage stats, Health

## Prioritized Backlog

### P0 (Critical)
- [ ] Build and test on actual Android device
- [ ] WebSocket streaming for chat responses

### P1 (High)
- [ ] Full-duplex voice audio streaming
- [ ] Firebase Cloud Messaging integration
- [ ] Finance tracking screen

### P2 (Medium)
- [ ] Morning report notifications
- [ ] Cross-device unlock QR code
- [ ] PC command integration
- [ ] Document/image attachment

### P3 (Low)
- [ ] Charts for mood/spending trends
- [ ] Deep linking support
- [ ] Widget for quick actions

## Next Tasks
1. Open project in Android Studio
2. Build debug APK
3. Test on physical device with ngrok tunnel
4. Verify chat and voice functionality
