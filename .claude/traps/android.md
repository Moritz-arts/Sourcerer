# The Android app

Read before working on `.github/android/`: the APK, its build, the stand-in for pywebview, what the program does differently on a phone. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

`Sourcerer-Android.apk` (v1.131, the user, 2026-12-29: "build me Sourcerer for Android phones too"): the same `Sourcerer_files`, run by python.org's Python for
Android as a **process of its own**, its page in a WebView. Android 7+, 64-bit (arm64-v8a, x86_64 -- python.org builds nothing for 32-bit phones). Attached to Stable
releases by the job `android` in `build-exe.yml`; not to Beta, like macOS and Linux.

How it fits together:
- `build.py` needs no Gradle: SDK tools, two Java classes, no library. It compiles `main.c` and Pillow (no wheel for Android; JPEG, PNG, WebP -- **no AVIF, TIFF or fonts**), takes the
  packages of `requirements.txt` as wheels (`--only-binary`: a new package with C parts and no Android wheel fails the build), and packs what Python reads by path into `assets/*.zip`.
- `Server.java`: a foreground service that unpacks those files once per installed version (`files/program`), starts Python and talks to it over stdin/stdout, JSON per line. `MainActivity.java`: the
  page, login windows over it, the folder picker, Back. `python/webview.py` **stands in for pywebview**: `desktop.py`, `accounts.py` and `server.py` call it as they do on a desktop, so a new use of
  pywebview in the program needs its counterpart there.
- `python/sitecustomize.py` sets `sys.frozen`: the app is `config.FROZEN` like PyInstaller's (no venv, no pip, gallery-dl is `sys.executable --gallery-dl`). `sys.platform` is `"android"`, never `"linux"`.
- Data: `Userdata` in the app's own folder (no other app and no file manager sees it, uninstalling deletes it, `allowBackup=false`: no logins in a cloud backup). Pictures: `Download/Sourcerer`.

Traps:
- **Only a file in the app's library folder may be executed** (Android 10+), and only `lib*.so` is put there: Python is `libsourcerer.so` (`main.c`, app.py built in as its script), with `extractNativeLibs`.
  Loading a module (`dlopen`) from the unpacked files is allowed.
- **127.0.0.1 is open to every app on the phone**, unlike a computer's programs, which all belong to the user. The service gives Python a random key (`SOURCERER_KEY`) and the WebView a cookie with it;
  `server._app_only` refuses everything else, `/api/ping` included.
- **targetSdk stays 34**: an app that targets 35 has its `dataSync` service ended after six hours a day.
- **Download and Documents are the only folders an app may fill with any file without asking** (Android 11+; Pictures takes only media files, and a `.part` is none). Any other folder needs "All files access", which
  the folder picker asks for. After a reinstall the old files belong to nobody and are invisible until that access is given.
- **Android's cookies name no domain** (`CookieManager.getCookie`), and a login needs one: `webview.cookies_of` finds it by asking what a made-up neighbour of the page would be sent.
  They name no end date either: an expired login is found by the site's refusal, not by `accounts.ends`.
- **A login window starts with every cookie removed** (`openWindow`): the WebView keeps them for ever, and a login that ran out would be saved again at once.
- The WebView's User-Agent loses `; wv` and `Version/4.0`: sign-in pages refuse a WebView by them.
- **The signing key must never change**: Android refuses an update signed with another one, and removing the old app deletes its data. It is in the repository's secrets (`ANDROID_KEYSTORE`, base64, and
  `ANDROID_KEYSTORE_PASSWORD`) and with the user, nowhere else; a release without the secrets gets no APK, a pull request's is signed with a throwaway key.
- Python ends when it is swiped away and nothing downloads (`webview.start`), or when its pipe closes. *Automatic refresh* works while the app is open or behind others.
- The phone layout is `app.css`'s last block (640 px, `hover: none`); the desktop's look is untouched. Back is `phoneBack` in `app.js`.

`smoke.py` installs the APK on an emulator and uses it, once per ABI: Google's x86_64 images translate arm64 programs (CI has KVM; without it an emulator takes ten minutes to start: `ANDROID_I_WANT_MY_TCG=yes emulator -accel off`).
**Never run on a real phone by us**: the logins of the sites in the WebView, long downloads with the screen off, makers that end background apps on their own.
