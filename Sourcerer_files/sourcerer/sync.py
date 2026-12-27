"""Runs the sources of artists, downloads what is new, decides which copy of a picture stays.

Artists wait in a queue and are handled one at a time in a background thread;
the window polls status(). There are two jobs, kept apart:

    sync      (mode "refresh") looks at the newest posts of every source, keeps what it
              saw (snapshots.py) and counts what is new and not downloaded (artists.pending).
              Nothing is downloaded -- unless the card has auto-download on: then the sync
              goes on to download what is new.
    download  (mode "download") asks every source what is new, walking its history as
              far as it takes, then downloads it -- several files at once, within each
              site's limits (net.py) -- so the card can say "87 / 240" and the activity
              bar a speed.

A file is new when its remote key was never seen for the artist: a file the
user deleted from the library is not fetched again. What happens to the same
picture from two sources is the artist's choice:

    keep_all   every source keeps its own copy
    best       one copy, the highest resolution (then the larger file)
    master     the master source's copy wins; elsewhere 'best' applies

Byte-identical files are kept once unless the choice is keep_all. Pictures
are compared only across sources: two similar posts on one site are usually
two versions the artist meant to post.
"""
import calendar
import collections
import datetime
import glob
import hashlib
import json
import logging
import os
import pathlib
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait as _wait_all

import requests

from . import accounts, avatars, config, db, imaging, net, snapshots, sources

log = logging.getLogger(__name__)

# The first sync of a source walks its whole history, page by page. A ceiling,
# so an account with years of posts cannot keep a sync running for a day.
MAX_PAGES = int(os.environ.get("SOURCERER_MAX_PAGES", "500"))
AVATAR_DAYS = 7              # how often a profile picture is looked for again
AVATAR_RETRY_HOURS = 6       # ... and how soon when a card has none: the reason is usually a login that is not there yet
                             # (a forum behind a bot check shows its pages to nobody else) or a bot check, and both can
                             # change within a day
ACCOUNT_HOURS = (5, 9)       # how often the saved logins are checked, drawn anew each time
CHECKED_HOURS = 12           # a login checked this recently is not asked again at a start
# A sweep (the automatic refresh, the refresh at start) reads a source at most once in Automatic refresh's hours (Settings > Auto-download, twelve by
# default: db.refresh_hours), on every site: an artist rarely posts every few hours, and every read is a request a site can count against the account.
# A card somebody asks for by name (Refresh or Download on it) is not held back (_cooling), and an artist opened in Browse is shown from its last
# look for as long (gallery.fresh_artist: the same hours).
# Seconds before the next card asks a site where a cookie login can get banned (pixiv, X, Patreon, a forum) the last one
# used -- Settings > Speed & safety decides how careful (net.PROFILES). Token logins (Mastodon, Bluesky) are not spaced: the lane paces them.
FOCUS_GAP = (4, 10)          # ... for the card somebody has opened in Browse: they are waiting
PICK_FROM = 40               # the next card is the first of this many waiting ones whose sites are not cooling down
GIVE_UP = 3                  # syncs a file may fail before its source completes without it
SWEEP_FILES = 200            # files one card downloads in a sweep (the refresh at start, the automatic refresh): a card with a backlog of hundreds held its site's lane
                             # for the better part of an hour (forum: 415 attachments in 35 minutes) while the cards behind it waited; the rest follows with the next sweep
                             # or the card's own Download, which has no limit
OFFLINE_AFTER = 4            # downloads in a row that lose their connection before the rest of a sync is left for the next one

_lock = threading.Lock()
_pools = {}                 # workers -> the download pool of that size, kept for good (_pool)
_save = threading.Lock()     # deciding and saving happen one file at a time
_queue = []                  # artist ids waiting
_auto = set()                # of those, queued by a sweep (the automatic refresh, the refresh at start): the look gaps hold (_cooling)
_cooled = collections.Counter()   # site -> sources a sweep left alone because they were read lately; said once when the sweep is done
_starting = set()            # popped by a worker, not in _running yet: busy all the same (merge asks, _pick avoids its sites)
_only = {}                   # artist id -> ids of the only sources a queued sync asks (Browse: download these)
_modes = {}                  # artist id -> "refresh", "download" or "order" for a queued job (none: the card's auto-download decides)
_followup = {}               # artist id -> sources (None: all) of a download asked for while the card's own job could not take it
PENDING_KEYS = 400           # posts per source whose keys are kept as "waiting for a download"
REFRESH_ITEMS = 120          # a sync (refresh) reads a source's newest pages until it has this many posts
REFRESH_PAGES = 4            # ... or this many pages
_used = {}                   # careful login site -> (artist id, when its last card was done with it)
_focused = set()             # queued cards that Browse opened: they go first, and wait less
WORKERS = 3                  # cards worked on at once -- only cards that share no site where requests must go one at a time
GDL_KINDS = ("x", "xenforo", "pixivfanbox", "fantia", "poipiku", "instagram", "deviantart",
             "artstation", "newgrounds", "furaffinity", "itaku", "subscribestar", "kemono", "inkbunny")      # read through gallery-dl: one listing per site at a time (_gdl._busy)
_running = {}                # artist id -> what its sync is doing, for the window (in the order they began)
_cancels = {}                # artist id -> the Event that cancels its running sync
_workers = set()             # the worker threads
_state = {"finished": None}
_log = collections.deque(maxlen=300)
_speed = collections.deque()  # (time, bytes) of the last seconds


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def status():
    """current: the card that began first and still runs; active: all of them (several can run at once)."""
    with _lock:
        active = [dict(c) for c in _running.values()]
        speed = _rate()
        for c in active:
            c["speed"] = speed
        return {"running": bool(_workers or _running), "current": active[0] if active else None, "active": active,
                "queue": list(_queue), "finished": _state["finished"], "log": list(_log)}


def event(kind, text, artist=None, **counts):
    """One line of the activity log, with what the window needs to draw it."""
    level = {"error": logging.ERROR, "warn": logging.WARNING}.get(kind, logging.INFO)
    log.log(level, "%s%s", (artist["name"] + ": ") if artist else "", text)
    with _lock:
        _log.append(dict(counts, kind=kind, text=text, time=_now(),
                         artist=artist["name"] if artist else "",
                         artist_id=artist["id"] if artist else None))


def _count_bytes(n):
    with _lock:
        _speed.append((time.monotonic(), n))


def _rate():
    """Bytes per second over the last five seconds. Called under _lock."""
    cut = time.monotonic() - 5
    while _speed and _speed[0][0] < cut:
        _speed.popleft()
    return int(sum(n for _, n in _speed) / 5)


# ---- where files go -----------------------------------------------------------

def library():
    return db.get_setting("library") or str(config.DEFAULT_LIBRARY)


def safe_name(name):
    """A file or folder name every system accepts: no reserved characters, no trailing dot."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".")
    if re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?", name):
        name = "_" + name
    return name[:120] or "Unnamed"


def artist_folder(artist, lib=None):
    """The card's own folder if one was chosen, else <library>/<name>. lib: library(), for a caller
    that asks for many cards."""
    if artist["folder"]:
        return pathlib.Path(artist["folder"])
    return pathlib.Path(lib or library()) / safe_name(artist["name"])


def target_folder(artist, label):
    base = artist_folder(artist)
    return base / safe_name(label) if artist["layout"] == "per_source" else base


MAX_STEM = 160               # characters of a file's name before its extension (a path is at most 260 on Windows, and the folders come first)
ARTIST_CHARS = 40            # ... of which the artist's name may take this many: the file's own name is what tells two files apart


def naming():
    """Settings > Library > File names: {"base": "original" | "number", "prefix": "" | "artist" | "date" | "source", "suffix": the same}."""
    st = db.settings()
    pick = lambda key: st[key] if st[key] in ("artist", "date", "source") else ""
    return {"base": "number" if st["name_base"] == "number" else "original", "prefix": pick("name_prefix"), "suffix": pick("name_suffix")}


def _piece(kind, artist, posted, label=""):
    """What a name's prefix or suffix says: the artist, the day the post was made (nothing where the site gives none), or the site the file
    came from -- its LABEL, the name a folder per source has too (label: none where it is not known)."""
    if kind == "artist" and artist is not None:
        return safe_name(artist["name"])[:ARTIST_CHARS].rstrip(" .")
    if kind == "date" and posted:
        return posted[:10]
    if kind == "source" and label:
        return safe_name(label)
    return ""


def _decorate(scheme, base, artist, posted, label=""):
    """<prefix>_<base>_<suffix>, only the pieces that are there."""
    parts = [_piece(scheme["prefix"], artist, posted, label), base, _piece(scheme["suffix"], artist, posted, label)]
    return "_".join(p for p in parts if p)[:MAX_STEM]


def _final_path(folder, media, ext, server_name, posted, artist=None, scheme=None, count=0, label=""):
    """Where a file goes: (path, number). Its name is the site's own where the site has one, or -- with numbered names -- the
    artist's next number (count + 1, on from the last one given, past any that is taken); the artist and the date stand in
    front of it or behind it as Settings say, and so does the site's name (label). The number is 0 for a name that is the site's own; the caller keeps the count."""
    scheme = scheme or naming()
    name = safe_name(server_name or media.filename or media.name)
    stem, own = os.path.splitext(name)
    # Keep an extension the name already has; add the one the content says.
    # Up to 12 characters: artists attach .swatches, .procreate, .brushset files.
    if not own or len(own) > 12 or not re.fullmatch(r"\.[A-Za-z0-9]+", own):
        stem, own = name, ext
    if scheme["base"] == "number":
        number = count + 1
        while (folder / (_decorate(scheme, "%04d" % number, artist, posted, label) + own)).exists():
            number += 1
        return folder / (_decorate(scheme, "%04d" % number, artist, posted, label) + own), number
    stem = _decorate(scheme, stem, artist, posted, label)
    path = folder / (stem + own)
    n = 2
    while path.exists():
        path = folder / ("%s_%d%s" % (stem, n, own))
        n += 1
    return path, 0


# ---- queue ------------------------------------------------------------------

_swept = -1e9                # when a sweep was last queued (monotonic): the automatic refresh that falls due within SWEEP_GAP of it has nothing to add
SWEEP_GAP = 1800


def _pool(workers):
    """The download pool, kept between artists: a pool per artist started cold threads, and every thread builds its own session (net._session),
    so every artist paid a new TLS handshake per worker and host before its first file came."""
    return _pools.setdefault(workers, ThreadPoolExecutor(max_workers=workers, thread_name_prefix="download"))


def _finish(futures):
    """Waits for every download handed to the pool, then raises the first that raised (as a pool of its own did on leaving its `with`)."""
    _wait_all(futures)
    for future in futures:
        future.result()


def next_card():
    """Seconds between two artists on a site where a login can get banned: the speed Settings chose (net.PROFILES)."""
    return net.profile()["gap"]


def enqueue(artist_ids=None, auto=False, only=None, mode=None):
    """Queue artists. None: a sweep -- the cards with auto-download (the automatic refresh and the refresh at start: comparing
    what a card finds with its library is what costs the time, so only those do), each held for Automatic refresh's hours after
    its last read (_cooling); no other card is in a sweep -- an artist is read when it is opened and by its own Refresh, never
    in the background (a card made from a login's follows is read the first time somebody opens it). Returns how many were
    added. only: the ids of the
    sources to ask -- the rest of the card is left alone this time (Browse: download what
    the filter shows). mode: "download" to download, "refresh" to only look; none lets the
    card's auto-download decide (a sync that downloads what it finds, or not).

    The longest unsynced first, in a random order among equals: not the same
    cards in the same order every day."""
    global _swept
    with db.connect() as con:
        # Cards only listed (made from a login's follows) are in nobody's sweep: a follow list can be a
        # thousand accounts, and reading every one of them is what spent a day's requests on a site before anybody
        # looked at an artist. Asking for one -- by name -- takes it into the routine. (Until v0.85 a listed card never
        # read at all was scanned once; 150 new follows were 150 background requests on a login: the user's rule,
        # 2026-11-29, is that only the follow lists and the cards with auto-download are read by themselves.)
        rows = con.execute(
            "SELECT id FROM artists" +
            ("" if artist_ids is not None else " WHERE listed = 0 AND auto_download = 1") +
            " ORDER BY COALESCE(last_sync, ''), RANDOM()").fetchall()
        ids = [r[0] for r in rows]
        if artist_ids is not None and not auto:
            con.executemany("UPDATE artists SET listed = 0 WHERE id = ?", [(i,) for i in artist_ids])
    if artist_ids is not None:
        wanted = set(artist_ids)
        ids = [i for i in ids if i in wanted]
    followed = 0
    with _lock:
        # A download asked for while the same card is only being looked at follows it.
        follows = {i for i, c in _running.items() if mode == "download" and c.get("mode") == "refresh"}
        waiting, busy = set(_queue), set(_running) | _starting          # (sets: a sweep passes every card, and the lock is held)
        added = [i for i in ids if i not in waiting and (i not in busy or i in follows)]
        new = set(added)
        _queue.extend(added)
        for i in added:
            if only:
                _only[i] = set(only)
            else:
                _only.pop(i, None)
            if mode:
                _modes[i] = mode
            else:
                _modes.pop(i, None)
        # Asked for again while it waits. A download for the whole card covers whatever waits; a
        # restricted one joins a restricted download. Nothing else changes a wait: a look is no reason
        # to widen a restricted download (Browse's filter said which sources), and a restricted
        # download must not make a card's sync a download of every source.
        for i in ids:
            if i in new:
                continue
            if i in waiting:
                if not only and mode == "download":
                    _only.pop(i, None)
                    _modes[i] = "download"
                    continue
                if only and i in _only:
                    _only[i] |= set(only)
                    if mode == "download":
                        _modes[i] = "download"
                    continue
                if mode == "download" and _modes.get(i) == "download" and i not in _only:
                    continue                           # a download of the whole card waits: it covers this
            if mode == "download":
                # A download the wait or the running job cannot take (a look, a restricted download of
                # other sources): it comes after them -- asked for, not lost.
                followed += 1
                _followup[i] = None if (not only or (i in _followup and _followup[i] is None)) else \
                    (_followup.get(i) or set()) | set(only)
        if auto or artist_ids is None:       # a sweep: it is not a card somebody asked for by name
            _auto.update(added)
            if added:
                _swept = time.monotonic()
        else:                              # somebody asked: not the careful sweep kind any more
            _auto.difference_update(added if only else ids)     # (a restricted ask of a queued card changes nothing else)
        # Under the same lock a worker leaves in when it runs dry, so an artist queued in that
        # moment never waits for a worker that is gone.
        _spawn()
    return len(added) + followed


def _unqueue(artist_id):
    """Take a card off the waiting list (the lock is held). True when it was on it."""
    if artist_id not in _queue:
        return False
    _queue.remove(artist_id)
    _auto.discard(artist_id)
    _focused.discard(artist_id)
    _only.pop(artist_id, None)
    _modes.pop(artist_id, None)
    _followup.pop(artist_id, None)
    return True


def focus(artist_id):
    """Browse opened this artist: if it waits for its turn it comes next (the card being worked on is finished first)
    and its sites' pauses are the short ones. True when it moved up."""
    with _lock:
        if artist_id not in _queue:
            return False
        _focused.add(artist_id)
        if _queue[0] != artist_id:
            _queue.remove(artist_id)
            _queue.insert(0, artist_id)
        return True


def _exclusive(url):
    """The site where this source must be read by one card at a time: a cookie login's (an account is what gets banned,
    and its gap between cards is kept per site) and one gallery-dl reads (its lock turns a second listing away). The other
    sites' lanes (net) pace whoever comes."""
    if not sources.site_for(url):
        return None
    if accounts.careful(sources.account_key(url)) or sources.kind_of(url) in GDL_KINDS:
        return net.site_of(url)
    return None


def _pick():
    """The next card to work on, taken off the queue (the lock is held), or None when every card that waits needs a site
    that another running card has. The card Browse opened first; else the first of the first few whose cookie-login
    sites are not cooling down from the last card -- so a card on pixiv does not hold up the Bluesky ones behind it --
    else, when nothing else runs, whichever will be ready soonest."""
    head = _queue[:PICK_FROM]
    now = time.monotonic()
    cooling = {i: 0.0 for i in head}
    sites = {i: set() for i in head}
    with db.connect() as con:
        rows = con.execute("SELECT artist_id, url, looked_at FROM sources WHERE artist_id IN (%s)" % ",".join("?" * len(head)), head).fetchall()
        busy, going = set(), list(set(_running) | _starting)       # (a card just picked is not in _running yet)
        if going:
            for aid, url in con.execute("SELECT artist_id, url FROM sources WHERE artist_id IN (%s)" % ",".join("?" * len(going)), going):
                busy.add(_exclusive(url))
    hours = db.refresh_hours()
    for aid, url, looked in rows:
        if aid in _auto and _cooling({"looked_at": looked}, True, hours):        # a sweep leaves this source alone: the card asks nothing there, so it need not wait for the site
            continue
        where = _exclusive(url)
        if where:
            sites[aid].add(where)
            used = _used.get(where)
            if used and used[0] != aid:
                cooling[aid] = max(cooling[aid], next_card()[0] - (now - used[1]))
    free = [i for i in head if not sites[i] & busy]
    if not free:
        return None
    for i in free:                                    # the card somebody opened: before the rest
        if i in _focused:
            _queue.remove(i)
            return i
    ready = [i for i in free if cooling[i] <= 0]
    chosen = ready[0] if ready else (min(free, key=lambda i: cooling[i]) if not (_running or _starting) else None)
    if chosen is not None:
        _queue.remove(chosen)
    return chosen


def cancel(artist_id):
    with _lock:
        if _unqueue(artist_id):
            return True
        if artist_id in _cancels:                     # running, or just picked
            _followup.pop(artist_id, None)
            _cancels[artist_id].set()
            return True
    return False


def cancel_all():
    """The activity bar's Cancel: what runs stops after its file and what waits is dropped -- a sweep over every card
    could otherwise only be ended by quitting."""
    with _lock:
        for i in list(_queue):
            _unqueue(i)
        _followup.clear()
        for event_ in _cancels.values():
            event_.set()


def _cancelled(cur):
    """Whether the sync that `cur` belongs to was cancelled."""
    event_ = _cancels.get(cur.get("artist_id"))
    return bool(event_ and event_.is_set())


def _spawn():
    """Workers for the cards that wait, up to WORKERS (the lock is held). A worker that finds nothing it may start while
    others run leaves; the ones that run pick the next card when they are done."""
    for _ in range(min(WORKERS - len(_workers), len(_queue))):
        t = threading.Thread(target=_work, daemon=True, name="sync")
        _workers.add(t)
        t.start()


def _work():
    me = threading.current_thread()
    while True:
        cooled = {}
        with _lock:
            artist_id = _pick() if _queue else None
            if artist_id is None:
                _workers.discard(me)
                if not _workers and not _running:
                    _state["finished"] = _now()
                    cooled = dict(_cooled)
                    _cooled.clear()
            else:
                _starting.add(artist_id)
                auto = artist_id in _auto
                only = _only.pop(artist_id, None)
                mode = _modes.pop(artist_id, None)
                _auto.discard(artist_id)
                cancel = _cancels[artist_id] = threading.Event()
        if artist_id is None:
            if cooled:
                hours = db.refresh_hours()
                event("info", "%d sources were left alone, read lately (%s) -- a sweep reads one again %s; a card asked for by name is always looked at" % (
                    sum(cooled.values()), ", ".join("%s %d" % (net.name_of(k), n) for k, n in sorted(cooled.items(), key=lambda kv: -kv[1])[:5]),
                    "after %s (Settings > Auto-download)" % hours_text(hours) if hours else "never (Automatic refresh is off)"))
            return
        try:
            _sync_artist(artist_id, auto, only, mode)
        except Exception as e:                       # never leave a card stuck as running
            log.exception("sync failed")
            event("error", "Sync failed: %s" % net.reason(e))
        finally:
            with _lock:
                _running.pop(artist_id, None)
                _cancels.pop(artist_id, None)
                _starting.discard(artist_id)
                later = _followup.pop(artist_id, False)
        if later is not False and not cancel.is_set():      # a download asked for meanwhile follows the job
            enqueue([artist_id], only=later, mode="download")


def scheduler():
    """Automatic refresh: the cards with auto-download, every few hours, while Sourcerer runs (and once at the start).
    And a look at every saved login, right at the start and then every
    ACCOUNT_HOURS, so a login that ran out is shown before a sync needs it."""
    def run():
        time.sleep(random.uniform(20, 60))    # the window first, and not the start's own second
        # The checks are spaced out (seconds between logins, a paced request each): the scan for new posts does not wait
        # for all of them -- only a little, so a login that ran out is mostly known -- it was 2-4 minutes after the start.
        checking = threading.Thread(target=check_accounts_at_start, daemon=True, name="account-check")
        checking.start()
        checking.join(45)
        threading.Thread(target=backfill_avatars, daemon=True, name="avatar-addresses").start()
        threading.Thread(target=restamp, daemon=True, name="file-times").start()
        # "Refresh at every start" (Settings > Auto-download): the cards with auto-download that are due -- not read within Automatic refresh's hours, _cooling --
        # look for new posts and download what they find; the accounts the logins follow are looked at by follows.start. With Automatic refresh off nothing is read.
        try:
            if db.get_setting("scan_on_start") == "1" and db.refresh_hours() and enqueue(auto=True):
                event("info", "Refreshing the artists with auto-download, as at every start")
        except Exception:
            log.exception("refresh at start")
        next_check = time.monotonic() + random.uniform(*ACCOUNT_HOURS) * 3600
        while True:
            time.sleep(60)
            if time.monotonic() >= next_check:
                next_check = time.monotonic() + random.uniform(*ACCOUNT_HOURS) * 3600
                try:
                    check_accounts(spread=True, fresh_hours=CHECKED_HOURS / 2)
                except Exception:
                    log.exception("account check")
            try:
                _upgrade_gallery_dl()                # (inside the try: a database that cannot be read for a moment must not end the scheduler for good)
                if _auto_due(time.time()):
                    time.sleep(random.randint(0, 180))
                    if time.monotonic() - _swept < SWEEP_GAP:
                        log.info("the automatic refresh was due, and a sweep ran %d minutes ago: the next one is set ahead", (time.monotonic() - _swept) // 60)
                    elif enqueue(auto=True):
                        event("info", "Automatic refresh started")
            except Exception:
                log.exception("scheduler")
    threading.Thread(target=run, daemon=True, name="scheduler").start()


def backfill_avatars():
    """Cards made by hand that do not know where their profile picture is (v0.32 kept the file, not the address) or what
    their profiles name: one card at a time, a few seconds apart, through a source on a site that is no login risk -- the
    rest learn it at their next sync. Cards of a follow list got both from the list."""
    with db.connect() as con:
        ids = [r[0] for r in con.execute("SELECT id FROM artists WHERE listed = 0 AND avatar_url IS NULL "
                                         "AND (avatar_checked IS NULL OR avatar_checked < datetime('now', '-%d hours'))"
                                         " ORDER BY id" % AVATAR_RETRY_HOURS)]
    for artist_id in ids:
        with db.connect() as con:
            rows = con.execute("SELECT id, url FROM sources WHERE artist_id = ? ORDER BY id", (artist_id,)).fetchall()
        rows = [r for r in rows if sources.site_for(r["url"]) and not accounts.careful(sources.account_key(r["url"]))
                and not net.paused(r["url"])]
        for row in rows:
            try:
                info = sources.profile(row["url"]) or {}
            except Exception as e:
                log.info("no profile from %s: %s", row["url"], net.reason(e))
                continue
            _note_links(row["id"], info)
            if info.get("avatar"):
                _set_avatar(artist_id, info["avatar"], info.get("avatar_headers"))
                break
        if rows:
            with db.connect() as con:
                con.execute("UPDATE artists SET avatar_checked = COALESCE(avatar_checked, ?) WHERE id = ?", (_now(), artist_id))
        time.sleep(random.uniform(4, 9))


def hours_text(hours):
    """Automatic refresh's hours as the page says them."""
    return {24: "a day", 168: "a week"}.get(hours, "%d hours" % hours)


def _auto_due(now):
    """Whether the automatic refresh is due now (Settings > Auto-download: not off, and its time has come -- also after Sourcerer was closed for days: the time
    is kept). When it is, the next one is set: not every n hours on the dot, a regular robot is the easiest to spot."""
    hours = db.refresh_hours()
    if not hours or now < _next_auto(now, hours):
        return False
    db.set_setting("next_auto", str(now + hours * 3600 * random.uniform(0.85, 1.2)))
    return True


def _next_auto(now, hours):
    """When the next automatic refresh is due (Unix time). None is kept yet -- a first start, or the hours were changed: the refresh at start (or the
    artist's own refresh) covers now, so the first one falls due a draw of the hours from here, not at once."""
    try:
        return float(db.get_setting("next_auto") or "")
    except ValueError:
        due = now + hours * 3600 * random.uniform(0.85, 1.2)
        db.set_setting("next_auto", str(due))
        return due


def _paused_event(site, until, why):
    event("warn", "%s rests until %s: %s" % (net.name_of(site), time.strftime("%H:%M", time.localtime(until)), why))


net.PAUSED.append(_paused_event)
net.NOTICES.append(lambda site, text: event("warn", text))        # (downloads stopped at the day's budget's reserve for Browse: no rest, but the activity log says why)


# ---- logins ---------------------------------------------------------------------------

USED = "a download found the login no longer works"     # (what _login_ran_out says after a real read: check_accounts tells it apart)
SOON = 3 * 86400            # a login ending this soon by its cookies' date is said in the activity log, once a run
_warned = set()             # (key, end) said already
_asked = {}                 # login -> when a refused file last had the site asked about it (monotonic)


def _login_ran_out(key, label, stamp=None, why="the site no longer accepts the login"):
    was = (accounts.load(key) or {}).get("state")
    accounts.mark(key, False, why, stamp)
    if was != "expired" and (accounts.load(key) or {}).get("state") == "expired":   # once, not on every sync
        event("error", "%s: the login has run out -- log in again under Manage Accounts" % label)


def _still_logged_in(key):
    """True / False, or None when there is no cheap way to tell (each site's still_logged_in; X reads a card's first page, or the login's own)."""
    site = next((s for s in sources.SITES if s.KIND == key.split(":", 1)[0]), None)
    check = getattr(site, "still_logged_in", None)
    return check(key) if check else None


def _upgrade_gallery_dl():
    """Once a week: X changes its insides about as often, and gallery-dl follows."""
    from .sources import _gdl
    last = db.get_setting("gdl_updated") or ""
    now = datetime.datetime.now(datetime.timezone.utc)
    if config.FROZEN or not _gdl.available() or (last and (now - datetime.datetime.fromisoformat(last)).days < 7):
        return
    db.set_setting("gdl_updated", now.isoformat())
    try:
        _gdl.upgrade()
    except Exception as e:
        log.info("gallery-dl not updated: %s", e)


def _hours_since(stamp):
    try:
        then = datetime.datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return 1e9
    return (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds() / 3600


def check_accounts(keys=None, spread=False, fresh_hours=0):
    """Ask every saved login (or those in keys) whether the site still takes it.
    Returns {label: True (works) / False (ran out) / None (not checked) / reason}.

    spread: a pause of a few seconds between two sites, never all at once.
    fresh_hours: a login checked more recently counts as it was found then,
    without asking -- X, which can only be asked by reading a timeline, a day.
    A site that is resting is not asked at all."""
    found, first = {}, True
    for a in accounts.accounts():
        if not a["logged_in"] or (keys and a["key"] not in keys):
            continue
        name = a["label"] if a["group"] not in ("Mastodon", "Misskey") else "%s (%s)" % (a["group"], a["label"])
        stamp = accounts.saved(a["key"])
        if a["ends"] and a["ends"] < time.time():
            _login_ran_out(a["key"], a["label"], stamp, a["why"])      # by the cookies' own date: the site is not asked
            found[name] = False
            continue
        if a["ends"] and a["ends"] - time.time() < SOON and (a["key"], a["ends"]) not in _warned:
            _warned.add((a["key"], a["ends"]))
            event("warn", "%s: the login runs out on %s -- log in again under Manage Accounts before then" %
                  (a["label"], time.strftime("%Y-%m-%d %H:%M", time.localtime(a["ends"]))))
        if not keys and a["state"] == "expired" and a["why"] == USED:
            # A page that greets the login does not undo what a real read found: Instagram's front page names a viewer whose session its API
            # sends home, and the next check turned the login green again while nothing downloaded. A new login or Check in Manage Accounts does.
            found[name] = False
            continue
        if net.paused(_site_url(a["key"])):
            found[name] = "resting"
            continue
        fresh = max(fresh_hours, 24 if a["key"] == "x" and not keys else 0)
        if fresh and a["state"] == "ok" and _hours_since(a["checked"]) < fresh:
            found[name] = True
            continue
        if spread and not first:
            time.sleep(random.uniform(5, 30))
        first = False
        try:
            ok = _still_logged_in(a["key"])
        except Exception as e:             # no answer says nothing about the login
            log.info("%s: login not checked: %s", a["key"], net.reason(e))
            found[name] = net.reason(e)
            continue
        found[name] = ok
        if ok is True:
            accounts.mark(a["key"], True, stamp=stamp)
        elif ok is False:
            _login_ran_out(a["key"], a["label"], stamp)
    return found


def _site_url(key):
    """A URL of the site a login belongs to, for its pause."""
    if key in accounts.SITES:
        return "https://" + accounts.SITES[key][2][0]
    if key in accounts.NAMED:
        return "https://" + accounts.NAMED[key][1]
    if key == "bluesky":
        return "https://bsky.app"
    host = key.split(":", 1)[1]
    if key.startswith("booru:"):                  # a booru is asked -- and rests -- under its API's host (rule34.xxx: api.rule34.xxx), as Manage Accounts shows it
        from .sources import booru
        host = booru.BOORUS.get(host, (0, 0, 0, 0, None))[4] or host
    return "https://" + host


def _and(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def check_accounts_at_start():
    """Every saved login, once at every start, said in the activity log."""
    try:
        found = check_accounts(spread=True, fresh_hours=CHECKED_HOURS)
    except Exception:
        log.exception("account check")
        return
    works = [n for n, ok in found.items() if ok is True]
    out = [n for n, ok in found.items() if ok is False]
    unsure = ["%s (%s)" % (n, ok) for n, ok in found.items() if isinstance(ok, str) and ok != "resting"]
    if not works and not out and not unsure:
        return
    parts = (["%s work%s" % (_and(works), "s" if len(works) == 1 else "")] if works else []) + \
            (["%s ran out" % _and(out)] if out else []) + \
            (["no answer from %s" % _and(unsure)] if unsure else [])
    event("error" if out else "warn" if unsure else "info", "Logins checked: " + "; ".join(parts))


# ---- profile pictures and names ---------------------------------------------------

def _ordered_sources(con, artist):
    """The card's sources, the master first: its picture and name are the ones meant."""
    return con.execute("SELECT * FROM sources WHERE artist_id = ? ORDER BY (id = ?) DESC, id",
                       (artist["id"], artist["master_source_id"] or 0)).fetchall()


def _note_links(source_id, info):
    """What the profile of a source names (sources.profile_links) -- combining cards uses it -- and what its bio names
    (sources.bio_links), which only the merge dialog suggests by."""
    if not isinstance(info, dict):
        return
    cols = [c for c in ("links", "mentions") if c in info]
    if cols:
        with db.connect() as con:
            con.execute("UPDATE sources SET %s WHERE id = ?" % ", ".join(c + " = ?" for c in cols),
                        [json.dumps(info[c]) if info[c] else None for c in cols] + [source_id])


def _set_avatar(artist_id, url, headers=None):
    """Where the site has the profile picture. Nothing is fetched or kept: the page shows it through /api/avatar,
    which fetches it into memory when somebody looks."""
    if not isinstance(url, str) or not url.startswith("https://"):
        return
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_url = ?, avatar_headers = ?, avatar_checked = ?, "
                    "avatar_hash = CASE WHEN avatar_url = ? THEN avatar_hash END WHERE id = ?",      # (a new picture: the old hash is no evidence)
                    (url, json.dumps(headers) if headers else None, _now(), url, artist_id))


class Busy(Exception):
    """The card is being synced right now."""


def merge(into_id, other_id, auto=False):
    """The card other_id becomes part of into_id: its sources, files and history move over and it
    is gone -- the way to put one artist's accounts together where the sites were not recognised as
    one. The downloaded files stay where they are (paths are kept). The result is a card the user
    acted on, so it is no longer only listed -- unless Sourcerer did it (auto: follows.combine) and
    both were listed, when nobody has touched the result and it stays out of every sweep, and one
    summary, not a line per merge, goes to the activity log. Returns how many sources moved."""
    if into_id == other_id:
        raise ValueError("Pick another card.")
    with _lock:       # looked at and taken off the waiting list in one step: the worker cannot pop it between
        if {into_id, other_id} & (set(_running) | _starting):
            raise Busy("The card is being synced. Try again when it is done.")
        _unqueue(other_id)
    moved = 0
    with db.connect() as con:
        a = con.execute("SELECT * FROM artists WHERE id = ?", (into_id,)).fetchone()
        b = con.execute("SELECT * FROM artists WHERE id = ?", (other_id,)).fetchone()
        if not a or not b:
            raise KeyError(into_id if not a else other_id)
        for src in con.execute("SELECT id, url FROM sources WHERE artist_id = ? ORDER BY id", (other_id,)).fetchall():
            same = con.execute("SELECT id FROM sources WHERE artist_id = ? AND url = ?", (into_id, src["url"])).fetchone()
            if same:                               # the same link on both: the one already there stays
                con.execute("UPDATE files SET source_id = ? WHERE source_id = ?", (same[0], src["id"]))
                con.execute("DELETE FROM sources WHERE id = ?", (src["id"],))
            else:
                con.execute("UPDATE sources SET artist_id = ? WHERE id = ?", (into_id, src["id"]))
                moved += 1
        # A file both cards have under one remote_key stays with the card that has it (a duplicate row
        # of the other card goes with that card); everything else is now into_id's.
        con.execute("UPDATE OR IGNORE files SET artist_id = ? WHERE artist_id = ?", (into_id, other_id))
        # What stayed behind clashed with a record of into_id. Where that record is a duplicate without a
        # file (path NULL) and the other card holds the real one, the file goes to the record -- or it
        # would stay in the folder with no card knowing it, and be downloaded a second time.
        for f in con.execute("SELECT * FROM files WHERE artist_id = ? AND path IS NOT NULL", (other_id,)).fetchall():
            con.execute("UPDATE files SET path = ?, sha256 = ?, phash = ?, width = ?, height = ?, size = ?, adopted = ?, "
                        "post_url = COALESCE(post_url, ?), posted = COALESCE(posted, ?) "
                        "WHERE artist_id = ? AND remote_key = ? AND path IS NULL",
                        (f["path"], f["sha256"], f["phash"], f["width"], f["height"], f["size"], f["adopted"],
                         f["post_url"], f["posted"], into_id, f["remote_key"]))
        con.execute("UPDATE OR IGNORE failures SET artist_id = ? WHERE artist_id = ?", (into_id, other_id))
        master = a["master_source_id"]
        if not master and b["master_source_id"] and con.execute(
                "SELECT 1 FROM sources WHERE id = ? AND artist_id = ?", (b["master_source_id"], into_id)).fetchone():
            master = b["master_source_id"]
        con.execute("UPDATE artists SET listed = ?, master_source_id = ?, avatar_url = ?, avatar_headers = ?, avatar_hash = ?, "
                    "last_activity = ?, favorite = ?, "
                    "pending = (SELECT COALESCE(SUM(pending), 0) FROM sources WHERE artist_id = ?) WHERE id = ?",
                    (1 if auto and a["listed"] and b["listed"] else 0, master,
                     a["avatar_url"] or b["avatar_url"], a["avatar_headers"] if a["avatar_url"] else b["avatar_headers"],
                     a["avatar_hash"] if a["avatar_url"] else b["avatar_hash"],          # (the hash of the picture the address shows)
                     max(filter(None, [a["last_activity"], b["last_activity"]]), default=None),
                     1 if a["favorite"] or b["favorite"] else 0, into_id, into_id))      # a star stays on the merged card
        # "Not the same artist" said about the card that goes holds for the one it joins.
        for (x,) in con.execute("SELECT CASE WHEN a = ? THEN b ELSE a END FROM apart WHERE a = ? OR b = ?",
                                (other_id, other_id, other_id)).fetchall():
            if x != into_id:
                con.execute("INSERT OR IGNORE INTO apart (a, b) VALUES (?, ?)", (min(x, into_id), max(x, into_id)))
        gone = avatars.path(other_id)                       # (its file is found by the name: before the row goes)
        con.execute("DELETE FROM artists WHERE id = ?", (other_id,))
    gone.unlink(missing_ok=True)                            # (the card that goes takes its kept profile picture with it)
    if not auto:
        event("info", "%s is part of %s now" % (b["name"], a["name"]))
    return moved


def check_card(artist_id):
    """Ask every source who the account is: the dots on the card, and the profile picture."""
    with db.connect() as con:
        artist = con.execute("SELECT * FROM artists WHERE id = ?", (artist_id,)).fetchone()
        rows = _ordered_sources(con, artist) if artist else []
    found = None
    for row in rows:
        if not sources.site_for(row["url"]):
            continue
        error = level = None
        try:
            info = sources.profile(row["url"]) or {}
            found = found or (info if info.get("avatar") else None)
            _note_links(row["id"], info)
        except Exception as e:
            error, level = net.reason(e), net.level(e)
        with db.connect() as con:
            con.execute("UPDATE sources SET last_checked = datetime('now'), last_error = ?, "
                        "last_level = ? WHERE id = ?", (error, level, row["id"]))
    try:
        if found:
            _set_avatar(artist_id, found["avatar"], found.get("avatar_headers"))
    except Exception as e:
        log.info("no profile picture for card %d: %s", artist_id, e)


def refresh_avatar(artist_id, force=False):
    """The profile picture again, at most every AVATAR_DAYS days -- artists change theirs."""
    with db.connect() as con:
        artist = con.execute("SELECT * FROM artists WHERE id = ?", (artist_id,)).fetchone()
        rows = _ordered_sources(con, artist) if artist else []
    if not artist:
        return
    if not force and artist["avatar_checked"]:
        age = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(
            artist["avatar_checked"]).replace(tzinfo=datetime.timezone.utc)
        # A card with no picture is not held for AVATAR_DAYS: what hid it is usually a login that has not been
        # made yet, and that can change the same day (a card that has a picture is a picture that can change).
        if age.total_seconds() < (AVATAR_DAYS if artist["avatar_url"] else AVATAR_RETRY_HOURS) * 3600:
            return
    for row in rows:
        try:
            info = sources.profile(row["url"])
            _note_links(row["id"], info)
            if info and info.get("avatar"):
                _set_avatar(artist_id, info["avatar"], info.get("avatar_headers"))
                return
        except Exception as e:
            log.info("no profile picture from %s: %s", row["url"], net.reason(e))
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_checked = ? WHERE id = ?", (_now(), artist_id))


def _login_made(key, how):
    """A login made: every card of that site with no profile picture is looked for again at the next chance --
    until now the site kept its pages from everybody, and the card's own `avatar_checked` would have held the
    next look for AVATAR_RETRY_HOURS (AVATAR_DAYS for a card that has a picture)."""
    if how in ("new", "renewed"):
        with db.connect() as con:
            con.execute("UPDATE artists SET avatar_checked = NULL WHERE avatar_url IS NULL AND id IN "
                        "(SELECT artist_id FROM sources WHERE kind = ?)", (key.split(":", 1)[0],))


accounts.CHANGED.append(_login_made)


# ---- one artist ---------------------------------------------------------------

def _cooling(src, sweep, hours=None):
    """Whether a sweep leaves this source alone: it was read less than Automatic refresh's hours ago (Settings > Auto-download; with it off, ever), whatever
    the site or the artist's activity. A card somebody asked for by name -- a click on Refresh or Download -- is never held back; one never read (or whose
    last look failed) has no gap. hours: db.refresh_hours(), for a caller that asks about many sources under a lock."""
    if not sweep or not src["looked_at"]:
        return False
    hours = db.refresh_hours() if hours is None else hours
    return not hours or _hours_since(src["looked_at"].replace(" ", "T") + "+00:00") < hours


def _unchanged(site, src):
    """Whether a site can tell without reading the source that nothing came since its last read (pixivFanbox: one feed of every supported creator's newest posts): a sweep
    leaves it alone then. Not with files of the card still to come (they are read where they stand), nor when its weekly walk to the end is due."""
    ask = getattr(site, "unchanged", None)
    try:
        return bool(ask and ask(src))
    except Exception:                                  # (no answer is "read it")
        log.exception("asking whether %s changed", src["url"])
        return False


def _space_out(where, artist_id, focused=False):
    """A card after a card on the same login site: a pause first, as a person
    moving on to the next artist would take -- not the next request at once."""
    used = _used.get(where)
    if used and used[0] != artist_id:
        wait = random.uniform(*(FOCUS_GAP if focused else next_card())) - (time.monotonic() - used[1])
        if wait > 0:
            (_cancels.get(artist_id) or threading.Event()).wait(wait)


def _gave_up(artist_id, key, failed):
    """Count a file's failed syncs; True once it should no longer hold its source back."""
    with db.connect() as con:
        if not failed:
            con.execute("DELETE FROM failures WHERE artist_id = ? AND remote_key = ?", (artist_id, key))
            return False
        con.execute("INSERT INTO failures (artist_id, remote_key, count) VALUES (?, ?, 1) "
                    "ON CONFLICT (artist_id, remote_key) DO UPDATE SET count = count + 1", (artist_id, key))
        return con.execute("SELECT count FROM failures WHERE artist_id = ? AND remote_key = ?",
                           (artist_id, key)).fetchone()[0] >= GIVE_UP


_P0 = re.compile(r"_p\d+$")


def _held(artist_id, keys):
    """Files not tried this time (a site rested, the sync was cancelled or capped): they
    count as unfinished, so a site that skips what it knows lists their chunk again."""
    with db.connect() as con:
        con.executemany("INSERT OR IGNORE INTO failures (artist_id, remote_key, count) VALUES (?, ?, 0)",
                        [(artist_id, k) for k in keys])


def _saved_keys(con, artist, restore):
    """The remote keys the card already has. When somebody asked for this card by name (restore), a file whose FOLDER is gone does not count: the
    user deleted the artist's folder and wants it back -- every post stayed "known" and Download said "Finished" with nothing saved and no folder
    made. A file missing from a folder that is still there was culled on purpose and stays known, and a sweep never fetches again (a folder somebody
    moved away would cost thousands of requests). Nothing is restored while the library's own folder is missing: an unplugged drive is no deleted artist."""
    rows = con.execute("SELECT remote_key, path FROM files WHERE artist_id = ?", (artist["id"],)).fetchall()
    if not restore or not artist_folder(artist).parent.exists():
        return {r[0] for r in rows}
    there, gone, keys = {}, 0, set()
    for key, path in rows:
        if path:
            folder = os.path.dirname(path)
            if folder not in there:
                there[folder] = os.path.isdir(folder)
            if not there[folder]:
                gone += 1
                continue
        keys.add(key)
    if gone:
        event("info", "%d saved file%s gone with %s folder: fetched again" % (
            gone, "" if gone == 1 else "s", "its" if gone == 1 else "their"), artist)
    return keys


def _sync_artist(artist_id, auto=False, only=None, mode=None):
    with db.connect() as con:
        artist = con.execute("SELECT * FROM artists WHERE id = ?", (artist_id,)).fetchone()
        if not artist:
            return
        # No mode asked for: a card with auto-download downloads what it finds, any other only looks.
        download = (mode or ("download" if artist["auto_download"] else "refresh")) == "download"
        ordering = mode == "order"          # (walk every page and put the saved files in the listing's order: no download)
        rows = con.execute("SELECT * FROM sources WHERE artist_id = ? ORDER BY id",
                           (artist_id,)).fetchall()
        known = set() if ordering else _saved_keys(con, artist, restore=not auto)
        held = [] if ordering else con.execute("SELECT remote_key, count FROM failures WHERE artist_id = ?",
                                               (artist_id,)).fetchall()
    # A site that skips what is saved by a work's first page (pixiv) must still list a work
    # whose other pages are unfinished -- and not one given up on, which would be listed on
    # every sync for nothing.
    pending = {r[0] for r in held if r[1] < GIVE_UP}
    skip = (known | {_P0.sub("_p0", r[0]) for r in held if r[1] >= GIVE_UP}) - \
           {_P0.sub("_p0", k) for k in pending}
    master = artist["master_source_id"] if artist["dedupe"] == "master" else None
    # The master first: its copies are then already there when the others come,
    # instead of replacing theirs one by one afterwards.
    srcs = sorted((s for s in rows if sources.site_for(s["url"]) and (not only or s["id"] in only)),
                  key=lambda s: s["id"] != master)
    # A download asked for on the card starts with the first page it reads: the files of each page go to the download pool at once, while the rest of the history is still being read
    # ("Checking sources" of an artist with thousands of files took minutes before the first one). Not a sweep (it is capped and held by _hold_rest, which needs the whole list), and not
    # with several sources under `master` (the master's copies must be there first: its listing and downloads come before the others').
    # Numbered names count from the oldest file up -- 1 is the oldest, the newest has the highest number, new posts go on from there -- and a source lists newest first: the whole list of what is
    # new must be read before the first file gets its number. So a download with numbered names is not streamed.
    numbered = download and naming()["base"] == "number"
    stream = download and not auto and not numbered and (master is None or len(srcs) <= 1)
    cur = {"artist_id": artist_id, "name": artist["name"], "phase": "scan", "done": 0, "total": 0,
           "first": any(not s["complete"] for s in srcs), "new": 0, "duplicates": 0,
           "failed": 0, "existing": 0, "file": "", "size": 0, "found": 0, "scanning": len(srcs) if stream else 0,
           "mode": "download" if download else "order" if ordering else "refresh"}
    with _lock:
        _running[artist_id] = cur
        if len(_running) == 1:
            _speed.clear()
    event("start", "Checking %d %s" % (len(srcs), "source" if len(srcs) == 1 else "sources"), artist)
    if auto:
        refresh_avatar(artist_id)
    else:                        # a card asked for by name (Refresh, Download): its profile picture is looked for again now, and its kept file at the next view
        refresh_avatar(artist_id, force=True)
        avatars.stale(artist_id)

    todo, walked, logins, looked = [], {}, set(), set()
    gave_up = {r[0] for r in held if r[1] >= GIVE_UP}      # a look does not count what was given up on
    with _lock:
        focused = artist_id in _focused                    # Browse opened this card: its sites' pauses are the short ones
        _focused.discard(artist_id)

    failed_sources = set()
    remaining = collections.Counter()                                             # per source: still to download
    unsettled = collections.defaultdict(set)                                      # ... and which
    when = {}                                                                     # (source id, remote key) -> the time its file gets (_timeline)
    # A streamed run knows its final times only at its end (_stamp_run); until then a file without a date carried the time it was saved, and the downloads
    # finish in any order: a forum's folder read "completely mixed" in the file manager for the hours its run took, and for good when it was cut off. So each
    # file gets a time in the listing's order at once (its post's date, or a hundredth of a second below the one listed before it); never stored as its stamp,
    # so the run's end still places it between its neighbours.
    prov, prov_last = {}, {}
    numbers = {}                                                                  # (source id, remote key) -> the number its file gets, with numbered names (_numbers)

    def one(job):
        src, site, media = job
        if _cancelled(cur):
            return
        if cur.get("offline"):                     # the connection is down or the disk is full: nothing more is tried this time, the next sync carries on
            failed_sources.add(src["id"])
            return
        key = (src["id"], media.remote_key)
        done = _fetch(artist, src, site, media, cur, when.get(key), numbers.get(key))
        at = when.get(key, prov.get(key))
        if done and at is not None:
            # A file with no time of its own yet: one saved with no date (stream), or one taken over from the folder (_adopt sets none; it kept
            # whatever time it had, and in a sweep that was for good).
            with db.connect() as con:
                row = con.execute("SELECT id, path, stamp FROM files WHERE artist_id = ? AND remote_key = ? AND path IS NOT NULL",
                                  (artist_id, media.remote_key)).fetchone()
                if row and row["stamp"] is None:
                    got = _stamp(row["path"], at)
                    if got is not None and key in when:          # a sweep's time is final; a streamed one is put right at the run's end
                        con.execute("UPDATE files SET stamp = ? WHERE id = ?", (got, row["id"]))
        settled = bool(done)
        if done is None:                           # its site rests: not tried, not counted
            failed_sources.add(src["id"])
        elif _gave_up(artist_id, media.remote_key, not done):
            settled = True                         # nobody waits for it any more
            event("warn", "Gave up on %s after %d failed syncs" % (media.post_url or media.url, GIVE_UP), artist,
                  post=media.post_url or "", key=media.remote_key)
        elif not done:
            failed_sources.add(src["id"])
        with _lock:
            cur["done"] += 1
            if settled:
                remaining[src["id"]] -= 1
                unsettled[src["id"]].discard(media.remote_key)
        if settled:
            frontier.settled(src["id"], media.remote_key)

    # What a streamed download does with each page instead of with the whole list at the end (the classic path below): the downloads of a source that was complete are not "complete" until they are
    # all there, the folder's leftovers of a cut-off download are cleaned, the numbers the window shows and the per-source counts of what is left.
    jobs, futures, begun, cleaned = [], [], set(), set()
    frontier = _Frontier()
    if stream:
        net.apply_settings()
        pool = _pool(net.profile()["parallel"])

    def hand_over(src, site, items):
        batch = [(src, site, m) for m in items]
        with _lock:
            first = src["id"] not in begun
            begun.add(src["id"])
            cur.update(phase="download", total=cur["total"] + len(batch))
            remaining[src["id"]] += len(batch)
            unsettled[src["id"]].update(m.remote_key for m in items)
            jobs.extend(batch)
            last = prov_last.get(src["id"], time.time() + 0.01)       # (pages come newest first)
            for m in items:
                t = _post_time(m.posted)
                last = t if t is not None else last - 0.01
                prov[(src["id"], m.remote_key)] = last
            prov_last[src["id"]] = last
        if first and src["complete"]:
            with db.connect() as con:
                con.execute("UPDATE sources SET complete = 0 WHERE id = ?", (src["id"],))
        folder = target_folder(artist, site.LABEL)
        if folder not in cleaned:
            cleaned.add(folder)
            net.clean_parts(folder)                # (what a download that was cut off left behind)
        futures.extend(pool.submit(one, job) for job in batch)

    def look(src):
        """One source looked at: what it found, or why not. None: left alone (cancelled, or read lately: _cooling)."""
        if _cancelled(cur):
            return None
        site = sources.site_for(src["url"])
        where = net.site_of(src["url"])
        login = sources.account_key(src["url"])
        login = login if login and accounts.logged_in(login) else None
        careful = bool(login) and accounts.careful(login)      # only a cookie login is spaced out: see accounts.careful
        stamp = accounts.saved(login) if login else None
        out = {"fresh": [], "walked": None, "looked": False, "careful": None, "site": site, "order": []}
        error = level = None
        rest = net.paused(src["url"])
        if rest:                                  # not even one request: the site said stop
            error, level = "%s rests until %s: %s" % (site.LABEL, time.strftime(
                "%H:%M", time.localtime(rest[0])), rest[1]), "warn"
        elif _cooling(src, auto):
            with _lock:
                _cooled[where] += 1
            return None
        elif auto and not pending and not _walk_again(src, site) and _unchanged(site, src):
            return None
        else:
            if careful:
                _space_out(where, artist_id, focused)
                out["careful"] = where
            try:
                if ordering and getattr(site, "MAX_NEW", 0):
                    return None                       # (a site whose posts all carry their date: the files have it already)
                if download or ordering:
                    # A sweep (the refresh at start, the automatic refresh) takes what is new: a source that is not complete stops at its first known post too
                    # (walked None: no word about completeness), or one stuck at "not complete" -- a few files that never came -- was read page by page to its very first post at every start.
                    fresh, out["walked"], capped, out["order"] = _scan(src, site, known, cur, skip, bool(pending), shallow=auto and download and not pending,
                                                                       emit=(lambda items: hand_over(src, site, items)) if stream else None,
                                                                       frontier=frontier if download else None, whole=mode == "download")
                    if stream:
                        fresh = []                                    # (all of it is on its way: nothing is left for the classic path)
                else:
                    fresh, capped = _glance(src, site, known | gave_up, cur), False
                out.update(looked=True, fresh=fresh)
                if capped and src["complete"]:
                    # The early stop would skip the rest of this backlog: walk on next time.
                    with db.connect() as con:
                        con.execute("UPDATE sources SET complete = 0 WHERE id = ?", (src["id"],))
                # No "still logged in" from a scan that went well: Mastodon and Bluesky
                # read as a visitor when a login died, Patreon answers one as a guest.
            except Exception as e:
                error, level = net.reason(e), net.level(e)
                if login and error.startswith(net.LOGIN_PREFIX):
                    _login_ran_out(login, site.LABEL, stamp, USED)
                elif not isinstance(e, net.SlowDown):    # a pause says so itself, once
                    event("warn", "%s could not be reached: %s" % (site.LABEL, error), artist)
        with db.connect() as con:
            # looked_at is what a sweep's look gap counts from: only a read that worked sets it (a look that failed, or met a resting site, is no reason to wait)
            con.execute("UPDATE sources SET last_checked = datetime('now'), last_error = ?, last_level = ?, "
                        "looked_at = CASE WHEN ? THEN datetime('now') ELSE looked_at END WHERE id = ?",
                        (error, level, 1 if out["looked"] and not error else 0, src["id"]))
        return out

    # The card's sources are looked at side by side where they are on different sites -- each site has its own
    # lane and its own pauses, so one slow site (X through gallery-dl) no longer holds the others up. The ones on one
    # site go one after the other. The results are put together in the order of the sources: the master's first.
    results, by_site = {}, collections.OrderedDict()
    for src in srcs:
        by_site.setdefault(net.site_of(src["url"]), []).append(src)

    def look_site(group):
        for src in group:
            try:
                results[src["id"]] = look(src)
            except Exception:
                log.exception("looking at %s", src["url"])
            finally:
                with _lock:
                    cur["scanning"] = max(0, cur["scanning"] - 1) if stream else 0

    if len(by_site) > 1:
        # (not called `pool`: hand_over submits to that name, and the files of an artist on two sites went to these looking threads, behind the looks)
        with ThreadPoolExecutor(max_workers=len(by_site)) as lookers:
            list(lookers.map(look_site, by_site.values()))
    else:
        for group in by_site.values():
            look_site(group)
    for src in srcs:
        out = results.get(src["id"])
        if not out:
            continue
        if out["careful"]:
            logins.add(out["careful"])
        if out["walked"] is not None:
            walked[src["id"]] = out["walked"]
        if out["looked"]:
            if not (download and out["walked"] is None):       # (a source read only as far as its first known post says nothing of what is left of it)
                looked.add(src["id"])
            todo += [(src, out["site"], m) for m in out["fresh"]]

    if ordering:
        return _ordered(artist, {sid: out for sid, out in results.items() if out}, cur, logins)
    if not download:
        return _looked(artist, todo, cur, logins, looked)
    if stream:
        # Everything is on its way already; what is left is to wait for it. A file that raised is raised here, as pool.map did.
        _finish(futures)
        with _lock:
            cur["scanning"] = 0
        todo = jobs
        _stamp_run(artist_id, jobs, {sid: out["order"] for sid, out in results.items() if out})
    else:
        orders = {sid: out["order"] for sid, out in results.items() if out}
        if numbered:
            # The whole list's times say which file is older; the run takes it from the oldest: a sweep's cap leaves the newest for the next sweep, so the numbers stay in the order the posts were made
            when.update(_timeline(artist_id, todo, orders))
            todo = _by_age(todo, when, master is None)
        todo, cut = _hold_rest(artist, todo, walked) if auto else (todo, [])
        everything = todo + cut
        with _lock:
            cur.update(phase="download", total=len(todo))
        # A source that was complete is not complete until this sync has got everything it found: stopped half way (a crash, the connection, the window
        # closed, Cancel), the next sync must walk on, or its early stop at the first known page would skip what was never saved.
        unfinished = [(src["id"],) for src in {s["id"]: s for s, _site, _m in everything}.values() if src["complete"]]
        if unfinished:
            with db.connect() as con:
                con.executemany("UPDATE sources SET complete = 0 WHERE id = ?", unfinished)
        for folder in {target_folder(artist, site.LABEL) for _src, site, _m in todo}:
            net.clean_parts(folder)                    # (what a download that was cut off left behind)
        remaining.update(collections.Counter(src["id"] for src, _site, _m in everything))
        for src, _site, m in everything:
            unsettled[src["id"]].add(m.remote_key)
        net.apply_settings()
        if numbered:
            numbers.update(_numbers(artist_id, todo))
        else:
            when.update(_timeline(artist_id, todo, orders))
        classic = _pool(net.profile()["parallel"])
        _finish([classic.submit(one, job) for job in todo])
    left = [m.remote_key for _src, site, m in todo if getattr(site, "SKIPS_KNOWN", False)]
    if left:
        with db.connect() as con:
            have = {r[0] for r in con.execute("SELECT remote_key FROM files WHERE artist_id = ?", (artist_id,))}
        _held(artist_id, [k for k in left if k not in have])
    for where in logins:
        _used[where] = (artist_id, time.monotonic())

    cancelled = _cancelled(cur)
    with db.connect() as con:
        # Complete only after a sync went all the way and got everything: until
        # then the next one walks the whole history again and finds what is missing.
        for sid, ok in walked.items():
            if ok and not cancelled and sid not in failed_sources:
                con.execute("UPDATE sources SET complete = 1, walked = ?, resume = NULL WHERE id = ?", (_now(), sid))
        con.execute("UPDATE artists SET last_sync = ?, last_new = ?, last_failed = ?, "
                    "last_activity = CASE WHEN ? THEN ? ELSE last_activity END WHERE id = ?",
                    (_now(), cur["new"], cur["failed"], cur["new"] > 0, _now(), artist_id))
        # What is left to download of each source that was read: what failed or was cut off. A source
        # that was not read (resting, an error, skipped, or outside this ask) keeps its count.
        _set_pending(con, artist_id, {sid: max(0, remaining[sid]) for sid in looked}, unsettled)
    event("cancelled" if cancelled else ("done" if not cur["failed"] else "warn"),
           "Cancelled" if cancelled else "Finished", artist,
           new=cur["new"], duplicates=cur["duplicates"], failed=cur["failed"], existing=cur["existing"])


def _cap(site):
    """How many new files one sync of this site may take (its MAX_NEW; 0: all) -- no cap with the guard off (Settings > Speed & safety)."""
    return getattr(site, "MAX_NEW", 0) if net.guard("chunks") else 0


def _hold_rest(artist, todo, walked):
    """(what a sweep downloads, what it holds): at most SWEEP_FILES of a card, in the order the list comes: the newest first -- the oldest first when the names are numbered
    (_by_age), so the numbers stay in the order the posts were made. The sources of what is held are not complete (their early stop would
    never reach it), its files are held (`failures`, so the next sweep walks on instead of stopping at the first known post: `pending`), they are read but not "read
    lately" (the next sweep -- the next start, the automatic refresh -- goes on at once, not after twelve hours), and the card says how many wait."""
    if len(todo) <= SWEEP_FILES or not net.guard("sweep"):
        return todo, []
    todo, cut = todo[:SWEEP_FILES], todo[SWEEP_FILES:]
    ids = {src["id"] for src, _site, _m in cut}
    walked.update(dict.fromkeys(ids, False))
    _held(artist["id"], [m.remote_key for _src, _site, m in cut])
    with db.connect() as con:
        con.executemany("UPDATE sources SET looked_at = NULL WHERE id = ?", [(sid,) for sid in ids])
    event("info", "%d of %d new files this time; the rest follows with the next sweep, or at once with Download on the card" % (SWEEP_FILES, SWEEP_FILES + len(cut)), artist)
    return todo, cut


def _by_age(todo, when, across=True):
    """A run's files oldest first, for numbered names: the posts in the order they were made -- by the time each file got (_timeline; an undated post sits between its neighbours) -- and the files of
    a post in the order its source lists them, the first image first. todo comes newest first, one source after the other; the files of a post are one after the other in it. across: the posts of all
    sources in one order; without it (a master source among several: its copies come first) the sources stay one after the other, each in its own order."""
    posts, last = [], None
    for index, job in enumerate(todo):
        src, _site, m = job
        mark = (src["id"], m.post_url) if m.post_url else None
        if mark is not None and mark == last:
            posts[-1][2].append(job)
        else:
            posts.append((when.get((src["id"], m.remote_key), 0.0), index, [job]))
        last = mark
    posts.sort(key=lambda post: (post[0], -post[1]))        # (the same time: the one listed later is the older)
    ordered = [job for post in posts for job in post[2]]
    if across:
        return ordered
    ids = list(dict.fromkeys(src["id"] for src, _site, _m in todo))
    return [job for sid in ids for job in ordered if job[0]["id"] == sid]


def _numbers(artist_id, todo):
    """(source id, remote key) -> the number each file of a run gets, in the order of todo (oldest first, _by_age), on from the last number the artist was given."""
    with db.connect() as con:
        row = con.execute("SELECT name_counter FROM artists WHERE id = ?", (artist_id,)).fetchone()
    start = row[0] if row else 0
    return {(src["id"], m.remote_key): start + i for i, (src, _site, m) in enumerate(todo, 1)}


def _ordered(artist, results, cur, logins):
    """The end of a walk that puts the saved files in the listing's order ("Put in upload order"): files saved before the order was kept have the
    times they were downloaded at, in whatever order the downloads finished. The files of a source whose posts carry no date keep the set of times
    they have -- handed out again, the latest to the newest listed post -- and a dated post's files get its date (the images of one post a few
    milliseconds apart, as _apart does). Nothing is downloaded and no file leaves its folder; the walk is the cost (one request a page)."""
    artist_id = artist["id"]
    for where in logins:
        _used[where] = (artist_id, time.monotonic())
    with db.connect() as con:
        rows = {r["remote_key"]: r for r in con.execute("SELECT id, remote_key, path FROM files WHERE artist_id = ?", (artist_id,))}
    marks, files = [], 0
    for out in results.values():
        if not out.get("looked"):
            continue
        saved = []                                       # (post, its row, the file's time now), the listing's order
        for m in out["order"]:
            r = rows.get(m.remote_key)
            try:
                if r is not None and r["path"]:
                    saved.append((m, r, os.path.getmtime(r["path"])))
            except OSError:
                continue
        dated = _apart([_post_time(m.posted) for m, _r, _t in saved])
        spare = iter(sorted((t for (_m, _r, t), d in zip(saved, dated) if d is None), reverse=True))
        for (m, r, now), d in zip(saved, dated):
            files += 1
            want = d if d is not None else next(spare)
            if abs(want - now) > 0.5 and not _cancelled(cur):
                got = _stamp(r["path"], want)
                if got is not None:
                    marks.append((got, r["id"]))
    with db.connect() as con:
        con.executemany("UPDATE files SET stamp = ? WHERE id = ?", marks)
    if _cancelled(cur):
        event("cancelled", "Cancelled", artist)
    else:
        event("done", "%d of %d saved files put in upload order" % (len(marks), files), artist, new=len(marks))


def _glance(src, site, known, cur):
    """The newest posts of a source -- REFRESH_ITEMS of them, or REFRESH_PAGES pages -- and which
    of them are not downloaded. Kept as the source's snapshot. No walk through the history, no
    skip list, nothing marked complete: this only looks."""
    fresh, seen, items = [], set(), []
    listing = site.pages(src["url"])
    try:
        for number, page in enumerate(listing, 1):
            items += page
            new = [m for m in page if m.remote_key not in known and m.remote_key not in seen]
            seen.update(m.remote_key for m in new)
            fresh += new
            with _lock:
                cur["found"] += len(new)
            # Newest first: when the page's oldest post is in the library, everything older is there as well -- no need
            # for the next pages (a refresh once read four pages of every artist to say "up to date"). The oldest, not
            # any: somebody who saved one new picture by hand has the rest of the page still to download.
            if (page and page[-1].remote_key in known) or len(items) >= REFRESH_ITEMS or number >= REFRESH_PAGES \
                    or _cancelled(cur):
                break
    finally:
        close = getattr(listing, "close", None)
        if close:
            close()
    snapshots.save(src["id"], items)
    return fresh


def _set_pending(con, artist_id, counts, keys=None):
    """counts: source id -> how many of its newest posts are not in the library; keys: source id -> which
    (the first PENDING_KEYS). The card's number is the sum over its sources, so one that was not read
    this time keeps what it had."""
    keys = keys or {}
    con.executemany("UPDATE sources SET pending = ?, pending_keys = ? WHERE id = ?",
                    [(n, json.dumps(sorted(keys.get(sid, ()))[:PENDING_KEYS]), sid) for sid, n in counts.items()])
    con.execute("UPDATE artists SET pending = (SELECT COALESCE(SUM(pending), 0) FROM sources WHERE artist_id = ?) "
                "WHERE id = ?", (artist_id, artist_id))


def _looked(artist, todo, cur, logins, looked):
    """The end of a sync that only looked: how many posts wait for a download, shown on the card;
    A card with auto-download never comes here. A look only
    reads the newest REFRESH_ITEMS posts of a source: a count above that is "at least"."""
    artist_id = artist["id"]
    found = collections.Counter(src["id"] for src, _site, _m in todo)
    for where in logins:
        _used[where] = (artist_id, time.monotonic())
    cancelled = _cancelled(cur)
    with db.connect() as con:
        con.execute("UPDATE artists SET last_sync = ? WHERE id = ?", (_now(), artist_id))
        if not cancelled:
            waits = collections.defaultdict(set)
            for src, _site, m in todo:
                waits[src["id"]].add(m.remote_key)
            _set_pending(con, artist_id, {sid: found[sid] for sid in looked}, waits)
        waiting = con.execute("SELECT pending FROM artists WHERE id = ?", (artist_id,)).fetchone()[0]
    if cancelled:
        event("cancelled", "Cancelled", artist)
    elif not looked:                               # every source rests, failed or was left alone for now
        event("info", "Nothing could be checked", artist)
    else:
        event("done", "%d%s new post%s to download" % (waiting, "+" if waiting >= REFRESH_ITEMS else "", "" if waiting == 1 else "s")
              if waiting else "Up to date", artist)


def pending_down(artist_id, source_id, key):
    """A post of this source was saved from Browse: if the last look counted it as waiting, one fewer does."""
    with db.connect() as con:
        row = con.execute("SELECT pending_keys FROM sources WHERE id = ?", (source_id,)).fetchone()
        try:
            keys = json.loads(row[0] or "[]") if row else []
        except ValueError:
            keys = []
        if key not in keys:
            return
        keys.remove(key)
        con.execute("UPDATE sources SET pending = MAX(pending - 1, 0), pending_keys = ? WHERE id = ?",
                    (json.dumps(keys), source_id))
        _set_pending(con, artist_id, {})


def _walk_again(src, site):
    """A site whose old posts can join a source later -- a booru post tagged
    with the artist years after it was uploaded -- is walked all the way now
    and then (the site's FULL_WALK_DAYS)."""
    days = getattr(site, "FULL_WALK_DAYS", 0)
    if not days:
        return False
    try:
        last = datetime.datetime.fromisoformat(src["walked"] or "").replace(tzinfo=datetime.timezone.utc)
    except ValueError:                     # never walked since the column came
        return True
    return (datetime.datetime.now(datetime.timezone.utc) - last).days >= days


class _Frontier:
    """How far a long walk got with everything settled: the cursor behind the last page whose new files are all there (saved, a duplicate, adopted, given up
    on), every page before it too. It is written to `sources.resume` as the downloads settle, so a sync that is cut off -- the window closed, Cancel, the
    connection, MAX_PAGES, a site's cap -- leaves it, and the next walk jumps there (_scan) instead of reading every page before it again (thousands of
    requests on a big first sync). A file that failed, was held or never came stops it at its page: what was listed but not saved is never jumped over."""
    def __init__(self):
        self.lock = threading.Lock()
        self.queue, self.where = collections.defaultdict(collections.deque), {}

    def page(self, sid, mark, keys):
        """A page read: mark is "<kind>:<cursor>" behind it, or None (no cursor, or one that must not be kept: a resumed walk's pages above the jump)."""
        with self.lock:
            entry = [mark, set(keys)]
            self.queue[sid].append(entry)
            for k in keys:
                self.where[(sid, k)] = entry
            self._advance(sid)

    def settled(self, sid, key):
        with self.lock:
            entry = self.where.pop((sid, key), None)
            if entry:
                entry[1].discard(key)
                self._advance(sid)

    def _advance(self, sid):
        q, mark = self.queue[sid], None
        while q and not q[0][1]:
            mark = q.popleft()[0] or mark
        if mark:                     # (under the lock: two threads must not write an older mark over a newer one)
            with db.connect() as con:
                con.execute("UPDATE sources SET resume = ? WHERE id = ? AND complete = 0", (mark, sid))


def _resume_at(src, site):
    """The cursor a walk of this source can jump to, if one was kept for this site (a source whose kind changed -- a server learned to be a Misskey -- starts over)."""
    try:
        kind, _, cursor = (src["resume"] or "").partition(":")
    except (KeyError, IndexError):
        return None
    return cursor if cursor and kind == site.KIND and not src["complete"] else None


def _scan(src, site, known, cur, skip=frozenset(), retry=False, shallow=False, emit=None, frontier=None, whole=False):
    """What this source has that is new: (media newest first, walked-to-the-end
    flag, stopped-at-a-cap flag, the listing as it was walked, known posts too: _timeline places the new ones among them). skip: what a site that can skip what is known
    without asking for it (pixiv's chunks) may leave out; retry: some file is
    unfinished, so such a site walks on instead of stopping at the first known page.
    shallow: a sweep -- a source that is not complete stops at its first known page as a complete one does, and the flag says None (it was not walked to the end,
    and nothing is claimed of it). A source with nothing saved has no known post to stop at: it is walked to its end as ever.
    emit: a function that is given the new files of each page as soon as the page is read (a streamed download: the first files are on their way while the rest of the history is still
    being read); what the site's cap leaves of a page is all it gets.
    frontier: a download's _Frontier -- the pages are told to it, and a source with a cursor kept from an earlier walk (_resume_at) is read from its top only to
    the first page with a known post (what came since), then from that cursor on.
    whole: a download asked for by name (Download whole artist, the menu, the card's "download now") -- a complete source is walked to its end too, not stopped
    at its first page with a known post: a source called complete with posts missing (a walk that ended early, a file saved from the gallery on top) got
    only the newest page, while the gallery showed the older posts undownloaded. On every press: what is saved already is not fetched again, only listed."""
    fresh, seen, order = [], set(), []
    skips = getattr(site, "SKIPS_KNOWN", False)
    resume = _resume_at(src, site) if frontier else None
    listing = iter(site.pages(src["url"], skip) if skips else site.pages(src["url"]))
    number = 0
    for page in iter(lambda: next(listing, None), None):
        number += 1
        order += page
        if number == 1 and not skips:        # (a site that skips what is saved lists only part of its first page)
            snapshots.save(src["id"], page)
        new = [m for m in page if m.remote_key not in known and m.remote_key not in seen]
        seen.update(m.remote_key for m in new)
        if frontier:                         # (before emit: a file may be saved before this line is reached otherwise)
            after = getattr(page, "after", None)
            frontier.page(src["id"], "%s:%s" % (site.KIND, after) if after and not resume else None, [m.remote_key for m in new])
        fresh += new
        with _lock:
            cur["found"] += len(new)
        # A site that limits how much one sync may take (pixiv's terms): the
        # rest comes with the next sync, which walks on from where this stopped.
        cap = _cap(site)
        if emit and new:
            emit(new[:cap - (len(fresh) - len(new))] if cap else new)
        if cap and len(fresh) >= cap:
            event("info", "%s: %d new files this time; the next sync fetches more." % (site.LABEL, cap))
            if skips:                      # a work cut in two must be listed again
                _held(src["artist_id"], [m.remote_key for m in fresh[cap:]])
            return fresh[:cap], False, True, order
        # Newest first: once a page holds something already seen, everything
        # older was seen too -- but only after one sync has gone all the way.
        if src["complete"] and not whole and len(new) < len(page) and not (skips and retry) and not _walk_again(src, site):
            return fresh, True, False, order
        if shallow and not src["complete"] and len(new) < len(page) and not (skips and retry):
            return fresh, None, False, order
        if resume and len(new) < len(page):
            # Everything from here down to the cursor was listed by an earlier walk and settled (_Frontier): go on behind it.
            getattr(listing, "close", lambda: None)()
            listing, resume = iter(site.pages(src["url"], after=resume)), None
            event("info", "%s: going on where the last sync stopped" % site.LABEL)
        if number >= MAX_PAGES:
            event("info", "%s: stopped after %d pages; the next sync carries on." % (
                site.LABEL, number))
            return fresh, False, True, order
        if _cancelled(cur):
            return fresh, False, False, order
    return fresh, True, False, order


def _fetch(artist, src, site, media, cur, when=None, assigned=None):
    """Download one file: True when it is there (or a duplicate), False when it
    failed, None when that is not the file's fault (its site rests, the connection dropped, the disk is full). when: the time the saved file gets (_timeline); none, its post's date.
    assigned: the number a numbered name gets (_numbers: the run gave them out oldest first); none, the artist's next."""
    folder = target_folder(artist, site.LABEL)
    if _adopt(artist, src, media, folder, cur):
        return True
    try:
        if media.fetch:
            part, sha, ext, server_name = media.fetch(folder, _count_bytes)
        else:
            # A file whose address the listing only guessed (a forum's attachment) is asked of the site first, and one that stays a guess is checked
            # against the file's hash: nothing else may be saved under the artist (sources.xenforo.resolve).
            url, check = (site.resolve(media) if hasattr(site, "resolve") else None) or (media.url, None)
            part, sha, ext, server_name = net.download(url, folder, media.mime, _count_bytes, headers=media.headers)
            if check:
                try:
                    check(part)
                except Exception:
                    part.unlink(missing_ok=True)
                    raise
    except net.SlowDown:                           # the site rests: said once, when it began
        with _lock:
            cur["failed"] += 1
        return None
    except Exception as e:
        reason = net.reason(e)
        if net.no_room(e):
            # The disk, not the file: counted like a failure, every file of every card was given up on for good after GIVE_UP syncs with a full disk.
            full = getattr(e, "full", True)
            with _lock:
                cur["failed"] += 1
                said = cur.get("offline")
                if full:
                    cur["offline"] = True          # (as with a dead connection: the rest of this sync is not tried)
            if not full:
                event("warn", "Not downloaded: %s (%s): it is tried again at the next sync" % (media.post_url or media.url, reason), artist,
                      post=media.post_url or "", key=media.remote_key)
            elif not said:
                event("error", "The disk is full (%s): what is left waits for the next sync" % reason, artist)
            return None
        if isinstance(e, (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError)) and "CERTIFICATE" not in str(e):
            # The network, not the file: a connection that dropped says nothing against it, so it is not counted towards giving up on it; it
            # is tried again at the next sync. A few in a row mean the connection is down: the rest of this sync is not tried at all.
            with _lock:
                cur["failed"] += 1
                cur["dropped"] = cur.get("dropped", 0) + 1
                first, lost = cur["dropped"] == 1, cur["dropped"] >= OFFLINE_AFTER and not cur.get("offline")
                if lost:
                    cur["offline"] = True
            if lost:
                event("warn", "The connection is down (%s): what is left waits for the next sync" % reason, artist)
            elif first:
                event("warn", "A download was interrupted (%s): it is tried again at the next sync" % reason, artist,
                      post=media.post_url or "", key=media.remote_key)
            return None
        login = sources.account_key(src["url"])
        if login and reason.startswith(net.LOGIN_PREFIX) and accounts.logged_in(login):
            _login_ran_out(login, site.LABEL, why=USED)     # pixiv's /pages answers a dead login with 401
        else:
            # post and key: the activity log jumps to the picture in the artist's gallery, or to its post
            event("warn", "Download failed: %s (%s)" % (media.post_url or media.url, reason), artist,
                  post=media.post_url or "", key=media.remote_key)
            if login and "(403)" in reason and accounts.account_for(media.url) == login and not accounts.expired(login):
                # A file that carries the login was refused: the site is asked (once an hour) whether it still takes the login -- a forum that
                # ended it answers every attachment with a 403, and the login read as working while nothing came.
                with _lock:
                    ask = time.monotonic() - _asked.get(login, -3600) >= 3600
                    if ask:
                        _asked[login] = time.monotonic()
                if ask:
                    check_accounts([login])
        with _lock:
            cur["failed"] += 1
        return False
    with _lock:
        cur["dropped"] = 0                         # (a file came through: the connection is there)
    size = part.stat().st_size
    phash, width, height = imaging.info(part)
    scheme = naming()
    with _save:
        count = 0
        if scheme["base"] == "number":
            if assigned:
                count = assigned - 1
            else:                                                  # (read under the lock: the card's row of this run is as old as the run)
                with db.connect() as con:
                    row = con.execute("SELECT name_counter FROM artists WHERE id = ?", (artist["id"],)).fetchone()
                count = row[0] if row else 0
        path, number = _final_path(folder, media, ext, server_name, media.posted, artist, scheme, count, site.LABEL)
        with _lock:
            cur.update(file=path.name, size=size)
        keep, replaces = _decide(artist, src, sha, phash, width, height, size)
        with db.connect() as con:
            if keep:
                os.replace(part, path)
                if number:                                         # a number is used only by a file that is kept
                    con.execute("UPDATE artists SET name_counter = MAX(name_counter, ?) WHERE id = ?", (number, artist["id"]))    # (files finish in any order)
                stamped = _stamp(path, when if when is not None else media.posted)
                for old in replaces:
                    _remove(old["path"])
                    con.execute("UPDATE files SET path = NULL WHERE id = ?", (old["id"],))
                with _lock:
                    cur["new"] += 1
            else:
                part.unlink(missing_ok=True)
                with _lock:
                    cur["duplicates"] += 1
            _record(con, artist, src, media, sha, str(path) if keep else None, phash, width, height, size, stamped if keep else None)
    return True


def _record(con, artist, src, media, sha, path, phash, width, height, size, stamp=None):
    """The file's row. One that exists keeps its place -- unless its file is gone (the user deleted it and downloaded it again,
    maybe under another name): then it points at the new one, or the picture would stay "not downloaded"."""
    old = con.execute("SELECT id, path FROM files WHERE artist_id = ? AND remote_key = ?",
                      (artist["id"], media.remote_key)).fetchone()
    if old is None:
        con.execute("INSERT INTO files (artist_id, source_id, remote_key, sha256, path, post_url, posted, phash, "
                    "width, height, size, stamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (artist["id"], src["id"], media.remote_key, sha, path, media.post_url, media.posted,
                     phash, width, height, size, stamp))
    elif not (old["path"] and os.path.isfile(old["path"])):
        if path:
            con.execute("UPDATE files SET source_id = ?, sha256 = ?, path = ?, phash = ?, width = ?, height = ?, size = ?, "
                        "stamp = COALESCE(?, stamp), adopted = 0 WHERE id = ?", (src["id"], sha, path, phash, width, height, size, stamp, old["id"]))
        elif old["path"]:                      # fetched again and it is a copy of a file kept elsewhere: no path left, so it stays known
            con.execute("UPDATE files SET path = NULL WHERE id = ?", (old["id"],))


def _local_names(media, artist=None):
    """Glob patterns a copy of this file already in the folder would match: its own name, also with the date in front (what
    v0.84 and older made of Settings > File names) and with the prefix and suffix the names have now. A numbered name says
    nothing of the file: only a file under the site's own name is told by its name."""
    if media.local:
        stems = media.local
    elif media.filename:
        stem = os.path.splitext(safe_name(media.filename))[0]
        # A name every other upload has ("image.png" on Patreon) says nothing
        # about which picture it is: such a file is downloaded, not guessed at.
        if len(stem) < 8 or re.match(r"(?i)(image|untitled|file|photo|picture|unknown|download)\b", stem):
            return []
        stems = [glob.escape(stem) + ".*"]
    else:
        return []
    found = stems + ["????-??-??_" + s for s in stems]
    scheme = naming()
    if artist is not None and scheme["base"] == "original" and (scheme["prefix"] or scheme["suffix"]):
        # (a date stands as ????-??-??: the post's day is not known to a name found on the disk; a site as *: any)
        piece = {"artist": glob.escape(_piece("artist", artist, "")), "date": "????-??-??", "source": "*"}
        before = piece.get(scheme["prefix"]) + "_" if scheme["prefix"] else ""
        after = "_" + piece.get(scheme["suffix"]) if scheme["suffix"] else ""
        for s in stems:
            body, dot, ext = s.rpartition(".")
            if dot and (before or after):
                found.append(before + body + after + "." + ext)
    return found


def _adopt(artist, src, media, folder, cur):
    """A file that is already there is taken over, not downloaded again: from
    the archive of a deleted card, or under its own name in the card's folder
    (a card made again, a collection that was there before Sourcerer)."""
    patterns = _local_names(media, artist)
    with db.connect() as con:                                 # the looking is outside the save lock: every download waits for it
        known = con.execute("SELECT * FROM archive WHERE remote_key = ?", (media.remote_key,)).fetchone()
        if not (known and known["path"] and os.path.isfile(known["path"])):
            known = None
            if not patterns or not folder.is_dir():
                return False
    if known:
        path, sha, phash = known["path"], known["sha256"], known["phash"]
        width, height, size = known["width"], known["height"], known["size"]
    else:
        path = None
        with db.connect() as con:
            for pattern in patterns:
                for candidate in folder.glob(pattern):
                    taken = con.execute("SELECT 1 FROM files WHERE path = ?", (str(candidate),)).fetchone()
                    if candidate.is_file() and not taken:
                        path = str(candidate)
                        break
                if path:
                    break
        if not path:
            return False
        sha, size = _sha256(path), os.path.getsize(path)
        phash, width, height = imaging.info(path)
    with _save, db.connect() as con:
        if not known and con.execute("SELECT 1 FROM files WHERE path = ?", (path,)).fetchone():
            return False                                      # another worker took that file while this one hashed it
        if known and not con.execute("SELECT 1 FROM archive WHERE remote_key = ?", (media.remote_key,)).fetchone():
            return False                                      # ... or adopted it from the archive: one file, one row
        _record(con, artist, src, media, sha, path, phash, width, height, size)
        # A file that was there before Sourcerer is the user's: _decide never deletes it for a better copy (one from the archive keeps its mark).
        con.execute("UPDATE files SET adopted = ? WHERE artist_id = ? AND remote_key = ? AND path = ?",
                    (known["adopted"] if known else 1, artist["id"], media.remote_key, path))
        con.execute("DELETE FROM archive WHERE remote_key = ?", (media.remote_key,))
    with _lock:
        cur["existing"] += 1
    return True


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decide(artist, src, sha, phash, width, height, size):
    """(keep the new file?, files it replaces). A file that was in the folder before Sourcerer (adopted) is never replaced: the better
    copy is kept beside it."""
    if artist["dedupe"] == "keep_all":
        return True, []
    # Not every file of the artist is statted for every new file (quadratic, and under the save lock): the sha is an
    # indexed lookup, and only the rows that can matter -- another source's, with a phash -- are checked on disk.
    with db.connect() as con:
        twins = con.execute("SELECT path FROM files WHERE artist_id = ? AND sha256 = ? AND path IS NOT NULL",
                            (artist["id"], sha)).fetchall()
        if any(os.path.exists(r["path"]) for r in twins):
            return False, []
        if not phash:
            return True, []
        rows = con.execute(
            "SELECT id, source_id, path, phash, width, height, size, adopted FROM files "
            "WHERE artist_id = ? AND path IS NOT NULL AND phash IS NOT NULL AND source_id IS NOT ?",
            (artist["id"], src["id"])).fetchall()
    same = [r for r in rows if imaging.distance(r["phash"], phash) <= imaging.SIMILAR and os.path.exists(r["path"])]
    if not same:
        return True, []
    master = artist["master_source_id"] if artist["dedupe"] == "master" else None
    mine = [r for r in same if not r["adopted"]]
    if master and src["id"] == master:
        return True, mine
    if master and any(r["source_id"] == master for r in same):
        return False, []

    def quality(w, h, s):
        return ((w or 0) * (h or 0), s or 0)
    best = max(quality(r["width"], r["height"], r["size"]) for r in same)
    if quality(width, height, size) > best:
        return True, mine
    return False, []


_ISO = re.compile(r"(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d)(?::(\d\d))?(?:[.,](\d+))?)?\s*(Z|[+-]\d\d(?::?\d\d)?)?")


def _post_time(posted):
    """The post's time as a unix timestamp, or None (no date, a date in the future, or before 1980). Python 3.10's fromisoformat reads few forms
    (no "+0900", fractions of 3 or 6 digits only), and the sites write all of them, so the text is put into one it reads."""
    m = _ISO.fullmatch((posted or "").strip())
    if not m:
        return None
    day, hm, sec, frac, zone = m.groups()
    text = "%sT%s:%s" % (day, hm or "00:00", sec or "00")
    if frac:
        text += "." + frac[:6].ljust(6, "0")
    if zone:
        text += "+00:00" if zone == "Z" else zone if ":" in zone else (zone + ":00" if len(zone) == 3 else zone[:3] + ":" + zone[3:])
    try:
        dt = datetime.datetime.fromisoformat(text)
        ts = (dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)).timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return ts if 315532800 < ts <= time.time() else None


STEP = 2.0                  # seconds between two posts of a source whose dates are not known (FAT keeps two-second times)
_stamp_said = []            # a failure to set a file's time is said once


def _apart(times):
    """Posts made in the same second (the images of one post) get times a few milliseconds apart, newest listed first, so the listing's order is
    what a file manager's sort shows: it would break the tie by file name. times: the listing's order, None for a post with no time yet."""
    out, i = list(times), 0
    while i < len(out):
        j = i + 1
        while out[i] is not None and j < len(out) and out[j] == out[i]:
            j += 1
        if j - i > 1:
            step = min(0.01, 0.9 / (j - i))
            for e in range(j - i):
                out[i + e] = out[i] - step * e
        i = j
    return out


def _timeline(artist_id, todo, orders=None):
    """(source id, remote_key) -> the time each file of this run gets (_stamp). A post's own date where the site gave one -- the day the SOURCE published
    it, never when the work was made. Where it did not (a forum's attachments in a sync) the listing's order: sources list newest first, so an undated
    post goes between the nearest posts around it in the listing that have a time -- dated posts, and files saved earlier (the time each was given:
    files.stamp, else the file's own). That keeps a run that carries on an older tail (a sync that was cancelled, cut off, or retried) below what the
    first run saved, a file that failed and comes later in its place, and a file whose folder was deleted at the time it had. Nothing around it (the
    first download, or the newest posts): STEP apart from now, newest on top. Downloads finish in any order, so the time a file was saved says nothing,
    and TrackImage's date is the OLDER of modified and created time: both are set. orders: source id -> its listing as it was walked (_scan)."""
    now = time.time()
    with db.connect() as con:
        rows = {r["remote_key"]: (r["stamp"], r["path"])
                for r in con.execute("SELECT remote_key, stamp, path FROM files WHERE artist_id = ?", (artist_id,))}

    def saved_time(key):
        stamp, path = rows[key]
        if stamp is not None:
            return stamp
        try:
            return os.path.getmtime(path) if path else None
        except OSError:
            return None

    def settle(out, sid, run, hi, lo):
        """The undated posts of `run`, between the time above them (hi) and below them (lo); either may be None."""
        k = len(run)
        if hi is None:                                      # the top of the listing: from now on, and above whatever is below
            hi = now + STEP if lo is None or lo < now else lo + STEP * (k + 1)
        step = STEP if lo is None or hi <= lo else max(min(STEP, (hi - lo) / (k + 1)), 0.001)
        for j, key in enumerate(run, 1):
            out[(sid, key)] = hi - step * j

    groups = collections.OrderedDict()
    for src, _site, m in todo:
        groups.setdefault(src["id"], []).append(m)
    out = {}
    for sid, items in groups.items():
        fresh = {m.remote_key for m in items}
        seq = list((orders or {}).get(sid) or [])
        listed = {m.remote_key for m in seq}
        seq += [m for m in items if m.remote_key not in listed]       # (all of them, when the listing is not known)
        keys, times, news = [], [], []
        for m in seq:
            k = m.remote_key
            if k in fresh:
                t = _post_time(m.posted)
                keys.append(k)
                times.append(t if t is not None or k not in rows else rows[k][0])   # (a file fetched again: back where it was)
                news.append(True)
            elif k in rows:
                keys.append(k)
                times.append(saved_time(k))
                news.append(False)
        spread = _apart([t if n else None for t, n in zip(times, news)])
        times = [s if n and s is not None else t for t, s, n in zip(times, spread, news)]
        hi, run = None, []
        for key, t, new in zip(keys, times, news):
            if t is None:
                if new:
                    run.append(key)
                continue
            if run:
                settle(out, sid, run, hi, t)
                run = []
            hi = t
            if new:
                out[(sid, key)] = t
        if run:
            settle(out, sid, run, hi, None)
    return out


def _stamp_run(artist_id, jobs, orders):
    """The times of a streamed run, put on its files at the end. The files were saved while the listing was still being read, with what they carried -- their post's date, or the time they were
    saved -- because a time between the neighbours of a post (_timeline) needs the whole listing: the images of one post a few milliseconds apart, an undated post between its dated neighbours, a
    file saved again at the time it had. A run that never gets here (the program was closed) leaves its files with those first times; Put files in upload order sets them right."""
    if not jobs:
        return
    when = _timeline(artist_id, jobs, orders)
    if not when:
        return
    with db.connect() as con:
        rows = {r["remote_key"]: (r["id"], r["path"], r["stamp"])
                for r in con.execute("SELECT id, remote_key, path, stamp FROM files WHERE artist_id = ? AND path IS NOT NULL", (artist_id,))}
        for (_sid, key), ts in when.items():
            row = rows.get(key)
            if not row or (row[2] is not None and abs(row[2] - ts) < 0.0005):
                continue
            done = _stamp(row[1], ts)
            if done is not None:
                con.execute("UPDATE files SET stamp = ? WHERE id = ?", (done, row[0]))


_k32 = []
_k32_lock = threading.Lock()


def _kernel32():
    """The kernel32 calls that set a file's created time, declared once on a DLL of our own: argtypes set here touch nobody else's."""
    with _k32_lock:
        if not _k32:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
            k32.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            _k32.append(k32)
        return _k32[0]


def _long(path):
    """A path Windows opens beyond 260 characters (the prefix), as it is."""
    p = os.path.abspath(str(path))
    if os.name != "nt" or len(p) < 240 or p.startswith("\\\\?\\"):
        return p
    return "\\\\?\\UNC\\" + p[2:] if p.startswith("\\\\") else "\\\\?\\" + p


def _say_once(text):
    if not _stamp_said:
        _stamp_said.append(text)
        log.warning("could not set the time of a saved file (%s): the files keep the time they were saved", text)


def _stamp(path, when):
    """Give a saved file a time as modified time (and, on Windows, as created time): when is a unix time or a post's date. Downloads run side by
    side and finish in any order, so the time a file was saved says nothing about which picture is newer: a file manager's "newest first" showed the
    artist's latest pictures mixed in. Best effort -- a file that cannot be stamped keeps the time it was saved. Returns the time it got, or None."""
    ts = when if isinstance(when, (int, float)) else _post_time(when)
    if ts is None:
        return None
    target = _long(path)
    try:
        os.utime(target, (ts, ts))
    except OSError as e:
        _say_once("%s" % e)
        return None
    if os.name == "nt":
        problem = None
        try:
            import ctypes
            from ctypes import wintypes
            k32 = _kernel32()
            handle = k32.CreateFileW(target, 0x100, 3, None, 3, 0x80, None)   # FILE_WRITE_ATTRIBUTES, share read+write, OPEN_EXISTING
            if handle in (None, wintypes.HANDLE(-1).value):
                problem = "the created time: the file could not be opened (error %d)" % ctypes.get_last_error()
            else:
                try:
                    t = ctypes.c_ulonglong(int((ts + 11644473600) * 10_000_000))    # 100 ns since 1601
                    if not k32.SetFileTime(handle, ctypes.byref(t), None, None):
                        problem = "the created time: SetFileTime failed (error %d)" % ctypes.get_last_error()
                finally:
                    k32.CloseHandle(handle)
            if not problem:                                           # read it back: a share that takes the call and ignores it is a failure too
                made = getattr(os.stat(target), "st_birthtime", None) or os.stat(target).st_ctime
                if abs(made - ts) > 2:
                    problem = "the created time reads %.0f s off" % (made - ts)
        except Exception as e:
            problem = "%s: %s" % (type(e).__name__, e)
        if problem:
            _say_once(problem)
    return ts


def restamp():
    """Once (setting file_times_v1): files saved before v0.64 got the time they were downloaded; give them their post's. Only files Sourcerer saved and
    nobody touched since: the file's time is still the one it was saved at (within ten minutes of its row), so a file Sourcerer adopted from the user's
    own folder, or one edited later, keeps its time."""
    if db.get_setting("file_times_v1"):
        return
    done, marks = 0, []
    try:
        with db.connect() as con:
            rows = con.execute("SELECT id, path, posted, created FROM files WHERE path IS NOT NULL AND posted IS NOT NULL AND posted != ''").fetchall()
        for r in rows:
            ts = _post_time(r["posted"])
            try:
                saved = calendar.timegm(time.strptime(r["created"], "%Y-%m-%d %H:%M:%S"))
                if ts is not None and abs(os.path.getmtime(r["path"]) - saved) <= 600 and abs(os.path.getmtime(r["path"]) - ts) > 1:
                    if _stamp(r["path"], ts) is not None:
                        marks.append((ts, r["id"]))
                        done += 1
            except (OSError, ValueError, TypeError):
                continue
        with db.connect() as con:
            con.executemany("UPDATE files SET stamp = ? WHERE id = ?", marks)
        db.set_setting("file_times_v1", "1")
        if done:
            log.info("%d saved files were dated by their posts, so a file manager sorts them by when they were posted", done)
    except Exception:
        log.exception("dating saved files")


def _remove(path):
    """A copy that lost to a better one. Only ever a file Sourcerer itself put there (_decide leaves an adopted one alone)."""
    try:
        os.remove(path)
    except OSError as e:
        log.warning("could not remove %s: %s", path, e)
