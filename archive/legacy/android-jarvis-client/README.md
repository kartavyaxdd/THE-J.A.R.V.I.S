# J.A.R.V.I.S Android Client

A native Android client for the J.A.R.V.I.S AI assistant backend. Built with Kotlin, Jetpack Compose, and Material 3.

## Features

### Core Functionality
- **Real-time Chat**: WebSocket-based streaming chat with markdown rendering
- **Voice Mode**: Wake word detection ("Jarvis") with Picovoice Porcupine
- **Offline Support**: Message queueing and local caching with Room
- **Biometric Auth**: PIN + fingerprint/face unlock with Android BiometricPrompt

### UI/UX
- **Dark Glassmorphism**: Iron Man-inspired design with translucent surfaces
- **Bottom Navigation**: Chat, Voice, Activity, Settings
- **Streaming Responses**: Real-time text streaming with thinking indicators
- **Markdown Support**: Code blocks, bold, headers rendering

### Monitoring
- **System Health**: API/WebSocket/Service status
- **Soul State**: Mood, personality, relationship depth
- **Usage Stats**: Token usage and cost tracking
- **Goals & Reminders**: View active goals and pending reminders

## Requirements

- Android 7.0+ (API 24+)
- Target SDK: Android 14 (API 34)
- J.A.R.V.I.S backend accessible via tunnel (ngrok/Cloudflare)

## Configuration

### Change Backend URL

1. **Build-time**: Edit `app/build.gradle.kts`:
   ```kotlin
   buildConfigField("String", "BASE_URL", "\"https://YOUR-TUNNEL-URL\"")
   ```

2. **Runtime**: Go to Settings > Backend URL in the app

### Picovoice Access Key

Get a free access key from [Picovoice Console](https://console.picovoice.ai/) and update in `app/build.gradle.kts`:
```kotlin
buildConfigField("String", "PORCUPINE_ACCESS_KEY", "\"YOUR-KEY\"")
```

## Permissions

The app requires these permissions:
- `INTERNET` - Network communication
- `RECORD_AUDIO` - Voice mode
- `CAMERA` - Flashlight control
- `USE_BIOMETRIC` - Biometric unlock
- `POST_NOTIFICATIONS` - Foreground service notifications
- `FOREGROUND_SERVICE_MICROPHONE` - Background voice listening

## Building

### Prerequisites
- Android Studio Hedgehog (2023.1.1) or later
- JDK 17
- Android SDK 34

### Build Steps

```bash
# Clone or copy the project
cd android-jarvis-client

# Build debug APK
./gradlew assembleDebug

# Build release APK
./gradlew assembleRelease

# Install on connected device
./gradlew installDebug
```

## Project Structure

```
app/src/main/java/com/jarvis/client/
├── JarvisApplication.kt        # Application class with Hilt
├── MainActivity.kt             # Main activity
├── data/
│   ├── api/
│   │   ├── JarvisApiService.kt # Retrofit API interface
│   │   ├── AuthInterceptor.kt  # Auth token injection
│   │   └── WebSocketManager.kt # Ktor WebSocket client
│   ├── local/
│   │   ├── JarvisDatabase.kt   # Room database
│   │   └── PreferencesManager.kt # DataStore preferences
│   ├── model/                  # Data models (match backend)
│   └── repository/
│       └── JarvisRepository.kt # Data layer
├── di/
│   └── AppModule.kt            # Hilt dependency injection
├── service/
│   ├── VoiceService.kt         # Foreground voice service
│   └── SyncWorker.kt           # WorkManager sync
├── ui/
│   ├── JarvisApp.kt            # Main Compose navigation
│   ├── theme/                  # Colors, typography, theme
│   ├── components/             # Reusable UI components
│   ├── screens/                # Screen composables
│   └── viewmodel/              # ViewModels
└── utils/
    └── Utils.kt                # Device utilities
```

## API Endpoints Used

The client communicates with these backend endpoints:

### Auth
- `GET /auth/status` - Check if auth required
- `POST /auth/login` - Login with PIN
- `GET /auth/verify` - Verify token

### Chat
- `POST /chat` - Send message (non-streaming)
- `POST /chat/realtime` - Send with web search
- `GET /chat/sessions` - List chat sessions
- `GET /chat/history/{id}` - Get chat history

### Soul
- `GET /soul/state` - Current mood/personality
- `GET /soul/learnings` - Learning journal
- `GET /soul/introspection` - Self-reflection

### Other
- `GET /health` - System health
- `GET /reminders` - List reminders
- `GET /goals` - List goals
- `GET /stats/usage` - Token usage

### WebSocket
- `WS /voice/ws` - Voice events stream

## Updating Without Coding

1. **Change Backend URL**: Settings > Backend URL
2. **Toggle Features**: Settings > Wake Word, Biometric, Auto-Lock
3. **Clear Data**: Settings > Logout (clears auth, keeps cache)

## Troubleshooting

### Connection Issues
- Verify backend is running and accessible
- Check ngrok tunnel is active
- Ensure URL includes `https://`

### Voice Not Working
- Grant microphone permission in Android settings
- Check Porcupine access key is valid
- Restart voice service from Voice screen

### Auth Loop
- Clear app data: Settings > Apps > J.A.R.V.I.S > Clear Data
- Re-enter PIN

## Architecture

- **MVVM**: ViewModels with StateFlow
- **Repository Pattern**: Single source of truth
- **Hilt**: Dependency injection
- **Room**: Local caching
- **WorkManager**: Background sync
- **Ktor**: WebSocket communication
- **Retrofit**: REST API calls

## Design Spec

Colors:
- DeepBlack: `#0A0A0F`
- PrimaryPurple: `#7C6AEF`
- CyanAccent: `#00D4FF`
- TealSuccess: `#4ECDC4`
- AmberWarning: `#F59E0B`

Text opacity:
- Primary: 100%
- Secondary: 80%
- Tertiary: 40%

## License

Private - For personal use with J.A.R.V.I.S backend.
