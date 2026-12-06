"""The Recommended view (v0.106): the artists the sites the user is logged in to suggest -- each to follow (Mastodon, Misskey and Bluesky
only, through their APIs: social.py), to make a card of, or to dismiss.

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
"""
import collections
import concurrent.futures
import html
import io
import json
import logging
import re
import threading
import time

from . import accounts, db, imaging, net, sources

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


def get(fresh=False):
    """{"logins": [{key, label, kind, items | error | none}], "dismissed": N}: a login's suggestions from memory unless they are older than KEPT or
    fresh is asked; the logins side by side. Items say whether a card has the account already (`card`) and whether Sourcerer can follow it (`follow`)."""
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
    pictures, out, seen = [], [], set()
    for a in logins:
        kind = a["key"].split(":", 1)[0]
        entry = {"key": a["key"], "label": a["label"] if a["group"] not in ("Mastodon", "Misskey") else "%s (%s)" % (a["group"], a["label"]), "kind": kind}
        if kind in NONE:
            out.append(dict(entry, none=NONE[kind]))
            continue
        with _lock:
            found = dict(_kept.get(a["key"], (0, {"items": []}))[1])
        items = []
        for it in found.pop("items", None) or []:
            try:
                url = sources.normalize(it["url"])
            except Exception:
                continue
            low = url.lower()
            if not url or low in gone or (low, a["key"]) in seen:
                continue
            seen.add((low, a["key"]))
            n = None
            if it.get("avatar") and net.public_https(it["avatar"]):
                n = len(pictures)
                pictures.append((it["avatar"], it.get("avatar_headers")))
            items.append({"url": url, "name": it.get("name") or url, "handle": it.get("handle") or "", "note": _plain(it.get("note")),
                          "picture": n, "card": cards.get(low), "follow": kind in ("bluesky", "mastodon", "misskey")})
        out.append(dict(entry, items=items, **found))
    with _lock:
        _pictures[0] += 1
        _pictures[1] = pictures
        generation = _pictures[0]
    return {"logins": out, "dismissed": len(gone), "generation": generation}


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
