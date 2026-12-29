"""Install the APK on the emulator (or phone) adb is connected to and use it as a user would.

    python .github/android/smoke.py <Sourcerer-Android.apk> [folder for screenshots] [arm64-v8a]

What only the device can get wrong: Python starting from the library folder, its modules loading, the page in the WebView, TLS certificates,
gallery-dl as a second run of the program, Pillow, a file in the phone's Download folder -- and a request without the app's key refused.
Needs an emulator image that allows `adb root` (google_apis, not google_apis_playstore): the page's key is read from the process.
With an ABI as the last argument that half of the APK is installed: the x86_64 images run arm64 programs too, translated -- what real phones run.
"""
import json
import pathlib
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

PACKAGE = "io.github.moritzarts.sourcerer"
VERSION = (pathlib.Path(__file__).resolve().parents[2] / "Sourcerer_files/VERSION").read_text(encoding="utf-8").strip()
failed = []


def check(ok, what, detail=""):
    print("%s  %s %s" % ("ok  " if ok else "FAIL", what, detail), flush=True)
    if not ok:
        failed.append(what)


def adb(*args, **kwargs):
    done = subprocess.run(["adb", *args], capture_output=True, timeout=kwargs.pop("timeout", 120), **kwargs)
    return done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")


def shell(command, **kwargs):
    return adb("shell", command, **kwargs).strip()


def until(test, seconds, every=2):
    end = time.time() + seconds
    while time.time() < end:
        found = test()
        if found:
            return found
        time.sleep(every)
    return None


def python():
    """Python's process, "" without one: the one that was given the key. By its name it is not found when it runs translated."""
    return shell("for p in /proc/[0-9]*; do tr '\\0' '\\n' < $p/environ | grep -q ^SOURCERER_KEY= && echo ${p#/proc/}; done 2>/dev/null").partition("\n")[0].strip()


def main():
    apk, shots = sys.argv[1], pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else ".")
    shots.mkdir(parents=True, exist_ok=True)
    install = ["install", "-r", "-g"] + (["--abi", sys.argv[3]] if len(sys.argv) > 3 else []) + [apk]

    def shot(name):
        (shots / (name + ".png")).write_bytes(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=120).stdout)

    print(adb("root").strip())
    adb("wait-for-device")
    said = adb(*install, timeout=600)
    check("Success" in said, "the APK installs", said.strip()[-200:])

    def start():
        """(address, Python's pid, the page's key) once it serves, else None."""
        adb("logcat", "-c")
        shell("am start -n %s/.MainActivity" % PACKAGE)
        where = until(lambda: re.search(r"serving at (http://127\.0\.0\.1:(\d+))/|Python (ended|did not run)", adb("logcat", "-d", "-s", "Sourcerer")), 420)
        if not where or not where.group(1):
            return None
        adb("forward", "tcp:" + where.group(2), "tcp:" + where.group(2))
        pid = python()
        return where.group(1), pid, re.search(r"SOURCERER_KEY=(\w+)", shell("tr '\\0' '\\n' < /proc/%s/environ" % pid)).group(1)

    app = start()
    if not app:
        shot("failed")
        print(adb("logcat", "-d", "-s", "Sourcerer", "AndroidRuntime")[-6000:], shell("tail -c 3000 /data/data/%s/files/Userdata/Logs/console.log" % PACKAGE))
        check(False, "Python starts and serves the page")
        return 1
    base, pid, key = app
    check(True, "Python starts and serves the page", base)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, body=None, cookie=None, raw=False):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(base + path, data, {"Content-Type": "application/json", "Cookie": "sourcerer_app=" + key if cookie is None else cookie})
        with opener.open(request, timeout=90) as r:
            answer = r.read()
        return answer if raw else json.loads(answer)

    for path in ("/api/state", "/", "/api/ping"):
        try:
            call(path, cookie="", raw=True)
            check(False, "another app gets nothing from %s" % path)
        except urllib.error.HTTPError as e:
            check(e.code == 403, "another app gets nothing from %s" % path, e.code)
    info = call("/api/info")
    check(info["version"] == VERSION and info["system"].startswith("Android"), "the page's own requests are answered", info["system"])
    check(info["window"] and info["frozen"] and not info["beta"], "it is a standalone build with a window")
    check(call("/api/state")["library"] == "/storage/emulated/0/Download/Sourcerer", "downloads go to Download/Sourcerer")

    # The page itself, as an accessibility service sees it.
    screen = lambda: shell("uiautomator dump /sdcard/ui.xml >/dev/null; cat /sdcard/ui.xml")
    page = until(lambda: "Recommended" in screen(), 90, 3)
    shot("start")
    check(page, "the window shows the page")

    def asked():
        """GitHub answered, if only to refuse a shared address: a certificate problem is ours and says "cannot connect" every time."""
        try:
            call("/api/update/check?channel=stable")
        except urllib.error.HTTPError as e:
            return "cannot connect" not in e.read().decode("utf-8", "replace")
        return True

    check(until(asked, 60, 5), "TLS works: the update check asks GitHub")     # (one lost connection right after the emulator's start is not ours)

    home = "/data/data/%s/files" % PACKAGE
    libs = re.search(r"LD_LIBRARY_PATH=(\S+)", shell("tr '\\0' '\\n' < /proc/%s/environ" % pid)).group(1)
    check(len(sys.argv) < 4 or libs.endswith("/arm64"), "the half of the APK that was asked for runs", libs)
    out = shell("cd %s; HOME=%s TMPDIR=/data/local/tmp PYTHONHOME=%s/program SOURCERER_APP=%s/program/app/app.py LD_LIBRARY_PATH=%s SOURCERER_DOWNLOADS=/sdcard/Download "
                "%s/libsourcerer.so --gallery-dl --version" % (home, home, home, home, libs, libs), timeout=300)
    check(re.search(r"^\d+\.\d+\.\d+", out, re.M), "gallery-dl runs as the program's second self", out[-300:])

    # A picture of Bluesky's own account: listed, downloaded, its thumbnail made (Pillow). Only told when the site does not answer.
    try:
        opener2 = urllib.request.urlopen("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor=bsky.app", timeout=30)
        opener2.close()
        card = call("/api/artists", {"sources": ["https://bsky.app/profile/bsky.app"]})["id"]
        gallery, items = call("/api/gallery/open", {"artist_id": card})["gallery"], []
        until(lambda: items.extend(i for i in call("/api/gallery/more", {"gallery": gallery}).get("items", []) if not i["video"]) or items, 60)
    except OSError as e:
        print("note  no picture was tried: %r" % e)
    else:
        pictures = lambda: set(shell("find /storage/emulated/0/Download/Sourcerer -type f 2>/dev/null").splitlines())
        before = pictures()                                 # (an uninstalled Sourcerer leaves its pictures)
        saved = call("/api/gallery/download", {"gallery": gallery, "item": items[0]["id"]})["item"]
        files = pictures() - before
        check(len(files) == 1 and saved["saved"], "a picture is saved in the phone's Download folder", files)
        thumb = call("/api/thumb/" + saved["large"].rsplit("/", 1)[1], raw=True)
        check(thumb[:2] == b"\xff\xd8", "its thumbnail is made", "%d bytes" % len(thumb))
        time.sleep(3)
        shot("card")

    # A login window over the page, closed with Back; the folder picker, left the same way.
    call("/api/accounts/login", {"key": "pixiv"})
    check(until(lambda: "Log in to Pixiv" in screen(), 60), "a login opens in a window of its own")
    if not until(lambda: re.search(r'class="android.widget.EditText"', screen()), 40):
        print("note  the site's login page showed no field to type in")
    shot("login")
    waiting = lambda: any(a["key"] == "pixiv" and a["pending"] == "waiting" for a in call("/api/accounts")["accounts"])
    check(waiting() and until(lambda: shell("input keyevent BACK") or not waiting(), 40, 4), "Back closes it, and the login is given up")
    picking = threading.Thread(target=lambda: picked.append(call("/api/pick-folder", {})), daemon=True)
    picked = []
    picking.start()
    check(until(lambda: "documentsui" in shell("dumpsys activity activities | grep -m1 ResumedActivity"), 60), "Browse opens the phone's folder picker")
    shot("folder")
    until(lambda: shell("input keyevent BACK") or picked, 40, 4)
    check(picked == [{"path": None}], "a picker that is left picks nothing", picked)

    shell("input keyevent HOME")
    time.sleep(8)
    check(call("/api/ping")["version"] == VERSION, "it goes on behind another app")
    check("Sourcerer" in shell("dumpsys notification --noredact | grep -A40 %s | grep android.title" % PACKAGE), "its notification is there")
    cards = len(call("/api/state")["artists"])
    shell("am force-stop com.google.android.documentsui; am start -n %s/.MainActivity" % PACKAGE)
    check(until(lambda: "Recommended" in screen(), 60, 3) and python() == pid, "opened again it is the same Sourcerer")
    task = re.search(r"taskId=(\d+): %s/" % re.escape(PACKAGE), shell("am stack list"))
    shell("am stack remove %s" % task.group(1) if task else "false")
    check(until(lambda: not python(), 40), "swiped away with nothing to download it ends")

    # An update: installed over the old one, the new files are used and the user's data is kept.
    said, app = adb(*install, timeout=600), start()
    check("Success" in said and app, "installed over itself, as an update is, it starts again")
    if app:
        base, pid, key = app
        check(len(call("/api/state")["artists"]) == cards, "... with its cards", cards)
    print("\n%d check(s) failed: %s" % (len(failed), "; ".join(failed)) if failed else "\nall checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
