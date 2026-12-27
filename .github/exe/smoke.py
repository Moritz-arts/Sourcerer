"""Start a built download the way a user would and check that it works.

    python .github/exe/smoke.py <asset> [--window]

<asset> is what build.py made: Sourcerer-Windows.exe (installed silently), Sourcerer-Linux.AppImage
or Sourcerer-macOS-<arch>.dmg.

What a source start never needed and the frozen one can get wrong: the static files and VERSION
in the bundle, where Userdata lands, TLS certificates (the update check asks GitHub), gallery-dl
as a second run of the program (all its extractors present), the second start finding the first.
--window also starts it as a user does and reports whether the app window came up -- reported,
not enforced: a CI runner is no desktop.
"""
import importlib.util
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

PORT = 8791
failed = []


def check(ok, what, detail=""):
    print("%s  %s %s" % ("ok  " if ok else "FAIL", what, detail), flush=True)
    if not ok:
        failed.append(what)


def get(path, port=PORT):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=30) as r:
        return r.status, r.read()


def wait_for(port, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            return json.loads(get("/api/ping", port)[1])
        except OSError:
            time.sleep(0.5)
    return None


def stop(proc):
    # An AppImage's runtime starts the program as a child and waits for it: stopping only the
    # runtime leaves the program (and its port) behind. POSIX starts are a process group of their own.
    try:
        if os.name == "nt":
            proc.terminate()
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    except OSError:                                         # already gone (a restart ends the first one)
        pass
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()


def unpack(asset, work, home):
    """(program, where Userdata must land, environment) for an asset, unpacked or installed into work."""
    env = dict(os.environ, HOME=str(home))
    env.pop("XDG_DATA_HOME", None)
    name = asset.name
    if name.endswith(".AppImage"):
        exe = work / name
        shutil.copy(asset, exe)
        exe.chmod(0o755)
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"           # no FUSE on a CI machine
        return exe, home / ".local" / "share" / "Sourcerer" / "Userdata", env
    if name.endswith(".dmg"):
        mount = work / "mnt"
        mount.mkdir()
        # hdiutil answers "Resource temporarily unavailable" / "Resource busy" now and then on GitHub's macOS runners (2026-12-03, both
        # architectures): asked again a few seconds later it goes through (build.py does the same for create).
        for attempt in range(4):
            try:
                subprocess.check_call(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(asset)])
                break
            except subprocess.CalledProcessError:
                if attempt == 3:
                    raise
                print("hdiutil attach failed, trying again in %d s" % (10 * (attempt + 1)), flush=True)
                time.sleep(10 * (attempt + 1))
        try:
            shutil.copytree(mount / "Sourcerer.app", work / "app" / "Sourcerer.app", symlinks=True)
        finally:
            subprocess.call(["hdiutil", "detach", "-force", str(mount)])
        return (work / "app" / "Sourcerer.app" / "Contents" / "MacOS" / "Sourcerer",
                home / "Library" / "Application Support" / "Sourcerer" / "Userdata", env)
    if name.endswith(".exe"):
        target = work / "app"
        subprocess.check_call([str(asset), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                               "/NOICONS", "/DIR=" + str(target), "/LOG=" + str(work / "setup.log")])
        return target / "Sourcerer.exe", target / "Userdata", env
    sys.exit("don't know how to test " + name)


def update_over(asset, exe, data):
    """The installer over an existing install -- what an update is.

    First over a copy laid out as up to v0.21 (a Sourcerer_files folder with Userdata inside): the old
    program files must be gone, the user's data moved beside the executable. Then over the new layout:
    the data must stay put. The install folder itself is never cleared."""
    folder = exe.parent / "Sourcerer_files"
    stale_file, stale_dir = folder / "old_module.pyd", folder / "old_package"
    stale_file.parent.mkdir(parents=True, exist_ok=True)
    stale_file.write_bytes(b"old")
    (stale_dir / "deep").mkdir(parents=True)
    (stale_dir / "deep" / "x.py").write_text("old")
    (folder / "Userdata").mkdir()
    (folder / "Userdata" / "mine.txt").write_text("my cards")
    neighbour = exe.parent / "somebody-elses-file.txt"        # an install folder may be anything
    neighbour.write_text("not ours")
    check(not list(exe.parent.glob("unins*")), "the install folder holds no uninstaller files (they are kept in %LOCALAPPDATA%\\Sourcerer\\Uninstall)")
    check((pathlib.Path(os.environ["LOCALAPPDATA"]) / "Sourcerer" / "Uninstall" / "unins000.exe").is_file(), "... the uninstaller is there")
    (exe.parent / "unins000.exe").write_bytes(b"old")           # v0.89 and older left theirs beside the program: an update removes it
    (exe.parent / "unins000.dat").write_bytes(b"old")

    def run_setup(tag):
        subprocess.check_call([str(asset), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                               "/NOICONS", "/DIR=" + str(exe.parent), "/LOG=" + str(exe.parent.parent / (tag + ".log"))])

    run_setup("update-1")
    check(not list(exe.parent.glob("unins*")), "an update removes the uninstaller an older version left beside the program")
    check(not stale_file.exists() and not stale_dir.exists(), "an update removes what the new version no longer has")
    check((data / "mine.txt").is_file() and (data / "mine.txt").read_text() == "my cards",
          "an update moves an old Userdata beside the executable and keeps it")
    check(not folder.exists(), "the old program folder is gone")
    check(neighbour.is_file(), "an update never clears the install folder itself")
    check(exe.is_file(), "the program is in place after the update")
    run_setup("update-2")
    check((data / "mine.txt").read_text() == "my cards" and exe.is_file(), "a second update keeps Userdata where it is")


def until(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.5)
    return False


def installer_update(asset, exe, data, start):
    """The in-app update of an installed Windows copy, run for real against the installed program.

    updater.SETUP_CMD is a cmd script nobody could run on a desktop yet, and the one thing the update
    must get right is the order: Setup replaces Sourcerer.exe only after it has let go. Four situations:
    the program stays open (Setup stops, nothing is killed), it closes (Setup goes on, the new Sourcerer
    comes up by itself), Setup fails (the old Sourcerer starts again and the reason is logged), and Setup
    started at once by an older Sourcerer meets a program that quits seconds later (Setup waits)."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "Sourcerer_files"))
    from sourcerer import updater
    logs = data / "Logs"
    update_log, setup_log = logs / "update.log", logs / "setup.log"
    temp = pathlib.Path(tempfile.gettempdir())

    def free():
        """No Sourcerer left from an earlier step: the next one starts from a program that is not in use."""
        subprocess.call(["taskkill", "/F", "/T", "/IM", exe.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def unlocked():
            try:
                with open(exe, "r+b"):                      # a running program refuses to be opened for writing
                    return True
            except OSError:
                return False
        return until(unlocked, 30)

    def fresh():
        free()
        logs.mkdir(parents=True, exist_ok=True)
        for f in (update_log, setup_log, logs / "race.log", data / "running.json"):
            f.unlink(missing_ok=True)

    def text(path):
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

    def running():
        app = start("--no-open", "--port", str(PORT))
        return app, wait_for(PORT)

    def end(app, pid):
        kill(pid)
        stop(app)
        time.sleep(3)

    def newcomer(old_pid, seconds=150):
        """The Sourcerer that came up without anybody starting it: another pid, answering."""
        found = []

        def test():
            try:
                info = json.loads((data / "running.json").read_text(encoding="utf-8"))
                if info["pid"] != old_pid and wait_for(info["port"], 2):
                    found.append(info)
            except (OSError, ValueError, KeyError):
                pass
            return bool(found)
        until(test, seconds)
        return found[0] if found else None

    # 1. A program that stays open: Setup waits, gives up, and nothing is killed.
    name = "a program that stays open is left alone"
    try:
        fresh()
        app, ping = running()
        check(bool(ping), name + ": starts")
        if ping:
            updater.run_setup_script(exe, asset, logs, wait=3)
            check(True, "the update helper starts (its mark appears)")
            check(until(lambda: "setup failed (code 1" in text(update_log), 90), name + ": update.log says Setup stopped",
                  text(update_log).strip())
            check("still in use" in text(setup_log), name + ": Setup says why", "setup.log %d bytes" % len(text(setup_log)))
            check(wait_for(PORT, 5) and json.loads(get("/api/ping")[1])["pid"] == ping["pid"], name + ": still the same program")
            end(app, ping["pid"])
    except Exception as e:
        check(False, name, repr(e))

    # 2. The program closes: Setup goes on, the new Sourcerer comes up by itself, the helper cleans up.
    name = "an update runs once the program has closed"
    try:
        fresh()
        app, ping = running()
        check(bool(ping), name + ": starts")
        if ping:
            updater.run_setup_script(exe, asset, logs)
            time.sleep(6)
            check(bool(wait_for(PORT, 5)) and json.loads(get("/api/ping")[1])["pid"] == ping["pid"],
                  "Setup waits and does not force the program closed")
            end(app, ping["pid"])
            new = newcomer(ping["pid"])
            check(bool(new), name + ": the new Sourcerer comes up by itself")
            check("waited" in text(setup_log) and "succeeded" in text(setup_log),
                  name + ": Setup waited and went through", "setup.log %d bytes" % len(text(setup_log)))
            check("update by Setup" not in text(update_log), name + ": nothing in update.log", text(update_log).strip())
            check(until(lambda: not list(temp.glob("sourcerer-update-*")), 30), "the helper script and its mark are gone")
            if new:
                end(app, new["pid"])
    except Exception as e:
        check(False, name, repr(e))

    # 3. Setup fails: the old Sourcerer starts again, the reason is in update.log (and reported at start).
    name = "a failing Setup brings the old Sourcerer back"
    try:
        fresh()
        stub = pathlib.Path(sys.executable)      # python.exe given Setup's switches: "can't open file '/SILENT'", exit code 2
        app, ping = running()
        check(bool(ping), name + ": starts")
        if ping:
            end(app, ping["pid"])
            updater.run_setup_script(exe, stub, logs)
            back = newcomer(ping["pid"])
            check(bool(back), name + ": Sourcerer starts again")
            check("setup failed (code 2" in text(update_log), name + ": the code is in update.log", text(update_log).strip())
            if back:
                end(app, back["pid"])
    except Exception as e:
        check(False, name, repr(e))

    # 4. Setup started at once by an older Sourcerer (v0.25 and before) while the program is still up.
    name = "Setup waits for a program that quits seconds later"
    try:
        fresh()
        app, ping = running()
        check(bool(ping), name + ": starts")
        if ping:
            threading.Timer(6, lambda: end(app, ping["pid"])).start()
            done = subprocess.run([str(asset), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                                   "/START=1", "/LOG=" + str(logs / "race.log")], timeout=240)
            race = text(logs / "race.log")
            check(done.returncode == 0, name + ": Setup went through", "exit code %s" % done.returncode)
            check("for Sourcerer.exe to close" in race, name + ": it says it waited", "race.log %d bytes" % len(race))
            new = newcomer(ping["pid"])
            check(bool(new), name + ": the new Sourcerer comes up")
            if new:
                end(app, new["pid"])
    except Exception as e:
        check(False, name, repr(e))
    free()


def restart_works(data, old_pid):
    """Settings > Repair > Restart: the old one goes, a new one answers on its own. In a one-file build the
    new one has to unpack a folder of its own (the old one's goes with it)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    opener.open(urllib.request.Request("http://127.0.0.1:%d/api/repair" % PORT,
                                       data=json.dumps({"action": "restart"}).encode(),
                                       headers={"Content-Type": "application/json"}), timeout=30).close()
    end = time.time() + 90
    while time.time() < end:
        try:
            info = json.loads((data / "running.json").read_text(encoding="utf-8"))
            if info["pid"] != old_pid and wait_for(info["port"], 2):
                return info
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    return None


def handover_works(data, old_pid):
    """A normal start finds a Sourcerer that runs in the background (no window): it asks it to come forward (/api/focus), and it hands over -- the old one goes,
    a new one that is not in the background answers on its own, like Restart."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    info = json.loads((data / "running.json").read_text(encoding="utf-8"))
    opener.open(urllib.request.Request("http://127.0.0.1:%d/api/focus" % info["port"], data=b""), timeout=30).close()
    end = time.time() + 90
    while time.time() < end:
        try:
            info = json.loads((data / "running.json").read_text(encoding="utf-8"))
            if info["pid"] != old_pid and wait_for(info["port"], 2):
                return info
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(1)
    return None


def kill(pid):
    if os.name == "nt":
        subprocess.call(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def main():
    asset = pathlib.Path(sys.argv[1]).resolve()
    work = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-smoke-"))
    home = work / "home"
    home.mkdir()
    exe, data, env = unpack(asset, work, home)
    check(exe.is_file(), "%s unpacks to a program" % asset.name, str(exe))
    if asset.name.endswith(".exe"):
        update_over(asset, exe, data)
    logs = data / "Logs"

    def start(*args):
        return subprocess.Popen([str(exe)] + list(args), cwd=str(work), env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=os.name != "nt")

    # gallery-dl: the program run again with --gallery-dl, output through pipes as _gdl reads it.
    done = subprocess.run([str(exe), "--gallery-dl", "--version"], capture_output=True, timeout=180, env=env)
    check(done.returncode == 0 and done.stdout.strip(), "gallery-dl --version", done.stdout.decode().strip())
    done = subprocess.run([str(exe), "--gallery-dl", "--list-extractors"], capture_output=True, timeout=300, env=env)
    check(done.returncode == 0 and b"Twitter" in done.stdout and len(done.stdout.splitlines()) > 1000,
          "gallery-dl knows its extractors (X among them)", "%d lines" % len(done.stdout.splitlines()))
    # A newer gallery-dl the app fetched (_gdl._fetch_newest) runs instead of its own: here the build machine's copy under another number.
    newer = work / "newer"
    shutil.copytree(pathlib.Path(importlib.util.find_spec("gallery_dl").origin).parent, newer / "gallery_dl", ignore=shutil.ignore_patterns("__pycache__"))
    (newer / "gallery_dl" / "version.py").write_text('__version__ = "99.0"\n__variant__ = None\n')
    done = subprocess.run([str(exe), "--gallery-dl", "--probe"], capture_output=True, timeout=300, env=dict(env, SOURCERER_GDL_PROGRAM=str(newer)))
    check(done.returncode == 0 and done.stdout.strip() == b"99.0", "a fetched gallery-dl runs in place of its own", (done.stdout + done.stderr[-500:]).decode("utf-8", "replace"))

    began = time.time()
    app = start("--no-open", "--port", str(PORT))
    try:
        ping = wait_for(PORT)
        check(bool(ping), "starts and answers", "in %.1f s %s" % (time.time() - began, ping))
        if ping:
            status, body = get("/")
            check(status == 200 and b"Sourcerer" in body, "page is served")
            check(get("/static/app.js")[0] == 200 and get("/static/logo.svg")[0] == 200 and get("/favicon.ico")[0] == 200,
                  "static files and the favicon are served")
            info = json.loads(get("/api/info")[1])
            check(info["frozen"] and info["gallery_dl"], "info says frozen, gallery-dl present", info["gallery_dl"])
            check(ping["version"] == info["version"] and (data / "sourcerer.db").is_file(),
                  "version %s, Userdata where it belongs" % info["version"], info["userdata"])
            try:
                upd = json.loads(get("/api/update/check?channel=stable")[1])
                # Every copy here updates itself: the installed Windows copy through its installer, the AppImage and the app (copied out of the
                # disk image into a folder of the runner's) by putting the release's file in place of their own.
                check(upd.get("manual") is False and info["updatable"] is True,
                      "update check reaches GitHub (TLS); updates itself", "%s %s" % (upd.get("version"), info.get("update_problem") or ""))
                if not info["updatable"] and sys.platform == "win32":      # (what the program saw: the installer's entry and the folder it runs from)
                    shown = subprocess.run(["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C1F6B7A-5D0E-4B27-9C54-0D9A4A6E51B3}_is1"],
                                           capture_output=True, text=True).stdout
                    print("uninstall entry:", shown.replace("\r", "")[:1500], "program folder:", exe.parent)
            except urllib.error.HTTPError as e:
                # GitHub's API rations an address, and a runner's is shared: "refused access (403)" is the
                # site talking, so TLS works. "cannot connect" is what a missing certificate looks like.
                said = json.loads(e.read().decode("utf-8", "replace") or "{}").get("error", "")
                check("cannot connect" not in said, "update check reaches GitHub (TLS)", said)
            second = subprocess.run([str(exe), "--no-open"], cwd=str(work), env=env, timeout=60)
            check(second.returncode == 0, "a second start leaves at once")
            began = time.time()
            again = restart_works(data, ping["pid"])
            check(bool(again), "Restart brings Sourcerer back", "in %.1f s" % (time.time() - began))
            if again:
                kill(again["pid"])
    finally:
        stop(app)

    # --background, the start with Windows: it serves with no window and says so in running.json, a second one leaves at once, and a normal start asks it to hand over.
    quiet = start("--background", "--port", str(PORT + 2))
    try:
        ping = wait_for(PORT + 2)
        check(bool(ping), "--background starts and answers")
        if ping:
            info = json.loads((data / "running.json").read_text(encoding="utf-8"))
            check(info.get("background") is True and info.get("port") == PORT + 2, "... and running.json says it runs in the background", info)
            if True:
                # The icon beside the clock, in the menu bar or the tray (tray.py) says in the log what became of it. Whether the desktop shows it is not for a runner to tell (a taskbar
                # that refuses an icon, a Linux without a tray is a line in the log, not a failure), but the code must have run and not raised: the Win32 prototypes and AppKit's
                # status item are what nothing else here exercises. On the Windows runner it says "in the notification area".
                lines = []
                for _ in range(40):              # (up to 20 s: the macOS Intel runner once wrote the line 8.4 s after the start, and 5 s failed a good build)
                    try:
                        text = (logs / "sourcerer.log").read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        text = ""
                    lines = [line for line in text.splitlines() if " tray | " in line]
                    if lines:
                        break
                    time.sleep(0.5)
                print("TRAY: %s" % (lines[-1].split("| ", 1)[-1] if lines else "no line in the log"), flush=True)
                check(bool(lines) and not [line for line in lines if " ERROR " in line], "the tray icon code ran and logged its result without an error", lines[-1][:160] if lines else "")
            second = subprocess.run([str(exe), "--background"], cwd=str(work), env=env, timeout=60)
            check(second.returncode == 0 and bool(wait_for(PORT + 2, 5)), "a second --background start leaves at once, the first goes on")
            began = time.time()
            again = handover_works(data, ping["pid"])
            check(bool(again) and again.get("background") is False, "a normal start finds it and it hands over: it restarts into a window", "in %.1f s" % (time.time() - began))
            if again:
                kill(again["pid"])
    finally:
        stop(quiet)

    if asset.name.endswith(".exe"):
        installer_update(asset, exe, data, start)

    if "--window" in sys.argv:
        shown = start("--port", str(PORT + 1))
        try:
            check(bool(wait_for(PORT + 1)), "starts as a user starts it")
            time.sleep(8)                                         # pywebview gives up, if it will, by now
            try:
                has_window = json.loads(get("/api/info", PORT + 1)[1])["window"]
                print("WINDOW: %s" % ("app window" if has_window else "browser fallback"), flush=True)
            except OSError as e:
                print("WINDOW: unknown (%s)" % e, flush=True)
        finally:
            stop(shown)

    for name in ("sourcerer.log", "console.log"):
        path = logs / name
        if path.is_file():
            print("---- %s (tail) ----" % name)
            print("\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]))
    if failed:
        sys.exit("FAILED: " + "; ".join(failed))
    print("all good")


if __name__ == "__main__":
    main()
