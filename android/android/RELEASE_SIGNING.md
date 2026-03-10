# Android Release Signing

The `android` project supports optional release signing through `local.properties` or environment variables.

Supported keys:

- `releaseStoreFile` or `JARVIS_RELEASE_STORE_FILE`
- `releaseStorePassword` or `JARVIS_RELEASE_STORE_PASSWORD`
- `releaseKeyAlias` or `JARVIS_RELEASE_KEY_ALIAS`
- `releaseKeyPassword` or `JARVIS_RELEASE_KEY_PASSWORD`
- `jarvisAllowCleartextRelease` or `JARVIS_ALLOW_CLEARTEXT_RELEASE`

Example `local.properties` entries:

```properties
releaseStoreFile=C\:\\path\\to\\jarvis-release.jks
releaseStorePassword=your-store-password
releaseKeyAlias=your-key-alias
releaseKeyPassword=your-key-password
jarvisAllowCleartextRelease=false
```

Build commands:

```powershell
.\gradlew.bat assembleDebug
.\gradlew.bat assembleRelease
```

Outputs:

- Debug APK: `app/build/outputs/apk/debug/app-debug.apk`
- Signed release APK: `app/build/outputs/apk/release/app-release.apk` when signing is configured
- Unsigned release APK: `app/build/outputs/apk/release/app-release-unsigned.apk` when signing is not configured
