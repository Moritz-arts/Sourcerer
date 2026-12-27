"""gallery-dl, run as a program of its own, for sites whose insides change every few weeks.

X is the reason: its web API needs rotating query ids, about forty feature
flags and a per-request transaction id computed from its own scripts.
gallery-dl follows those changes almost weekly; a copy of our own would stay
broken until the next Sourcerer release. gallery-dl only *lists* here (-N
prints one JSON line per file and downloads nothing); Sourcerer downloads the
files itself, through net.py, with its own names and duplicate rules.

A separate process, not an import: gallery-dl is GPL-2.0, and an upgrade of it
(Settings > Updates, once a week by itself; pip, in the apps _fetch_newest)
reaches the next X fix without a Sourcerer release.
Its cookies come from a config file written for the one run (mode 600, then
deleted) -- never the command line, which other programs can read. Its cache
holds login state and lives in Userdata, like everything Sourcerer keeps.
"""
import collections
import importlib.util
import json
import logging
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import zipfile

from .. import config, net

log = logging.getLogger(__name__)
DIR = config.USERDATA / "gallery-dl"
CACHE = DIR / "cache.sqlite3"
PROGRAM = DIR / "program"     # the apps: a folder per gallery-dl fetched since the app was built (_fetch_newest)
PYPI = "https://pypi.org/pypi/gallery-dl/json"
PAGE = 20                     # files per page handed to sync's scan, for its early stop
STOP = object()               # what a `warn` function returns to end the listing at once: the process is terminated and what it printed so far stands (no "exit 4" failure)
_count = [0]
# One gallery-dl per site reads at a time: its pacing (sleep-request) lives
# inside one process, so two of them -- a sync and a link check -- would each
# ask at full speed. The lock is held while a page is read, not while a caller
# keeps a listing suspended (a gallery does, between pages): two X accounts on
# one card, or a sync during an open gallery, would otherwise wait for it
# forever. Whoever cannot get its turn in WAIT_INFO seconds gives up.
_busy = {}
_busy_lock = threading.Lock()
WAIT_INFO = 30
_fetching = threading.Lock()


def _site_lock(section):
    with _busy_lock:
        return _busy.setdefault(section, threading.Lock())


class Failed(RuntimeError):
    """gallery-dl stopped with an error; .auth says whether a login would help."""

    def __init__(self, text, auth=False, slow=False):
        super().__init__(text)
        self.auth, self.slow = auth, slow


def available():
    return importlib.util.find_spec("gallery_dl") is not None


def upgrade():
    """pip install -U gallery-dl into Sourcerer's own environment -- the way X's
    fixes reach users between Sourcerer releases. The apps have no pip: _fetch_newest.
    Returns the version after."""
    if config.FROZEN:
        with _fetching:                                # (the button, while the weekly one runs)
            _fetch_newest()
        return version()
    env = dict(os.environ, PIP_CACHE_DIR=str(config.ROOT / "venv" / "pip-cache"),
               PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONNOUSERSITE="1")
    kwargs = {"capture_output": True, "timeout": 600, "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000           # CREATE_NO_WINDOW
    done = subprocess.run([_python(), "-m", "pip", "install", "-U", "-q", "gallery-dl"], **kwargs)
    if done.returncode:
        raise RuntimeError("pip could not update gallery-dl: %s" %
                           (done.stderr.decode("utf-8", "replace").strip().splitlines() or ["?"])[-1])
    log.info("gallery-dl is now %s", version())
    return version()


def _fetch_newest():
    """What pip does, for the apps: the newest gallery-dl from PyPI, checked against the SHA-256 PyPI names, into a folder of its own in Userdata. It is
    plain Python and needs only what the app already holds (requests); a version that needs more fails its trial run and is never used.
    The folder in use is left alone: a listing may be reading from it."""
    from ..updater import version_tuple
    info = net.get_json(PYPI)
    new = info["info"]["version"]
    if version_tuple(new) <= version_tuple(version()):
        return
    wheel = next((u for u in info["urls"] if u["filename"].endswith("-none-any.whl") and not u["yanked"]), None)
    if not re.fullmatch(r"\d+(\.\d+)+", new) or not wheel:
        raise RuntimeError("PyPI has no gallery-dl %s for this app" % new)
    folder, used = PROGRAM / new, _newer()
    shutil.rmtree(folder, ignore_errors=True)          # (one that failed before)
    part, sha, _ext, _name = net.download(wheel["url"], PROGRAM)
    try:
        if sha != wheel["digests"]["sha256"]:
            raise RuntimeError("the download does not match PyPI's checksum")
        with zipfile.ZipFile(part) as z:
            z.extractall(folder, [n for n in z.namelist() if n.startswith("gallery_dl/")])
        out, err, code = _finish(_start([sys.executable, "--gallery-dl", "--probe"], program=folder), 180)
        if code or out.decode("utf-8", "replace").strip() != new:
            raise RuntimeError("gallery-dl %s does not run in this app (%s)" % (new, (err.decode("utf-8", "replace").strip().splitlines() or ["?"])[-1][:200]))
        (folder / "works").touch()                     # only now is it used (_newer)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        part.unlink(missing_ok=True)
    for old in PROGRAM.iterdir():
        if old not in (folder, used):
            shutil.rmtree(old, ignore_errors=True)
    log.info("gallery-dl is now %s", new)


def _bundled():
    try:
        from importlib.metadata import version as v
        return v("gallery-dl")
    except Exception:
        return ""


def _newer():
    """The folder of the gallery-dl fetched since this app was built, or None: a new app may carry a newer one than the last one fetched."""
    if not config.FROZEN:
        return None
    from ..updater import version_tuple
    best = max((p.parent for p in PROGRAM.glob("*/works")), key=lambda p: version_tuple(p.name), default=None)
    return best if best and version_tuple(best.name) > version_tuple(_bundled()) else None


def version():
    newer = _newer()
    return newer.name if newer else _bundled()


def _python():
    """The venv's interpreter. On Windows python.exe, not the pythonw.exe
    Sourcerer runs in: a console program whose pipes are certain to work,
    started with CREATE_NO_WINDOW so no console flashes up."""
    exe = sys.executable
    if os.name == "nt" and exe.lower().endswith("pythonw.exe"):
        console = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.isfile(console):
            return console
    return exe


def _config(section, options):
    """section: the extractor's category -- gallery-dl reads extractor.<category> for it. None: the options
    are for whichever extractor the URL finds (extractor.<option>): a forum is found by a name of its own
    making, or by one gallery-dl knows it under, and options kept under another name were ignored."""
    DIR.mkdir(parents=True, exist_ok=True)
    _count[0] += 1
    path = DIR / ("run-%d-%d.json" % (os.getpid(), _count[0]))
    options = dict(options)
    if not net.guard("gdl_sleep"):                          # (Settings > Speed & safety > guards: no pause between two pages)
        for key in ("sleep-request", "sleep"):
            if key in options:
                options[key] = 0
    if not net.guard("windows") and options.get("ratelimit") == "abort":
        options["ratelimit"] = "wait"                       # (gallery-dl's own default: it asks on until the site says no, and waits out a window it has used up)
    conf = {"extractor": dict({"input": False}, **options) if section is None else {"input": False, section: options}}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(conf, f)
    if options.get("cookies"):
        os.close(os.open(_jar(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))     # (readable by this user only, before gdl_run.py appends to it)
    return path


def _jar(conf):
    """Where gdl_run.py notes the cookies the site sets during a run that carries a login (SOURCERER_GDL_COOKIES): _take_cookies keeps them
    for the login afterwards. A file, not stderr: stderr goes to the log, and a cookie's value never does."""
    return conf.with_suffix(".cookies")


def _take_cookies(conf):
    """The cookies the run's answers set, into the login (accounts.absorb) -- also of a run ended early: gdl_run.py writes each answer's at
    once, while gallery-dl's own cookies-update writes only at a run's natural end, and Sourcerer terminates most listings at a known post."""
    from .. import accounts
    path = _jar(conf)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    finally:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    for line in lines:
        try:
            entry = json.loads(line)
            accounts.absorb(entry["url"], entry["cookies"])
        except (ValueError, KeyError, TypeError):
            continue                                  # (a line cut off by a terminated run)


def _command(conf, args, url, trace=False):
    # The exe has no "python -m": app.py runs gallery-dl when started with --gallery-dl.
    run = [sys.executable, "--gallery-dl"] if config.FROZEN else [_python(), "-m", "gallery_dl"]
    if (trace or _jar(conf).exists()) and not config.FROZEN:     # gdl_run.py: gallery-dl, and what X's answers look like, the cookies a login's answers set (see there)
        run = [_python(), str(pathlib.Path(__file__).resolve().parent.parent / "gdl_run.py")]
    return run + ["--config-ignore", "-c", str(conf),
            "--cache-file", str(CACHE), "--no-input"] + args + [url]


def _start(cmd, trace=False, conf=None, program=None):
    # In the one-file build gallery-dl is the program itself again; it shares the parent's unpacked
    # folder unless told otherwise, so it must not be told otherwise (see updater.INDEPENDENT).
    # trace: True is gdl_run.py's whole shim (X's answers, the follows' recovery); "limits" only reports the limits X announces;
    # "xenforo" lets a forum's media list carry the dates its page shows.
    # program: the folder of the gallery-dl to run instead of the app's own (gdl_run.py), by default the newest one fetched.
    program = program or _newer()
    env = {k: v for k, v in os.environ.items() if k != "PYINSTALLER_RESET_ENVIRONMENT"}
    kwargs = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "stdin": subprocess.DEVNULL,
              "cwd": str(DIR), "env": dict(env, PYTHONIOENCODING="utf-8",
                                           **({"SOURCERER_GDL_TRACE": trace if isinstance(trace, str) else "1"} if trace else {}),
                                           **({"SOURCERER_GDL_PROGRAM": str(program)} if program else {}),
                                           **({"SOURCERER_GDL_COOKIES": str(_jar(conf))} if conf and _jar(conf).exists() else {}))}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000           # CREATE_NO_WINDOW
    return subprocess.Popen(cmd, **kwargs)


def _failure(code, errors, lines=()):
    """What a non-zero exit means, from gallery-dl's exit bits and what it said."""
    text = errors[-1] if errors else "gallery-dl stopped (exit %d)" % code
    text = re.sub(r"^\[[\w.-]+\]\[\w+\]\s*", "", text)
    joined = " ".join(list(errors) + list(lines))
    # 16: authentication / authorisation. An expired X session shows up as a
    # redirect to the login page and a bare "403 Forbidden" instead.
    auth = bool(code & 16) or "login page" in joined or "AuthRequired" in joined
    slow = bool(code & 8) or "Rate limit" in joined or "ChallengeError" in joined
    return Failed(text, auth=auth, slow=slow)


def items(url, section, options, fields, lock=None, site=None, only=None, trace=False, warn=None):
    """Yield pages (lists) of dicts, one per file, newest first.

    fields: {name: gallery-dl format expression}, e.g. {"url": "{_url!j}"}.
    lock: what one read at a time is per (the site; a forum is one host, though gallery-dl's section for
    every forum is the same), by default the section.
    site: a URL of the site whose day's budget this read counts against. gallery-dl runs with -v then and every request it makes is
    counted (_Watch) -- the files of a page said nothing about what the site was asked. only: a regex the path of a request must
    match to count (X: its API, not the scripts it loads for the request signature). trace: a mode of gdl_run.py ("xenforo").
    warn: a function that is given every warning line of gallery-dl and returns True for one it has taken over (PoiPiku counts the posts a password
    closes and says them once, instead of one line each); any other is logged as ever. STOP ends the listing there (pixivFanbox: the site refuses the posts, and
    every further one is a request spent for nothing -- a listing that yields nothing is never between two pages for the caller to look).
    Stopping early -- closing this generator -- ends the gallery-dl process.
    """
    fmt = "prepare:{{" + ",".join('"%s":%s' % (k, v) for k, v in fields.items()) + "}}"
    lock = _site_lock(lock or section)
    watch = _Watch(site, only) if site else None
    listing = _items(url, section, options, fmt, watch, trace, warn)
    try:
        while True:
            if not lock.acquire(timeout=WAIT_INFO):
                raise net.SlowDown("busy with another listing of this site; try again in a moment")
            try:
                page = next(listing, None)
            finally:
                lock.release()
            if page is None:
                return
            if watch and not watch.n:
                net.spend(site)           # gallery-dl's log shows no request at all (its format changed?): a page is about one
            yield page
    finally:
        listing.close()


_LIMIT = re.compile(r"\[sourcerer\]\[limit\] (\S+) (\d+) (\d+) (\S+)")


def _limit_line(site, text):
    """A line gdl_run.py printed for the limit X announced on an answer: net.announce keeps it (the window, and what is left of it)."""
    hit = _LIMIT.search(text)
    if hit:
        try:
            net.announce(site, {"x-rate-limit-limit": hit.group(2), "x-rate-limit-remaining": hit.group(3),
                                "x-rate-limit-reset": hit.group(4)}, hit.group(1))
        except Exception:
            log.exception("reading the limit gallery-dl's log shows")


class _Watch:
    """The requests a gallery-dl run makes, read from its -v log: each is counted against the site's budget and tallied
    (net.spend, net.note), and the limit X announces on its answers (gdl_run.py prints it) goes to net.announce."""
    def __init__(self, site, only=None):
        self.site, self.only, self.n = site, re.compile(only) if only else None, 0

    def line(self, text):
        try:
            hit = _HTTP.search(text)
            if hit:
                if self.only and not self.only.search(hit.group(1)):
                    return
                self.n += 1
                net.note(self.site, hit.group(1).rsplit("/", 1)[-1] or hit.group(1), int(hit.group(2)))
                net.spend(self.site)
                return
            _limit_line(self.site, text)
        except Exception:
            log.exception("counting gallery-dl's requests")


def _items(url, section, options, fmt, watch=None, trace=False, warn=None):
    conf = _config(section, options)
    trace = "limits" if watch else trace
    proc = _start(_command(conf, ["-N", fmt] + (["-v"] if watch else []), url, trace), trace, conf)
    errors, lines = [], collections.deque(maxlen=400)       # (-v: a long listing would keep every debug line)
    stopped = threading.Event()                              # a warn function asked for the end: the exit code of the terminated process says nothing

    def read_errors():
        for raw in proc.stderr:
            line = raw.decode("utf-8", "replace").strip()
            lines.append(line)
            if watch:
                watch.line(line)
            if "][error]" in line:
                errors.append(line)
            elif "][warning]" in line:
                try:
                    taken = warn(line) if warn else False
                except Exception:
                    log.exception("reading gallery-dl's warning")
                    taken = False
                if taken is STOP:
                    stopped.set()
                    taken = False
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                if not taken:
                    log.info("gallery-dl: %s", line)
    reader = threading.Thread(target=read_errors, daemon=True)
    reader.start()
    try:
        page = []
        for raw in proc.stdout:
            try:
                page.append(json.loads(raw.decode("utf-8")))
            except ValueError:
                continue
            if len(page) >= PAGE:
                yield page
                page = []
        if page:
            yield page
        code = proc.wait()
        reader.join(5)
        if code and not stopped.is_set():
            raise _failure(code, errors, lines)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
        conf.unlink(missing_ok=True)
        _take_cookies(conf)


def info(url, section, options, timeout=120, partial=False, verbose=False, site=None):
    """The JSON gallery-dl gives for a small listing (a profile's info, a list of followed accounts): its messages.
    partial: a list read -- when gallery-dl stops with an error after some messages, those are returned (the accounts
    already read are not thrown away) unless it was a login or a rate limit.
    verbose: gallery-dl runs with -v and a digest of what it did goes to the log (_digest): a list that comes back empty
    without an error otherwise says nothing, and gallery-dl's own words were thrown away.
    site: a URL of the site whose day's budget the read counts against (verbose then): every request of its -v log is counted, also
    when gallery-dl stops with an error -- a count made from what came back missed the requests of a read that failed half way."""
    lock = _site_lock(section)
    if not lock.acquire(timeout=WAIT_INFO):
        raise net.SlowDown("busy with another listing of this site; try again in a moment")
    try:
        return _info(url, section, options, timeout, partial, verbose or bool(site), site)
    finally:
        lock.release()


LAST = {}                       # what the last verbose read learned: {"account": {"screen_name", "follows", "followers"}} (gdl_run.py)
_HTTP = re.compile(r'"(?:GET|POST) (/[^ ?"]*)[^"]*" (\d{3}) (\S+)')


def _digest(messages, lines):
    """What a gallery-dl run did, for the log: the kinds of messages it printed, its requests (the last part of the path,
    status, size) and its own warnings. -v prints no cookie, and the lines are cut to these parts."""
    kinds = collections.Counter(m[0] for m in messages if m)
    requests, said = [], []
    for line in lines:
        hit = _HTTP.search(line)
        if hit:
            requests.append("%s %s %s" % (hit.group(1).rsplit("/", 1)[-1] or hit.group(1), hit.group(2), hit.group(3)))
        elif "][warning]" in line or "][error]" in line or "API error" in line or "[sourcerer][trace]" in line:
            # (gallery-dl says an API error of X only at debug level, and keeps going with what it got: an answer
            # of HTTP 200 with errors in it ended as an empty list)
            text = re.sub(r"^\[[\w.-]+\]\[\w+\]\s*", "", line)[:3600 if "[sourcerer][trace]" in line else 200]
            if text not in said:
                said.append(text)
    return "messages %s; requests: %s; it said: %s" % (dict(kinds) or "none", ", ".join(requests[-12:]) or "none",
                                                      " | ".join(said[:6]) or "nothing")


def _finish(proc, timeout):
    """(what it printed, its errors, its exit code) of a run that is short; Failed when it takes longer than timeout."""
    try:
        return proc.communicate(timeout=timeout) + (proc.returncode,)
    except subprocess.TimeoutExpired:
        # Left running it would go on asking the site with the account's cookies while the next listing starts.
        proc.kill()
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:         # the one-file build: kill() reaches the bootloader, its child keeps the pipes open
            for pipe in (proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except OSError:
                    pass
        raise Failed("gallery-dl took more than %d s; it was stopped" % timeout) from None


def _info(url, section, options, timeout=120, partial=False, verbose=False, site=None):
    conf = _config(section, options)
    try:
        out, err, code = _finish(_start(_command(conf, ["-j"] + (["-v"] if verbose else []), url, verbose), verbose, conf), timeout)
    finally:
        conf.unlink(missing_ok=True)
        _take_cookies(conf)
    lines = err.decode("utf-8", "replace").splitlines()
    if site:                                      # every request the read made, failed reads too (_Watch: net.spend, net.note)
        watch = _Watch(site)
        for line in lines:
            watch.line(line)
    if verbose and section == "twitter":          # the limits X announced on this read (gdl_run.py): where its window stands
        for line in lines:
            _limit_line("https://x.com", line)
    if code:
        if verbose:
            log.info("gallery-dl %s stopped (exit %d): %s", section, code, _digest([], lines))
        raise _failure(code, [l for l in lines if "][error]" in l], lines)
    messages = json.loads(out.decode("utf-8") or "[]")
    if verbose:
        log.info("gallery-dl %s: %s", section, _digest(messages, lines))
        for line in lines:
            hit = re.search(r"\[sourcerer\]\[trace\] account (\{.*\})", line)
            if hit:
                try:
                    LAST["account"] = json.loads(hit.group(1))
                except ValueError:
                    pass
    # -j reports an error as a message [-1, {"error": ..., "message": ...}] and exits 0.
    for i, m in enumerate(messages):
        if m and m[0] == -1:
            e = m[-1] if isinstance(m[-1], dict) else {}
            name, text = e.get("error", ""), e.get("message", "")
            auth = name.startswith("Auth") or "authenticate you" in text.lower()      # X: AbortExtraction "Could not authenticate you"
            slow = name == "ChallengeError" or "rate limit" in text.lower()      # ratelimit: abort ends with this
            if partial and i and not (auth or slow):
                log.warning("gallery-dl stopped after %d messages: %s: %s", i, name, text)
                LAST["cut"] = {"n": i, "error": name, "message": text}       # the list is not whole: x.following says so (_look must not call it read)
                return messages[:i]
            raise Failed("%s: %s" % (name, text), auth=auth, slow=slow)
    return messages
