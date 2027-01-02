"""The Recommended view (v0.106): the artists the sites the user is logged in to suggest -- each to look at, to follow (social.py; the artist's
own page where Sourcerer cannot), to make a card of, or to dismiss -- and, for Merge sources, further accounts of the artists the user has.

Read only when the view is opened or its Refresh is pressed -- one click each, nothing runs by itself or in a sweep -- one thread per login,
and kept KEPT seconds. What each login is asked (its site module's suggestions()):

    Bluesky      app.bsky.actor.getSuggestions
    Mastodon     /api/v2/suggestions of the login's server
    Misskey      users/recommendation of the login's server
    pixiv        ajax/discovery/users                 } written from the sites' own pages, never run with a login here:
    pixivFanbox  creator.listRecommended              } inside net.guess, read tolerantly, a shape that does not fit is logged

X and Patreon have no list of suggestions Sourcerer can read (X's comes from the web app's signed requests; Patreon's API has none): the
view says so. A dismissed suggestion is kept out for good (setting rec_dismissed, the newest MAX_DISMISSED) and the pictures go through
PICTURES by number -- the page never hands the server an address to fetch.

Since v1.132 a suggestion is an ARTIST, not an account (_joined): the accounts its profile declares come with it, those its bio names only
where the names agree, and two sites' suggestions that are one artist by the rules cards are joined by (follows._Twins) are one. A click opens all
its accounts in the gallery without a card (preview). Everything of it lives in _artists, in memory: nothing is written.

Since v1.133 (the user: "not filtered by source") it is ONE list, the logins' suggestions in turns, and a row's pictures are not one account's:
a card's are its snapshots, at no request; else the accounts are asked one after another until there are ENOUGH pictures, the site that refuses
most last (_looked). An account that is suggested, or named by a card's profile, and belongs to an artist who has a card WITHOUT it is no new
artist but a further account of that one (_more): "you have them on X, they are on Pixiv too". That takes no request either: what the profiles
and bios name was kept when they were read (sources.links, sources.mentions). Since v1.134 the page shows those in Merge sources only; a row in
sight there asks for the account's profile picture (face), to compare it with the card's.
"""
import base64
import collections
import concurrent.futures
import contextlib
import html
import io
import itertools
import json
import logging
import re
import threading
import time
import urllib.parse

import requests

from . import accounts, db, follows, gallery, imaging, net, snapshots, social, sources

log = logging.getLogger(__name__)

KEPT = 1800                     # seconds a login's suggestions are shown again without asking its site
MAX_DISMISSED = 3000
NOTE_CHARS = 220
NONE = {"x": "X", "patreon": "Patreon"}        # logins whose site gives no list of suggestions Sourcerer can read
SETTING = "rec_dismissed"
APART = "rec_apart"             # ... and the accounts marked "Not the same" in Merge sources: each list is brought back where it was made

_lock = threading.Lock()
_kept = {}                      # login key -> (when, {"items": [...]} or {"error": "..."})
_pictures = [0, []]             # generation, [(address, headers)]: what /api/recommended/picture/<generation>/<n> may fetch
_made = collections.OrderedDict()   # address -> the 128 px JPEG made of it (memory only, as every picture but a card's own)
_artists = {}                   # address of a suggestion -> {"name", "urls", "card", "looks": [(address, its newest posts)]}: what works and preview may open
MAX_ARTISTS = 3000              # ... of them kept: a few listings' worth
WORKS = 8                       # pictures in a row (AV_PICS in app.js)
ENOUGH = 4                      # ... after which no further account of the artist is asked for more
FACE_DAYS = 30                  # the picture of an offered account is kept this long (table `offered`) before its site is asked again
ASKED = ("bluesky", "mastodon", "misskey", "pixiv", "x")     # whose account is asked first for them; the rest after these (pixivFanbox: bot checks)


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


def dismissed(setting=SETTING):
    try:
        got = json.loads(db.get_setting(setting) or "[]")
    except ValueError:
        got = []
    return [u for u in got if isinstance(u, str)]


def dismiss(url, on=True, setting=SETTING):
    """Keep a suggestion out (or, with on false and no url, bring every dismissed one back)."""
    with _lock:
        have = dismissed(setting)
        if not on:
            have = [u for u in have if url and u != url.lower()]
        elif url.lower() not in have:
            have = (have + [url.lower()])[-MAX_DISMISSED:]
        db.set_setting(setting, json.dumps(have))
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


def _sites(urls, can, followed):
    return [{"url": u, "site": sources.site_name(u), "kind": sources.kind_of(u), "host": sources._host(u), "follow": sources.kind_of(u) in can,
             "following": u.lower() in followed} for u in urls]


def _keep(name, urls, card=None, media=None, fresh=False):
    """The artist under its first address, for works and preview -- with the looks it had, unless fresh."""
    with _lock:
        was = _artists.pop(urls[0], None)             # (put back at the end: the oldest go first)
        seen = time.time()
        _artists[urls[0]] = {"name": name, "urls": urls, "card": card, "asking": was["asking"] if was else threading.Lock(),
                             "looks": was["looks"] if was and was["looks"] and not fresh else [(urls[0], snapshots.Snap(seen, media, seen))] if media else []}
        for old in list(_artists)[:-MAX_ARTISTS]:
            del _artists[old]


def _lane(urls, card=None):
    """What a row's look waits behind in the page: one at a time per site it asks first."""
    return "card" if card else sources.kind_of(min(urls, key=_turn))


def _turn(url):
    kind = sources.kind_of(url)
    return ASKED.index(kind) if kind in ASKED else len(ASKED)


def _known():
    """What is in memory and in the cards, no site asked: (logins, {login: its answer}, the cards (follows._Twins), dismissed, what the follow lists
    name, [(artist, its card or None)])."""
    logins, twins, gone = _logins(), follows._Twins(), set(dismissed()) | set(dismissed(APART))
    with db.connect() as con:
        followed = {r[0] for r in con.execute("SELECT url FROM followed")}
    with _lock:
        read = {a["key"]: _kept.get(a["key"], (0, {"items": []}))[1] for a in logins}
    artists = []
    for artist in _joined([(key, it) for key, got in read.items() for it in got.get("items") or []]):
        urls, it = artist["urls"], artist["entry"]
        card = next((twins.owner[u.lower()] for u in urls if u.lower() in twins.owner), None)
        if card is None:                              # (by the rules an account of a follow list joins a card by: what the profiles name, a sure account name)
            card = twins.find(it.get("name") or "", {sources.kind_of(u) for u in urls}, urls[0], [u.lower() for u in urls[1:]])
        artists.append((artist, card))
    return logins, read, twins, gone, followed, artists


def _more(twins, gone, followed, artists, can):
    """Further accounts of the artists who have a card: [{"card", "sites": [{..., "why"}]}], the user's own cards first. What the card's
    profiles name themselves, what a bio names under the same name, and what a login's site suggested -- less what a card has, a login follows or the user
    dismissed, and never a second account of one site (that is usually another person: follows.py)."""
    with db.connect() as con:
        names = dict(con.execute("SELECT id, name FROM artists").fetchall())
        gone = gone | {r[0] for r in con.execute("SELECT url FROM offered WHERE gone")}      # (face: there is no such account)
    found = {}
    offers = itertools.chain(
        ((card, u, "named in their profile") for card, links in twins.declared.items() for u in sorted(links)),
        ((card, u, "recommended by " + sources.site_name(artist["urls"][0])) for artist, card in artists if card for u in artist["urls"]),
        ((card, u, "named in their bio") for card, said in twins.mentions.items() for u in sorted(said)
         if _alike(twins.keys.get(card, set()) | twins.hkeys.get(card, set()), u)))
    for card, url, why in offers:
        key, kind = url.lower(), sources.kind_of(url)
        have = found.setdefault(card, {})
        if card in names and kind != "unsupported" and key not in twins.owner and key not in followed and key not in gone \
                and kind not in twins.kinds[card] and kind not in {sources.kind_of(u) for u in have}:
            have[url] = why
    out = []
    for card in sorted((c for c in found if found[c]), key=lambda c: (twins.listed[c], -c)):
        urls = list(found[card])
        _keep(names[card], urls, card)
        out.append({"card": card, "sites": [dict(s, why=found[card][s["url"]]) for s in _sites(urls, can, followed)]})
    return out


def more():
    """Merge sources: {"more": [...] (_more), "dismissed": how many accounts are marked "Not the same"}. No site is asked."""
    _logins_, _read_, twins, gone, followed, artists = _known()
    return {"more": _more(twins, gone, followed, artists, social.followable()), "dismissed": len(dismissed(APART))}


def get(fresh=False):
    """{"logins": [label], "notes": [{text, bad}], "items": [...], "dismissed": N, "generation"}: a login's suggestions from memory unless they are
    older than KEPT or fresh is asked; the logins side by side, their artists in turns. Items say whether a card has one of the accounts already (`card`) and,
    per account (`sites`), whether Sourcerer can follow it (`follow`) and a login does (`following`). One that is a further account of a card is in more()."""
    now = time.monotonic()
    with _lock:
        ask = [a["key"] for a in _logins() if a["key"].split(":", 1)[0] not in NONE and (fresh or now - _kept.get(a["key"], (-1e9,))[0] > KEPT)]
    if ask:
        with concurrent.futures.ThreadPoolExecutor(min(6, len(ask))) as pool:
            list(pool.map(_read, ask))
    logins, read, twins, gone, followed, artists = _known()
    can = social.followable()
    offered = {(o["card"], s["url"].lower()) for o in _more(twins, gone, followed, artists, can) for s in o["sites"]}
    moved = {id(artist) for artist, card in artists if any((card, u.lower()) in offered for u in artist["urls"])}
    labels, notes, turns, pictures = [], [], [], []
    for a in logins:
        kind = a["key"].split(":", 1)[0]
        if kind in NONE:
            continue
        label = a["label"] if a["group"] not in ("Mastodon", "Misskey") else "%s (%s)" % (a["group"], a["label"])
        labels.append(label)
        if read[a["key"]].get("error"):
            notes.append({"text": "%s could not be read: %s" % (label, read[a["key"]]["error"]), "bad": True})
        items = []
        for artist, card in artists:
            it, urls = artist["entry"], artist["urls"]
            if artist["login"] != a["key"] or id(artist) in moved or any(u.lower() in gone for u in urls):
                continue
            n = None
            if it.get("avatar") and net.public_https(it["avatar"]):
                n = len(pictures)
                pictures.append((it["avatar"], it.get("avatar_headers")))
            name = it.get("name") or urls[0]
            items.append({"url": urls[0], "name": name, "handle": it.get("handle") or "", "note": _plain(it.get("note")), "picture": n, "card": card,
                          "sites": _sites(urls, can, followed), "lane": _lane(urls, card)})
            _keep(name, urls, card, it.get("works"), fresh)
        turns.append(items)
    none = [NONE[k] for k in NONE if any(a["key"] == k for a in logins)]
    if none:
        notes.append({"text": "%s %s no list of suggestions Sourcerer can read." % (" and ".join(none), "give" if len(none) > 1 else "gives"), "bad": False})
    with _lock:
        _pictures[0] += 1
        _pictures[1] = pictures
        generation = _pictures[0]
    return {"logins": labels, "notes": notes, "items": [it for turn in itertools.zip_longest(*turns) for it in turn if it],
            "dismissed": len(dismissed()), "generation": generation}


def _artist(url):
    """A suggestion by its address. KeyError: none that was listed -- the page cannot name an account of its own choice."""
    with _lock:
        return _artists[url]


def addresses():
    """Every account suggested or offered so far: the icons of their sites may be fetched (server._icon_places)."""
    with _lock:
        return [u for a in _artists.values() for u in a["urls"]]


def listed(url, card):
    """The account as a card keeps it, when it was offered for this card (_more). KeyError: it was not."""
    with _lock:
        artist = next((a for a in _artists.values() if a["card"] == card and url in a["urls"]), None)
    if artist is None:
        raise KeyError(url)
    return sources.normalize(url)


def _patient(url):
    """Around a request somebody looks at a row for. Nobody is stood waiting by a login that is read like a person (pixiv, pixivFanbox): its lane keeps
    its pace and its breaks."""
    return contextlib.nullcontext() if accounts.careful(sources.account_key(url)) else net.interactive()


def face(url, card):
    """The profile picture of an account Merge sources offers for this card, to compare it with the card's -- or of a suggestion whose list named none (card: the
    one it has, or None): {"picture": a data: address or "", "gone": there
    is no such account}. From the suggestion that named it, else its site is asked, once in FACE_DAYS -- X without the login. KeyError: not offered."""
    url, key = listed(url, card), url.lower()
    with db.connect() as con:
        row = con.execute("SELECT data, gone FROM offered WHERE url = ? AND at > datetime('now', ?)", (key, "-%d days" % FACE_DAYS)).fetchone()
    data, gone = row or (None, 0)
    if not row:
        with _lock:
            info = next((it for _at, got in _kept.values() for it in got.get("items") or [] if it["url"].lower() == key and it.get("avatar")), None)
        try:
            if not info:
                with _patient(url):
                    info = (sources.x.profile(url, guest=True) if sources.kind_of(url) == "x" else sources.profile(url)) or {}
        except requests.HTTPError as e:
            # Deleted, renamed, or a site whose /@name only looks like Mastodon's. Anything else says nothing about the account.
            if e.response is None or e.response.status_code not in (404, 410):
                raise
            info, gone = {}, 1
        if info.get("avatar") and net.public_https(info["avatar"]):
            _ctype, raw = net.fetch_picture(info["avatar"], headers=info.get("avatar_headers"), limit=6 << 20, allow_video=False)
            data = imaging.avatar(io.BytesIO(raw))
        with db.connect() as con:
            con.execute("DELETE FROM offered WHERE at < datetime('now', ?)", ("-%d days" % FACE_DAYS,))
            con.execute("INSERT OR REPLACE INTO offered (url, data, gone) VALUES (?, ?, ?)", (key, data, gone))
    return {"picture": "data:image/jpeg;base64," + base64.b64encode(data).decode() if data else "", "gone": bool(gone)}


def _shown(looks):
    """The pictures of these looks that have a still, newest first."""
    return sorted((m for _u, snap in looks for m in snap.items if (m.thumb or m.large or m.url) and not gallery._no_still(m)),
                  key=lambda m: m.posted or "", reverse=True)


def _looked(artist):
    """The suggestion's newest posts, [(address, Snap)]: what its listing brought; a card's own snapshots; else the first page of its accounts, one after
    another until there are ENOUGH pictures -- kept as long as the suggestion. An account that cannot be read is passed over (the user's rows showed
    nothing but pixivFanbox's bot check although the artist's other accounts could be read); only when none can does the row say why."""
    with artist["asking"]:                        # (the row and a click on it: one request, not two)
        looks, failed = artist["looks"], []
        if not looks and artist["card"]:
            with db.connect() as con:
                rows = con.execute("SELECT id, url FROM sources WHERE artist_id = ?", (artist["card"],)).fetchall()
            looks += [(r["url"], snap) for r, snap in ((r, snapshots.load(r["id"])) for r in rows) if snap and snap.items]
        if not looks:
            for url in sorted(artist["urls"], key=_turn):
                try:
                    with _patient(url):
                        with contextlib.closing(sources.site_for(url).pages(url)) as pages:
                            page, now = list(next(pages, [])), time.time()
                except Exception as e:
                    failed.append("%s: %s" % (sources.site_name(url), e.args[0] if isinstance(e, sources.LoginRequired) and e.args else net.reason(e)))
                    continue
                looks.append((url, snapshots.Snap(now, page, now)))
                if len(_shown(looks)) >= ENOUGH:
                    break
        if not looks and failed:
            raise RuntimeError("; ".join(failed))
        return looks


def works(url):
    """[{thumb, date}] of the newest pictures of a suggestion, for its row; clips without a still are passed over."""
    return [{"thumb": "/api/recommended/work?" + urllib.parse.urlencode({"u": url, "k": m.remote_key}), "date": m.posted or ""}
            for m in _shown(_looked(_artist(url)))[:WORKS]]


def work(url, key):
    """(content type, bytes) of one of them, small, as the Artists view's are. KeyError: not one of this suggestion's."""
    def find():
        for at, snap in _artist(url)["looks"]:
            for m in snap.items:
                if m.remote_key == key:
                    return m, sources.site_for(at)
        raise KeyError(key)
    return gallery.small_picture(("recommended", key), find)


def preview(url):
    """The suggestion for gallery.open_gallery: (name, its accounts as source rows), one its row read shown at once from that."""
    artist = _artist(url)
    looks = dict(artist["looks"])
    return artist["name"], [{"id": -n, "artist_id": None, "url": u, "snap": looks.get(u)} for n, u in enumerate(artist["urls"], 1)]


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
