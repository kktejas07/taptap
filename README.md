# TapTap

A small Expo + React Native starter that is ready to talk to a backend hosted on your VPS with
[Dokploy](https://dokploy.com). It runs on iOS, Android, and the web from one codebase.

The home screen has a tap counter and a **Backend status** card that calls
`GET {EXPO_PUBLIC_API_URL}/health` with an 8-second timeout, so you can confirm the connection
from a real device or browser.

## Requirements

- Node.js 20+ (Node 22 recommended)
- npm
- Expo Go on a phone, or an iOS/Android simulator
- Optional: Docker (for the web build)

## Local development

```bash
npm install
cp .env.example .env      # then edit EXPO_PUBLIC_API_URL
npm start                 # scan the QR code or press i / a / w
```

`EXPO_PUBLIC_API_URL` is read at build time, so reload the app after changing `.env`
(or restart with `npx expo start --clear`).

| Target            | Use this API URL                       |
| ----------------- | -------------------------------------- |
| Web / iOS sim     | `http://localhost:3000`                |
| Android emulator  | `http://10.0.2.2:3000`                 |
| Physical device   | `http://<your-computer-LAN-IP>:3000`   |
| Production        | `https://api.yourdomain.com`           |

Use HTTPS for production builds: iOS App Transport Security and Android's network security
config can block plain HTTP. For the web build, your backend must allow the web origin via CORS.

## Connecting to your Dokploy backend

1. In Dokploy, deploy your API and Postgres as usual and note the public HTTPS URL.
2. Make sure the API exposes `GET /health` (any `2xx` response works).
3. Allow the app origins in your API's CORS settings if you also use the web build.
4. Put the URL in `.env` for local development:

   ```bash
   EXPO_PUBLIC_API_URL=https://api.yourdomain.com
   ```

5. For cloud builds, set `EXPO_PUBLIC_API_URL` in the Expo dashboard or with EAS:

   ```bash
   npx eas-cli@latest env:create --name EXPO_PUBLIC_API_URL \
     --value https://api.yourdomain.com --environment production
   ```

Only `EXPO_PUBLIC_` variables are exposed to the app bundle. Never put secrets in them.

## Build the mobile app with EAS

```bash
npx eas-cli@latest login
npx eas-cli@latest build:configure   # first run only; sets bundle IDs
npx eas-cli@latest build --platform android
npx eas-cli@latest build --platform ios
```

`eas.json` includes `preview` (internal distribution) and `production` profiles.

## Web build and Docker (optional)

The web version can be deployed as a container on Dokploy:

```bash
docker build --build-arg EXPO_PUBLIC_API_URL=https://api.yourdomain.com -t taptap-web .
docker run --rm -p 8080:80 taptap-web
# open http://localhost:8080
```

In Dokploy: create an application, connect this repository, choose the **Dockerfile** build
type, expose port **80**, and set `EXPO_PUBLIC_API_URL` as a build argument. The container
serves the single-page app with a `/health` endpoint for health checks.

## Scripts

| Command                 | Description                        |
| ----------------------- | ---------------------------------- |
| `npm start`             | Start the Expo dev server          |
| `npm run ios`           | Start on the iOS simulator         |
| `npm run android`       | Start on an Android emulator       |
| `npm run web`           | Start in the browser               |
| `npm run typecheck`     | Run TypeScript checks              |
| `npm run export:web`    | Produce a production web build in `dist/` |

## Project structure

```text
App.tsx            Home screen and backend health check
app.json           Expo app config (name, slug, scheme, web output)
eas.json           EAS build profiles
Dockerfile         Optional web image (Expo export + nginx)
nginx.conf         SPA routing and caching for the web image
.env.example       API URL template
```

## Troubleshooting

- **Unavailable on a physical device** — `localhost` points at the phone. Use your computer's
  LAN IP (`ipconfig getifaddr en0` on macOS) or the public HTTPS URL.
- **Works in the emulator but not a release build** — use HTTPS; Android release builds and
  iOS block cleartext HTTP by default.
- **Web build shows a CORS error** — add the web origin to your API's allowed origins.
- **Environment change not applied** — reload the app or run `npx expo start --clear`.
