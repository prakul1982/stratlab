# StratLab for Android (Trusted Web Activity)

The Android app is a thin shell that opens https://stratlab.studio full screen (a Trusted Web Activity, TWA). There is no second copy of
the product: what ships on the site is what the app shows. The app adds a launcher icon, a splash screen, the site's phone
notifications through the app, and a Play Store listing.

- Package name: `studio.stratlab.app` (cannot be changed after the first upload)
- Launcher name: StratLab; host: `stratlab.studio`; start address: `/?source=android-app`
- versionCode 1, versionName 1.0.0 (`app/build.gradle` and `twa-manifest.json` say the same)
- Nothing is sold inside the app. The site recognises the start address, hides every buy button and says "Manage your plan on
  stratlab.studio" (Google Play's payments policy for subscriptions bought outside Play).
- **No signing key or password is in this repository, and none must ever be committed** (`.gitignore` blocks `*.keystore`, `*.jks`,
  `keystore.properties`).

## What is already done

- Web side: manifest with maskable icons (192, 512, 1024), offline page and push in the service worker, and the Digital Asset Links
  file at https://stratlab.studio/.well-known/assetlinks.json (served by the API, forwarded by the site's web server; it lists the
  fingerprints in the Railway variable `ANDROID_SHA256_FINGERPRINTS`, empty until you set it).
- This folder: `twa-manifest.json` (Bubblewrap's project file) and a complete Gradle project written by hand from the androidbrowserhelper
  template (it could not be built inside the sandbox where it was written: there was no Android SDK. The first build on your computer is
  the first real test; if Android Studio offers to update the Gradle or plugin versions, accept).

## Your steps

### 1. Build the app bundle (.aab)

Pick one way.

**A. Android Studio (simplest)**
1. Install Android Studio (free, developer.android.com/studio). It brings its own Java and the Android SDK.
2. Open this `android/` folder (File > Open). Let it sync; it creates the Gradle wrapper itself.
3. Build > Generate Signed App Bundle / APK > Android App Bundle. Choose "Create new" key store, save the `.jks` file **outside
   this repository** (a password manager or an encrypted drive, and back it up; losing it means asking Google for an upload-key
   reset). Pick `release`. The bundle is at `app/release/app-release.aab`.

**B. Bubblewrap (command line)**
1. Install Node 18+, then `npm i -g @bubblewrap/cli`. On first run it offers to download the Java JDK and Android SDK.
2. In this folder: `bubblewrap update` (reads `twa-manifest.json`, rewrites the project), then `bubblewrap build`. It asks for a key store
   path and passwords on your terminal (and creates the key if the file doesn't exist). Keep that file out of the repository.
3. The bundle is `app-release-bundle.aab`; Bubblewrap also prints the key's SHA-256 fingerprint.

### 2. Play Console account
1. Go to play.google.com/console and sign up as a developer: a one-time fee of US$25, Google account, identity check. A
   personal account must run a closed test (12 testers for 14 days) before production access; an organisation account does not.
2. Create app: name "StratLab", default language English (India), App, Free.

### 3. Play App Signing and the fingerprint
1. In the app: Test and release > Setup > App signing. Enrol in Play App Signing (the default for new apps) and upload the `.aab`
   from step 1 (the upload key you made signs it; Google re-signs what users get with its own key).
2. Open App signing and copy the **SHA-256 certificate fingerprint of the "App signing key certificate"** (a line of 32 pairs,
   `AB:CD:...`). Also copy the "Upload key certificate" one if you want to test a build sideloaded from your own key.
3. In Railway, on the API service, set the variable `ANDROID_SHA256_FINGERPRINTS` to the fingerprint(s), comma-separated, and let it
   redeploy. Check https://stratlab.studio/.well-known/assetlinks.json lists them. Until that is right the app opens the site with a
   browser address bar on top (Chrome could not verify the pairing); with it right, the bar is gone.
   Google's test: developers.google.com/digital-asset-links/tools/generator.

### 4. Fill in the listing and upload
1. Store listing: text from `store-listing.md`; graphics (512 px icon: `../frontend/public/icon-512.png`; 1024x500 feature graphic;
   phone screenshots as listed there).
2. App content: privacy policy URL `https://stratlab.studio/privacy`; the content-rating and data-safety answers in `store-listing.md`; ads
   declaration (the site shows ads: answer Yes); target audience 18+; the "financial features" declaration (no loans, no trading
   or money handling by the app; it is research and paper trading).
3. Test and release > Testing > Internal testing > create a release, upload the `.aab`, add your own Gmail as a tester, roll out.
   Install through the opt-in link on a phone and check: opens with no address bar, sign-in works, a notification arrives, and the
   Plans page says "Manage your plan on stratlab.studio" with no buy button.
4. When happy: Production > create release (or promote the tested one) > send for review. First reviews take a few days.

### Later releases
Raise `versionCode` by 1 (and `versionName`) in **both** `app/build.gradle` and `twa-manifest.json`, build, upload. Changes to the site need
no new app: it loads the live site.

## Checks that run in the repository
`frontend/unit/feat112-android.test.mjs` (the manifest, the TWA project, the in-app rule) and `backend/tests/test_android_assetlinks.py`
(the Digital Asset Links file).
