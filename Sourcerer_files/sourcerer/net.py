"""HTTP: JSON requests and streamed downloads, polite to every site.

Speed comes from reusing connections (one requests.Session per thread, so a
new file costs no new TLS handshake; the gallery's pictures, each asked for on a thread of
its own, share one session, _picture_session) and from downloading several files at
once. Politeness comes from two limits per site: how many requests run at
once, and a pause between two of them -- Settings' values, or a site's own
stricter ones (HOSTS). A 429 or 5xx is waited out, honouring Retry-After,
except on the hosts in STOP_HOSTS: there the source stops and the next sync
carries on. Sourcerer says who it is in its User-Agent and never pretends to
be a browser on the public APIs it uses.

Connections are TLS 1.3 only, on Python's own defaults (_Tls13): bot checks
(baraag.net's, the big forum networks') refuse the handshake urllib3 makes --
the one every Python scraper makes -- whatever the headers say. A server
without TLS 1.3 is remembered and gets the usual handshake (_OLD_TLS).

What keeps a logged-in account safe (an account can be locked, not just a
page refused):
  - a request that carries a login goes alone, at least LOGIN_PACE apart,
    whatever Settings say, and every gap is drawn at random (JITTER) with a
    longer reading break now and then -- a metronome is the easiest robot to spot.
    A file download of such a login and the requests somebody waits for follow the
    speed Settings chose (PROFILES), and the pictures somebody is looking at come a
    browser's way: several at once, no pause;
  - a site that says stop -- a 429, a bot check, a lock -- is paused as a whole
    (pause(): every host of the company, all cards, the gallery, the checks),
    for as long as it asks or for hours, and the pause outlives a restart;
  - a day's budget per site (BUDGETS): what is left waits for tomorrow.
"""
import contextlib
import datetime
import email.utils
import errno
import hashlib
import http.cookiejar
import ipaddress
import json
import logging
import mimetypes
import os
import pathlib
import random
import re
import shutil
import socket
import ssl
import threading
import time
import urllib.parse

import requests
from requests.adapters import HTTPAdapter

from . import accounts, config

log = logging.getLogger(__name__)
TIMEOUT = (15, 60)          # connect, read
RETRIES = 4
RESUMES = 8                 # how often one file whose connection drops is carried on from where it stopped (_rest_of)
DISK_RESERVE = 200 << 20    # what a download leaves free on the disk: a system with none left breaks in stranger ways than a missing picture

_local = threading.local()
_lock = threading.Lock()
_hosts = {}                 # (host, carries a login, small pictures, a token only, a picture somebody looks at, a file download) -> its limiter's state
_limits = {"speed": "normal", "tune": {}, "row": None, "limits": False, "guards": frozenset()}      # the level of PROFILES Settings chose, what was moved on top of it, the row that makes (configure), whether the day's limits stop a site at all, and the guards that are on
CAP = 300                   # the longest Retry-After waited out; a longer one pauses the site

# Sites stricter than Settings: (requests at once, seconds apart). With
# Settings, the gentler of the two wins.
HOSTS = {"www.pixiv.net": (1, 1.5), "i.pximg.net": (2, 0.4), "www.patreon.com": (1, 1.5),
         # A leading dot: every host below that domain (Patreon's and X's file servers).
         ".patreonusercontent.com": (2, 0.6), ".twimg.com": (2, 0.4),
         # The boorus' APIs: e621 asks for at most one request a second, the others
         # are run by volunteers on donated servers.
         "danbooru.donmai.us": (1, 1.0), "safebooru.donmai.us": (1, 1.0), "e621.net": (1, 1.0),
         "gelbooru.com": (1, 1.0), "api.rule34.xxx": (1, 1.0), "rule34.us": (1, 1.0),
         "safebooru.org": (1, 1.0), "yande.re": (1, 1.0), "konachan.com": (1, 1.0),
         "konachan.net": (1, 1.0), "www.sakugabooru.com": (1, 1.0), "aibooru.online": (1, 1.0),
         "xbooru.com": (1, 1.0), "tbib.org": (1, 1.0), "hypnohub.net": (1, 1.0), "booru.allthefallen.moe": (1, 1.0),
         "misskey.io": (2, 0.5),
         # Fanbox, Fantia and PoiPiku read with a login: one request at a time, the login lane spaces them further.
         "downloads.fanbox.cc": (2, 0.6), "api.fanbox.cc": (1, 1.5), "fantia.jp": (1, 1.5), "c.fantia.jp": (2, 0.6),
         # PoiPiku's robots.txt asks for a crawl delay of 5 s on its pages; its picture hosts (cdn., img.) are a public CDN and keep the speed chosen:
         # at 2 at once and 0.6 s apart a page of 60 thumbnails took 18 s.
         "poipiku.com": (1, 5.0),
         # Instagram locks accounts that read like a program: its pages one at a time, 6 s apart (gallery-dl's own pace); its CDN keeps the speed chosen.
         "www.instagram.com": (1, 6.0), "i.instagram.com": (1, 6.0),
         # Pawchive blocks who asks for more: one request a second and five downloads at once (its own words), over all its file servers (ONE_LANE).
         "pawchive.pw": (1, 1.0), ".pawchive.pw": (5, 1.0)}
# Domains of HOSTS whose file servers count as one host, previews included: the site's limit is for the visitor, not for each server. Its small pictures'
# host (img.) is not meant: a grid of them comes like any other.
ONE_LANE = (".pawchive.pw",)
# Not retried on a 429 or a bot check. pixiv's terms forbid "large numbers of
# actions within a short period"; tools that kept retrying there had accounts restricted.
STOP_HOSTS = {"www.pixiv.net"}

LOGIN_PACE = 2.0            # seconds at least between two requests carrying a login
TOKEN_PACE = 1.0            # ... carrying only a token (Mastodon allows 300 requests in 5 minutes): no jitter-long gaps, no breaks
JITTER = (1.0, 1.6)         # every gap times this, drawn anew: longer, never shorter
READ_EVERY = (20, 40)       # a logged-in site gets a break after this many requests ...
READ_BREAK = (15, 60)       # ... of this many seconds
# A forum that let FRIENDLY_AFTER requests with the login through without a word is read at FORUM_PACE and rests less often
# (_friendly): a forum has no daily budget and most ask for nothing like pixiv's care, so the careful lane made a list of
# followed members take twice as long as a person clicking through it. Any word from the forum -- a refusal, a pause, a bot
# check -- ends it for FRIENDLY_REST (_unfriendly), and only forums can earn it: pixiv, X & co. keep the careful lane always.
FORUM_PACE = 1.0
FRIENDLY_AFTER = 12
FRIENDLY_REST = 6 * 3600      # (24 h until v0.85: one word, even a refused profile page, read a forum's files one at a time, 8 s apart, for a day)
FORUM_READ_EVERY = (40, 80)
FORUM_READ_BREAK = (6, 20)
# ---- the speed choice -----------------------------------------------------------------------------------------------------------
# One word in Settings (`speed`) rules how fast Sourcerer talks to the sites and how safe a login stays: each level is a row of this table, and
# nothing else reads a speed out of Settings (until v0.62 there were five -- parallel downloads, connections per site, the pause between
# requests, the gap between artists and the pace of files on a login -- and nobody could tell what they added up to).
#   parallel  files downloaded at once, all sites together
#   per_host  requests at once to one site (a site's own limit, HOSTS, may be lower)
#   pause     seconds between two requests to one site (times JITTER)
#   gap       seconds between two artists on a site where a login can get banned (sync.next_card)
#   pace      seconds between two pages, lists or API calls of such a site (times JITTER; a site that said a word: never less than LOGIN_PACE)
#   files     seconds between two STARTS of a file of such a site (times JITTER), `login_files` of them at once, a rest of `rest` seconds every
#             `every` files (None: no rest). The start gap is the speed: 'normal' was 0.6 s (a file a second, ~330 KB/s of ordinary pictures) with two
#             at once until v0.70 -- the second slot never helped, the gap did not allow a file to wait for it
#   look      seconds between two requests of such a site while somebody waits for the page (a gallery opened, a click): at most this, at least half
#   preview   (at once, seconds apart) of the pictures somebody looks at, from a host that carries no login: a browser asks for a page of them all at
#             once (HTTP/2: every picture over one connection; requests has one connection per picture), so 'normal' takes twelve, 'fast' sixteen -- six until
#             v1.122 (the user: "Bluesky's pictures are there at once, so a forum's can be"); at one picture per HOSTS' pace a page of sixty took half a minute
#   browse    the same from a site that wants the login (a forum's attachments, Fanbox, Fantia): its own lane, still counted in the day's budget and
#             stopped by a pause like every other request, and at LOGIN_PACE a page of sixty took minutes
# Lists, pages and everything else a login asks keep `pace` (LOGIN_PACE; 'fast' 1 s since v1.125): those requests are what an account is flagged for, a file or a
# picture is a file. A site that said a word lately (_calm) is read carefully whatever is chosen. 'normal' is what the settings were until v0.62
# (the user's own, 2026-10-23) with the pictures as a browser takes them; 'careful' is v0.33's.
PROFILES = {
    "careful": {"parallel": 8, "per_host": 4, "pause": 0.25, "gap": (15, 60), "pace": LOGIN_PACE, "files": 2.0, "login_files": 1, "every": (20, 40),
                "rest": (15, 60), "look": 1.0, "preview": (4, 0.08), "browse": (3, 0.3)},
    "normal": {"parallel": 24, "per_host": 32, "pause": 0.1, "gap": (3, 15), "pace": LOGIN_PACE, "files": 0.2, "login_files": 4, "every": (150, 300),
               "rest": (6, 20), "look": 0.5, "preview": (12, 0.0), "browse": (12, 0.0)},
    "fast": {"parallel": 48, "per_host": 32, "pause": 0.0, "gap": (1, 6), "pace": 1.0, "files": 0.1, "login_files": 6, "every": None, "rest": None,
             "look": 0.25, "preview": (16, 0.0), "browse": (16, 0.0)},
}


def profile():
    """The row Settings > Speed & safety make: the level chosen, with what was moved on top of it (_row)."""
    return _limits["row"] or PROFILES.get(_limits["speed"]) or PROFILES["normal"]


# ---- the fine-tuning: sliders under the three levels (Settings > Speed & safety) ------------------------------------------------------------------
# A level is a row of PROFILES. What the user moves is kept apart (the setting `speed_tune`, knob -> number) and laid over the row, so "Normal, but 10 files
# at once" is Normal in everything else, and choosing a level takes the sliders back to it. The daily limits are not part of a level: they stay. All of it
# runs at the user's own risk, and the page says so. risk: which way is riskier ('high': a bigger value, 'low': a smaller one); safe: the value that is no
# riskier than 'normal'; danger: beyond it a value is riskier than anything a level offers; zero: how risky 0 is (None: as the direction says); account: a
# value that can cost an account, not only a site's patience.

def _knob(key, group, label, unit, low, high, step, risk, safe, danger, account, hint="", zero=None, default=None):
    return {"key": key, "group": group, "label": label, "unit": unit, "low": low, "high": high, "step": step, "risk": risk, "safe": safe,
            "danger": danger, "account": account, "hint": hint, "zero": zero, "default": default}


GROUPS = [
    {"key": "downloads", "title": "Downloads", "hint": "Sites without a login, and how much comes down at once."},
    {"key": "login", "title": "Sites with your login", "hint": "pixiv, X, Patreon, pixivFanbox, Fantia, PoiPiku and forums: what an account is flagged for."},
    {"key": "browse", "title": "Browse", "hint": "The pictures you look at."},
    {"key": "limits", "title": "Daily limits", "hint": "Requests made with your login, per site and day. A site that reaches its limit rests until tomorrow."},
]
KNOBS = [
    _knob("parallel", "downloads", "Downloads at once", "", 1, 64, 1, "high", 24, 48, False, "All sites added up."),
    _knob("per_host", "downloads", "Connections per site", "", 1, 32, 1, "high", 32, 32, False, "A touchy site keeps its own lower limit."),
    _knob("pause", "downloads", "Pause between two requests to a site", "s", 0, 2, 0.05, "low", 0.1, -1, False, "Sites without a login."),
    _knob("pace", "login", "Between two pages or lists", "s", 0, 10, 0.1, "low", LOGIN_PACE, 1.0, True, "Pages, lists and API calls with your login."),
    _knob("login_files", "login", "Files at once", "", 1, 8, 1, "high", 4, 6, True, "Files with your login; a touchy site keeps its own lower limit."),
    _knob("files", "login", "A new file starts every", "s", 0, 5, 0.05, "low", 0.2, 0.1, True, "Files with your login: the gap between two starts."),
    _knob("every", "login", "Reading break after", "files", 0, 600, 5, "high", 150, 1000, True, "0: no breaks.", zero=1),
    _knob("rest", "login", "A reading break lasts", "s", 0, 120, 1, "low", 6, 1, True, "", zero=1),
    _knob("gap_min", "login", "Between two artists, at least", "s", 0, 120, 1, "low", 3, 1, True, "Sourcerer draws a gap between the two."),
    _knob("gap_max", "login", "Between two artists, at most", "s", 0, 180, 1, "low", 15, 6, True),
    _knob("look", "login", "While you wait for a page", "s", 0.1, 3, 0.05, "low", 0.5, 0.25, True, "A gallery you open, a click."),
    _knob("preview_n", "browse", "Pictures at once, sites without a login", "", 1, 24, 1, "high", 12, 16, False, "A browser asks for a page's pictures all at once."),
    _knob("browse_n", "browse", "Pictures at once, sites with your login", "", 1, 24, 1, "high", 12, 16, True),
] + [_knob("limit_" + key, "limits", label, "requests", low, high, 50, "high", default, default * 2, True, default=default)
     for key, label, default, low, high in (("pixiv", "pixiv", 1500, 200, 6000), ("patreon", "Patreon", 1500, 200, 6000), ("x", "X", 600, 100, 3000),
                                            ("pixivfanbox", "pixivFanbox", 300, 50, 1500), ("fantia", "Fantia", 300, 50, 1500), ("poipiku", "PoiPiku", 1000, 100, 4000), ("instagram", "Instagram", 200, 50, 1500),
                                            ("other", "Forums and other sites with a login", 3000, 200, 10000))]
_BY_KEY = {k["key"]: k for k in KNOBS}
_SPEED_KEYS = {k["key"] for k in KNOBS if k["group"] != "limits"}


def _base_value(level, key):
    """What a knob is at a level of PROFILES (a daily limit: its default)."""
    row = PROFILES.get(level) or PROFILES["normal"]
    if key in ("parallel", "per_host", "login_files", "pause", "pace", "files", "look"):
        return row[key]
    return {"every": row["every"][0] if row["every"] else 0, "rest": row["rest"][0] if row["rest"] else 0, "gap_min": row["gap"][0],
            "gap_max": row["gap"][1], "preview_n": row["preview"][0], "browse_n": row["browse"][0]}.get(key, (_BY_KEY.get(key) or {}).get("default"))


def clean_tune(raw, level):
    """What the user moved, checked: a known knob, a finite number inside its range and on its step; one that equals the level's own value is no change."""
    out = {}
    for key, value in (raw or {}).items():
        knob = _BY_KEY.get(key)
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if not knob or number != number or number in (float("inf"), float("-inf")):
            continue
        number = max(knob["low"], min(knob["high"], number))
        number = round(round(number / knob["step"]) * knob["step"], 4)
        number = int(number) if knob["step"] >= 1 else number
        out[key] = number
    if "gap_min" in out or "gap_max" in out:                   # the gap's end is never below its start (_row would raise it unseen)
        low, high = out.get("gap_min", _base_value(level, "gap_min")), out.get("gap_max", _base_value(level, "gap_max"))
        if high < low:
            out["gap_max"] = low
    return {k: v for k, v in out.items() if abs(v - _base_value(level, k)) > 1e-9}


def _row(level, tune):
    """The row of PROFILES a level makes with what was moved laid over it (the level's own dict when nothing was)."""
    base = PROFILES.get(level) or PROFILES["normal"]
    mine = {k: v for k, v in (tune or {}).items() if k in _SPEED_KEYS}
    if not mine:
        return base
    row = dict(base)
    for key in ("parallel", "per_host", "login_files"):
        if key in mine:
            row[key] = int(mine[key])
    for key in ("pause", "pace", "files", "look"):
        if key in mine:
            row[key] = float(mine[key])
    if "every" in mine:
        row["every"] = (int(mine["every"]), 2 * int(mine["every"])) if mine["every"] else None
    if "rest" in mine:
        row["rest"] = (float(mine["rest"]), round(4 * float(mine["rest"]), 1)) if mine["rest"] else None
    if row["every"] and not row["rest"] and "rest" not in mine:
        row["rest"] = PROFILES["normal"]["rest"]               # breaks asked for on a level that had none: they last what 'normal's do
    if "gap_min" in mine or "gap_max" in mine:
        low, high = float(mine.get("gap_min", base["gap"][0])), float(mine.get("gap_max", base["gap"][1]))
        row["gap"] = (low, max(low, high))
    if "preview_n" in mine:
        row["preview"] = (int(mine["preview_n"]), base["preview"][1])
    if "browse_n" in mine:
        row["browse"] = (int(mine["browse_n"]), base["browse"][1])
    return row


def tuning():
    """What the user moved: {knob: value}."""
    return dict(_limits["tune"])


def speed_state(full=True):
    """Everything the page needs for Settings > Speed & safety: the level, the sliders (what each is, its range, where it turns risky), the values of every
    level and the values now, and the row the program runs by (the page says in words what the level does from it, so the text cannot drift)."""
    level, tune = _limits["speed"], tuning()
    names = [k["key"] for k in KNOBS]
    out = {"level": level, "tuned": any(k in _SPEED_KEYS for k in tune), "limits_changed": any(k not in _SPEED_KEYS for k in tune),
           "guards": [dict(g, on=guard(g["key"])) for g in GUARDS], "values": {k: tune.get(k, _base_value(level, k)) for k in names}, "row": profile()}
    if full:                                                   # the tables never change: the page asks for them once (/api/state?speed=full)
        out.update(groups=GROUPS, knobs=KNOBS, levels={n: {k: _base_value(n, k) for k in names} for n in PROFILES})
    return out


# ---- the guards ---------------------------------------------------------------------------------------------------------------------
# Everything Sourcerer does to keep a site, or the account on it, from being asked too much is one of these, and each is a switch in Settings > Speed & safety (v0.91, the user:
# "remove every hidden safety guard and put them only in Settings, so I decide how far I can push Sourcerer and set the safety up anew from there"). **They are all OFF by default.**
# A guard that is off does nothing -- no rest is stored, no limit read -- while what the sites say themselves is still read (a 429 still fails that request); nothing here
# disguises Sourcerer: the honest User-Agent and the plain handshake are not guards. A new place that holds a request back, rests a site or caps a run asks `guard(key)`.
GUARDS = [
    {"key": "day_limits", "label": "Daily limits",
     "hint": "A site that reaches its day's budget of requests rests until tomorrow (the budgets are set below), and file downloads leave the last 15 % of it for Browse. Off: requests are only counted."},
    {"key": "rests", "label": "Rest a site that objects",
     "hint": "A 429, a bot check, a 409, X's lock or a Retry-After of more than five minutes: the site is left alone for hours (pixiv is never asked again after a 429). Off: only that request fails, the next one asks again."},
    {"key": "refusals", "label": "Rest a site that refuses the login",
     "hint": "Three refused pages in a row, or eight refused files: the site rests for two to four hours. Off: every request asks, whatever the answers were."},
    {"key": "windows", "label": "Keep to a site's own rate-limit window",
     "hint": "X, Mastodon and Bluesky say how many requests are left in their window: Sourcerer rests X before it is empty, waits for a nearly used window to reopen and lets gallery-dl stop at six left. Off: it asks until the site says no."},
    {"key": "down", "label": "Leave a site alone when its server is down",
     "hint": "Two answers of 502 or 504 in a row and the site is left alone for 2 to 10 minutes, longer while it stays down. Off: every request asks, and waits the site's Retry-After."},
    {"key": "careful", "label": "Read carefully after a site said a word",
     "hint": "A refusal or a rest puts the site on the careful lane for six hours: a login's files one at a time, a forum's quick lane ended. Off: the speed you chose, always."},
    {"key": "lane", "label": "A login's own lane",
     "hint": "Requests with a cookie login go one at a time, at least two seconds apart, at random gaps and with a reading break now and then; a token (Mastodon, Bluesky) at least a second apart. Off: they go like any other site's, at the sliders' pace."},
    {"key": "hosts", "label": "The limits of touchy sites",
     "hint": "pixiv, Patreon, the boorus, PoiPiku, Fanbox, Fantia and X's picture host keep fewer requests at once and longer gaps than the level you chose. Off: the level rules."},
    {"key": "gdl_sleep", "label": "gallery-dl waits between pages",
     "hint": "X, pixivFanbox, Fantia, PoiPiku and forums are read by gallery-dl with a pause of 2 to 7 seconds between two pages. Off: none."},
    {"key": "chunks", "label": "A first sync takes a part of a long history",
     "hint": "pixiv takes 500 works, X 400 files, Patreon 500 and a booru 1000 new files per sync; the next sync carries on. Off: one sync takes everything it finds."},
    {"key": "sweep", "label": "A sweep downloads at most 200 files per artist",
     "hint": "The refresh at every start and the automatic refresh hold the rest of a big backlog for the next one, so one artist does not keep a site's lane for long. Off: no limit."},
    {"key": "follow_gap", "label": "Read a follow list at most once in 11 to 23 hours",
     "hint": "X, Patreon, pixivFanbox, Fantia and forums list the accounts you follow with many requests. Off: Refresh follows and every look asks again."},
    {"key": "reuse", "label": "Show a recently read artist from its saved posts",
     "hint": "An artist you open is shown from what the last look saved, without asking the site, for Automatic refresh's hours (All artists: 5 minutes, an hour on a login site). Off: opening an artist always reads the site live and shows its newest posts."},
    {"key": "offline_all", "label": "All artists never asks a login site",
     "hint": "X, pixiv, Patreon, pixivFanbox, Fantia and forums are shown in All artists from what the last looks saved. Off: All artists reads every one of them live, one account after the other."},
]
_GUARD_KEYS = tuple(g["key"] for g in GUARDS)


def guard(key):
    """Whether a guard is on (Settings > Speed & safety). All of them are off until the user switches them on."""
    return _limits["limits"] if key == "day_limits" else key in _limits["guards"]


def stored_guards():
    """The guards that are on, as the setting `guards` holds them (a JSON list); a damaged value is none."""
    from . import db
    try:
        return clean_guards(json.loads(db.get_setting("guards") or "[]"))
    except ValueError:
        return frozenset()


def clean_guards(raw):
    """The guards that are on, from what was stored: a list of known keys."""
    return frozenset(k for k in (raw if isinstance(raw, (list, tuple, set, frozenset)) else ()) if k in _GUARD_KEYS and k != "day_limits")


def day_limit(site):
    """The day's budget of requests made with a login on this site: what the user set (Settings > Speed & safety) or the default; BUDGET for a site that has
    no figure of its own (a forum). 0: no limit (the user switched the daily limits off) -- every caller must read that as "never", not as "nothing allowed"."""
    if not _limits["limits"]:
        return 0
    mine = _limits["tune"]
    return int(mine.get("limit_" + site, BUDGETS[site]) if site in BUDGETS else mine.get("limit_other", BUDGET))


# Requests a day carrying a login, per site -- real HTTP requests, counted one by one (X, Fanbox and Fantia: what gallery-dl asked,
# read from its log, _gdl.items(site=); until v0.42 they counted the files of a page, ~10 times what the site was asked, and the
# 1500 of X were spent by "All artists" long before X had seen that many requests). None of the sites publishes a number for
# these web endpoints: the figures are guesses (the research of 2026-10-21 put X at 300-500 and the feeds' sites far lower),
# kept where users were not locked so far, and tuned by what the tally says (note(), the log's "requests today" lines).
# pixiv's terms name no number; Pikura's users saw 24-72 h suspensions after long batch runs.
BUDGETS = {"pixiv": 1500, "patreon": 1500, "x": 600, "pixivfanbox": 300, "fantia": 300, "poipiku": 1000, "instagram": 200}
BUDGET = 3000
BOT_REST = (12, 24)         # hours a site rests after it answered with a block page (not a challenge that passes)
FILE_REFUSALS = 8           # different files in a row a site may refuse before it rests (a page, a list or an API call: three)
BROWSE_RESERVE = 0.15       # the share of a site's day budget that file downloads leave for Browse (its pages and small pictures): they stop at 85 % (_keep_for_browse)
GATEWAY = (502, 504)        # a gateway with nothing behind it: the site's own server is down or overloaded (a 503 is the site asking, handled apart)
DOWN_AFTER = 2              # such answers in a row, with nothing that went through between, after which the site is left alone (gateway())
DOWN_REST = (120, 600)      # seconds: the first rest of a site that is down, doubled while it stays down, and the longest
DOWN_WORDS = "down or busy"  # what such a rest says: pause() takes it for no word against Sourcerer (no careful lane afterwards)
_down = {}                  # site -> [answers of that kind in a row, rests so far]

# A site is every host one company runs: a stop from pixiv's API stops its image host too (pause()). The day's budget counts only
# the requests that carry the login -- the API hosts: the cookie domains (accounts.SITES) leave out the image hosts.
_SITES = {"pixiv.net": "pixiv", "pximg.net": "pixiv", "patreon.com": "patreon",
          "patreonusercontent.com": "patreon", "x.com": "x", "twitter.com": "x", "twimg.com": "x",
          "bsky.app": "bluesky", "bsky.network": "bluesky", "bsky.social": "bluesky",
          "misskey.io": "misskey", "misskeyusercontent.jp": "misskey", "fanbox.cc": "pixivfanbox", "fantia.jp": "fantia",
          "poipiku.com": "poipiku", "instagram.com": "instagram", "cdninstagram.com": "instagram", "deviantart.com": "deviantart",
          "artstation.com": "artstation", "tumblr.com": "tumblr", "newgrounds.com": "newgrounds", "ngfiles.com": "newgrounds",
          "furaffinity.net": "furaffinity", "itaku.ee": "itaku", "subscribestar.com": "subscribestar", "subscribestar.adult": "subscribestar",
          "kemono.cr": "kemono", "kemono.su": "kemono", "pawchive.pw": "pawchive", "pawchive.st": "pawchive", "inkbunny.net": "inkbunny", "metapix.net": "inkbunny"}
NAMES = {"pixiv": "Pixiv", "patreon": "Patreon", "x": "X", "bluesky": "Bluesky", "misskey": "Misskey.io",
         "pixivfanbox": "pixivFanbox", "fantia": "Fantia", "poipiku": "PoiPiku", "instagram": "Instagram", "deviantart": "DeviantArt",
         "artstation": "ArtStation", "tumblr": "Tumblr", "newgrounds": "Newgrounds", "furaffinity": "FurAffinity", "itaku": "Itaku",
         "subscribestar": "SubscribeStar", "kemono": "Kemono", "pawchive": "Pawchive", "inkbunny": "Inkbunny"}
PAUSED = []                 # callbacks(site, until, why), for the activity log
NOTICES = []                # callbacks(site, text): something that is no rest but the activity log should say, once a day (_keep_for_browse)
_noticed = set()            # (site, day) of the notices said
# host -> fn(url): the same file's new address (or None) for a signed link a FILE request was refused (403) with. PoiPiku's originals are CloudFront
# links that run out, and a gallery or a sync may hold one for hours: the file is asked for again once, with the link the site gives now.
RENEWERS = {}


class SlowDown(Exception):
    """A site asked Sourcerer to stop for now -- a 429, a bot check, a lock,
    the day's budget -- and is paused (pause())."""


def site_of(url):
    host = (urllib.parse.urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    for suffix, name in _SITES.items():
        if host == suffix or host.endswith("." + suffix):
            return name
    return host


def name_of(site):
    return NAMES.get(site, site)


# ---- pauses and budgets: kept in the database, so a restart does not undo them -------

_state = {}


def _stored(key):
    if key not in _state:
        from . import db
        try:
            _state[key] = json.loads(db.get_setting(key) or "{}")
        except (ValueError, TypeError):
            _state[key] = {}
    return _state[key]


_dirty = {}
_flushing = threading.Lock()


def _store(key):
    """Marks key to be saved; called under _lock, which every request to every host takes -- the write waits for the
    database (a follows page, a merge can hold it for seconds) and must not hold them all, so _flush() writes it."""
    _dirty[key] = json.dumps(_state[key])


def _flush():
    from . import db
    if not _dirty:                               # (every spend() asks: nothing to write must not wait for a write that is on its way)
        return
    with _flushing:
        while _dirty:
            key, text = _dirty.popitem()
            try:
                db.set_setting(key, text)
            except Exception as e:               # kept, and written with the next change: a rest of a day must not be forgotten
                _dirty.setdefault(key, text)
                log.warning("could not save %s: %s", key, e)
                break


def _pause_guard(why):
    """The guard a rest belongs to, from what it says."""
    if BUDGET_REST in why:
        return "day_limits"
    if DOWN_WORDS in why:
        return "down"
    if "rate-limit window" in why:
        return "windows"
    if "refused the login" in why or "files in a row" in why:
        return "refusals"
    return "rests"


_unguarded = {}


def pause(url, seconds, why, say=True):
    """Leave a site alone for seconds: no sync, check or gallery asks it meanwhile. say: tell the activity log (PAUSED); a rest renewed in a row says it once.
    False when the guard that rest belongs to is off (Settings > Speed & safety): nothing is stored then and the site is asked again."""
    site, until = site_of(url), time.time() + seconds
    kind = _pause_guard(why)
    if not guard(kind):
        now = time.time()
        if now - _unguarded.get((site, kind), 0) > 600:
            _unguarded[(site, kind)] = now
            log.info("%s: %s -- no rest, the guard \"%s\" is off (Settings > Speed & safety)", site, why, next(g["label"] for g in GUARDS if g["key"] == kind))
        return False
    with _lock:
        pauses = _stored("paused")
        old = pauses.get(site)
        if old and old[0] >= until and guard(_pause_guard(old[1])):         # (a longer rest of a guard that is off is none)
            return True
        pauses[site] = [until, why]
        _store("paused")
    _flush()
    log.info("%s paused for %d min: %s", site, seconds // 60, why)
    if BUDGET_REST not in why and DOWN_WORDS not in why:      # (the day's budget is Sourcerer's own limit and a server that is down says nothing against Sourcerer: no careful lane for either)
        _unfriendly(url)
    for fn in PAUSED if say else ():
        try:
            fn(site, until, why)
        except Exception:
            log.exception("after pausing %s", site)
    return True


def stop(url, seconds, why, text):
    """pause(), then SlowDown: this request is over either way; the site rests only while its guard is on."""
    if pause(url, seconds, why):
        raise SlowDown(text)
    raise SlowDown(text.split(";")[0] + " (it is not resting: that guard is off in Settings)")


def _keep_for_browse(url, first=False):
    """A file download may use (1 - BROWSE_RESERVE) of its site's day budget; past that it is refused with SlowDown -- the site is not paused, Browse goes on with the rest of
    the day (spend() pauses at 100 %). The user's log of 2026-11-29: one artist's downloads, a file every seven seconds all night, spent 5900 of a forum's 6000 requests; at
    16:57 Browse had shown 28 pictures and then nothing -- the forum rested until the next day, "artists do not load, not even the ones I did not download". first: somebody
    waits for this one (a picture saved from Browse, interactive()): never refused, it is Browse's own."""
    site = site_of(url)
    limit, day = day_limit(site), time.strftime("%Y-%m-%d")
    if first or not limit:                          # (no limit: nothing to keep a share of)
        return
    entry = _stored("spent").get(site)
    if (entry[1] if entry and entry[0] == day else 0) < limit * (1 - BROWSE_RESERVE):
        return
    text = "%s: downloads stop for today at %d %% of its %d requests -- the rest is kept for Browse (raise the limit under Settings > Speed & safety > Daily limits to go on; " \
           "the downloads carry on tomorrow)" % (name_of(site), round(100 * (1 - BROWSE_RESERVE)), limit)
    with _lock:
        new = (site, day) not in _noticed
        _noticed.add((site, day))
    if new:
        for fn in NOTICES:
            try:
                fn(site, text)
            except Exception:
                log.exception("after the notice of %s", site)
    raise SlowDown(text)


def gateway(url, code):
    """A request answered 502 or 504: the site's front door is open and nothing is behind it -- its server is down or overloaded. One is a blip (the request is retried
    as ever); DOWN_AFTER in a row with nothing that went through between and the site is left alone -- DOWN_REST at first, twice as long each time it is still down -- and
    SlowDown is raised. Without it every request waited out the Retry-After the forum sent with its 502 (a minute, three times: 3.5 minutes with the site's lane held, for
    each request that queued behind it -- v0.85's log of a forum that answered 502 for hours, while nothing from it loaded). The first answer after a rest renews it, longer:
    a site that is still down is asked once, not three times. Any answer that is no 502 / 504 (_get) ends the count."""
    if not guard("down"):
        return
    site = site_of(url)
    with _lock:
        entry = _down.setdefault(site, [0, 0])
        entry[0] += 1
        if entry[0] < DOWN_AFTER:
            return
        entry[0], entry[1] = DOWN_AFTER - 1, entry[1] + 1
        rests = entry[1]
        seconds = min(DOWN_REST[0] * 2 ** min(rests - 1, 8), DOWN_REST[1]) * random.uniform(1.0, 1.25)
    pause(url, seconds, "it answers %d (%s): it is %s" % (code, "Bad Gateway" if code == 502 else "Gateway Timeout", DOWN_WORDS), say=rests == 1)
    raise SlowDown("%s answers %d: it is %s; Sourcerer leaves it alone for a while" % (name_of(site), code, DOWN_WORDS))


# What a pause says when a login began it: a new login ends it (lift).
LOGIN_PAUSES = ("refused the login", "files in a row", "bot check", "took Sourcerer for a bot", "let only a browser through")


def lift(url):
    """A login saved anew ends the rest its refusal or a bot check began -- the advice
    was to log in -- and forgets the refusals counted against the old one."""
    site = site_of(url)
    with _lock:
        _refused.pop(site, None)
        _clean.pop(site, None)
        _fast.discard(site)
        if _stored("unfriendly").pop(site, None):          # (a login made anew starts the forum's count of quiet requests afresh)
            _store("unfriendly")
        pauses = _stored("paused")
        entry = pauses.get(site)
        if entry and any(w in entry[1] for w in LOGIN_PAUSES):
            del pauses[site]
            _store("paused")
    _flush()


_clean = {}                 # forum -> requests with its login that went through without a word
_fast = set()               # forums read at FORUM_PACE now


def _forum(url):
    return (accounts.account_for(url) or "").startswith("xenforo:")


def _friendly(url):
    """One more request with a forum's login that went through. The FRIENDLY_AFTER-th makes the forum a fast lane -- unless it
    said a word less than FRIENDLY_REST ago."""
    if not _forum(url):
        return
    site, now = site_of(url), time.time()
    with _lock:
        if site in _fast or _stored("unfriendly").get(site, 0) > now:
            return
        _clean[site] = _clean.get(site, 0) + 1
        if _clean[site] < FRIENDLY_AFTER:
            return
        _fast.add(site)
    log.info("%s: %d requests went through without a word: Sourcerer reads it a page a second now", site, FRIENDLY_AFTER)


def _unfriendly(url):
    """A site said a word (a refusal, a pause, a bot check): back to the careful lane, and no fast one for FRIENDLY_REST -- a forum's
    quiet lane, and every site's login pace for files (_calm). Nothing with the guard off."""
    if not guard("careful"):
        return
    site = site_of(url)
    with _lock:
        _clean.pop(site, None)
        _fast.discard(site)
        _stored("unfriendly")[site] = time.time() + FRIENDLY_REST
        _store("unfriendly")
    _flush()


def _calm(url):
    """True when the site has said nothing against Sourcerer for FRIENDLY_REST (or the careful lane is off). Called under _lock."""
    return not guard("careful") or _stored("unfriendly").get(site_of(url), 0) <= time.time()


def _rhythm(url, bulk):
    """(seconds between two requests, reading break after this many requests or None, of this many seconds) for a request that carries a cookie
    login. Pages, lists and API calls go at the row's `pace` (a forum that stayed quiet, _friendly, at FORUM_PACE when that is faster); a file download
    at the row's `files` -- the quiet forum's earned pace stays where it is faster. A site that said a word (not _calm) is read at the careful lane
    whatever was chosen: never faster than LOGIN_PACE. Called under _lock."""
    wanted, quiet = profile(), site_of(url) in _fast
    if quiet:
        pace, every, rest = min(FORUM_PACE, wanted["pace"]), FORUM_READ_EVERY, FORUM_READ_BREAK
    else:
        pace, every, rest = wanted["pace"], READ_EVERY, READ_BREAK
    if not _calm(url):
        return max(pace, LOGIN_PACE), READ_EVERY, READ_BREAK
    if bulk and (wanted["files"] < pace or not quiet or "files" in _limits["tune"]):      # (a files slider the user moved beats a forum's earned pace)
        pace, every, rest = wanted["files"], wanted["every"], wanted["rest"]
    return pace, every, rest


BUDGET_REST = "requests are done; the rest follows tomorrow"      # what a rest says when the day's budget began it (spend)


def _room_again(site):
    """Whether today's count is below the day's limit AS IT IS NOW. A rest the budget began was stored with the limit of that moment, and a user who raised the
    limit (Settings > Speed & safety > Daily limits) had a site that still rested until tomorrow: the manage-accounts row said so, the gallery's pictures failed with it.
    Only today's count decides: after midnight the rest runs out by itself (a random half hour to three more, as spend() drew it)."""
    entry = _stored("spent").get(site)
    return bool(entry) and entry[0] == time.strftime("%Y-%m-%d") and entry[1] < day_limit(site)


def _end_rest(site, entry):
    """Forgets the stored rest `entry` of a site (unless another one took its place meanwhile)."""
    with _lock:
        pauses_ = _stored("paused")
        if pauses_.get(site) is entry:
            del pauses_[site]
            _store("paused")
    _flush()


def _rest(site):
    """(until, why) while the site rests, else None; a rest of the day's budget that the limit has room for again is ended here."""
    entry = _stored("paused").get(site)
    if not entry or entry[0] <= time.time():
        return None
    if not guard(_pause_guard(entry[1])):             # a rest of a guard that is off (switched off while it ran, or begun before the guards were switches): forgotten
        _end_rest(site, entry)
        return None
    if BUDGET_REST in entry[1] and _room_again(site):  # (the daily limits are on here: with them off the guard check above ended it)
        _end_rest(site, entry)
        log.info("%s: the rest ends, the day's limit has room again (%d of %d requests)", site, _stored("spent").get(site, [0, 0])[1], day_limit(site))
        return None
    return entry


def paused(url):
    """(until, why) while a site is paused, else None."""
    return _rest(site_of(url))


def pauses():
    """The pauses now running, for the window: [{site, name, until (Unix time), why}]."""
    return [{"site": s, "name": name_of(s), "until": e[0], "why": e[1]}
            for s, e in ((s, _rest(s)) for s in sorted(_stored("paused"))) if e]


def _stopped(url):
    entry = paused(url)
    if entry:
        raise SlowDown("%s rests until %s: %s" % (name_of(site_of(url)),
                                                  time.strftime("%H:%M", time.localtime(entry[0])), entry[1]))


def _hours(low, high):
    return random.uniform(low, high) * 3600


def spend(url, n=1):
    """Count requests that carried a login; past the day's budget the site rests until tomorrow."""
    site, day = site_of(url), time.strftime("%Y-%m-%d")
    with _lock:
        spent = _stored("spent")
        entry = spent.get(site)
        if not entry or entry[0] != day:
            entry = spent[site] = [day, 0]
        entry[1] += n
        limit = day_limit(site)
        over = bool(limit) and entry[1] >= limit        # (no limit: the count goes on, nothing rests)
        if over or entry[1] % 10 < n:
            _store("spent")
    _flush()
    if over:
        tomorrow = time.mktime(time.strptime(day, "%Y-%m-%d")) + 86400
        pause(url, tomorrow - time.time() + _hours(0.5, 3), "today's %d %s" % (limit, BUDGET_REST))


# ---- what was really asked, and what the sites say about their limits -------------------------------------

MAX_WINDOW = 3600           # seconds: the longest rate-limit window believed (X's are 15 minutes)
MAX_WINDOW_WAIT = 600       # ... and the longest a request waits for one to reopen (Mastodon's and Bluesky's are 5 minutes)
MAX_ENDPOINTS = 40          # kinds of request kept per site and day; the rest is counted together
TALLY_EVERY = 50            # the tally is saved and said in the log every this many requests of a site
_LIMIT_HEADERS = (("X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"),         # Mastodon
                  ("RateLimit-Limit", "RateLimit-Remaining", "RateLimit-Reset"),               # Bluesky
                  ("x-rate-limit-limit", "x-rate-limit-remaining", "x-rate-limit-reset"))      # X's own (gdl_run.py hands them over)
_said, _low, _refusals_said = set(), {}, {}
_windows = {}               # (site, kind of request) -> (left, limit, reset as Unix time, when seen): the last window a site announced


def _endpoint(url):
    """The kind of request, not the one: the path without ids and without the query ('/ajax/user/#/profile/all'). A forum that routes through `index.php?` keeps its route in
    the query, and with the path alone a whole day of it was one kind of request ('/forum/index.php 5894' -- pages, files or what?): the words of the route stay
    ('/forum/index.php?media/full', '/forum/index.php?members/following'), the names and numbers in it do not. A hash goes too: a forum's thumbnails
    ('/data/xfmg/thumbnail/1234/12345-b5b1c0d8...jpg') were each a kind of their own, and after MAX_ENDPOINTS a day's tally was nearly all "(other)"."""
    parts = urllib.parse.urlparse(url)
    path = re.sub(r"(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{8,}|\d{3,}", "#", parts.path or "/")
    route = parts.query.split("&", 1)[0]
    if path.endswith("index.php") and route and "=" not in route:
        words = [w for w in route.strip("/").split("/") if re.fullmatch(r"[a-z][a-z-]{1,24}", w)]
        if words:
            path += "?" + "/".join(words[:3])
    return path[:60]


def _lane_text(site):
    """What the log says of the lane a forum is read on, or "" -- 'why is it slow' must be answerable from the log. Called under _lock."""
    if site in _fast:
        return "; quiet lane"
    until = _stored("unfriendly").get(site, 0)
    if until > time.time():
        return "; careful lane until %s (the site said a word)" % time.strftime("%H:%M", time.localtime(until))
    if site in _clean:
        return "; careful lane (%d of %d quiet requests to the quiet one)" % (_clean[site], FRIENDLY_AFTER)
    return ""


def _tally_text(site, entry):
    rows = sorted(entry[1].items(), key=lambda kv: -kv[1][0])
    total, refused = sum(r[0] for _, r in rows), sum(r[1] for _, r in rows)
    budget = day_limit(site) if site in BUDGETS else None
    return "requests today on %s: %d%s (%s%s)%s" % (
        name_of(site), total, " of %d allowed" % budget if budget else "",
        ", ".join("%s %d" % (e, r[0]) for e, r in rows[:5]) + (", ..." if len(rows) > 5 else ""),
        "; %d refused" % refused if refused else "", _lane_text(site))


def note(url, endpoint, status=200, n=1):
    """One request really made, tallied per site and kind of request for the day. BUDGETS used to count whatever came by (X: the
    files of a page) and nobody could say what a site was really asked, so no limit could be judged. The tally is kept in the
    settings (a restart does not forget the day) and said in the log every TALLY_EVERY requests -- the one place a user looks, and
    where the sites' limits get measured."""
    site, day = site_of(url), time.strftime("%Y-%m-%d")
    text = ""
    with _lock:
        tally = _stored("tally")
        entry = tally.get(site)
        if not entry or entry[0] != day:
            entry = tally[site] = [day, {}]
        if endpoint not in entry[1] and len(entry[1]) >= MAX_ENDPOINTS:
            endpoint = "(other)"
        row = entry[1].setdefault(endpoint, [0, 0])
        row[0] += n
        if status >= 400:
            row[1] += n
        if sum(r[0] for r in entry[1].values()) % TALLY_EVERY < n:
            _store("tally")
            text = _tally_text(site, entry)
    if text:
        _flush()
        log.info("%s", text)


def usage(site):
    """What the site was asked today: {"used" (counted against the budget), "budget" (the limit as it is set now: Settings > Speed & safety; 0: no limit),
    "kinds": [[endpoint, n, refused], ...]}. Only for a site whose requests are counted at all (a cookie login, a booru's key): the caller knows."""
    day = time.strftime("%Y-%m-%d")
    with _lock:
        spent, tally = _stored("spent").get(site), _stored("tally").get(site)
    return {"used": spent[1] if spent and spent[0] == day else 0, "budget": day_limit(site),
            "kinds": [[e, r[0], r[1]] for e, r in sorted(tally[1].items(), key=lambda kv: -kv[1][0])[:8]]
            if tally and tally[0] == day else []}


def announce(url, headers, name=""):
    """The limit a site says it has. Their own headers are the only measurement there is for these endpoints: told once a day per
    host (and per kind of request where a site has several, X), and a warning when little is left of the window."""
    for names in _LIMIT_HEADERS:
        limit, left = headers.get(names[0]), headers.get(names[1])
        if limit and left and str(limit).isdigit() and str(left).isdigit():
            break
    else:
        return
    limit, left, host = int(limit), int(left), (urllib.parse.urlparse(url).hostname or "")
    key, now = (host, name), time.time()
    reset = _as_time(headers.get(names[2]))
    at = time.strftime("%H:%M", time.localtime(reset)) if reset else headers.get(names[2]) or "?"     # (X's raw "1797519726" said nothing)
    with _lock:
        if reset:
            _windows[(site_of(url), name)] = (left, limit, reset, now)
        first = (key, time.strftime("%Y-%m-%d")) not in _said
        _said.add((key, time.strftime("%Y-%m-%d")))
        warn = left <= max(3, limit // 20) and now - _low.get(key, 0) > 600
        if warn:
            _low[key] = now
    where = "%s%s" % (host, " " + name if name else "")
    if first:
        log.info("%s says it allows %d requests per window (%d left, resets at %s%s)", where, limit, left,
                 at, ", policy " + headers["RateLimit-Policy"] if headers.get("RateLimit-Policy") else "")
    if warn:
        log.warning("%s: only %d of %d requests are left in this window (resets at %s)", where, left, limit, at)
    # A kind of request with its own small window (X's timelines: 50 in a quarter of an hour) is left alone BEFORE it is empty: the next card is not started
    # (x.pages asks _stopped between its pages), where bursting down to 3 left ended in a 429 and a rest of 101 minutes -- the account's reputation, not just the hour.
    if guard("windows") and name and limit <= 200 and left <= max(6, limit // 8) and reset and reset > now and not paused(url):
        pause(url, min(reset - now, MAX_WINDOW) + random.uniform(30, 120),
              "its rate-limit window is nearly used up (%d of %d left for %s); it reopens then" % (left, limit, name))


def _as_time(value):
    """A reset header as Unix time: X gives seconds since the epoch (a value that large is milliseconds), Mastodon a date.
    None when it is neither, or not a finite time."""
    try:
        text = str(value).strip()
        when = float(text) if text.replace(".", "", 1).isdigit() else datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None
    when = when / 1000 if when > 1e11 else when
    return when if 0 < when < 4e9 else None


def window_wait(url):
    """Seconds until the window a site announced reopens, when its last answers said little was left of it -- else None. gallery-dl
    stops X's listing by itself below six requests (`ratelimit: abort`) before X refuses anything: the window is what to wait for,
    not a random hour or two."""
    if not guard("windows"):
        return None
    site, now = site_of(url), time.time()
    with _lock:
        waits = [reset - now for (s, _), (left, limit, reset, seen) in _windows.items()
                 if s == site and left <= max(5, limit // 20) and now - seen < 1200 and 0 < reset - now <= MAX_WINDOW]
    return max(waits) if waits else None             # (a window longer than X's quarter of an hour is not believed: a skewed clock, another unit)


@contextlib.contextmanager
def guess(on=True):
    """A request whose endpoint is a guess (written from a page's requests, never run against a real login: Patreon's follow
    lists): a 403 on it says nothing about the login and is not counted as a refused one -- three of them paused Patreon for hours
    although the cookie was fine. A 401, a bot check's page and a 429 are still what they are."""
    before = getattr(_local, "guess", False)
    _local.guess = before or on
    try:
        yield
    finally:
        _local.guess = before


def _sample(resp, size=4000):
    """The start of an error answer (small ones only: a refusal is never a big file)."""
    try:
        if int(resp.headers.get("Content-Length") or 0) > 200000:
            return ""
        return resp.text[:size]
    except Exception:
        return ""


def _describe(resp):
    """What a refusal looked like, in a few words and nothing that is the account's: the kind of answer, who sent it, the title of an
    HTML page or the code of a JSON error. 'refused access (403)' said nothing about whether it was a password, a bot check or a block."""
    bits = [(resp.headers.get("Content-Type") or "no type").split(";")[0].strip()]
    if resp.headers.get("Server"):
        bits.append("server " + resp.headers["Server"][:20])
    if resp.headers.get("cf-ray"):
        bits.append("cf-ray")
    if resp.headers.get("cf-mitigated"):
        bits.append("cf-mitigated " + resp.headers["cf-mitigated"][:20])
    text = _sample(resp)
    if "json" in bits[0]:
        try:
            error = (resp.json().get("errors") or [{}])[0]
            bits.append("error " + str(error.get("code_name") or error.get("code") or error.get("title") or "?")[:40])
        except Exception:
            pass
    else:
        title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
        if title:
            bits.append('title "%s"' % " ".join(title.group(1).split())[:50])
    return ", ".join(bits)


# What a block page of Cloudflare's says (its challenge and its error pages); the big login sites answer their API in JSON.
_BLOCK_WORDS = ("just a moment", "attention required", "checking your browser", "cf-chl", "challenge-platform")


def _bot_page(url, resp):
    """Whether a 403 is a bot check's page rather than a refused login. A password problem answers in JSON; an HTML page from behind
    Cloudflare is its block. (A forum's 403 is an HTML page too -- 'you may not view this' -- so the Server header alone only counts
    for the big sites, whose API is never HTML.)"""
    if "html" not in (resp.headers.get("Content-Type") or "").lower():
        return False
    if any(w in _sample(resp).lower() for w in _BLOCK_WORDS):
        return True
    if getattr(_local, "guess", False):               # a guessed endpoint: only the page's own words, not the Server header
        return False
    return site_of(url) in BUDGETS and ("cloudflare" in (resp.headers.get("Server") or "").lower() or bool(resp.headers.get("cf-ray")))


def _forum_page(resp):
    """Whether a 403 is a forum's own page (XenForo's "Oops! We ran into some problems": this member may not view that page) and not a guard's bare 403 or a block
    page. It is about THAT page, as a refused file is about that file: one such page -- a member's profile, read for a picture -- put a whole forum on the careful lane
    for a day, and its files were read one at a time, eight seconds apart (the user's log of 2026-11-28)."""
    if "html" not in (resp.headers.get("Content-Type") or "").lower():
        return False
    text = _sample(resp)
    return 'id="XF"' in text or 'id="XenForo"' in text


def _say_refusal(url, resp):
    """What a refused request looked like, once per site and kind of request every ten minutes."""
    key = (site_of(url), _endpoint(url), resp.status_code)
    now = time.time()
    with _lock:
        if now - _refusals_said.get(key, 0) < 600:
            return
        _refusals_said[key] = now
    sent = (getattr(resp, "request", None) is not None and resp.request.headers.get("Cookie")) or ""
    names = sorted({c.split("=", 1)[0].strip() for c in sent.split(";") if c.strip()})          # (names only, never a value)
    agent = "Sourcerer's own" if not getattr(resp, "request", None) or resp.request.headers.get("User-Agent") == config.USER_AGENT else "the login window's"
    log.warning("%s answered %d on %s: %s; cookies sent: %s; User-Agent: %s", urllib.parse.urlparse(url).hostname, resp.status_code, key[1], _describe(resp),
                ", ".join(names) or "none", agent)


_refused = {}               # site -> [pages, lists and API calls refused in a row, since, the files refused in a row]


def _renewed(url):
    fn = RENEWERS.get((urllib.parse.urlparse(url).hostname or "").lower())
    if not fn:
        return None
    try:
        return fn(url)
    except SlowDown:
        raise
    except Exception as e:                        # (the refusal stands, and says what it said)
        log.info("a new link for %s: %s", urllib.parse.urlparse(url).hostname, reason(e))
        return None


_SIGNING = ("expires", "signature", "key-pair-id")


def _unsigned(url):
    """The address without a signed link's signature: a new signature is the same file. The rest of the query stays -- a forum that routes through
    `index.php?attachments/12/` names its file THERE, and cutting the query would make every file of it one."""
    base, sep, query = url.partition("?")
    if not sep:
        return url
    keep = [part for part in query.split("&") if part.split("=", 1)[0].lower() not in _SIGNING]
    return base + ("?" + "&".join(keep) if keep else "")


def _refusal(url, ok, file=False):
    """A login refused again and again (401/403) is not asked further for a while.

    A refused *file* is about that file -- a post in a section the account may not see, another member's attachment -- not about the
    login, which a page or a list judges. A forum's attachments are numbered one after the other, so three attachments of one post
    behind a permission came in a row, and "it refused the login three times in a row" rested the forum for hours while the login
    worked (2026-11-03). A file counts once however often it is asked for, and it takes FILE_REFUSALS different ones in a row; a
    page, a list or an API call still takes three."""
    site = site_of(url)
    with _lock:
        if ok:
            _refused.pop(site, None)
            return
        now = time.time()
        pages, since, files = _refused.get(site, [0, now, set()])
        if now - since > 900:
            pages, since, files = 0, now, set()
        if file:
            files.add(_unsigned(url))               # (a signed link is the same file with every new signature)
        else:
            pages += 1
        _refused[site] = [pages, since, files]
        why = ("it refused the login three times in a row" if pages >= 3 else
               "it refused %d files in a row" % len(files) if len(files) >= FILE_REFUSALS else "")
    if why:
        pause(url, _hours(2, 4), why)


def _carries_login(url, headers=None, params=None):
    """True for a request that carries a cookie login or a booru's key (the careful lane: one at a time, LOGIN_PACE apart,
    reading breaks, a daily budget -- what an account gets banned for); "token" for one that only carries a
    token (Mastodon, Bluesky): TOKEN_PACE apart, nothing more; False for none."""
    # (a Cookie of the caller's own: a cookies.txt asked about before it is kept is a login all the same)
    if accounts.headers_for(url) or any(k.lower() == "cookie" for k in (headers or {})) or \
            (params and any(k in params for k in ("api_key", "login"))):
        return True
    return "token" if any(k.lower() == "authorization" for k in (headers or {})) else False

# Extensions for the content types sites actually send, so a file whose URL
# has none (Mastodon's ".../original", Bluesky's getBlob) still opens properly.
_EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif",
        "image/webp": ".webp", "image/avif": ".avif", "image/heic": ".heic",
        "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov",
        "audio/mpeg": ".mp3", "audio/ogg": ".ogg", "audio/mp4": ".m4a"}


def configure(speed=None, tune=None, limits=None, guards=None):
    with _lock:
        if limits is not None:
            _limits["limits"] = bool(limits)
        if guards is not None:
            _limits["guards"] = clean_guards(guards)
        if speed in PROFILES:
            _limits["speed"] = speed
        if tune is not None:
            _limits["tune"] = clean_tune(tune, _limits["speed"])
        elif speed in PROFILES:
            _limits["tune"] = clean_tune(_limits["tune"], _limits["speed"])
        _limits["row"] = _row(_limits["speed"], _limits["tune"])


def apply_settings():
    """What Settings say about speed, taken from the database: at the start, when they are saved and when a sync begins."""
    from . import db
    try:
        tune = json.loads(db.get_setting("speed_tune") or "{}")
    except ValueError:
        tune = {}
    configure(speed=db.get_setting("speed"), tune=tune if isinstance(tune, dict) else {}, limits=db.get_setting("day_limits") == "1", guards=stored_guards())


def _tls13():
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    return ctx


_CTX = _tls13()             # one for every session: building one loads the system's certificates, ~6 ms per thread's session


class _Tls13(HTTPAdapter):
    """Python's default TLS context, TLS 1.3 only. baraag.net answered 403
    and VerticalScope's forums 409 (or nothing) to urllib3's handshake, while
    this one, curl's and a browser's passed -- with the same honest headers."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = _CTX
        return super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, *args, **kwargs):
        kwargs["ssl_context"] = _CTX
        return super().proxy_manager_for(*args, **kwargs)


# Hosts (host[:port], as requests sends it) without TLS 1.3 get the usual
# handshake. They refuse 1.3 with an alert (gelbooru.com) or simply hang up
# (Amazon's older load balancers). An alert is proof at once, a hang-up only
# the second time: once may be a passing fault, and the fallback is the very
# handshake the bot checks refuse.
_OLD_TLS = set()
_hung_up = {}
_NO_TLS13 = ("PROTOCOL_VERSION", "UNSUPPORTED_PROTOCOL", "WRONG_VERSION_NUMBER", "NO_PROTOCOLS_AVAILABLE")


def _origin(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme, p.hostname, p.port or (443 if p.scheme == "https" else 80)


class _Session(requests.Session):
    """requests drops a Cookie header of our own on every redirect, the same host's too, and builds the
    next hop's from its jar -- which holds none of a login that goes as a header (see _get). A forum
    that answers /forum/ with a 301 to /forum/index.php, and a bot check that challenges a request
    without cookies, then saw a visitor on the second hop: the login looked expired seconds after it was
    made. The header goes along again to the same place (scheme, host and port), and to no other."""

    def rebuild_auth(self, prepared_request, response):
        super().rebuild_auth(prepared_request, response)
        sent = response.request.headers.get("Cookie")
        if not sent or _origin(response.request.url) != _origin(prepared_request.url):
            return
        mine = {c.split("=", 1)[0].strip() for c in sent.split(";")}
        # What the answers set meanwhile (the jar's header) stays, unless it is a login cookie's name.
        extra = [c.strip() for c in (prepared_request.headers.get("Cookie") or "").split(";")
                 if c.strip() and c.split("=", 1)[0].strip() not in mine]
        prepared_request.headers["Cookie"] = "; ".join([sent] + extra)


def _session():
    s = getattr(_local, "session", None)
    if s is None:
        s = _local.session = _Session()
        s.headers["User-Agent"] = config.USER_AGENT
        s.mount("https://", _Tls13())
    for netloc in list(_OLD_TLS):
        if "https://%s/" % netloc not in s.adapters:
            s.mount("https://%s/" % netloc, HTTPAdapter())     # the longer prefix wins
    return s


_shared = None
_shared_lock = threading.Lock()


def _picture_session():
    """One session for every gallery picture, kept for good. A request of the page runs on a
    thread of its own, so _session() would build a fresh one -- a new TLS context and a new
    handshake -- for each of sixty thumbnails, and that was most of the wait. It takes no
    cookies: what a login needs goes per request (_get), and nothing leaks between hosts."""
    global _shared
    with _shared_lock:
        if _shared is None:
            s = _shared = requests.Session()
            s.headers["User-Agent"] = config.USER_AGENT
            s.cookies.set_policy(http.cookiejar.DefaultCookiePolicy(allowed_domains=[]))
            s.mount("https://", _Tls13(pool_connections=32, pool_maxsize=32))      # (a connection per picture of a host's lane at once)
        for netloc in list(_OLD_TLS):
            if "https://%s/" % netloc not in _shared.adapters:
                _shared.mount("https://%s/" % netloc, HTTPAdapter(pool_connections=4, pool_maxsize=32))
        return _shared


def _lacks_tls13(e, session):
    """Whether a failed handshake shows that its server -- the request's own or
    a redirect's -- speaks no TLS 1.3. Judged by what this attempt used: a
    thread that tried 1.3 while another one found out is not a second failure."""
    url = e.request.url if getattr(e, "request", None) is not None else ""
    netloc = urllib.parse.urlparse(url).netloc.lower()
    if not netloc or "CERTIFICATE" in str(e) or not isinstance(session.get_adapter(url), _Tls13):
        return False
    with _lock:
        if netloc not in _OLD_TLS:
            _hung_up[netloc] = _hung_up.get(netloc, 0) + 1
            if not any(m in str(e) for m in _NO_TLS13) and _hung_up[netloc] < 2:
                return False
            _OLD_TLS.add(netloc)
            log.info("%s speaks no TLS 1.3; using TLS 1.2 there", netloc)
    return True


class _Polite:
    """At most per_host requests to one host at a time, pace seconds apart --
    one at a time and LOGIN_PACE apart for requests carrying a login, timed
    from the end of the last one, with a reading break now and then."""

    def __init__(self, url, login=False, first=False, preview=False, browse=False, bulk=False):
        # first: somebody is waiting for this one -- a gallery's large view, or a download they
        # asked for (interactive()). It goes ahead of what can wait and takes no reading break.
        # browse: a picture somebody is looking at, from a site that wants the login; bulk: a file download of one (both: PROFILES).
        self.token = login == "token"
        self.url, self.login = url, login is True
        self.first = first or bool(getattr(_local, "interactive", 0))
        self.preview = preview and not login
        self.browse, self.bulk = browse and self.login, bulk and self.login
        self.host = urllib.parse.urlparse(url).hostname or ""
        one = next((d for d in ONE_LANE if self.host.endswith(d) and self.host != "img" + d), None)
        if one:
            self.host, self.preview = one, False

    def __enter__(self):
        _stopped(self.url)
        if self.bulk:
            _keep_for_browse(self.url, self.first)      # (a file download: the last part of the day's budget is for Browse)
        own = _own(self.host)
        with _lock:
            speed = profile()
            limit, pace = min(speed["per_host"], own[0]), max(speed["pause"], own[1])
            every, rest = None, None
            own_lane = guard("lane")
            self.jitter = JITTER if own_lane else (1.0, 1.0)
            if self.browse:                      # a browser's way; the host's own limits still hold
                # (not the level's `pause`: 'normal' kept a tenth of a second between two pictures, so a forum's grid came at ten a second at
                # most, whatever "six at once and no pause" promised -- a grid of sixty took six seconds on a forum that answers at once)
                limit, pace = min(speed["browse"][0], limit), max(speed["browse"][1], own[1])
            elif self.login and not own_lane:
                # No lane of its own (Settings > Speed & safety > guards): a login's requests go like any other site's, at the sliders' pace -- a page every `pace`
                # seconds, a file every `files`, as many at once as the level says -- with no jitter and no reading break.
                limit = max(1, min(int(speed.get("login_files") or 1) if self.bulk else speed["per_host"], own[0]))
                # (a quiet forum's earned page a second holds here too: with the guard off its pages stayed at `pace` while the log said "a page a second now")
                page = min(FORUM_PACE, speed["pace"]) if site_of(self.url) in _fast else speed["pace"]
                pace = max(pace, speed["files"] if self.bulk else page)
            elif self.login:                     # Settings can make this gentler, never faster
                base, every, rest = _rhythm(self.url, self.bulk)
                limit, pace = 1, max(pace, base)
                if self.bulk and every and pace > base:
                    # A host that keeps a slower pace of its own (Fanbox's, Fantia's file hosts) rests after as many files as take the same TIME: the
                    # level's count is for the pace the level goes at, and at 0.6 s a start 150-300 files would be minutes without a rest.
                    every = (max(1, round(every[0] * base / pace)), max(1, round(every[1] * base / pace)))
                if self.bulk and _calm(self.url):
                    # A file is a file, not a page or a list (what an account is flagged for): several at once, a new one started every `pace`
                    # seconds, the way a browser opens its connections to a site. A touchy host keeps its own limit; a site that said a
                    # word is read one file at a time (_calm).
                    limit = max(1, min(int(speed.get("login_files") or 1), own[0]))
            elif self.token and own_lane:
                limit, pace = 1, max(pace, TOKEN_PACE if not self.first else 0.3)
            elif self.preview:
                limit, pace = speed["preview"]
            if self.login and not self.browse and self.first:   # somebody waits: the gap of a person browsing, not of a scan
                pace = max(speed["pause"], min(own[1], speed["look"]), speed["look"] / 2)
            lane = (self.host, self.login, self.preview, self.token, self.browse, self.bulk)
            entry = _hosts.get(lane)
            if entry is None or entry["limit"] != limit:
                # (a new limit keeps the old lane's times: a site that just said a word got its next request at once, with no gap at all)
                entry = _hosts[lane] = {
                    "sem": threading.BoundedSemaphore(limit), "limit": limit, "start": entry["start"] if entry else 0.0, "end": entry["end"] if entry else 0.0,
                    "count": 0, "break": random.randint(*(every or READ_EVERY)), "first": 0}
            self.entry = entry
            if self.first:
                entry["first"] += 1
        # A request somebody is looking at (the gallery's large view) goes before
        # those that can wait (the grid's pictures) -- the same slots, not more.
        while not self.first and entry["first"]:
            time.sleep(0.05)
        try:
            entry["sem"].acquire()
        finally:
            if self.first:
                with _lock:
                    entry["first"] -= 1
        try:
            with _lock:
                # One at a time: the gap runs from the end of the last request,
                # so a slow answer does not eat it.
                at = (entry["end"] if self.login and not self.browse and limit == 1 else entry["start"]) + pace * random.uniform(*self.jitter)
                reading_break = 0.0                  # (not "pause": that is the module's function to rest a site)
                if every and rest:                   # (a login's request; none on 'fast', and none for a picture somebody looks at)
                    entry["count"] += 1
                    if entry["count"] >= entry["break"] and not self.first:
                        entry["count"], entry["break"] = 0, random.randint(*every)
                        reading_break = random.uniform(*rest)
                now = time.monotonic()
                entry["start"] = max(at + reading_break, now)
            if at > now:
                time.sleep(at - now)
            # The reading break is slept holding the lane's only slot: somebody who opens the artist meanwhile
            # (first) must not wait a minute for it. It ends as soon as one waits; the gap above stays.
            end = time.monotonic() + reading_break
            while time.monotonic() < end and not entry["first"]:
                time.sleep(0.2)
            _stopped(self.url)                   # a pause may have begun meanwhile
        except BaseException:
            entry["sem"].release()
            raise
        return self

    def __exit__(self, *exc):
        self.entry["end"] = time.monotonic()
        self.entry["sem"].release()


def waiting():
    """True inside interactive(): somebody is waiting for what this thread asks."""
    return bool(getattr(_local, "interactive", 0))


@contextlib.contextmanager
def interactive(alone=False):
    """Requests made while somebody waits for the answer (a download asked for in the
    gallery): ahead of those that can wait in a site's lane, and without the reading break
    a login lane takes now and then. The gaps between requests stay: they are the site's.
    alone: the listing is the only source of the gallery, so nobody sets the times of its posts
    against another source's (see sole())."""
    _local.interactive = getattr(_local, "interactive", 0) + 1
    _local.sole = getattr(_local, "sole", 0) + bool(alone)
    try:
        yield
    finally:
        _local.interactive -= 1
        _local.sole -= bool(alone)


def sole():
    """True inside interactive(alone=True): the posts of this listing are only ever ordered among themselves, which their
    own order does -- a time that costs a request per post (a forum's) is not worth asking for."""
    return bool(getattr(_local, "sole", 0))


@contextlib.contextmanager
def watching(fn):
    """fn(done, total) hears every chunk of the files this thread downloads (total 0: the site did not say) --
    the gallery's ring round a tile's download button."""
    before = getattr(_local, "watch", None)
    _local.watch = fn
    try:
        yield
    finally:
        _local.watch = before


def _own(host):
    """A host's own limits: its HOSTS entry, or its domain's (".twimg.com"); none with the guard off."""
    if not guard("hosts"):
        return (99, 0)
    if host in HOSTS:
        return HOSTS[host]
    parts = host.split(".")
    for i in range(1, len(parts) - 1):
        if "." + ".".join(parts[i:]) in HOSTS:
            return HOSTS["." + ".".join(parts[i:])]
    return (99, 0)


def _retry_after(resp):
    """Seconds a site asks to wait: Retry-After (seconds or a date), Patreon's
    body, or Mastodon's X-RateLimit-Reset (a time). None when it says nothing."""
    value = (resp.headers.get("Retry-After") or "").strip()
    if value.isdigit():
        return int(value)
    if value:
        try:
            return max(0.0, email.utils.parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError):
            pass
    try:
        return int(resp.json()["errors"][0]["retry_after_seconds"])
    except Exception:
        pass
    when = _as_time(resp.headers.get("X-RateLimit-Reset"))
    return max(0.0, when - time.time()) if when else None


def _keep_cookies(resp):
    """What the answers (the redirects' too) set for the cookie login the request carried goes into the login, as a browser keeps it
    (accounts.absorb). The session's jar caught them before and they went nowhere: the login's header is all a login request sends."""
    try:
        for r in list(resp.history) + [resp]:
            got = [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path, "expires": str(c.expires or "")} for c in r.cookies]
            if got:
                accounts.absorb(r.url, got)
    except Exception as e:                # (never the request's undoing; never a cookie's value in the log)
        log.warning("cookies of %s not kept: %s", urllib.parse.urlparse(resp.url or "").hostname, e.__class__.__name__)


def _get(url, params=None, stream=False, headers=None, method="GET", data=None, json=None, tries=None,
         pooled=False, file=False):
    """A response, retrying what passes with time. The caller holds _Polite(url). `file`: a picture or a download -- a 403 on it is
    about that file, not about the login (_refusal).

    A site the user logged in to gets what proves the login (accounts.py) --
    per request, never in the shared session, so it reaches no other host.
    Cookies go as a Cookie header of their own: requests' cookies= is sent in
    addition to what the session caught from earlier answers, and pixiv read
    its guest PHPSESSID from there first, so a logged-in sync silently ran as
    a guest. A POST (a login's token) is sent once, never repeated.

    A stop is never argued with: a bot check, a 409, a 429 on pixiv or on a
    login, a wait longer than CAP -- the site is paused and SlowDown raised.
    """
    lane = _carries_login(url, headers, params)
    login = lane is True
    own = accounts.headers_for(url)
    headers = dict(own, **(headers or {}))
    keep = bool(own.get("Cookie")) and headers.get("Cookie") == own["Cookie"]     # (a cookies.txt asked about before it is kept: not the saved login's)
    host = urllib.parse.urlparse(url).hostname or ""
    tries = tries or (RETRIES if method == "GET" else 1)
    attempt = handshakes = 0
    renewed = False
    while attempt < tries:
        session = _picture_session() if pooled else _session()
        if lane:
            # A site that announced its window nearly used up (Mastodon: 300 requests in 5 minutes, and a look of ours is two requests at
            # one a second -- the log of 2026-10-23 had 250 in six minutes): wait for the window to reopen instead of running into a 429.
            wait = window_wait(url)                  # (None with the windows guard off)
            if wait:
                log.info("%s: its rate-limit window is nearly used up; waiting %d s for it to reopen", host, wait + 1)
                time.sleep(min(wait, MAX_WINDOW_WAIT) + random.uniform(0.5, 3))
        if login:
            spend(url)
        try:
            resp = session.request(method, url, params=params, stream=stream, timeout=TIMEOUT,
                                   headers=headers, data=data, json=json)
            if keep:
                _keep_cookies(resp)
            code = resp.status_code
            if code == 403 and file and not renewed:
                fresh = _renewed(url)
                if fresh and fresh != url:
                    renewed = True
                    resp.close()
                    url = fresh
                    continue                      # the same attempt again, with the new link
            if lane:                              # a login's or a token's request: tallied, and the limit it announces is read
                note(url, _endpoint(url), code)
                announce(url, resp.headers)
            if code in GATEWAY:
                try:
                    gateway(url, code)            # the second in a row and the site is down: it rests, nobody waits out its Retry-After
                except SlowDown:
                    resp.close()
                    raise
            elif code < 500:
                _down.pop(site_of(url), None)     # an answer that is no gateway's: whatever was wrong is over
            if login and code == 403:
                if _bot_page(url, resp):          # Cloudflare's block page: not a password problem, and not for three tries
                    why = _describe(resp)
                    resp.close()
                    log.warning("%s answered 403 with a bot check page (%s)", host, why)
                    accounts.pass_ran_out(url)
                    stop(url, _hours(*BOT_REST), "it showed a bot check", "%s showed a bot check; Sourcerer leaves it alone for some hours" % host)
                _say_refusal(url, resp)
            if resp.headers.get("cf-mitigated") == "challenge":
                resp.close()
                accounts.pass_ran_out(url)
                stop(url, _hours(6, 12), "it showed a bot check", "%s showed a bot check; Sourcerer leaves it alone for some hours" % host)
            if code == 409 or "is_suspected_bot" in resp.headers.get("Set-Cookie", ""):
                pause(url, _hours(6, 12), "it took Sourcerer for a bot")
                resp.raise_for_status()
            # A 503 that stays after the retries: with a single try (a gallery picture) one
            # transient 503 says nothing, and resting a whole site for it would stop its syncs.
            if code == 429 or (code == 503 and tries > 1 and attempt == tries - 1):
                wait = _retry_after(resp)
                if guard("rests") and (host in STOP_HOSTS or login or attempt == tries - 1 or (wait or 0) > CAP):
                    resp.close()
                    stop(url, (wait or (_hours(6, 12) if host in STOP_HOSTS else _hours(1, 3))) * random.uniform(1.05, 1.3), "it asked Sourcerer to slow down",
                          "%s asked Sourcerer to slow down; it rests for a while" % host)
            if (code == 429 or code >= 500) and attempt < tries - 1:
                wait = _retry_after(resp)
                if (wait or 0) > CAP:               # a maintenance page's "come back in two hours"
                    if guard("rests"):
                        resp.close()
                        stop(url, wait * random.uniform(1.05, 1.3), "it asked Sourcerer to slow down", "%s asked Sourcerer to slow down; it rests for a while" % host)
                    wait = CAP                      # (the guard is off: the longest wait there is, then it asks again)
                resp.close()
                delay = (wait if wait is not None else 5 * 2 ** attempt) * random.uniform(1.0, 1.25)
                log.info("%s answered %s; waiting %ds", host, code, delay)
                time.sleep(delay)
                attempt += 1
                continue
            if login and code in (401, 403):
                if not (code == 403 and getattr(_local, "guess", False)):
                    # A permission on one file, or the forum's own "you may not view this" for one page, is no word about how Sourcerer behaves
                    own = code == 403 and not file and _forum_page(resp)
                    _refusal(url, False, own or (file and code == 403))
                    if not own and not (file and code == 403):
                        _unfriendly(url)
            elif login and code < 400:
                _refusal(url, True)
                _friendly(url)
            resp.raise_for_status()
            return resp
        except (requests.ConnectionError, requests.Timeout) as e:
            if isinstance(e, requests.exceptions.SSLError):
                if "CERTIFICATE" in str(e):          # does not get better by asking again
                    raise
                if _lacks_tls13(e, session):
                    continue                     # the same attempt again, the old way
                if handshakes < 2:               # a failed handshake sent nothing: safe for a POST too
                    handshakes += 1
                    time.sleep(1)
                    continue
            if attempt >= tries - 1:
                raise
            time.sleep(3 * (attempt + 1) * random.uniform(1.0, 1.25))
            attempt += 1
    raise RuntimeError("no answer from %s" % url)


# Matched by its start: errors stored by older versions end differently.
LOGIN_PREFIX = "log in first"
LOGIN = LOGIN_PREFIX + ": Manage Accounts"


def level(e):
    """'warn' when a source works with a catch the user can act on or wait out
    (a login, a bot check, a site asking to slow down), 'error' when it does not."""
    if isinstance(e, SlowDown) or e.__class__.__name__ == "LoginRequired":
        return "warn"
    if isinstance(e, requests.HTTPError) and e.response is not None and \
            e.response.status_code in (401, 429):
        return "warn"
    return "error"


def reason(e):
    """A failed request in a few words, for a card's dot and the activity log."""
    if e.__class__.__name__ == "LoginRequired":
        return LOGIN
    if isinstance(e, SlowDown):
        return str(e)
    if isinstance(e, requests.HTTPError) and e.response is not None:
        code = e.response.status_code
        host = urllib.parse.urlparse(e.response.url or "").hostname or "the site"
        if code == 409 or "is_suspected_bot" in e.response.headers.get("Set-Cookie", ""):
            return "%s took Sourcerer for a bot and refused it (%d)" % (host, code)
        return {401: LOGIN + " (401)", 403: "%s refused access (403)" % host,
                404: "not found (404)", 410: "gone (410)",
                429: "too many requests (429)"}.get(code, "%s answered HTTP %d" % (host, code))
    if isinstance(e, requests.Timeout):
        return "no answer (timeout)"
    if isinstance(e, requests.ConnectionError):
        return "cannot connect"
    return str(e) or e.__class__.__name__


def get_json(url, params=None, headers=None):
    params = {k: v for k, v in (params or {}).items() if v is not None}
    with _Polite(url, _carries_login(url, headers, params)):
        return _get(url, params, headers=headers).json()


def post_read(url, json=None, headers=None, data=None):
    """A POST that only reads (Misskey's whole API is one, PoiPiku's links of a post another): the site's ordinary lane, retried like a GET."""
    with _Polite(url, _carries_login(url, headers)):
        return _get(url, headers=headers, method="POST", json=json, data=data, tries=RETRIES).json()


def get_json_next(url, params=None, headers=None):
    """get_json and the next page's address from the Link header (Mastodon pages by it), or None.
    The address comes from the server: one on another host or without https would be sent the
    login's token, so it is not followed."""
    params = {k: v for k, v in (params or {}).items() if v is not None}
    with _Polite(url, _carries_login(url, headers, params)):
        resp = _get(url, params, headers=headers)
        found = (resp.links.get("next") or {}).get("url")
    here, there = urllib.parse.urlsplit(url), urllib.parse.urlsplit(found or "")
    same_host = there.netloc.lower() == here.netloc.lower()
    if found and there.scheme == "http" and same_host and here.scheme == "https":
        # A server behind a proxy that does not know it is https writes http:// here: the same host, which this request
        # reached over https, is asked over https again -- the list would end after its first page otherwise.
        found, there = "https" + found[4:], there._replace(scheme="https")
    if found and not (there.scheme == "https" and same_host):
        # Another host, or no https: the token must not go there, and a list that ends here is not read to its end.
        raise RuntimeError("the next page of the list is at %s, which Sourcerer does not follow (another host or not https): "
                           "the list is cut short" % (there.scheme + "://" + there.netloc))
    return resp.json(), found


_public = {}                    # (host, port) -> (verdict, until when it is kept): see public_https
PUBLIC_KEPT = 600


def public_https(url):
    """Whether url is an https address that leads out to the internet, not into this machine or its
    network -- for addresses a site hands out (an avatar, an account's home). The name is resolved
    here; a name that does not resolve is let through (a proxy may know it) and so is a redirect.
    A verdict is kept PUBLIC_KEPT seconds per host, not for the run: a hotel's network before its login page
    answers every name with a private address, and a run-long "not public" kept a CDN's pictures away for weeks."""
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or not parts.hostname:
            return False
        key = (parts.hostname, parts.port or 443)
    except ValueError:
        return False
    kept = _public.get(key)
    if kept and kept[1] > time.monotonic():
        return kept[0]
    try:
        verdict = all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global
                      for info in socket.getaddrinfo(key[0], key[1], proto=socket.IPPROTO_TCP))
    except socket.gaierror:
        verdict = True
    except (OSError, ValueError):
        verdict = False
    _public[key] = (verdict, time.monotonic() + PUBLIC_KEPT)
    return verdict


def post_json(url, data=None, json=None, headers=None):
    """A login's request (a token, a session): sent once, the answer as JSON."""
    with _Polite(url, True):
        resp = _get(url, headers=headers, method="POST", data=data, json=json)
        return resp.json() if resp.content.strip() else {}     # Bluesky's deleteSession: nothing


def get_text(url, params=None, headers=None):
    """A page as text, for the sites that have no API (forums)."""
    with _Polite(url, _carries_login(url, headers, params)):
        resp = _get(url, params, headers=headers)
        return resp.text, resp.url


def extension(content_type, url="", fallback=".bin"):
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in _EXT:
        return _EXT[ctype]
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    if 1 < len(ext) <= 5:
        return ext
    return mimetypes.guess_extension(ctype) or fallback


def _disposition_name(header):
    """The file name a server sends along (Content-Disposition), if any."""
    if not header:
        return ""
    m = re.search(r"filename\*\s*=\s*[^']*''([^;]+)", header, re.I)
    if m:
        return urllib.parse.unquote(m.group(1)).strip('" ')
    m = re.search(r'filename\s*=\s*"?([^";]+)"?', header, re.I)
    return m.group(1).strip() if m else ""


class DiskFull(OSError):
    """A download the disk has no room for. full: no other file would fit either; False: only this one is too big for what is left."""

    def __init__(self, text, full=True):
        super().__init__(text)
        self.full = full


def _room(folder, size=0):
    """Raise DiskFull when a file of `size` bytes (0: not known yet) would leave less than DISK_RESERVE free where `folder` is."""
    try:
        disk = shutil.disk_usage(folder)
    except OSError:
        return
    if disk.total and disk.free < size + DISK_RESERVE:             # (total 0: a network drive that does not say)
        full = disk.free < DISK_RESERVE
        raise DiskFull("%d MB free in %s" % (disk.free >> 20, folder) if full else
                       "a file of %d MB does not fit: %d MB free in %s" % (size >> 20, disk.free >> 20, folder), full)


def no_room(e):
    """Whether e says the disk has no room: ours (_room), or the system's own word while a file was written (a quota, a length nobody announced)."""
    return isinstance(e, DiskFull) or isinstance(e, OSError) and (e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))
                                                                  or getattr(e, "winerror", None) in (39, 112))


def download(url, folder, mime_hint="", progress=None, headers=None):
    """Stream url into folder/<random>.part.

    Returns (part_path, sha256, extension, the server's file name or "").
    progress(n) is called with every chunk's size, for the speed shown.
    """
    folder.mkdir(parents=True, exist_ok=True)
    _room(folder)                                # before the site is asked: a full disk would throw away every file it sends
    part = folder / (".%s.part" % os.urandom(6).hex())
    digest = hashlib.sha256()
    # The whole transfer counts against the site's limit, not just its start.
    with _Polite(url, _carries_login(url, headers), bulk=True):
        return _stream(url, part, digest, mime_hint, progress, headers)


def clean_parts(folder, older=3600):
    """What a download that was cut off (the window closed, the power went) left in a folder: its unfinished .part file. Only those untouched for
    `older` seconds -- another download may be writing one."""
    try:
        for part in pathlib.Path(folder).glob(".????????????.part"):
            if time.time() - part.stat().st_mtime > older:
                part.unlink(missing_ok=True)
    except OSError:
        pass


def _rest_of(url, headers, held, total, mark, dropped):
    """The answer that carries a file on from byte `held` after its connection dropped -- or `dropped`, the error that cut it off, when the site does not
    give exactly that: If-Range (mark: the file's ETag or date) makes it send the whole file when it changed since, and two halves of different
    files must never become one."""
    try:
        resp = _get(url, stream=True, file=True, headers=dict(headers or {}, **{"Range": "bytes=%d-" % held, "If-Range": mark, "Accept-Encoding": "identity"}))
    except requests.RequestException:
        raise dropped from None
    span = re.match(r"bytes (\d+)-\d+/(\d+)$", resp.headers.get("Content-Range") or "")
    if resp.status_code != 206 or resp.headers.get("Content-Encoding") or not span or (int(span[1]), int(span[2])) != (held, total):
        resp.close()
        raise dropped
    return resp


def _stream(url, part, digest, mime_hint, progress, headers):
    resp = _get(url, stream=True, headers=headers, file=True)
    try:
        # A web page where a file should be: a hotlink guard or a login wall,
        # never something to keep under a picture's name.
        if (resp.headers.get("Content-Type") or "").startswith("text/html") and \
                not mime_hint.startswith("text/html"):
            raise RuntimeError("%s sent a web page instead of the file" % urllib.parse.urlparse(url).hostname)
        ext = extension(resp.headers.get("Content-Type") or mime_hint, url)
        name = _disposition_name(resp.headers.get("Content-Disposition"))
        watch, done = getattr(_local, "watch", None), 0
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except ValueError:
            total = 0
        _room(part.parent, total)
        whole = total and not resp.headers.get("Content-Encoding")          # (compressed: the length says nothing about the bytes that arrive)
        etag = (resp.headers.get("ETag") or "").strip()
        mark = (etag if etag.startswith('"') else resp.headers.get("Last-Modified")) if whole else None      # (a weak ETag, W/"...", is no promise about bytes)
        written = resumed = 0
        with open(part, "wb") as out:
            while True:
                try:
                    for chunk in resp.iter_content(1 << 16):
                        digest.update(chunk)
                        out.write(chunk)
                        written += len(chunk)
                        if progress:
                            progress(len(chunk))
                        if watch:
                            done += len(chunk)
                            watch(done, total)
                    # A connection that closed early is not a short file: with the length known (and no compression to change it) it is an error, or a
                    # picture cut off in the middle would be kept as the whole one.
                    if whole and written != total:
                        raise requests.exceptions.ChunkedEncodingError("the connection closed after %d of %d bytes" % (written, total))
                    break
                except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as e:
                    if not mark or not 0 < written < total or resumed >= RESUMES:
                        raise
                    resumed += 1
                    resp.close()
                    log.info("%s: the connection dropped after %d of %d bytes, going on from there", urllib.parse.urlparse(url).hostname, written, total)
                    time.sleep(3 * random.uniform(1.0, 1.25))
                    resp = _rest_of(url, headers, written, total, mark, e)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        resp.close()
    return part, digest.hexdigest(), ext, name


_GENERIC = ("", "application/octet-stream", "binary/octet-stream", "application/x-octet-stream", "application/unknown")
_PLAYED = ("video/", "audio/")


class NoPicture(RuntimeError):
    """What was asked for is no picture the grid can show (a page, a zip, a clip where a still was wanted): refused from the first bytes, the rest
    of the body is never read. The gallery's route answers it with a quiet 404."""


def sniff(data):
    """The content type of a picture, a clip or a sound by its first bytes ("" when they say nothing known): a server whose type table does not
    know WebP or WebM answers application/octet-stream, which is no reason to refuse the file."""
    head = bytes(data[:16])
    if head[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if head[:2] == b"BM" and len(head) > 14:
        return "image/bmp"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis"):
            return "image/avif"
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"):
            return "image/heic"                        # no browser engine shows it: said so, not mistaken for a clip
        return "audio/mp4" if brand in (b"M4A ", b"M4B ") else "video/mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if head[:4] == b"OggS":
        return "video/ogg"
    if head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if head[:4] == b"fLaC":
        return "audio/flac"
    return ""


def fetch_picture(url, headers=None, limit=40 << 20, first=False, video_limit=300 << 20, allow_video=True):
    """A picture, a clip or a sound for the gallery, as (content type, bytes): asked for once, no retries -- a preview is not worth asking a
    site twice -- and nothing else is accepted (NoPicture). A generic answer (octet-stream) is judged by its first bytes, which are read before
    anything more: a zip is never downloaded to find out. A picture is held to `limit`, a clip to `video_limit`; `allow_video=False` (a grid
    picture, a profile picture, an icon: callers that want a still) refuses a clip before its body is read, whatever its size."""
    with _Polite(url, _carries_login(url, headers), first, preview=not first, browse=not first):
        resp = _get(url, stream=True, headers=headers, tries=1, pooled=True, file=True)
        try:
            host = urllib.parse.urlparse(url).hostname
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if not ctype.startswith(("image/",) + _PLAYED) and ctype not in _GENERIC:
                raise NoPicture("%s sent no picture" % host)
            head = b""
            if ctype in _GENERIC:
                head = resp.raw.read(32, decode_content=True)
                ctype = sniff(head)
                if not ctype:
                    raise NoPicture("%s sent no picture" % host)
            played = ctype.startswith(_PLAYED)
            if played and not allow_video:
                raise NoPicture("%s sent a clip, not a picture" % host)
            cap = video_limit if played else limit
            data = head + resp.raw.read(cap + 1 - len(head), decode_content=True)
        finally:
            resp.close()
    if len(data) > cap:
        raise ValueError("file too large")
    return ctype, data


def fetch_bytes(url, limit=10 << 20, headers=None):
    """A small file (a profile picture) as bytes."""
    with _Polite(url, _carries_login(url, headers)):
        resp = _get(url, stream=True, headers=headers, file=True)
        try:
            data = resp.raw.read(limit + 1, decode_content=True)
        finally:
            resp.close()
    if len(data) > limit:
        raise ValueError("file too large")
    return data
