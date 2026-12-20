# Construction Field mobile app

## Connecting a phone to the backend

The phone cannot use `127.0.0.1` or `localhost` to reach a backend running on a development computer. Those addresses point to the phone itself.

The built-in default is `http://127.0.0.1:8000/api/v1`, which only works for a desktop build on the same computer. Always pass the address at build time:

| Where the app runs | `API_BASE_URL` |
| --- | --- |
| Android emulator | `http://10.0.2.2:8000/api/v1` (the emulator's name for the host computer) |
| Real phone, same Wi-Fi | `http://<computer Wi-Fi IPv4>:8000/api/v1` |
| Real phone, deployed server | `https://<api host>/api/v1` |

The computer's Wi-Fi address comes from the router and can change between days, so read it again with `ipconfig` (the IPv4 line under "Wireless LAN adapter Wi-Fi", not a VirtualBox or vEthernet adapter). Docker publishes port 8000 on every interface, and the phone and computer must be on the same Wi-Fi network. Before building, open `http://<that address>:8000/health` in the phone's browser; it must show `{"status":"healthy"}`.

```powershell
flutter run --dart-define=API_BASE_URL=http://YOUR_COMPUTER_LAN_IP:8000/api/v1
flutter build apk --release --dart-define=API_BASE_URL=https://YOUR_API_HOST/api/v1
```

Plain `http` only works in a debug build (`flutter run`, or `flutter build apk --debug`). Release builds turn off cleartext traffic, so a release APK pointed at an `http://` LAN address fails with a connection error even when `/health` opens in the browser. Release builds need the deployed HTTPS address.

For a development-only readiness screen, add
`--dart-define=ENABLE_AI_DIAGNOSTICS=true` and open
`/dev/ai-diagnostics`. It checks the API, authenticated session, microphone
permission, audio format, and timeout. It does not fake recording, upload,
transcription, or AI success. Leave the flag unset in production builds.

Find the computer's Wi-Fi IPv4 address with `ipconfig`. If the browser cannot open `/health`, allow inbound TCP port 8000 in Windows Firewall for private networks. Do not use an HTTP LAN URL for production releases; use HTTPS.

## Flutter Mobile Docker Tools

Optional reproducible Flutter analysis, tests, and Android builds are available through the repository's `mobile-tools` Docker Compose profile. The mobile application is not a runtime container and is excluded from normal Compose startup. See the root [README](../README.md#flutter-mobile-docker-tools) for commands, caches, artifacts, signing, CI guidance, and iOS limitations.
