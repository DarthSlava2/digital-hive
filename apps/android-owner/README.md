# Android app for apiary owners

The app wraps the existing owner Next.js site, preserving its site routes and workflows, including file upload and voice-journal microphone permission.

Install Android Studio with Android SDK platform 35 and JDK 17+. Start the stack with `start-site.bat`, then build from Android Studio or with its bundled Gradle 8.9+:

```powershell
gradle -p apps/android-owner assembleDebug -POWNER_URL=http://192.168.1.20:3000
```

Replace the URL with the computer's Wi-Fi IPv4 address. The phone and computer must use the same network, and the API/site launcher must be running. APK output: `apps/android-owner/app/build/outputs/apk/debug/app-debug.apk`.
