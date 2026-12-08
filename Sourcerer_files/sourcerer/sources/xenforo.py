"""XenForo forums: a member's media gallery (XenForo Media Gallery), an album,
or a thread's attachments. Most forums show their media to members only:
log in to the forum under Manage Accounts.

Listing goes through gallery-dl's XenForo extractor (_gdl.py). The forum is made known to it by
its base (_options): the "xenforo:<url>" form takes only scheme and host as the forum, so a forum
in a folder (example.com/forum/) lost the folder and was asked at the wrong place. The files are the
/full originals, downloaded by Sourcerer itself -- their Content-Disposition
carries the uploader's file name, where gallery-dl only knows the title.

A forum without the Media Gallery addon has no gallery to list: a member's media sits in an attachment
browser (an addon). pages() asks once per forum whether the gallery exists and, where there is none,
walks that browser itself (_attachment_pages) -- no gallery-dl -- dating its files by their posts.

Many forums sit behind a bot check that lets only browsers through. The
login window is one: its cookies -- Cloudflare's pass among them -- and its
User-Agent go along with every request to the forum (accounts.py).
"""
import contextlib
import datetime
import hashlib
import html
import json
import logging
import random
import re
import threading
import time
import urllib.parse

import requests

from . import _gdl, kinds
from .. import accounts, config, db, net

log = logging.getLogger(__name__)
KIND = "xenforo"
LABEL = "XenForo"
# What a XenForo link points at, below the forum's base (which may be a folder): the base, the route's
# "index.php?" when the link has it, the kind and the slug.id. A forum behind a guard that lets only "/"
# and "index.php?*" through answers the friendly path with a bare 403, so a link keeps the route it came with.
_PATH = re.compile(r"^(.*?)/(index\.php\?)?(media/users|members|media/albums|threads)/([^/?#]+)", re.I)
# tls12: off, so gallery-dl shakes hands with TLS 1.3 only, as net.py does --
# VerticalScope's forums answered its usual handshake with 409 (see net._Tls13).
# retries: 0 -- gallery-dl would answer a 429 with four more requests, with the login.
OPTIONS = {"sleep-request": "2.0-5.0", "metadata": False, "tls12": False, "retries": 0}
OPEN_SLEEP = "1.5-3.0"   # ... while somebody waits for the page (an artist's gallery): faster, but a forum is no X (no daily budget, bot checks): never under 1.5 s
# The title is the picture's alt text in the listing, which gallery-dl cuts into filename and extension ("IMG_1234.jpg"): no request.
# The date is the time of its tile in the page, and thumb the tile's small picture (gdl_run.py's "xenforo" mode adds both; a gallery-dl without
# them, or a page that shows none, says null).
FIELDS = {"url": "{_url!j}", "id": "{id!j}", "title": "{filename!j}", "ext": "{extension!j}", "date": "{date!j}", "thumb": "{thumb!j}"}
LOGIN = ("recommended", "Most forums show their media to members only.")
FOLLOWS_HOURS = 11       # follows.py reads a forum's list of followed members at most this often (Fanbox's and Fantia's pace)
MAX_FOLLOW_PAGES = 200   # 4 000 follows: a forum that never ends its list is the forum's fault


def _parts(url):
    p = urllib.parse.urlparse(url.strip())
    m = _PATH.match(p.path + ("?" + p.query if p.query else ""))
    return (p, m) if m and p.hostname else (p, None)


NUMBERED = ("members", "media/users", "media/albums")      # routes that stand for XenForo's alone, with the slug left out


def match(url):
    p, m = _parts(url)
    # A slug.id is XenForo's mark; other forum software names its pages differently. A forum that leaves the name out of
    # the address (`members/12`) is known by the member route alone -- its follow list names members so -- and so is the
    # form normalize() writes for it (`media/users/12`): if match() refused its own output the stored source was "unsupported"
    # on the next read (kind_of() looks at the address every time). A thread has no such form: `threads/12` says nothing.
    return bool(m and (re.search(r"\.\d+$", m.group(4)) or (m.group(3).lower() in NUMBERED and m.group(4).isdigit())))


def normalize(url):
    """A member's media gallery for a member's link; albums and threads as they are."""
    p, m = _parts(url)
    kind = m.group(3).lower()
    if kind == "members":
        kind = "media/users"
    return "https://%s%s/%s%s/%s" % (p.netloc.lower(), m.group(1).rstrip("/"), (m.group(2) or "").lower(), kind, m.group(4))


def account_key(url):
    return "xenforo:" + _host(url)


def still_logged_in(key, cookies=None, base=None):
    """cookies, base: a cookies.txt asked about before it is kept (accounts._site_greets) -- a login without "Stay logged in" has no
    <prefix>user cookie, and only the forum's page says whether it is one."""
    base = base or (accounts.load(key) or {}).get("base") or "https://" + key.split(":", 1)[1]
    headers = {"Cookie": "; ".join("%s=%s" % kv for kv in cookies.items())} if cookies else None
    text, _final = net.get_text(base + "/", headers=headers)
    return 'data-logged-in="true"' in text


def _host(url):
    return accounts.host_of(url)


def _base(url):
    """The forum's base: scheme, host and the folder the forum sits in (a link's own first part)."""
    p, m = _parts(url)
    return "%s://%s%s" % (p.scheme, p.netloc.lower(), m.group(1).rstrip("/"))


def _options(url):
    """What gallery-dl gets for this forum (extractor-wide: see _gdl._config): the login, the pacing, and the
    forum's base registered as an instance of its own, which is what makes a forum it does not know by name
    -- or one in a folder -- match at all. The key must differ from every name gallery-dl knows."""
    options = dict(OPTIONS, cookies=accounts.jar("xenforo:" + _host(url), fresh=True),
                   xenforo={"sourcerer-" + _host(url): {"root": _base(url)}})
    # The forum's own pass (Cloudflare) holds only with the browser that earned it.
    options.update({"user-agent": accounts.headers_for(url).get("User-Agent") or config.USER_AGENT,
                    "browser": ""})
    if net.waiting():
        options["sleep-request"] = OPEN_SLEEP
    if re.search(r"[/?]threads/", url):
        options["order-posts"] = "desc"          # newest first, for the early stop
    return options


def account_name(url):
    """The member in a link as words -- "john-doe.12" is "john doe" -- for a card made without a name. (A forum that routes through
    `index.php?` has the member in the query, so the last part of the path says "index.php".)"""
    p, m = _parts(url)
    if not m:
        return ""
    slug = urllib.parse.unquote(m.group(4)).rsplit(".", 1)[0]
    return re.sub(r"[-_]+", " ", slug).strip()


def _jsonld(page):
    """The page's schema.org block (XenForo writes one on member pages and on media items), or {}."""
    for quote in ('"', "'"):
        raw = re.search(r"<script type=%sapplication/ld\+json%s>(.*?)</script>" % (quote, quote), page, re.S)
        if raw:
            try:
                data = json.loads(raw.group(1))
                return data[0] if isinstance(data, list) and data else data if isinstance(data, dict) else {}
            except ValueError:
                return {}
    return {}


# The forum's own words on an error page (XenForo's blockMessage), not the two notices every page carries for a browser without JavaScript or an old one.
_SAYS = re.compile(r'<div class="blockMessage(?![^"]*(?:noJsOnly|js-browserWarning))[^"]*"[^>]*>(.*?)</div>', re.S)


def _members_only(e, url):
    """A 401/403 of a forum told by its page: its login form (or a page that says nobody is logged in) asks for the login -- also when one is saved: it
    did not take --, and a XenForo page of a logged-in member is the forum refusing that account this page, in its own words. "refused access (403)"
    said neither (the user, 2026-12-03: a member's attachment browser on a forum without the Media Gallery)."""
    from . import LoginRequired
    if e.response is None or e.response.status_code not in (401, 403):
        return
    text, host = (e.response.text or "")[:60000], _host(url)
    saved = accounts.logged_in("xenforo:" + host)
    if 'id="XF"' in text:
        if not saved:
            raise LoginRequired("this forum shows it to members only") from e
        if 'data-logged-in="false"' in text or 'data-template="login"' in text:
            log.warning("%s answered %s with its login page although a login is saved: the login did not take", host, e.response.status_code)
            raise LoginRequired("%s did not take the login: log in to it again" % host) from e
        said = _SAYS.search(text)
        said = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", said.group(1)))).strip()[:160] if said else ""
        raise RuntimeError("%s does not let your account see this%s" % (host, ": " + said if said else " (403)")) from e
    if "Log in" in text or not saved:
        raise LoginRequired("this forum shows it to members only") from e


def profile(url):
    """The member's name and picture. A member's own page says both in its schema block (name, image) -- and in og:image, for a
    forum that writes no schema; an album or a thread has no member, and its title says what it is."""
    p, m = _parts(url)
    slug = m.group(4).rsplit(".", 1)[0]
    kind = m.group(3).lower()
    handle = "%s on %s" % (slug, p.hostname)
    if kind in ("members", "media/users"):
        page = "https://%s%s/%smembers/%s/" % (p.netloc.lower(), m.group(1).rstrip("/"), m.group(2) or "", m.group(4))
        try:
            text, _final = net.get_text(page)
        except requests.HTTPError as e:
            _members_only(e, url)
            raise
        main = _jsonld(text).get("mainEntity") or {}
        name = html.unescape(main.get("name") or "").strip()
        if not name:
            og = re.search(r'<meta property="og:title" content="([^"]*)"', text)
            name = html.unescape(og.group(1)).split(" | ")[0].strip() if og else ""
        picture = main.get("image") or ""
        if not picture:
            og = re.search(r'<meta property="og:image" content="([^"]*/avatars/[^"]*)"', text) or \
                 re.search(r'<img src="([^"]+/avatars/[lmo]/[^"]+)"', text)
            picture = html.unescape(og.group(1)) if og else ""
        if name or picture:
            return {"name": name or slug, "handle": handle, "avatar": urllib.parse.urljoin(page, picture) if picture else ""}
    try:
        text, _final = net.get_text(url)
    except requests.HTTPError as e:
        _members_only(e, url)
        raise
    title = re.search(r'<h1 class="p-title-value"[^>]*>(.*?)</h1>', text, re.S)
    name = re.sub(r"<[^>]+>", "", title.group(1)).strip() if title else slug
    name = re.sub(r"^Media added by\s+", "", html.unescape(name)) or slug
    avatar = re.search(r'<img src="([^"]+/avatars/[lmo]/[^"]+)"', text)
    return {"name": name, "handle": handle,
            "avatar": urllib.parse.urljoin(url, html.unescape(avatar.group(1))) if avatar else ""}


# ---- the members this login follows ----------------------------------------------------------------

# A follow list's rows: the link to a name and the link to that member's profile picture each carry
# `data-user-id`, so a row is put together by that id and not by where the two sit on the page -- a theme moves
# them apart, and a member without a picture has no picture link at all (the forum draws their initials). The
# login's own name sits on the same page, in the account bar, so rows come from the `username` links and the
# login's own id is left out.
_LINK = re.compile(r"<a\b[^>]*>", re.I)
_ID = re.compile(r'data-user-id="(\d+)"')
_HREF = re.compile(r'href="([^"]+)"')
_IMG = re.compile(r"<img\b[^>]*>", re.I)
# a theme that hangs the row's picture on a class instead of a data-user-id: `class="avatar-u12-s"`
_AVATAR_UID = re.compile(r'class="avatar-u(\d+)[-_]', re.I)
# The login's own member id, from the account page: `members/<name>.<id>`, or `members/<id>` on a
# forum that does not put the name in the address (example.com).
_ME = re.compile(r"members/([a-z0-9_.-]+\.\d+|\d+)", re.I)
# A forum page is a forum page: it loads its own stylesheet and carries XenForo's own markers. The bot check
# answers 200 with a page of its own -- a title of "<host> | Verification", no rows -- so nothing raises and an
# empty list would be read as "this account follows nobody".
_FORUM = re.compile(r"css\.php\?css=public|data-xf-init", re.I)


def _wall(text, host):
    """Stop when the answer is the forum's guard instead of the page: the login ran out, or Sourcerer is being
    checked. `net.get_text` cannot tell the two apart -- a check answers 200 with a page that has neither the
    forum's stylesheet nor XenForo's markers."""
    if not _FORUM.search(text):
        raise net.SlowDown("%s answered with a page of its own instead of the forum's: a bot check, or a login "
                           "that ran out" % host)


def _row_name(text, after):
    """The name inside a link: the template's tags off, the entities of a name with accents turned back."""
    end = text.find("</a>", after)
    return html.unescape(re.sub(r"<[^>]+>", "", text[after:end] if end > after else "")).strip()


def _row_picture(window, base):
    """The biggest profile picture a row links: XenForo puts the small one in `src` and a bigger one in `srcset` as
    its 2x. A member without a picture has none, and there is nothing to store."""
    found = re.search(r'srcset="([^"]+)"', window) or re.search(r'src="([^"]+)"', window)
    if not found:
        return ""
    biggest = found.group(1).split(",")[-1].strip().split()          # the last entry of a srcset is the largest
    return urllib.parse.urljoin(base, html.unescape(biggest[0])) if biggest else ""


def _rows(text, base, mine):
    """Every member a follow list names, in the order the page has them: [(profile address, name, picture)].
    `mine` is the login's own id -- the account bar names it on the same page, and it is not a follow."""
    named, picture = {}, {}
    for link in _LINK.finditer(text):
        tag = link.group(0)
        who = _ID.search(tag)
        if not who:
            continue
        uid = who.group(1)
        end = text.find("</a>", link.end())
        window = text[link.end():end] if end > link.end() else ""
        if 'class="username' in tag:
            href = _HREF.search(tag)
            if href and uid not in named:
                named[uid] = (urllib.parse.urljoin(base, html.unescape(href.group(1))),
                              _row_name(text, link.end()))
        elif 'class="avatar' in tag and uid not in picture:
            picture[uid] = _row_picture(window, base)
    if not all(picture.get(uid) for uid in named):          # (a theme of the other kind: see _AVATAR_UID)
        for img in _IMG.finditer(text):
            tag = img.group(0)
            who = _ID.search(tag) or _AVATAR_UID.search(tag) if 'class="avatar' in tag else None
            if who and not picture.get(who.group(1)):
                picture[who.group(1)] = _row_picture(tag, base)
    return [(u, n, picture.get(uid, "")) for uid, (u, n) in named.items() if uid != mine]


def _member_of_login(base, host):
    """(`slug.id`, base) of the member the login is: a follow list is a page of *someone's* follows, and a forum names the
    login nowhere else. `index.php?account/` says it -- one request per look, and it is not kept, because the same
    forum can be logged in as another account the next day and a kept id would then read that account's list.
    The base is the folder the login window was opened from; one taken from an add-on's page (`example.com/watched`) is
    no folder of the forum and every route below it 404s, so the host's root is tried once and the base that answered is
    handed back for the caller to keep."""
    top = "https://" + urllib.parse.urlsplit(base).netloc
    for at in ([base, top] if base != top else [base]):
        try:
            text, _final = net.get_text("%s/index.php?account/" % at)
        except requests.HTTPError as e:
            if _status(e) == 404 and at != top:
                continue
            raise
        base = at
        break
    who = _ME.search(text)
    if not who:
        _wall(text, host)
        raise net.SlowDown("%s did not say which member the login is: log in again in Manage Accounts" % host)
    return who.group(1), base


def following(key):
    """(list name, pages) of the members this login follows: the page the follow list is on, the address a person
    clicks (`index.php?members/<me>/following/`). A forum puts the route in the query and prints no pagination for
    this list at all, so a page with fewer rows than the page before it is the last -- the forum's own end, not an
    empty page -- and the walk has a page cap. A row costs no extra request: its name and its profile picture come
    from the page it is listed on, and both are keyed by the id the row carries."""
    base = ((accounts.load(key) or {}).get("base") or ("https://" + key.split(":", 1)[1])).rstrip("/")
    host = urllib.parse.urlsplit(base).hostname or key

    def pages():
        me, here = _member_of_login(base, host)
        if here != base:
            accounts.update(key, base=here)            # (what worked is what the login keeps: the next look, and still_logged_in, start there)
        mine = me.rsplit(".", 1)[-1]
        full, seen = 0, set()
        for page in range(1, MAX_FOLLOW_PAGES + 1):
            # `&` before `page=`: the route lives in the query (`index.php?members/...`), the form every XenForo
            # answers even when its links use friendly URLs (see _PATH).
            url = "%s/index.php?members/%s/following/&" % (here, me)
            if page > 1:
                url += "page=%d" % page
            text, _final = net.get_text(url)
            rows = [r for r in _rows(text, here, mine) if r[0].lower() not in seen]
            if not rows:
                _wall(text, host)              # a challenge page has no rows: it does not mean "follows nobody"
                break
            seen.update(r[0].lower() for r in rows)
            yield [{"url": u, "name": n, "avatar": p} for u, n, p in rows]
            if full and len(rows) < full:
                break                          # no pagination printed: a page shorter than the one before is the last
            full = max(full, len(rows))
            if page == MAX_FOLLOW_PAGES:
                log.warning("%s: the list of followed members was cut at %d pages", host, MAX_FOLLOW_PAGES)

    yield ("following", pages())


def info(media):
    """What the forum knows of one picture -- its title, description, who and when, size, views -- from the picture's own page: one
    request, asked when the viewer opens it (a listing page holds a title only; gallery-dl's `metadata` would ask for every
    picture of it). {} when the page says nothing. A file of an attachment browser sits in a post of a thread: one read of the post's
    page gives the post's own time (and dates its neighbours) -- and the page's schema block (title, author, views, likes, replies) only
    where it is THIS file's: the block describes the thread's opening post, so it is given when that post is the file's (its time is the
    post's) and the post holds this one file alone. A post with several files gets its date only: its counts are the post's, not one picture's."""
    if not _is_attachment(media):
        return _page_info(media.post_url)
    clock, post = _post_clock(_host(media.post_url)), int(_POST_ID.search(media.post_url).group(1))
    text = _get(media.post_url)[0]
    told = {k: t for k, v in _read_times(text).items() if (t := _epoch(v)) is not None}
    if told:
        _learn(clock, told)
    when = told.get(post) or _anchors(clock).get(post)
    if when is None:
        return {}
    out = {"posted": _iso(when)}
    if _own_files(text, str(post)) == 1:
        page = _page_info(media.post_url, text)
        opened = _epoch(page.get("posted") or "")
        if opened is not None and abs(opened - when) < 120:          # the schema block is this post's
            page.pop("width", None), page.pop("height", None), page.pop("size", None)   # (a thread's, never the file's)
            out.update(page, posted=out["posted"])
    return out


def _own_files(text, post_id):
    """How many files a post's OWN part of its page shows: the part from its anchor to the next post's. A thread page also carries the
    neighbours' files, so counting the whole page read a post of one picture as a dozen."""
    anchors = [(m.start(), m.group(1)) for m in _ANCHOR.finditer(text)]
    start = next((at for at, pid in anchors if pid == post_id), None)
    if start is None:
        return 0
    part = text[start:next((at for at, pid in anchors if at > start and pid != post_id), len(text))]
    routed = {m.group(1) for v in re.findall(r'(?:href|src)="([^"]*)"', part, re.I) if (m := _ROUTE.search(html.unescape(v)))}
    data = set(re.findall(r'/attachments/\d+/(\d+)-', part))
    return max(len(routed), len(data))


def _page_info(post_url, text=None):
    """The schema block of a media page (name, dateCreated) or of a post's page (a DiscussionForumPosting: headline, datePublished).
    text: the page already read, so the answer costs no request."""
    if text is None:
        text, _final = net.get_text(post_url)
    schema = _jsonld(text)
    main = schema.get("mainEntity") or schema

    def number(x):
        m = re.match(r"\s*(\d+)", str((x.get("name") if isinstance(x, dict) else x) or ""))
        return int(m.group(1)) if m else 0

    stats = {}
    for st in main.get("interactionStatistic") or []:
        kind = str((st.get("interactionType") or {}).get("@type") if isinstance(st.get("interactionType"), dict) else st.get("interactionType") or "")
        for word, key in (("View", "views"), ("Like", "likes"), ("Comment", "comments")):
            if word in kind:
                stats[key] = st.get("userInteractionCount")
    author = main.get("author")
    out = {"title": html.unescape(main.get("name") or main.get("headline") or ""), "description": html.unescape(main.get("description") or ""),
           # (+0000 is not an ISO offset to every parser)
           "posted": re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", main.get("dateCreated") or main.get("datePublished") or ""), "author": html.unescape((author.get("name") if isinstance(author, dict) else author) or ""),
           "size": main.get("contentSize") or "", "width": number(main.get("width")), "height": number(main.get("height"))}
    out.update(stats)
    return {k: v for k, v in out.items() if v not in ("", 0, None)}


# The dates of a forum's pictures, by (host, id): the tile's own, the picture's page, or an estimate between two of those.
_dated = {}
MAX_DATED = 20000


def _tile_thumb(base, f):
    """A media gallery tile's small picture as an address -- the forum's own or a public host's (_thumb) -- or "" : the grid then makes its own from
    the original, which is the file itself and a thousand times the bytes. It must be the picture's own (XenForo names it `<media id>-<hash>`):
    an avatar or an icon the page puts first in the tile is not."""
    small = f.get("thumb")
    if not small or not re.search(r"[/.]%s-" % re.escape(str(f.get("id"))), small):
        return ""
    return _thumb(base, small)


def _media(base, host, f):
    """One media gallery item. Its file's type comes from the listing's extension (the address ends in /full, so nothing else says it): a video is
    played by the viewer, a GIF or WebP is shown as the file itself where it moves. The tile's small picture is the forum's own thumbnail --
    a fixed-size crop, which says nothing of the picture's shape (`crop`)."""
    from . import Media
    kind, small = _type_of(f.get("ext")), _tile_thumb(base, f)
    return Media(remote_key="xenforo:%s:%s" % (host, f["id"]), url=f["url"], post_url=_post(f), thumb=small,
                 # the title is the file name's last resort and what a tile says (the forum's own name for the file
                 # comes with the download, and wins)
                 posted=_when(f.get("date")), name=_title(f), mime=kind, video=kind.startswith("video/"), crop=bool(small),
                 # The forum shows its files to members only: the gallery fetches
                 # them through Sourcerer, with the login, and makes its own small copy.
                 large=f["url"], preview_headers={})


def _post(f):
    return f["url"].rsplit("/full", 1)[0] + "/" if "/full" in f["url"] else f["url"]


def _epoch(text):
    try:
        return datetime.datetime.fromisoformat(_when(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# What the exact times read so far say about the forum's clock, kept across listings and restarts (setting `xenforo_clock:<host>`): the
# media ids run on for the whole forum, so a time read for one member's picture dates another member's as well -- the first artist of a
# forum costs its asks, the second few, the tenth none. Exact times only: an estimate as an anchor would add its error to the next.
_clock, _clock_lock = {}, threading.Lock()
MAX_CLOCK = 3000          # anchors kept per forum: more are thinned out (every other one), so the whole range stays covered


def _anchors(host):
    """A copy of the exact times known for the forum (id -> epoch): the dict itself is shared by the threads of every gallery."""
    if host not in _clock:
        try:
            loaded = {int(k): float(v) for k, v in json.loads(db.get_setting("xenforo_clock:" + host, "{}")).items()}
        except (ValueError, TypeError, AttributeError):
            loaded = {}
        with _clock_lock:                       # (the setting is read outside the lock: a slow database must not stall every gallery)
            _clock.setdefault(host, loaded)
    with _clock_lock:
        return dict(_clock[host])


def _learn(host, learned):
    """Keep what a batch read (id -> epoch). Past MAX_CLOCK every other anchor goes -- never the lowest or the newest, which are the
    ends the next batch needs -- and the setting is written outside the lock."""
    with _clock_lock:
        known = _clock.setdefault(host, {})
        known.update(learned)
        if len(known) > MAX_CLOCK:
            for n in sorted(known)[1:-1:2]:
                del known[n]
        text = json.dumps(known)
    db.set_setting("xenforo_clock:" + host, text)


def _iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


ASKS = 7                  # pages a batch of twenty may cost for its dates: the ends, then the middle of the widest gap
CLOSE = 2 * 86400         # a gap between two known times this narrow (seconds) is not asked into: the id between them is good enough


def _fill_dates(host, batch, ordered=False, times=None):
    """Dates for the pictures of a batch whose tile showed none (the list page of many forums shows no time at all). A picture's page has
    the exact time -- one request each, which a gallery of hundreds cannot ask for. A forum numbers its media as it goes, so the id is a
    clock that only runs forward: the time of the batch's lowest and highest id is read from their own pages, then of the middle one of the
    widest gap between two known times, until the gaps are under two days or ASKS pages were read; the pictures between are placed by their
    id, which cannot be wrong by more than the gap they sit in. Done in a sync too (v0.108, the user: every file must carry the time it was posted
    at, so a file manager's "newest" is the forum's order -- a sync that asked nothing gave every forum file the time it was saved), but not
    when the forum is an open gallery's only source *and* lists its pictures newest first by id (`ordered`, checked page by
    page in pages(): the ids only run forward, so the forum's own order is the order of their dates -- the first page used to wait for up to
    seven page requests; the viewer still shows the exact time when a picture opens). A forum that lists in another order is dated as ever; whatever is known is kept (_dated) and the next listing asks for nothing it knows. Any trouble -- the forum rests, wants a
    login, says no time -- leaves the pictures as they are (undated, or estimated from what was read). `host` names the clock: a forum
    whose files hang in posts is dated by the posts' own ids, a clock of its own (`_post_clock`). `times(item)` says what asking about one
    item tells -- {id: time}, its own and any other the page carries -- where the item's page is not the media item's."""
    rows = []
    for f in batch:
        try:
            n = int(f.get("id"))
        except (TypeError, ValueError):
            continue
        when = _when(f.get("date"))
        if when:
            f["date"] = _dated[(host, n)] = when
        elif (host, n) in _dated:
            f["date"] = _dated[(host, n)]
        else:
            rows.append((n, f))
    if not rows or (net.sole() and ordered):
        return
    known = _anchors(host)
    for n, f in rows:
        if n in known:
            f["date"] = _dated[(host, n)] = _iso(known[n])
    rows = sorted((r for r in rows if not r[1].get("date")), key=lambda r: r[0])
    if not rows:
        return
    anchors, asked, learned = dict(known), [0], {}

    def covered(n):
        """Known times on both sides of n that are close enough to place it: nothing to ask."""
        lo = max((a for a in anchors if a < n), default=None)
        hi = min((b for b in anchors if b > n), default=None)
        return lo is not None and hi is not None and abs(anchors[hi] - anchors[lo]) <= CLOSE

    by_id = dict(rows)

    def ask(n, f):
        try:
            told = times(f) if times else {n: _page_info(_post(f)).get("posted")}
        except Exception as e:
            log.info("%s: no date for picture %s: %s", host, n, net.reason(e))
            return False
        asked[0] += 1
        for k, v in told.items():                # (the page of one post carries its neighbours' times too: each one is an anchor)
            e = _epoch(v)
            if e is not None:
                anchors[k] = learned[k] = e
                if k in by_id:
                    by_id[k]["date"] = _dated[(host, k)] = _when(v)
        return bool(f.get("date"))

    working = True                       # (a forum that rests or shows no time is not asked again)
    for n, f in (rows[:1] + rows[-1:] if len(rows) > 1 else rows):
        if not f.get("date") and not covered(n) and not ask(n, f):
            working = False
            break
    while working and asked[0] < ASKS:
        ns = sorted(anchors)
        gaps = [(abs(anchors[b] - anchors[a]), a, b) for a, b in zip(ns, ns[1:])
                if any(a < n < b and not f.get("date") for n, f in rows)]
        if not gaps or max(gaps)[0] <= CLOSE:
            break
        _, a, b = max(gaps)
        between = [(n, f) for n, f in rows if a < n < b and not f.get("date")]
        if not ask(*between[len(between) // 2]):
            break
    ns = sorted(anchors)
    for n, f in rows:
        if f.get("date") or not ns:
            continue
        lo = max((a for a in ns if a < n), default=None)
        hi = min((b for b in ns if b > n), default=None)
        if lo is None or hi is None:
            continue                            # never beyond the known times: the newest anchor's date for a picture posted since would be a lie
        f["date"] = _dated[(host, n)] = _iso(anchors[lo] + (anchors[hi] - anchors[lo]) * (n - lo) / (hi - lo))
    if learned:
        _learn(host, learned)
    if len(_dated) > MAX_DATED:
        _dated.clear()


def _title(f):
    """The picture's name as the list shows it: the alt text, which is the title the uploader's file name became ("IMG_1234.jpg") --
    gallery-dl cuts it at the last dot, so it is put back together; the id when the list says nothing."""
    title, ext = (f.get("title") or "").strip(), (f.get("ext") or "").strip()
    return (title + "." + ext if title and ext else title) or str(f["id"])


def _when(text):
    """The time a tile shows as ISO ("2020-05-01T12:00:00+0000" has no colon in its offset, which older Pythons do not read), or ""."""
    text = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", str(text or "").strip())
    return text if re.match(r"\d{4}-\d\d-\d\d", text) else ""


# ---- a forum without a media gallery: its attachment browser ------------------------------------------------

# A tile links to the post its file sits in and shows a small copy. The file is `/attachments/<id>/`, the raw original with no
# Content-Disposition: the tile's alt text, the uploader's file name, names it. The tile shows no time; its post does. Attributes are
# read one by one (a theme puts `class` first, or `alt` before `src`); the post and the file are addressed by their ids, and only the
# small copy is taken from the page (_thumb): nothing a page says sends Sourcerer anywhere.
# **The number in the small copy's name is the DATA's id, not the attachment's** (data/attachments/<bucket>/<data id>-<md5 of the file>.jpg; the
# route wants the attachment id): XenForo numbers the two apart -- an upload nobody attached, a file two posts share -- so
# `/attachments/<data id>/` is, on a forum where they differ, another member's file. That was the viewer's "right picture, then a completely wrong
# one" and what a sync saved under the artist. resolve() asks the post's page which attachment is which; the data id stays the last resort
# and then the file must hash to the md5 in the small copy's name.
_TILE = re.compile(r'<a\b([^>]*)>\s*<img\b([^>]*)>', re.I)
_POST_ID = re.compile(r"\bposts/(\d+)")
_TILE_POST = re.compile(r'href="[^"]*?' + _POST_ID.pattern + r'/?"', re.I)
_TILE_FILE = re.compile(r'src="([^"]*?/attachments/\d+/(\d+)-[^"]+)"', re.I)
_TILE_ALT = re.compile(r'alt="([^"]*)"', re.I)
_THUMB_MD5 = re.compile(r"/attachments/\d+/\d+-([0-9a-f]{32})\.", re.I)      # the file's md5, in its small copy's name
# An attachment's own address -- `attachments/<slug>.<id>/`, `attachments/<id>/`, behind `index.php?` too -- and not a small copy's
# (`data/attachments/<bucket>/<data id>-<md5>.jpg`, whose next part is not the end of the address).
_ROUTE = re.compile(r"attachments/(?:[^/?#]*\.)?(\d+)/?(?:$|[?#])")
_ANCHOR = re.compile(r'id="post-(\d+)"')
_POST_TIME = re.compile(r'id="post-(\d+)"|datetime="([^"]+)"', re.I)
_EXT = re.compile(r"\.(?=[a-z0-9]*[a-z])[a-z0-9]{2,5}$", re.I)       # "a.jpg", not "v2.5": the uploader's name, or a title with a dot
_type_of = kinds.type_of                                                   # (the table lives in kinds.py: Fanbox, Fantia and Mastodon read it too)


_gallery_route = {}            # host -> whether its media gallery exists (only what was settled is kept)


def _get(url):
    """A forum page at an address Sourcerer worked out itself (the gallery's front page, the attachment browser, a post): a 403 on
    it says nothing about the login (net.guess), so it is not counted as a refused one."""
    with net.guess():
        return net.get_text(url)


def _status(e):
    return e.response.status_code if e.response is not None else 0


def _post_clock(host):
    """The name of the clock a forum's posts are dated by (post ids run forward like media ids): its own, apart from the media ids'."""
    return host + "/posts"


def _is_attachment(media):
    """A file of an attachment browser: its key is `xenforo:<host>:a<id>`, where a gallery's is `xenforo:<host>:<id>`."""
    return media.remote_key.rpartition(":")[2].startswith("a")


def _tiles(text):
    """[(post id, small copy, data id, the uploader's file name)] of a browser page (the number in the small copy's name: see above)."""
    out = []
    for link, img in _TILE.findall(text):
        post, file = _TILE_POST.search(link), _TILE_FILE.search(img)
        if post and file:
            alt = _TILE_ALT.search(img)
            out.append((post.group(1), html.unescape(file.group(1)), file.group(2), html.unescape(alt.group(1)).strip() if alt else ""))
    return out


def _thumb(base, src):
    """A tile's small copy as an address: the forum's own, or a public host's (a CDN) -- a page never sends Sourcerer into this
    machine or its network. "" when it would."""
    url = urllib.parse.urljoin(base + "/", src)
    host = urllib.parse.urlsplit(url).hostname or ""
    if host != urllib.parse.urlsplit(base).hostname and not net.public_https(url):
        return ""
    return url


def _name(alt, att_id):
    """(name, filename) of a file by the name its uploader gave it. One with no extension (a title, "v2.5") names no file: it is
    the name's stem and the content type says the extension; with no name at all the id does."""
    ext = _EXT.search(alt)
    return ((alt[:ext.start()] if ext else alt) or att_id), (alt if ext else "")


def _post_attachments(text, page, post_id):
    """({data id: address}, {file name: [addresses]}) of what a post's page says about its attachments: the link of each -- around its small
    copy, which names the data -- and, for the pictures a post shows inline at full size (the attachment's own address in `src`, the file's name
    in `alt`), the name; those are looked for in the post's own part of the page only, where a name may be any thread's "image.jpg".
    Only addresses on the page's own host: nothing a page says sends Sourcerer, and the forum's login, anywhere else (a link to this machine's network)."""
    by_data, by_name = {}, {}
    forum = urllib.parse.urlsplit(page).hostname

    def own(href):
        url = urllib.parse.urljoin(page, html.unescape(href))
        return url if urllib.parse.urlsplit(url).scheme in ("http", "https") and urllib.parse.urlsplit(url).hostname == forum else ""
    for link, img in _TILE.findall(text):
        href, small = re.search(r'href="([^"]*)"', link, re.I), _TILE_FILE.search(img)
        if href and small and _ROUTE.search(html.unescape(href.group(1))) and own(href.group(1)):
            by_data[small.group(2)] = own(href.group(1))
    anchors = [(m.start(), m.group(1)) for m in _ANCHOR.finditer(text)]
    start = next((at for at, pid in anchors if pid == post_id), None)
    if start is not None:
        end = next((at for at, pid in anchors if at > start and pid != post_id), len(text))
        for tag in re.findall(r"<img\b([^>]*)>", text[start:end], re.I):
            src, alt = re.search(r'src="([^"]*)"', tag, re.I), _TILE_ALT.search(tag)
            if src and alt and "/data/attachments/" not in src.group(1) and _ROUTE.search(html.unescape(src.group(1))) and own(src.group(1)):
                by_name.setdefault(html.unescape(alt.group(1)).strip(), set()).add(own(src.group(1)))
    return by_data, by_name


_attachments, _att_lock = {}, threading.Lock()       # (host, data id) -> the address its post's page gave the attachment
_unsettled = {}                                      # (host, data id) -> when the page of its post did not say, or its data id was another file: not asked again soon
_read_posts = {}                                     # post address -> (until, what its page named by data id, by file name): the page read lately, kept whole
_page_locks = {}                                     # forum -> the lock of its page reads: a sync's reads of the pages that name attachments go one at a time
MAX_ATTACHMENTS, MAX_READ_POSTS = 20000, 2000
RETRY_AFTER = 300                                    # seconds: a viewer that is opened again must not fetch a page, or a wrong original, every time


def _known(host, data_id):
    """(settled?, address) from what pages were read already."""
    with _att_lock:
        if (host, data_id) in _attachments:
            return True, _attachments[(host, data_id)]
        return (True, "") if _unsettled.get((host, data_id), 0) > time.time() else (False, "")


def _named(by_data, by_name, data_id, alt):
    """What a page read says of one attachment: its link by data id, else the one picture of its post that has its file name."""
    same = by_name.get(alt) or ()
    return by_data.get(data_id) or (next(iter(same)) if len(same) == 1 else "")


def _settle(host, data_id, found):
    """What a page said of one attachment, kept ("" too: not asked again soon). Called under _att_lock."""
    if found:
        _attachments[(host, data_id)] = found
    else:
        _unsettled[(host, data_id)] = time.time() + RETRY_AFTER


def _attachment_address(root, data_id, alt, post_url):
    """The address of the attachment whose data has this id, from the page of its post ("" when the page does not say). One request per page
    of a thread: every attachment on it is remembered, so the files of a thread's other posts cost nothing.

    A sync asks for twenty files at once, and most of them share a post or a page of a thread: each of them used to read that page for itself
    (a post with six pictures was six requests, each waiting its turn in the forum's lane -- one page every two to three seconds, which was the
    whole speed of a forum's downloads). They now take turns and look again before they read: the page the one before them read has usually
    named theirs. Somebody who waits for the picture (the viewer) is not put behind them: the lane lets him go first."""
    host = _host(root)
    done, found = _known(host, data_id)
    if done:
        return found
    with contextlib.nullcontext() if net.waiting() else (_page_locks.get(host) or _page_locks.setdefault(host, threading.Lock())):
        done, found = _known(host, data_id)
        if done:
            return found
        with _att_lock:
            lately = _read_posts.get(post_url)
            if lately and lately[0] > time.time():    # this post's page was read lately: it said what it says, for its other pictures too
                found = _named(lately[1], lately[2], data_id, alt)
                _settle(host, data_id, found)
                return found
        text, page = _get(post_url)
        by_data, by_name = _post_attachments(text, page, _POST_ID.search(post_url).group(1))
        del text
        found = _named(by_data, by_name, data_id, alt)
        _keep_page(host, post_url, by_data, by_name)
        with _att_lock:
            _settle(host, data_id, found)
    return found


def _keep_page(host, post_url, by_data, by_name):
    """What a post's page named, kept: its attachments' addresses, and the page for RETRY_AFTER."""
    with _att_lock:
        if len(_attachments) > MAX_ATTACHMENTS:
            _attachments.clear()
        if len(_read_posts) > MAX_READ_POSTS:
            _read_posts.clear()
        _attachments.update({(host, data): url for data, url in by_data.items()})
        _read_posts[post_url] = (time.time() + RETRY_AFTER, by_data, by_name)


def _md5_check(expect, key):
    """A check that a file -- bytes, or a path -- is the one whose small copy's name carried this md5. A file that is not is remembered (`key`):
    its data id is another attachment's here, and it is not fetched again for a while."""
    def check(data):
        digest = hashlib.md5()
        if isinstance(data, (bytes, bytearray)):
            digest.update(data)
        else:
            with open(data, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
        if digest.hexdigest() != expect:
            with _att_lock:
                _unsettled[key + ("wrong",)] = time.time() + RETRY_AFTER
            raise RuntimeError("the forum sent another file than the one its list shows (an attachment's number cannot be read off its small copy)")
    return check


def resolve(media):
    """What fetching a file of this forum needs, or None when the address it was listed with is the file's (a gallery's `/full`):
    (address, check). An attachment browser's file is addressed by the number in its small copy's name, which is the data's id and may
    be another attachment's -- the page of its post says which one it is (no check: the page is the forum's word). Where it does not, the
    data id is tried as the attachment id and the file must hash to the md5 in the small copy's name (`check`); with neither it raises,
    so that a picture the forum cannot be asked for is shown as its small copy and a sync fails it, and no other member's file is shown or saved."""
    if not _is_attachment(media):
        return None
    root, data_id = media.url.rsplit("attachments/", 1)[0], media.remote_key.rpartition(":a")[2]
    url = _attachment_address(root, data_id, media.filename or media.name, media.post_url)
    if url:
        return url, None
    key = (_host(root), data_id)
    expect = _THUMB_MD5.search(media.thumb or "")
    if expect and _unsettled.get(key + ("wrong",), 0) <= time.time():
        return media.url, _md5_check(expect.group(1).lower(), key)
    raise RuntimeError("the forum's page of the post does not say which attachment this file is" if not expect else
                       "the forum sent another file than the one its list shows (an attachment's number cannot be read off its small copy)")


def _root(base, indexphp):
    """Where a forum's routes begin: the friendly `<base>/`, or `<base>/index.php?` for a forum that answers only that."""
    return base + ("/index.php?" if indexphp else "/")


_page_style = {}               # host -> how its attachment browser is paged ("path" or "query", see _att_url), once a page after the first brought new files that way


def _att_url(root, member, page, indexphp, style=None):
    """A page of a member's attachment browser. style is how the forum asks for a page: "path", `page-N` after the route (what XenForo's own links do), or "query",
    `?page=N` (`&page=N` behind `index.php?`). None: the usual one of the route, `page-N` behind the friendly route and `&page=N` in the query behind `index.php?`."""
    style = style or ("query" if indexphp else "path")
    if page <= 1:
        tail = ""
    elif style == "path":
        tail = "page-%d" % page
    else:
        tail = ("&page=%d" if indexphp else "?page=%d") % page
    return "%smembers/%s/attachment-browser/%s" % (root, member, tail)


def _own_links(text, member):
    """The addresses on a page that name this member's attachment browser (`.../members/<name>.<id>/attachment-browser/...`)."""
    ident = re.search(r"(\d+)$", urllib.parse.unquote(member))
    if not ident:
        return []
    mine = re.compile(r"[./]%s/attachment-browser" % ident.group(1))
    return [href for href in (html.unescape(h) for h in re.findall(r'href="([^"]*)"', text, re.I)) if mine.search(href)]


def _shapes(links):
    """What a page's links to its own attachment browser look like with the host and the numbers taken out (`/members/N/attachment-browser/?page=N`): for the log, where
    a forum that pages in a way nobody has seen shows how. Anything with a long token in it is left out."""
    out = {re.sub(r"\d+", "N", re.sub(r"^https?://[^/]+", "", link))[:90] for link in links if not re.search(r"[0-9a-f]{16,}", link, re.I)}
    return sorted(out)[:4]


def _pager(text, member):
    """{page number: "path" | "query"}: the pages after the first that the links of this member's attachment browser name on a page, and how they write them. Only the
    numbers and the form are read -- a link a page gives is never followed, the walk builds its own addresses."""
    found = {}
    for href in _own_links(text, member):
        number, form = re.search(r"/page-(\d+)(?!\d)", href), "path"
        if not number:
            number, form = re.search(r"[?&]page=(\d+)(?!\d)", href), "query"
        if number and int(number.group(1)) > 1:
            found.setdefault(int(number.group(1)), form)
    return found


def _uses_media_gallery(url):
    """Whether the forum has a Media Gallery: its front page 404s where the addon is missing (an unknown route). Asked for the forum,
    never for a member -- one the gallery does not know must not switch a gallery forum away -- and once: a rest or a network error
    raises and keeps nothing; any other answer (a refusal, an error page) means the route exists, and gallery-dl goes on as before."""
    host = _host(url)
    if host not in _gallery_route:
        try:
            _get(_base(url) + "/index.php?media/")
            _gallery_route[host] = True
        except requests.HTTPError as e:
            _gallery_route[host] = _status(e) != 404
        # said once per forum and run: which of the two ways a forum's members are read ("it only fetched 20, the attachment browser has 200" -- a forum with a gallery is
        # read through the gallery alone, and its members' attachments are not listed)
        log.info("%s: %s", host, "members are read from its Media Gallery" if _gallery_route[host] else "no Media Gallery: members are read from their attachment browser")
    return _gallery_route[host]


def _has_attachment_browser(url):
    """Whether a member's own profile page links to their attachment browser. A profile that cannot be read, or a page that is not the
    forum's (an error page, a guard's), is a no -- never a rest: that was v0.81's six hours."""
    p, m = _parts(url)
    page = "%s%smembers/%s/" % (_base(url), "/" + (m.group(2) or ""), m.group(4))
    try:
        text = _get(page)[0]
    except requests.HTTPError as e:
        log.info("%s: the member's profile could not be read (%s)", _host(url), _status(e))
        return False
    return bool(_FORUM.search(text) and _own_links(text, m.group(4)))


def _read_times(text):
    """{post id: time} of a thread or post page. XenForo prints each post twice -- an anchor and the message itself -- and the
    post's own time after the first; the datetime a page opens with dates the thread and belongs to no post, and the times
    that follow (an edit, a reaction) are not the post's."""
    times, cur = {}, ""
    for m in _POST_TIME.finditer(text):
        if m.group(1):
            if int(m.group(1)) not in times:
                cur = m.group(1)
                times[int(cur)] = ""
        elif cur:
            times[int(cur)], cur = _when(m.group(2)), ""
    return {k: v for k, v in times.items() if v}


def _post_times(post):
    """What asking about a post tells _fill_dates: {post id: time} of the thread page its address answers with -- the post and its
    neighbours, one request for all. The page also names the post's attachments: kept for _attachment_address, which a sync's download
    of the same post would otherwise read again."""
    text, page = _get(post["url"])
    _keep_page(_host(post["url"]), post["url"], *_post_attachments(text, page, _POST_ID.search(post["url"]).group(1)))
    return _read_times(text)


def _attachment_media(base, root, host, tile, post):
    from . import Media
    post_id, thumb, data_id, alt = tile
    # `url` is what the data id would be as an attachment id: the address resolve() starts from, and a wrong file where the two differ.
    url, (name, filename) = "%sattachments/%s/" % (root, data_id), _name(alt, data_id)
    return Media(remote_key="xenforo:%s:a%s" % (host, data_id), url=url, large=url, name=name, filename=filename,
                 post_url=post["url"], posted=_when(post["date"]), thumb=_thumb(base, thumb), mime=_type_of(alt), video=_type_of(alt).startswith("video/"),
                 # the forum shows its files to members only: the gallery fetches even the small copies through Sourcerer, with the login
                 preview_headers={})


def _attachment_pages(url):
    """A member's attachments, page by page, whole posts newest first. A page's posts are dated by _fill_dates, its files handed on in
    batches of `_gdl.PAGE`. The route is the link's own; after a 403 or 404 on page 1 the other is tried once, and then -- for a link
    with a folder in front of the member (`example.com/watched/members/...`, which a follow list read from a wrong base wrote) -- both
    again from the host's root. There is no end-of-list
    marker: the walk ends on a 404 or a page with nothing new (past the end the forum answers with the last page), never on a short one --
    a tile that is no picture has other markup. Sync's own page cap bounds a forum that never ends.

    **How a forum is paged is not known beforehand** (v0.86: "it fetched 20 files, the attachment browser has 200" -- the second page, asked for as `page-2`, came
    back as the first again, which reads as the end, and the source was then complete with one page): the form the forum's own links use for the pages after the
    first is taken (_pager), what an earlier walk of the forum found to work is used first (_page_style), and when page 2 brings nothing new before any form
    was proved, the other form is asked once. A walk that ends before a page its own links name is an error, never "complete"."""
    p, m = _parts(url)
    base, host, member, indexphp = _base(url), _host(url), m.group(4), bool(m.group(2))
    top = "%s://%s" % (p.scheme, p.netloc.lower())
    page, seen, last, swapped, rooted = 1, set(), None, False, base == top
    style = _page_style.get(host)            # None: the route's usual form, until the forum's own links say another
    verified, tried = host in _page_style, False
    named, files, ended, shapes = {}, 0, "", []          # {page: form} the pages' links named; files listed; why the walk ended; what the first page's links look like
    while True:
        root = _root(base, indexphp)
        try:
            text = _get(_att_url(root, member, page, indexphp, style))[0]
        except requests.HTTPError as e:
            if page == 1 and not swapped and _status(e) in (403, 404):
                indexphp, swapped = not indexphp, True      # the guard answers the friendly route with a bare 403/404: its other way
                continue
            if page == 1 and not rooted and _status(e) in (403, 404):
                base, rooted, indexphp, swapped = top, True, bool(m.group(2)), False
                continue
            if _status(e) != 404:
                _members_only(e, base)
                raise
            text = None                                     # no such page: the end (or a member with no attachments) -- unless it is only the form asked for
        new = [tile for tile in _tiles(text) if tile[2] not in seen] if text else []
        if not new and page > 1 and not verified and not tried:
            # Nothing new on page 2 before any form of asking was proved: the end -- or a forum that does not page the way this asked (it answers the first page
            # again, or with a 404). The other form, once.
            tried = True
            other = "query" if (style or ("query" if indexphp else "path")) == "path" else "path"
            try:
                again = _get(_att_url(root, member, page, indexphp, other))[0]
            except requests.HTTPError:
                again = ""
            more = [tile for tile in _tiles(again) if tile[2] not in seen]
            if more:
                log.info("%s: its attachment browser is paged by %s", host, "?page=N" if other == "query" else "page-N")
                style, text, new = other, again, more
            again = more = None
        if not new:
            if text:
                try:
                    _wall(text, host)                       # a guard's page has no tiles either: that is no end of the list
                except net.SlowDown:
                    net.pause(base, 6 * 3600, "it let only a browser through")
                    raise
            ended = "no page %d" % page if text is None else "nothing new on page %d" % page
            break
        found = _pager(text, member)
        if page == 1:
            shapes = _shapes(_own_links(text, member))
        for number, form in found.items():
            named.setdefault(number, form)
        if style is None and found:
            style = found.get(page + 1) or next(iter(found.values()))      # the forum's own links say how it pages
        if page > 1 and not verified:
            verified = True
            _page_style[host] = style or ("query" if indexphp else "path")
        files += len(new)
        del text, found                                     # (a suspended generator keeps its frame: not a page of HTML it is done with)
        seen.update(tile[2] for tile in new)
        posts = {pid: {"id": pid, "url": "%sposts/%s/" % (root, pid), "date": ""} for pid, *_ in new}
        ids = [int(i) for i in posts]
        seq = ([last] if last is not None and last != ids[0] else []) + ids       # (a post may continue on the next page)
        _fill_dates(_post_clock(host), list(posts.values()), all(a > b for a, b in zip(seq, seq[1:])), _post_times)
        last = ids[-1]
        for i in range(0, len(new), _gdl.PAGE):
            yield [_attachment_media(base, root, host, tile, posts[tile[0]]) for tile in new[i:i + _gdl.PAGE]]
        page += 1
    # The walk ended by itself: said in the log, which is the only place to answer "why only 20 of 200" (a reader that stops early -- a look, a complete source's
    # early stop -- never gets here).
    read = page - 1
    if files:
        log.info("%s: attachment browser of %s: %d file%s on %d page%s (%s)%s", host, member, files, "" if files == 1 else "s", read, "" if read == 1 else "s", ended,
                 # one page of a good many files: a forum that pages some way not known is told by how its links look
                 "; its links to itself: %s" % ", ".join(shapes) if read == 1 and files >= 10 and shapes else "")
    if max(named, default=0) > read:
        said = "%s: the forum's own links name %d pages of this attachment browser, but the walk ended after %d (%s)" % (host, max(named), read, ended)
        if read <= 1:                                   # never past the first page: no way of asking for the others worked -- that is not the end of the list, and not "complete"
            raise RuntimeError(said + ": that is not the end of the list")
        log.warning("%s", said)                         # (it got past page 2, so the way of asking works: a pager that counts more than the browser shows is the forum's own)


def pages(url):
    from . import LoginRequired
    host = _host(url)
    net._stopped(url)
    # a forum without the Media Gallery addon: its member pages 404 and a member's media is its attachment browser
    if _parts(url)[1].group(3).lower() in ("members", "media/users") and not _uses_media_gallery(url):
        yield from _attachment_pages(url)
        return
    if not _gdl.available():
        raise RuntimeError("Forums need gallery-dl, which did not install: Settings > Repair")
    listing = _gdl.items(url, None, _options(url), FIELDS, lock="xenforo:" + host, trace="xenforo")
    last, shown = None, False                      # the id of the last picture of the page before; whether a page came
    while True:
        try:
            batch = next(listing)
        except StopIteration:
            return
        except _gdl.Failed as e:
            # The status, not the digits: a thread id may contain 409.
            status = re.search(r"'(\d{3}) ", str(e))
            status = status.group(1) if status else ""
            if status in ("502", "504"):
                net.gateway(url, int(status))      # nothing behind the forum's gateway: the second answer in a row and it rests (SlowDown), for every reader of it
            if status == "429" or (e.slow and status != "409"):
                net.stop(url, random.uniform(1, 3) * 3600, "it asked Sourcerer to slow down", "%s asked Sourcerer to slow down; it rests for a while" % host)
            if e.slow or status == "409":
                net.stop(url, 6 * 3600, "it let only a browser through", "%s let only a browser through: log in to it under Manage "
                         "Accounts, so Sourcerer can use your login window's pass" % host)
            if status == "404" and not shown and _parts(url)[1].group(3).lower() in ("members", "media/users"):
                # a member the Media Gallery does not know has no page there (the forum's front page answered, so it has the addon): nothing to list,
                # not "could not be reached" at every sweep. NOT the attachment browser instead (v0.81 tried): its error page for such a member has no
                # forum markup, `_wall` read it as a bot check and the whole forum rested for six hours. Only a member whose own profile page -- a forum
                # page, checked -- links to their attachment browser is read from it (a forum whose gallery holds nobody's pictures: their posts do).
                if _has_attachment_browser(url):
                    log.info("%s: no gallery page for this member (404): read from their attachment browser", host)
                    yield from _attachment_pages(url)
                    return
                log.info("%s: no gallery page for this member (404): nothing to list", host)
                return
            if e.auth or status == "403":
                raise LoginRequired("this forum shows it to members only") from e
            raise
        shown = True
        batch = [f for f in batch if f.get("id") and f.get("url")]
        ids = [int(f["id"]) for f in batch if str(f["id"]).isdigit()]
        seq = ([last] if last is not None else []) + ids
        ordered = len(ids) == len(batch) and all(a > b for a, b in zip(seq, seq[1:]))      # newest first, by id, across the pages too
        last = ids[-1] if ids else last
        _fill_dates(host, batch, ordered)
        base = _base(url)
        yield [_media(base, host, f) for f in batch]
        base = _base(url)
