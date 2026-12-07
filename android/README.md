# Reel Inbox for Android

Adds **Save reel** to Android's Share menu: pick a folder (from the server's list, or
type a new one) and the link goes to your reel-inbox server. The answer
(`Queued for Tech`, `Already saved in Tech`, or an error) shows as a toast.
No libraries, no tracking, ~40 KB; it only talks to the server you configure, over HTTPS.

## Install with Obtainium

1. In [Obtainium](https://github.com/ImranR98/Obtainium): **Add app** → paste
   `https://github.com/nab-os/reel-inbox` → Add. It installs the APK from the latest
   GitHub release and updates it when a new one is published.
2. Open **Reel Inbox**: server `https://reels.glargh.fr`, and the `TOKEN` from the
   server's `.env` → **Save and test**. It shows ✓ Connected, your folders and recent jobs.
3. In Instagram/TikTok/YouTube: **Share → Save reel**.

## Build

```
ANDROID_HOME=~/Android/Sdk ./gradlew assembleDebug          # app/build/outputs/apk/debug/
```

## Release

Push a tag: `git tag v0.2.0 && git push origin v0.2.0`. The `release` workflow builds the
APK, signs it, and attaches it to a GitHub release; Obtainium picks it up. Version code is
derived from the tag (1.2.3 → 10203), so tags must only go up.

Signing uses four repository secrets: `KEYSTORE_BASE64` (`base64 -w0 release.jks`),
`KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD`. **Keep the keystore**: Android only
accepts updates signed with the same key, so losing it means uninstalling and reinstalling.
