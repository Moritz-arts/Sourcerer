"""X (Twitter). A profile's media timeline needs a logged-in account: log in
under Manage Accounts. Listing goes through gallery-dl (_gdl.py), which
keeps up with X's ever-changing web API; the files -- pbs.twimg.com at
name=orig, the highest-bitrate video -- need no login and are downloaded by
Sourcerer itself.

X locks accounts that read too much too fast. So the listing is paced
(sleep-request, a random gap), a rate limit ends the listing (gallery-dl stops by
itself when X's window is nearly used up, before X refuses anything) and X rests
until that window reopens -- a quarter of an hour; a second stop within two hours
means the pace is too much and X rests an hour or two (waiting it out and going on
is what drains an account), a locked account pauses X for a day or two instead of
being worked around,
a first sync of a long-running account takes at most MAX_NEW files at a
time, and the day's requests -- X's API calls, counted as gallery-dl makes them --
count against net.BUDGETS["x"].
"""
import json
import logging
import random
import threading
import time

import re

from . import _gdl
from .. import accounts, net

log = logging.getLogger(__name__)
KIND = "x"
LABEL = "X"
MAX_NEW = 400
_URL = re.compile(r"^https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})(?=[/?#]|$)", re.I)
# Paths of x.com that are not accounts.
_RESERVED = {"home", "i", "explore", "search", "settings", "notifications", "messages", "compose",
             "intent", "share", "hashtag", "login", "logout", "signup", "tos", "privacy", "jobs"}
OPTIONS = {"sleep-request": "2.0-4.0", "ratelimit": "abort", "locked": "abort",
           "retweets": False, "quoted": False, "text-tweets": False, "videos": True}
# The first page of a gallery takes two or three requests (the account, the timeline); at a scan's
# gap of 2-4 s each, somebody opening an artist waited ten seconds. A person scrolling x.com asks
# as often, so an open gallery reads at about half that gap -- still random, never regular.
OPEN_SLEEP = "1.0-2.0"
WINDOW_AGAIN = 2 * 3600   # a second window-abort within this long rests X for an hour or two, not just until the window reopens
_window_rest = [0.0]      # when X last rested until its window reopened
FOLLOWS_HOURS = 23        # follows.py reads the list of followed accounts at most this often
LOGIN = ("required", "X shows a profile's media only to logged-in accounts.")
FIELDS = {"url": "{_url!j}", "tweet": "{tweet_id!j}", "num": "{num!j}", "key": "{filename!j}",
          "ext": "{extension!j}", "date": '"{date:%Y-%m-%dT%H:%M:%SZ}"', "user": "{author[name]!j}",
          "type": "{type!j}", "w": "{width!j}", "h": "{height!j}"}


def match(url):
    m = _URL.match(url.strip())
    return bool(m) and m.group(1).lower() not in _RESERVED


def _name(url):
    return _URL.match(url.strip()).group(1)


_ids, _ids_lock = None, threading.Lock()       # name (lower case) -> the account's id, kept in the settings (x_ids)


def _remembered(name, new=None):
    """An account's id, kept. A listing by name asks UserByScreenName every time (150 per quarter of an hour, 136 of 350 requests in the log of 2026-11-28); by id
    it asks UserByRestId (500), and the id does not change when the artist renames the account. Only what X itself said (profile) is kept."""
    global _ids
    from .. import db
    key = name.lower()
    with _ids_lock:
        if _ids is None:
            try:
                _ids = json.loads(db.get_setting("x_ids") or "{}")
            except (ValueError, TypeError):
                _ids = {}
            if not isinstance(_ids, dict):
                _ids = {}
        if new and str(new).isdigit() and _ids.get(key) != str(new):
            _ids[key] = str(new)
            db.set_setting("x_ids", json.dumps(_ids))
        return _ids.get(key)


def account_key(url):
    return "x"


def normalize(url):
    return "https://x.com/%s" % _name(url)


def _options():
    options = dict(OPTIONS, cookies=accounts.jar("x", fresh=True))
    if net.waiting():
        options["sleep-request"] = OPEN_SLEEP
    return options


def _run(fn, *args):
    from . import LoginRequired
    try:
        return fn(*args)
    except _gdl.Failed as e:
        text = str(e).lower()
        # An artist who blocked the account or protects their tweets says "...blocked your
        # account" -- not a lock of ours, and not a dead login either: only that source fails.
        if "blocked your account" in text or "tweets are protected" in text:
            raise RuntimeError("X: %s" % str(e).split(":", 1)[-1].strip()) from e
        if "temporarily locked" in text:       # gallery-dl: "Account temporarily locked"
            net.stop("https://x.com", random.uniform(24, 48) * 3600, "X locked the account -- unlock it at x.com in your browser",
                     "X locked the account; Sourcerer leaves X alone for a day or two")
        if e.slow:
            # gallery-dl stops by itself when X's window is nearly used up (below six requests left: "Rate limit exceeded") --
            # X refused nothing. The window says when it reopens (gdl_run.py hands over its headers); a random hour or two only
            # where nothing is known (a challenge).
            wait = net.window_wait("https://x.com") if "rate limit" in text else None
            if wait is not None and time.time() - _window_rest[0] > WINDOW_AGAIN:
                _window_rest[0] = time.time()
                net.pause("https://x.com", wait + random.uniform(30, 120),
                          "its rate-limit window is used up (gallery-dl stopped before X refused); it reopens then")
                raise net.SlowDown("X's rate-limit window is used up; it reopens in %d minutes" % (wait // 60 + 1)) from e
            net.stop("https://x.com", random.uniform(1, 2) * 3600, "X asked Sourcerer to slow down", "X asked Sourcerer to slow down; it rests for a while")
        if e.auth:
            raise LoginRequired("X: log in" + (" again" if accounts.logged_in("x") else "")) from e
        raise


FOLLOW_TIMEOUT = 900     # seconds: a list of thousands, one request per hundred with gallery-dl's gaps
HOME_FILES = 300         # the Following timeline is read as far as this many media files: who posted lately, not the whole list


def _picture(url):
    return "" if not url or "default_profile" in url else url.replace("_normal.", "_400x400.")


def _expanded(u, part):
    ent = u.get("entities") if isinstance(u.get("entities"), dict) else {}
    part = ent.get(part)
    return [x.get("expanded_url") for x in part.get("urls") or [] if isinstance(x, dict)] if isinstance(part, dict) else []


def _mentions(*users):
    """The accounts a bio names: its text and the addresses X expanded from the short links in it."""
    from . import bio_links
    texts = []
    for u in users:
        if not isinstance(u, dict):
            continue
        bio = u.get("profile_bio") if isinstance(u.get("profile_bio"), dict) else {}
        texts += [u.get("description"), bio.get("description")] + _expanded(u, "description") + _expanded(bio, "description")
    return bio_links(texts)


def _website(*users):
    """The accounts the profile's website field names (sources.profile_links): the artist's own word, like pixiv's declared links --
    the bio only names friends as often (`_mentions`). gallery-dl's user has it as `url` (the new profile's `websites.url`), X's own answer
    as `legacy.url` -- a t.co link, expanded under `entities.url` -- or `website` / `websites` in the newer shape."""
    from . import profile_links
    found = []
    for u in users:
        if isinstance(u, dict):
            found += [u.get("url"), u.get("website"), u.get("websites")] + _expanded(u, "url")
    return profile_links([f for f in found if f])


def _followed(messages):
    """The accounts of gallery-dl's list of followed users (messages of type 6, one user each)."""
    out = []
    for m in messages:
        user = m[-1] if m and m[0] == 6 and isinstance(m[-1], dict) else None
        if not user:
            continue
        legacy = user.get("legacy") if isinstance(user.get("legacy"), dict) else {}
        core = user.get("core") if isinstance(user.get("core"), dict) else {}
        name = core.get("screen_name") or legacy.get("screen_name") or user.get("screen_name") or user.get("name")
        if not name or not _URL.match("https://x.com/%s" % name):
            continue
        out.append({"url": "https://x.com/%s" % name,
                    "name": core.get("name") or legacy.get("name") or user.get("nick") or name,
                    "avatar": _picture((user.get("avatar") or {}).get("image_url") or legacy.get("profile_image_url_https") or
                                       user.get("profile_image") or ""),
                    "links": _website(user, legacy),
                    "mentions": _mentions(user, legacy)})
    return out


def _authors(messages, me):
    """The accounts that posted the files of a timeline (type 2 and 3 messages say whose tweet it is), once each."""
    out, seen = [], set()
    for m in messages:
        meta = m[-1] if m and m[0] in (2, 3) and isinstance(m[-1], dict) else {}
        user = meta.get("author") if isinstance(meta.get("author"), dict) else meta.get("user")
        if not isinstance(user, dict):
            continue
        name = user.get("name")
        if not name or name.lower() in seen or str(user.get("id")) == me or not _URL.match("https://x.com/%s" % name):
            continue
        seen.add(name.lower())
        out.append({"url": "https://x.com/%s" % name, "name": user.get("nick") or name,
                    "avatar": _picture(user.get("profile_image") or "")})
    return out


def _who():
    """Whose list it was, from the read that just ended (gdl_run.py asks X for the login's own account): an empty list of an account
    that follows nobody is no fault of Sourcerer's -- it is the wrong account."""
    who = _gdl.LAST.get("account") or {}
    if not who.get("screen_name"):
        return ""
    n = who.get("follows")
    if n == 0:
        return " -- the login is @%s, and X says that account follows nobody: log in under Manage Accounts with the account that follows the artists" % who["screen_name"]
    return " -- the login is @%s, X says it follows %s account%s, but sent none" % (who["screen_name"], n, "" if n == 1 else "s")


def following(key):
    """(list name, pages[, note]) of the accounts the login follows: [{"url", "name", "avatar"}], newest follow first.
    The whole list is gallery-dl's `/id:<number>/following` (the number is the login's own `twid` cookie), printed at the
    end (-j) -- one go, once a day at most (follows.HOURS). When that does not come -- no twid in the saved login, X
    changed the endpoint, an empty answer -- the accounts of the Following timeline (https://x.com/home, what the
    page shows after the login) are taken instead: only those that posted media lately, but never nothing, and the
    note says why the full list is missing."""
    from . import LoginRequired
    jar = accounts.jar("x")
    # Names only, never a value: an `auth_token` or `ct0` that is missing makes gallery-dl read as a guest, which shows no list.
    _gdl.LAST.pop("account", None)                       # whose list this read is: set by the read itself, never by an earlier one
    _gdl.LAST.pop("cut", None)
    given = accounts.jar("x", fresh=True)
    log.info("X follows: the saved login has the cookies %s; gallery-dl gets %s%s", ", ".join(sorted(jar)) or "none",
             ", ".join(sorted(given)) or "none", ("; left out as expired: " + ", ".join(sorted(set(jar) - set(given)))) if set(jar) - set(given) else "")
    twid = jar.get("twid") or ""
    me = re.sub(r"\D", "", twid.rpartition("%3D")[2] or twid.rpartition("=")[2])
    if not _gdl.available():
        raise RuntimeError("X's list needs gallery-dl, which did not install: Settings > Repair")
    problem, note, home = "", "", False
    net._stopped("https://x.com")
    if me:
        try:
            messages = _run(_gdl.info, "https://x.com/id:%s/following" % me, "twitter", _options(), FOLLOW_TIMEOUT, True, True)
            net.spend("https://x.com", max(1, len(messages) // 50))
            out = _followed(messages)
            problem = "" if out else "X's list of followed accounts came back empty" + _who()
            cut = _gdl.LAST.pop("cut", None)
            if out and cut:                                # an error after some accounts: what came is kept, and the look is not "done"
                note = "X's list was cut off after %d accounts (%s: %s) -- the rest comes with the next look" % (
                    cut["n"], cut["error"], cut["message"][:80])
        except (net.SlowDown, LoginRequired):
            raise
        except Exception as e:
            out, problem = [], net.reason(e)
    else:
        out, problem = [], "the saved login has no twid cookie, so X's own account is unknown"
    if not out and (_gdl.LAST.get("account") or {}).get("follows") == 0:
        # An account that follows nobody has no timeline of followed accounts either: asking X for it again is no use, and
        # the next look is the next ordinary one, not four hours away.
        error = RuntimeError(problem)
        error.final = True
        raise error
    if not out:
        try:
            net._stopped("https://x.com")
            messages = _run(_gdl.info, "https://x.com/home", "twitter", dict(_options(), **{"file-range": "1-%d" % HOME_FILES}), FOLLOW_TIMEOUT, False, True)
            net.spend("https://x.com", max(1, len(messages) // 50))
            out = _authors(messages, me)
        except (net.SlowDown, LoginRequired):
            raise
        except Exception as e:
            raise RuntimeError("%s; the Following timeline did not work either: %s" % (problem, net.reason(e))) from e
        if not out:
            raise RuntimeError("%s; the Following timeline showed no account" % problem)
        note = "%s -- the %d accounts of the Following timeline were taken instead (log in to X again if the full list should come)" % (problem, len(out))
        home = True
    yield "home" if home else "", [out[i:i + 100] for i in range(0, len(out), 100)], note


def profile(url, guest=False):
    """Who the account is. X shows this to guests too. guest: asked without the login, whose budget it then does not touch (the pictures of Merge
    sources: as many as the list is long); a limit X puts on guests is no reason for the login to rest either."""
    from . import note_total
    if not _gdl.available():
        raise RuntimeError("X needs gallery-dl, which did not install: Settings > Repair")
    net._stopped("https://x.com")
    try:
        at = "https://x.com/%s/info" % _name(url)
        messages = _gdl.info(at, "twitter", dict(OPTIONS, **{"sleep-request": OPEN_SLEEP})) if guest else _run(_gdl.info, at, "twitter", _options())
    finally:
        if not guest and accounts.logged_in("x"):            # (a profile picture every week per card: a request the budget did not see -- failed ones too)
            net.spend("https://x.com")
            net.note("https://x.com", "UserByScreenName")
    user = next((m[-1] for m in messages if m and m[0] == 2 and isinstance(m[-1], dict)), {})
    _remembered(_name(url), user.get("id"))
    if user.get("media_count") is not None:
        note_total(url, user["media_count"])          # (what X says the account posted with media: the page's "images posted")
    return {"name": user.get("nick") or user.get("name") or _name(url),
            "handle": "@" + (user.get("name") or _name(url)),
            # The default egg is no picture of the artist.
            "avatar": "" if "default_profile" in (user.get("profile_image") or "") else
                      user.get("profile_image") or "",
            "links": _website(user),
            "mentions": _mentions(user)}


def follow(url, on):
    """Follow or unfollow as the login, with the request X's own page sends: gallery-dl's X client makes it after it read the profile
    (gdl_run.py, `follow`). Never run with a login here."""
    if not _gdl.available():
        raise RuntimeError("X needs gallery-dl, which did not install: Settings > Repair")
    messages = _run(lambda: _gdl.info("https://x.com/%s/info" % _name(url), "twitter", dict(_options(), retries=0),
                                       verbose="follow" if on else "unfollow", site="https://x.com"))
    _remembered(_name(url), next((m[-1].get("id") for m in messages if m and m[0] == 2 and isinstance(m[-1], dict)), None))


def pages(url):
    from . import LoginRequired, Media
    if not _gdl.available():
        raise RuntimeError("X needs gallery-dl, which did not install: Settings > Repair")
    if not accounts.logged_in("x"):
        raise LoginRequired("X shows a profile's media only to a logged-in account")
    net._stopped("https://x.com")
    # The requests X is asked count against the day's budget as gallery-dl makes them (its API only: /i/api/), read from its log.
    who = _remembered(_name(url))
    listing = _gdl.items("https://x.com/%s/media" % ("id:" + who if who else _name(url)), "twitter", _options(), FIELDS, site="https://x.com", only="/i/api/")
    while True:
        net._stopped("https://x.com")      # spent or refused meanwhile: gallery-dl cannot see a pause
        try:
            batch = _run(next, listing)
        except StopIteration:
            return
        yield [Media(remote_key="x:%s:%s" % (f["tweet"], f["num"]), url=f["url"],
                     post_url="https://x.com/%s/status/%s" % (f.get("user") or _name(url), f["tweet"]),
                     posted=f.get("date") or "", name="%s_%s" % (f["tweet"], f["num"]),
                     filename="%s.%s" % (f["key"], f["ext"]) if f.get("key") else "",
                     **_previews(f))
               for f in batch]


def _me():
    """The login's own account id, from its twid cookie ("u%3D<id>"), or ""."""
    twid = accounts.jar("x").get("twid") or ""
    return re.sub(r"\D", "", twid.rpartition("%3D")[2] or twid.rpartition("=")[2])


def still_logged_in(key):
    """Whether X takes the login: the first page of a card's X account -- or, with no X card (a login made only for its follows), of the
    login's own account: an expired session read as a guest and said nothing for ever. True / False, None when there is no way to ask."""
    from . import LoginRequired
    from .. import db
    with db.connect() as con:
        url = next((r[0] for r in con.execute("SELECT url FROM sources ORDER BY id") if match(r[0])), None)
    if url:
        who = _remembered(_name(url))
        target = "id:" + who if who else _name(url)
    else:
        me = _me()
        target = "id:" + me if me else ""
    if not target or not _gdl.available():
        return None
    net._stopped("https://x.com")
    listing = _gdl.items("https://x.com/%s/media" % target, "twitter", _options(), FIELDS, site="https://x.com", only="/i/api/")
    try:
        _run(next, listing)
    except StopIteration:
        pass
    except LoginRequired:
        return False
    except net.SlowDown:
        return None                    # busy with another listing, or resting: no answer
    finally:
        listing.close()
    return True


def _previews(f):
    """X's own sizes of a picture (name=small, 680 px; name=large); a video
    plays from its mp4."""
    src = f.get("url") or ""
    if "pbs.twimg.com/media/" in src:
        size = lambda name: re.sub(r"([?&]name=)\w+", r"\g<1>" + name, src) if "name=" in src else \
            src + ("&" if "?" in src else "?") + "name=" + name
        return {"thumb": size("small"), "large": size("large"), "width": f.get("w") or 0, "height": f.get("h") or 0}
    return {"large": src, "video": True, "width": f.get("w") or 0, "height": f.get("h") or 0}
