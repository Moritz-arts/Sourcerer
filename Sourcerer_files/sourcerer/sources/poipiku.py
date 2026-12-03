"""PoiPiku (https://poipiku.com/<id>/): an artist's posts and their pictures.

A visitor sees the 640 px copies the pages show (the original answers 403); the login (a window under Manage Accounts:
the POIPIKU_LK cookie, empty for a visitor) gives the originals and the posts shown to members. Listing goes through
gallery-dl (_gdl.py); the files are downloaded by Sourcerer itself through net.py with the login's cookie.

The site's robots.txt asks for a crawl delay of 5 seconds: a sync spaces gallery-dl's pages by it (a gallery somebody waits for goes faster). A post has no date on
its page, so `posted` stays empty and the order of the listing (newest first) dates the saved files.

An artist can close a post with a password they hand out themselves (a key on the site): gallery-dl opens it only with that password, which Sourcerer keeps per PoiPiku
account (set_password) and gives to every listing of it; what stays closed is counted and said once (_Skips).
"""
import html
import json
import logging
import random
import re
import threading
import time
import urllib.parse

from . import _gdl, kinds
from .. import accounts, net

log = logging.getLogger(__name__)
KIND = "poipiku"
LABEL = "PoiPiku"
HOME = "https://poipiku.com"
LOGIN = ("recommended", "Logged out, PoiPiku shows 640 px copies only; the original pictures and the posts for members need the login.")
# /<id>/, a post (/<id>/<post>.html) or the list page's own address (IllustListPcV.jsp?PG=0&ID=<id>).
_URL = re.compile(r"^https?://(?:www\.)?poipiku\.com/(?:IllustListPcV\.jsp\?(?:[^#]*&)?ID=(\d+)(?=&|#|$)|(\d+)(?=[/?#]|$))", re.I)
OPTIONS = {"sleep-request": "5.0-7.0", "ratelimit": "abort"}        # robots.txt: Crawl-delay 5, kept by every sync
OPEN_SLEEP = "2.5-4.0"      # ... while somebody waits for the page (an artist's gallery): a person clicking through posts. One post is one page: 5-7 s made the first screen two minutes
FIELDS = {"url": "{_url!j}", "post": "{post_id!j}", "num": "{num!j}", "user": "{user_id!j}", "key": "{filename!j}", "ext": "{extension!j}"}
# Only a file on the site's own picture hosts: <host>/<user, nine digits>/<name> (the post's lock and warning icons are on /img/ and /assets/).
# A member's original is a signed CloudFront link (<name>?Expires=...&Signature=...&Key-Pair-Id=...): without the query every logged-in file was dropped.
# img-org.poipiku.com is where a member's originals are served from (poipiku-dl, a downloader of 2020, takes every link of a post's answer that names it): a
# listing of a logged-in account found no file at all when only cdn. and img. were known.
_FILE = re.compile(r"^https://(?:cdn|img|img-org)\.poipiku\.com/(?:user_img\d+/)?\d{9}/[^/?#]+(?:\?[^#\s]*)?$")
_COPY = re.compile(r"^(.+?)\.(\w+)_(?:120|360|640)\.jpg$")            # a rendition: <name>.<ext>_640.jpg, the original is <name>.<ext>


def match(url):
    return bool(_URL.match(url.strip()))


def _id(url):
    m = _URL.match(url.strip())
    return m.group(1) or m.group(2)


def account_key(url):
    return "poipiku"


def normalize(url):
    return "%s/%s/" % (HOME, _id(url))


def profile(url):
    uid = _id(url)
    text, _final = net.get_text(HOME + "/IllustListPcV.jsp", params={"PG": 0, "ID": uid, "KWD": ""})
    name = re.search(r'class="UserInfoUserName">(?:<a[^>]*>)?([^<]+)', text)
    avatar = re.search(r'src="(https://cdn\.poipiku\.com/\d{9}/profile_[^"]+)"', text)
    return {"name": html.unescape(name.group(1)).strip() if name else "PoiPiku " + uid,
            "handle": "poipiku.com/" + uid, "avatar": avatar.group(1) if avatar else ""}


# ---- the accounts a login follows ---------------------------------------------------------------------------------------------------
# PoiPiku has no list of them: "Following" (MyHomePcV.jsp, the tab "quiet follow") is the FEED of their posts, newest first, in the same cards the public
# pages use (<a class="IllustUser" href="/<id>/"><img class="IllustUserThumb" ...><h2 class="IllustUserName">), paged by PG (0-based, a PageBar with a link to the
# next one). So the follows are the authors found in it: whoever posted lately -- an account that follows and has not posted for longer than the feed reaches is
# missing until it posts. Written from the public feeds' markup (NewArrivalPcV.jsp), not seen with a real login.
# A feed is ordered by when the authors POSTED, not by when one followed them: a new follow's last post can be on any page, so the walk never stops at a page of known
# accounts (follows._look: WHOLE_FEED) and there is no minimum between two looks (no FOLLOWS_HOURS: "Refresh follows" right after following somebody must find them). A look is
# up to MAX_FEED_PAGES requests, 5 s apart (robots.txt): minutes, in the background, inside the day's budget.
WHOLE_FEED = True
MAX_FEED_PAGES = 40
_USER = re.compile(r'<a class="IllustUser" href="/(\d+)/">(.*?)</a>', re.S)            # the grid's card (the public pages)
_ITEM = re.compile(r'<div class="IllustItemUser">(.*?)</h2>', re.S)                    # the list's post header (the Following feed: a post, its emoji keyboard, ...)
_UID = re.compile(r'href="/(\d+)/"')
_NAME = re.compile(r'class="IllustUserName">([^<]*)<|class="IllustItemUserName"><a[^>]*>([^<]*)<')
_ALT = re.compile(r'class="IllustUserThumb"[^>]*\balt="([^"]*)"')
_AVATAR = re.compile(r'(?:src="|url\([\'"]?)(https://cdn\.poipiku\.com/\d{9}/profile_[^"\')]+)')    # (the default picture is no avatar: the initials show)
_BAR = re.compile(r'<nav class="PageBar">(.*?)</nav>', re.S)


def _authors(text):
    """The accounts of one feed page, once each, in the order they come: [{"url", "name", "avatar"}]. Two layouts: the grid's cards and the list's post headers."""
    found = list(_USER.findall(text))
    for inner in _ITEM.findall(text):
        uid = _UID.search(inner)
        if uid:
            found.append((uid.group(1), inner))
    out, seen = [], set()
    for uid, inner in found:
        if uid in seen:
            continue
        seen.add(uid)
        name = _NAME.search(inner)
        name = (name.group(1) or name.group(2)) if name else (_ALT.search(inner) or [None, ""])[1]
        avatar = _AVATAR.search(inner)
        out.append({"url": "%s/%s/" % (HOME, uid), "name": html.unescape(name or "").strip(), "avatar": avatar.group(1) if avatar else ""})
    return out


_LOGIN_PAGE = re.compile(r'class="LoginFormInfoMsg"|class="LoginItem"|<title>\s*ログイン')


def still_logged_in(key):
    """Whether PoiPiku takes the login: its Following feed shows a member the feed and a visitor, at the same address, the login page
    (seen as a visitor, 2026-12-03: title ログイン, the login form's own classes). A login that ran out stayed green for ever, and every sync
    after it downloaded the 640 px copies a visitor sees -- under the keys of the originals, so they were never replaced. None when the page
    says neither (a markup nobody has seen: no verdict rather than a wrong red dot)."""
    text, _final = net.get_text(HOME + "/MyHomePcV.jsp")
    if _LOGIN_PAGE.search(text):
        return False
    if _authors(text) or "PageBar" in text:
        return True
    return None


def following(key):
    """(list name, pages) of the accounts in the login's Following feed. A feed that shows the login page is an expired login (it says so);
    one with no post at all is a login that follows nobody, or nobody who posted: an empty list, no error."""
    def pages():
        seen, last = set(), 0
        for page in range(MAX_FEED_PAGES):
            net._stopped(HOME)
            text, _final = net.get_text(HOME + "/MyHomePcV.jsp", params={"PG": page})
            fresh = [a for a in _authors(text) if a["url"] not in seen]
            if not fresh and page == 0:                  # (nothing is "seen" yet: no author at all)
                if "LoginButton" in text or "LoginFormEmailPcV" in text:
                    raise RuntimeError("PoiPiku showed its login page: log in again in Manage Accounts")
                log.warning("PoiPiku: the Following feed shows no post card (%d bytes; IllustThumb x%d, IllustUser x%d, IllustItemUser x%d, PageBar x%d) -- the markup differs from what is known",
                            len(text), text.count("IllustThumb"), text.count("IllustUser"), text.count("IllustItemUser"), text.count("PageBar"))
            seen.update(a["url"] for a in fresh)
            last = page
            if fresh:
                yield fresh
            bar = _BAR.search(text)
            if not bar or not re.search(r'href="[^"]*[?&]PG=%d(?:&|")' % (page + 1), bar.group(1)):
                break                  # no link to the next page: this was the last (a page past the end answers with the last one, so never walk on a guess)
        log.info("PoiPiku: %d accounts in the Following feed (%d pages)", len(seen), last + 1)
    yield "", pages()


def _run(fn, *args):
    try:
        return fn(*args)
    except _gdl.Failed as e:
        if e.slow or "429" in str(e):
            net.stop(HOME, random.uniform(1, 2) * 3600, "PoiPiku asked Sourcerer to slow down", "PoiPiku asked Sourcerer to slow down; it rests for a while")
        raise


def _thumb(base):
    """The site's small rendition of a file: public and unsigned, under <host>/<nine digits>/ -- cdn.poipiku.com, also for a member's original served from another path
    (user_img..) or from img-org.; a file listed on img.poipiku.com keeps its own host (its rendition may live there only)."""
    m = re.match(r"https://(cdn|img|img-org)\.poipiku\.com/(user_img\d+/)?(\d{9})/([^/?#]+)$", base)
    if not m:
        return base + "_360.jpg"
    return "https://%s.poipiku.com/%s/%s_360.jpg" % ("img" if m.group(1) == "img" and not m.group(2) else "cdn", m.group(3), m.group(4))


def _media(f):
    """The Media of one listed file, or None for a file that is none of the artist's (an icon, a lock)."""
    from . import Media
    url = (f.get("url") or "").replace("&amp;", "&")
    if not _FILE.match(url) or f.get("num") is None:
        return None
    base = url.partition("?")[0]             # the small rendition is public and unsigned, so it is made from the address without the signature
    name = urllib.parse.unquote(base.rsplit("/", 1)[-1])
    m = _COPY.match(name)
    if m:                                    # a visitor's 640 px copy: the picture is under its own name, without the rendition's
        base = base[:base.rfind("/") + 1] + "%s.%s" % (m.group(1), m.group(2))
        name = "%s_640.jpg" % m.group(1)
    post = f.get("post")
    return Media(remote_key="poipiku:%s:%s" % (post, f["num"]), url=url,
                 post_url="%s/%s/%s.html" % (HOME, f.get("user") or "", post), posted="",
                 name="%s_%s" % (post, f["num"]), filename=name, headers={"Referer": HOME + "/"},
                 thumb=_thumb(base), large=url, preview_headers={"Referer": HOME + "/"}, **kinds.typed(name))


# ---- signed links that run out ------------------------------------------------------------------------------------------------------------
# A member's original is a CloudFront link that stops working at its `Expires` time. A sync lists the whole artist (5-7 s a post) BEFORE it downloads the first file, and the gallery
# shows posts from snapshots that are hours old: the links were dead by the time their files were asked for, and cdn.poipiku.com answered with 403 ("refused access") -- a blurry
# large view, a manual download that did not go through, a sync that failed every file. Two hooks ask the site for the post's links again (ShowIllustDetailF.jsp, as gallery-dl's
# listing asks it), once per post at a time, and keep the answer until it runs low itself:
#   resolve(media) -- sync._fetch and the gallery's viewer ask it before the request: a link with under RENEW seconds left is replaced;
#   renew(url)     -- net._get asks it when a FILE request of a signed link was refused (403): the file is asked for once more with the link the site gives now (a clock that is
#                     off, or a lifetime nobody saw, make the first hook wrong).
# The listed link is always the fallback: when the site cannot give a new one (a login that ran out, a post that changed) the request goes out with what the listing gave, and a refusal
# says what it says. A link that is good, and every visitor's copy (no query), costs no request. The request is a guess lane (net.guess): its 403 is no verdict on the login.
RENEW = 30
FAILED_FOR = 300                               # seconds a post whose new links could not be had is left alone
SITE_AFTER, SITE_FAILED_FOR = 3, 600           # ... and when that many posts failed within it, the whole site (a login that ran out is no post's fault) for this long
_EXPIRES = re.compile(r"[?&]Expires=(\d+)")
_IDS = re.compile(r"^https://[^/]+/(?:user_img\d+/)?(\d{9})/(\d{9})_[^/?#]+\?")      # the account's nine digits, then the file's name, which begins with the post's nine
_SRC = re.compile(r'src="([^"]*)"')
_fresh = {}                                    # post id -> ([the post's links as the site gave them], the time its first one runs out)
_failed = {}                                   # post id -> when its last renewal failed
_site_off = 0.0                                # when several posts in a row got no new link: nothing is asked for SITE_FAILED_FOR seconds
_locks, _locks_mu = {}, threading.Lock()


def _left(url):
    """Seconds a signed link has left, None for one with no expiry (a visitor's copy)."""
    m = _EXPIRES.search(url or "")
    return int(m.group(1)) - time.time() if m else None


def _lock_of(post):
    with _locks_mu:
        if len(_locks) > 500:                  # (only the ones nobody holds)
            for k in [k for k, v in _locks.items() if not v.locked()]:
                del _locks[k]
        return _locks.setdefault(post, threading.Lock())


def _cached(post, base):
    """The link of the file `base` from what the site said of its post lately (until the first of them runs low), or None."""
    got = _fresh.get(post)
    if got and got[1] - time.time() > RENEW:
        return next((u for u in got[0] if u.partition("?")[0] == base), None)


def _ask(user, post, base):
    """The post's links, asked of the site (ShowIllustDetailF.jsp, as gallery-dl's listing asks it) and kept; the link of the file `base`. Raises when the site gives none for it."""
    page = "%s/%s/%s.html" % (HOME, user, post)
    cookie = accounts.headers_for(HOME + "/").get("Cookie", "")
    cookie = "; ".join(([cookie] if cookie else []) + ["%s=%s" % kv for kv in (("LANG", "en"), ("POIPIKU_CONTENTS_VIEW_MODE", "1")) if kv[0] + "=" not in cookie])  # (what gallery-dl's listing sends)
    with net.guess():
        data = net.post_read(HOME + "/f/ShowIllustDetailF.jsp", data={"ID": user, "TD": post, "AD": "-1", "PAS": password_of(page)},
                             headers={"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest",
                                      "Origin": HOME, "Referer": page, "Cookie": cookie})
    links = [u.replace("&amp;", "&") for u in _SRC.findall(data.get("html") or "")] if not data.get("error_code") else []
    links = [u for u in links if _FILE.match(u)]
    found = next((u for u in links if u.partition("?")[0] == base), None)
    if not found:
        raise RuntimeError("PoiPiku gave no new link for this file (the login ran out, or the post changed)")
    runs = [e for e in map(_left, links) if e is not None]
    _fresh[post] = (links, time.time() + min(runs) if runs else 0)
    _forget(_fresh, lambda v: v[1] > time.time())
    return found


def _forget(table, alive):
    """Drops what is no longer of use from a table that is only written under a post's lock."""
    for k in [k for k, v in table.items() if not alive(v)]:
        table.pop(k, None)


def _failure(post, error):
    """A post that got no new link is left alone for FAILED_FOR; SITE_AFTER of them in that time stop the whole site (a login that ran out is no post's fault)."""
    global _site_off
    now = time.time()
    _failed[post] = now
    _forget(_failed, lambda t: now - t < FAILED_FOR)
    log.warning("PoiPiku: no new link for post %s: %s", post, net.reason(error))
    if len(_failed) >= SITE_AFTER and now - _site_off > SITE_FAILED_FOR:
        _site_off = now
        log.warning("PoiPiku: no new link for %d posts in a row -- the login may have run out (Manage Accounts); not asked again for %d minutes", SITE_AFTER, SITE_FAILED_FOR // 60)


def _link(url, drop=False):
    """The new link of the file `url` names, asked of the site (once per post at a time: its files are fetched side by side and wait for the same answer). Raises when it cannot be had.
    drop: the link in hand was just refused, so what is kept of its post is not to be believed."""
    global _site_off
    m = _IDS.match(url)
    if not m:
        raise RuntimeError("not a PoiPiku link")
    user, post, base = str(int(m.group(1))), str(int(m.group(2))), url.partition("?")[0]
    if drop:
        _fresh.pop(post, None)
    found = _cached(post, base)
    if found:
        return found
    with _lock_of(post):
        found = _cached(post, base)
        if found:
            return found
        if time.time() - _failed.get(post, 0) < FAILED_FOR:
            raise RuntimeError("PoiPiku gave no new link for this post a moment ago")
        if time.time() - _site_off < SITE_FAILED_FOR:
            raise RuntimeError("PoiPiku gave no new links for several posts a moment ago")
        net._stopped(HOME)
        try:
            found = _ask(user, post, base)
        except net.SlowDown:
            raise
        except Exception as e:
            _failure(post, e)
            raise
        _site_off = 0.0
        return found


def resolve(media):
    """(address, None) of a file whose signed link is running out -- the site's new one -- else None (the address the listing gave is used)."""
    left = _left(media.url)
    if left is None or left > RENEW:
        return None
    try:
        return _link(media.url), None
    except net.SlowDown:
        raise
    except Exception:                          # (said by _link): the listed link may still work -- a clock that is off -- and a refusal will say so
        return None


def renew(url):
    """net._get's hook: the new link of a signed file that was refused (403), or None."""
    if _left(url) is None:
        return None
    return _link(url, drop=True)


net.RENEWERS["cdn.poipiku.com"] = renew
net.RENEWERS["img.poipiku.com"] = renew
net.RENEWERS["img-org.poipiku.com"] = renew


# ---- posts a password closes -------------------------------------------------------------------------------------------------------------
# Without the password gallery-dl lists nothing of such a post and says "13705027: 'Password is incorrect.'" -- also when none was given at all, which read like a
# wrong login. The artist's password is kept per PoiPiku ACCOUNT, not per card (the setting poipiku_passwords, {id: password}; outside config.DEFAULTS, so
# /api/settings never shows it; the card dialog sends it with the card) and goes into every listing of that account, a sync's and a gallery's. What a listing could not open
# is counted (poipiku_locked: the card dialog says it) and said once, instead of once a post.
PASSWORDS, LOCKED = "poipiku_passwords", "poipiku_locked"
_SKIPPED = re.compile(r"\[poipiku\]\[warning\] (\d+): '(.*)'\s*$")
_told = {}                                     # account -> what the log said of it last: a look says it again only when it changed
_keep = threading.Lock()


def _setting(key):
    from .. import db
    try:
        data = json.loads(db.get_setting(key) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _put(key, data):
    from .. import db
    db.set_setting(key, json.dumps(data))


def password_of(url):
    return str(_setting(PASSWORDS).get(_id(url), ""))


def protections():
    """Reads both settings once and gives a function that says, for a link, what the card dialog shows: {"password", "locked"} (the state is built for a thousand cards)."""
    passwords, locked = _setting(PASSWORDS), _setting(LOCKED)

    def of(url):
        uid = _id(url)
        return {"password": str(passwords.get(uid, "")), "locked": int(locked.get(uid) or 0)}
    return of


def set_password(url, password):
    """Keeps the artist's password for this account (empty: forgets it). True when it changed: what the last looks could not open is unknown until the next one."""
    uid, password = _id(url), (password or "").strip()[:100]
    with _keep:
        data = _setting(PASSWORDS)
        if data.get(uid, "") == password:
            return False
        if password:
            data[uid] = password
        else:
            data.pop(uid, None)
        _put(PASSWORDS, data)
        locked = _setting(LOCKED)
        if locked.pop(uid, None) is not None:
            _put(LOCKED, locked)
        _told.pop(uid, None)
    return True


class _Skips:
    """The posts gallery-dl could not open in one listing, taken from its warnings (_gdl.items(warn=)): counted, and said once (report)."""
    def __init__(self):
        self.posts = {}                        # post id -> what gallery-dl said ("Password is incorrect.")

    def line(self, text):
        hit = _SKIPPED.search(text)
        if hit:
            self.posts[hit.group(1)] = hit.group(2)
        return bool(hit)

    def report(self, url, had_password, full):
        """After a listing: how many posts stayed closed is kept for the card dialog (a listing that went to its end -- full -- is exact, an early stop can only add)
        and the activity log says it once for as long as it does not change."""
        try:
            uid, n = _id(url), len(self.posts)
            with _keep:
                locked = _setting(LOCKED)
                old = int(locked.get(uid) or 0)
                new = n if full else max(old, n)
                if new != old:
                    locked[uid] = new
                    if not new:
                        del locked[uid]
                    _put(LOCKED, locked)
                key = (tuple(sorted(self.posts)), had_password)
                if not n:
                    _told.pop(uid, None)
                    return
                if _told.get(uid) == key:
                    return
                _told[uid] = key
            _say(url, self._text(had_password))
        except Exception:
            log.exception("PoiPiku: counting the posts a password closes")

    def _text(self, had_password):
        shut = sorted((p for p, why in self.posts.items() if "assword" in why), key=int, reverse=True)
        other = {}
        for post, why in self.posts.items():
            if "assword" not in why:
                other.setdefault(why.rstrip(". "), []).append(post)
        out = []
        if shut:
            out.append("%d post%s protected by a password and skipped (%s%s). %s" % (
                len(shut), " is" if len(shut) == 1 else "s are", ", ".join(shut[:4]), ", ..." if len(shut) > 4 else "",
                "The password saved on the card does not open %s." % ("it" if len(shut) == 1 else "them") if had_password
                else "Enter the artist's password on the card, under its PoiPiku link."))
        for why, posts in sorted(other.items()):
            out.append("%d post%s could not be opened: %s (%s%s)." % (len(posts), "" if len(posts) == 1 else "s", why, ", ".join(sorted(posts, key=int, reverse=True)[:4]), ", ..." if len(posts) > 4 else ""))
        return " ".join(out)


def _say(url, text):
    """One line in the activity log, under the card's name where the link belongs to a card."""
    from .. import db, sync
    artist = None
    try:
        with db.connect() as con:
            row = con.execute("SELECT a.id, a.name FROM sources s JOIN artists a ON a.id = s.artist_id WHERE s.url = ? LIMIT 1", (normalize(url),)).fetchone()
        artist = {"id": row["id"], "name": row["name"]} if row else None
    except Exception:
        log.exception("PoiPiku: the card of a link")
    sync.event("info", text, artist)


def pages(url):
    if not _gdl.available():
        raise RuntimeError("PoiPiku needs gallery-dl, which did not install: Settings > Repair")
    net._stopped(HOME)
    options = dict(OPTIONS, cookies=accounts.jar("poipiku", fresh=True))
    password = password_of(url)
    if password:
        options["passwords"] = password        # gallery-dl's own option: one password for every post of the run (it reaches gallery-dl through the run's config file, never the command line)
    if net.waiting():
        options["sleep-request"] = OPEN_SLEEP
    skips, done = _Skips(), False
    try:
        # A logged-in read counts its requests against the day's budget (gallery-dl's log, _gdl.items(site=)); a visitor's is nobody's.
        listing = _gdl.items(normalize(url), "poipiku", options, FIELDS, site=HOME if accounts.logged_in("poipiku") else None, warn=skips.line)
        while True:
            net._stopped(HOME)
            try:
                batch = _run(next, listing)
            except StopIteration:
                done = True
                return
            yield [m for m in map(_media, batch) if m]
    finally:
        skips.report(url, bool(password), done)
