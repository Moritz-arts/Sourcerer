"""The Recommended view (v0.106): the artists the sites the user is logged in to suggest -- each to look at, to follow (Mastodon, Misskey and
Bluesky only, through their APIs: social.py), to make a card of, or to dismiss.

Read only when the view is opened or its Refresh is pressed -- one click each, nothing runs by itself or in a sweep -- one thread per login,
and kept KEPT seconds. What each login is asked (its site module's suggestions()):

    Bluesky      app.bsky.actor.getSuggestions
    Mastodon     /api/v2/suggestions of the login's server
    Misskey      users/recommendation of the login's server
    pixiv        ajax/discovery/users                 } written from the sites' own pages, never run with a login here:
    pixivFanbox  creator.listRecommended              } inside net.guess, read tolerantly, a shape that does not fit is logged

X and Patreon have no list of suggestions Sourcerer can read (X's comes from the web app's signed requests; Patreon's API has none): the
view says so. A dismissed suggestion is kept out for good (setting rec_dismissed, the newest MAX_DISMISSED), one already on a card says
so and opens it, and the pictures go through PICTURES by number -- the page never hands the server an address to fetch.

Since v1.132 a suggestion is an ARTIST, not an account (_joined): the accounts its profile declares come with it, those its bio names only
where the names agree, and two sites' suggestions that are one artist by the rules cards are joined by (follows._Twins) are one. Its row shows
the newest pictures (works: the first page of the account, asked when the row comes into sight -- pixiv's answer brings them) and a click opens all
its accounts in the gallery without a card (preview), starting from that page. Everything of it lives in _artists, in memory: nothing is written.
"""
import collections
import concurrent.futures
import contextlib
import html
import io
import json
import logging
import re
import threading
import time
import urllib.parse

from . import accounts, db, follows, gallery, imaging, net, snapshots, social, sources

log = logging.getLogger(__name__)

KEPT = 1800                     # seconds a login's suggestions are shown again without asking its site
MAX_DISMISSED = 3000
NOTE_CHARS = 220
NONE = {"x": "X gives no list of suggestions Sourcerer can read", "patreon": "Patreon gives no list of suggestions Sourcerer can read"}
SETTING = "rec_dismissed"

_lock = threading.Lock()
_kept = {}                      # login key -> (when, {"items": [...]} or {"error": "..."})
_pictures = [0, []]             # generation, [(address, headers)]: what /api/recommended/picture/<generation>/<n> may fetch
_made = collections.OrderedDict()   # address -> the 128 px JPEG made of it (memory only, as every picture but a card's own)
_artists = {}                   # address of a suggestion -> {"name", "urls", "snap": its account's first page or None}: what works and preview may open
MAX_ARTISTS = 1000              # ... of them kept: a few listings' worth
WORKS = 8                       # pictures in a row (AV_PICS in app.js)


def _ask(key):
    """What one login's site suggests: [{url, name, handle, avatar, avatar_headers?, note}]."""
    kind, _, where = key.partition(":")
    from .sources import bluesky, mastodon, misskey, pixiv, pixivfanbox
    if kind == "bluesky":
        return bluesky.suggestions() or []
    if kind == "mastodon":
        return mastodon.suggestions(where)
    if kind == "misskey":
        return misskey.suggestions(where)
    if kind == "pixiv":
        return pixiv.suggestions()
    return pixivfanbox.suggestions()


def _logins():
    return [a for a in accounts.accounts() if a["logged_in"] and a["key"].split(":", 1)[0] in ("bluesky", "mastodon", "misskey", "pixiv", "pixivfanbox", "x", "patreon")]


def _read(key):
    try:
        found = {"items": _ask(key)}
    except Exception as e:
        log.info("suggestions of %s: %s", key, net.reason(e))
        found = {"error": e.args[0] if isinstance(e, (sources.LoginRequired, RuntimeError)) and e.args else net.reason(e)}
    with _lock:
        _kept[key] = (time.monotonic(), found)
    return found


def _plain(note):
    """A bio as one short line of text (Mastodon's is HTML)."""
    text = re.sub(r"<br\s*/?>|</p>", " ", note or "", flags=re.I)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()
    return text if len(text) <= NOTE_CHARS else text[:NOTE_CHARS - 1].rstrip() + "…"


def dismissed():
    try:
        got = json.loads(db.get_setting(SETTING) or "[]")
    except ValueError:
        got = []
    return [u for u in got if isinstance(u, str)]


def dismiss(url, on=True):
    """Keep a suggestion out (or, with on false and no url, bring every dismissed one back)."""
    with _lock:
        have = dismissed()
        if not on:
            have = [u for u in have if url and u != url.lower()]
        elif url.lower() not in have:
            have = (have + [url.lower()])[-MAX_DISMISSED:]
        db.set_setting(SETTING, json.dumps(have))
    return len(have)


def _joined(found):
    """The accounts the logins suggest, [(login key, entry)] in the order shown, as artists: [{"login", "urls", "entry"}], urls with the
    suggested account first and never two of one site."""
    twins, out = follows._Twins(cards=False), []
    for key, it in found:
        try:
            url = sources.normalize(it["url"])
        except Exception:
            continue
        kind, name, links = sources.kind_of(url), it.get("name") or "", it.get("links") or []
        n = twins.owner.get(url.lower())
        if n is None:
            n = twins.find(name, {kind}, url, links)
        if n is None:
            n = len(out)
            out.append({"login": key, "urls": [], "entry": it})
            twins.register(n, name, True)
        names = {k for k in (follows.name_key(name), follows._base_key(name), follows.handle_key(url)) if len(k) >= twins.MIN}
        # What the profile declares is the artist's own word; a bio names friends as often, so the names have to say the same.
        for u in [url] + links + [m for m in it.get("mentions") or [] if _alike(names, m)]:
            if sources.kind_of(u) not in twins.kinds[n] and u.lower() not in twins.owner:
                out[n]["urls"].append(u)
                twins.attach(n, sources.kind_of(u), u, links if u == url else (), name if u == url else None)
    return out


def _alike(names, url):
    theirs = follows.handle_key(url)
    return bool(theirs) and any(theirs == k or follows.near(theirs, k) for k in names)


def get(fresh=False):
    """{"logins": [{key, label, kind, items | error | none}], "dismissed": N}: a login's suggestions from memory unless they are older than KEPT or
    fresh is asked; the logins side by side, an artist two of them suggest under the first. Items say whether a card has one of the accounts already
    (`card`) and, per account (`sites`), whether Sourcerer can follow it (`follow`)."""
    logins = _logins()
    now = time.monotonic()
    with _lock:
        ask = [a["key"] for a in logins if a["key"].split(":", 1)[0] not in NONE and (fresh or now - _kept.get(a["key"], (-1e9,))[0] > KEPT)]
    if ask:
        with concurrent.futures.ThreadPoolExecutor(min(6, len(ask))) as pool:
            list(pool.map(_read, ask))
    with db.connect() as con:
        cards = {}
        for row in con.execute("SELECT artist_id, url FROM sources"):
            cards.setdefault(sources.normalize(row["url"]).lower(), row["artist_id"])
    gone = set(dismissed())
    with _lock:
        read = {a["key"]: _kept.get(a["key"], (0, {"items": []}))[1] for a in logins}
    artists = _joined([(key, it) for key, got in read.items() for it in got.get("items") or []])
    can = {a["key"].split(":", 1)[0] for a in logins} & set(social.SITES)
    pictures, out = [], []
    for a in logins:
        kind = a["key"].split(":", 1)[0]
        entry = {"key": a["key"], "label": a["label"] if a["group"] not in ("Mastodon", "Misskey") else "%s (%s)" % (a["group"], a["label"]), "kind": kind}
        if kind in NONE:
            out.append(dict(entry, none=NONE[kind]))
            continue
        items = []
        for artist in artists:
            it, urls = artist["entry"], artist["urls"]
            if artist["login"] != a["key"] or any(u.lower() in gone for u in urls):
                continue
            url, n = urls[0], None
            if it.get("avatar") and net.public_https(it["avatar"]):
                n = len(pictures)
                pictures.append((it["avatar"], it.get("avatar_headers")))
            items.append({"url": url, "name": it.get("name") or url, "handle": it.get("handle") or "", "note": _plain(it.get("note")),
                          "picture": n, "card": next((cards[u.lower()] for u in urls if u.lower() in cards), None),
                          "sites": [{"url": u, "site": sources.site_name(u), "kind": sources.kind_of(u), "host": sources._host(u),
                                     "follow": sources.kind_of(u) in can} for u in urls]})
            with _lock:
                was = _artists.pop(url, None)         # (put back at the end: the oldest go first)
                seen, media = time.time(), it.get("works")
                _artists[url] = {"name": it.get("name") or url, "urls": urls, "asking": was["asking"] if was else threading.Lock(),
                                 "snap": was["snap"] if was and was["snap"] and not fresh else snapshots.Snap(seen, media, seen) if media else None}
        out.append(dict(entry, items=items, **{k: v for k, v in read[a["key"]].items() if k != "items"}))
    with _lock:
        for old in list(_artists)[:-MAX_ARTISTS]:
            del _artists[old]
        _pictures[0] += 1
        _pictures[1] = pictures
        generation = _pictures[0]
    return {"logins": out, "dismissed": len(gone), "generation": generation}


def _artist(url):
    """A suggestion by its address. KeyError: none that was listed -- the page cannot name an account of its own choice."""
    with _lock:
        return _artists[url]


def _looked(artist):
    """The suggestion's newest posts: what its listing brought, else the first page of its account -- one look, kept as long as the suggestion."""
    with artist["asking"]:                        # (the row and a click on it: one request, not two)
        if not artist["snap"]:
            url = artist["urls"][0]
            # Nobody is stood waiting by a login that is read like a person (pixiv, pixivFanbox): its lane keeps its pace and its breaks.
            with contextlib.nullcontext() if accounts.careful(sources.account_key(url)) else net.interactive():
                with contextlib.closing(sources.site_for(url).pages(url)) as pages:
                    page, now = list(next(pages, [])), time.time()
            artist["snap"] = snapshots.Snap(now, page, now)
        return artist["snap"]


def works(url):
    """[{thumb, date}] of the newest pictures of a suggestion, for its row; clips without a still are passed over."""
    shown = [m for m in _looked(_artist(url)).items if (m.thumb or m.large or m.url) and not gallery._no_still(m)][:WORKS]
    return [{"thumb": "/api/recommended/work?" + urllib.parse.urlencode({"u": url, "k": m.remote_key}), "date": m.posted or ""} for m in shown]


def work(url, key):
    """(content type, bytes) of one of them, small, as the Artists view's are. KeyError: not one of this suggestion's."""
    def find():
        snap = _artist(url)["snap"]
        m = next((x for x in snap.items if x.remote_key == key), None) if snap else None
        if m is None:
            raise KeyError(key)
        return m, sources.site_for(url)
    return gallery.small_picture(("recommended", key), find)


def preview(url):
    """The suggestion for gallery.open_gallery: (name, its accounts as source rows), the first one shown at once from the page its row read."""
    artist = _artist(url)
    return artist["name"], [{"id": -n, "artist_id": None, "url": u, "snap": artist["snap"] if n == 1 else None}
                            for n, u in enumerate(artist["urls"], 1)]


def picture(generation, n):
    """The suggestion's profile picture, 128 px, made in memory. KeyError: no such picture (an older listing's number)."""
    with _lock:
        if generation != _pictures[0] or not 0 <= n < len(_pictures[1]):
            raise KeyError(n)
        url, headers = _pictures[1][n]
        data = _made.get(url)
    if data is None:
        _ctype, raw = net.fetch_picture(url, headers=headers, limit=6 << 20, allow_video=False)
        data = imaging.avatar(io.BytesIO(raw))
        with _lock:
            _made[url] = data
            while len(_made) > 400:
                _made.popitem(last=False)
    return data
