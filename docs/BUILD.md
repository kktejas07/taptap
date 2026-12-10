# Building the Tap Tap phone app

The website is built by Dokploy. The Android and iPhone apps are built in the cloud by Expo (EAS), so you do not need Android Studio or Xcode.

## One-time setup

1. Make a free account at https://expo.dev.
2. On your computer: `npm install` in this folder, then `npx eas-cli@latest login`.
3. `npx eas-cli@latest init` links the project to your account (it writes the project id into `app.json`; commit that change).

## Try the app on an Android phone

A development build is needed for the NFC UPI tap, the camera scan and the app lock, because Expo Go does not include them.

```
npx eas-cli@latest build --profile development --platform android
```

When the build finishes, Expo gives a link and a QR code. Open it on the phone and install the app.
Then run `npx expo start --dev-client` on your computer and open the app on the phone.

`preview` makes a standalone test app (no computer needed once installed):

```
npx eas-cli@latest build --profile preview --platform android
```

## iPhone

An iPhone build needs an Apple developer account (about US$99 a year):

```
npx eas-cli@latest build --profile development --platform ios
```

The NFC UPI tap is Android only.

## Release to the stores

```
npx eas-cli@latest build --profile production --platform all
npx eas-cli@latest submit --profile production --platform all
```

The API address used by every profile is set in `eas.json` (`EXPO_PUBLIC_API_URL`). Change it there if your API moves.
