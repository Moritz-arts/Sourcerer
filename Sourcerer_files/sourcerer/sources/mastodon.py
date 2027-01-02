"""Mastodon and other servers speaking its API (the fediverse). Public posts need no login.

A profile URL is https://<server>/@<user> (or /users/<user>). For an account
from another server seen through this one (https://a.social/@user@b.social),
b.social is asked directly: only an account's own server has all its posts.

Some servers show their API to logged-in users only (401), and followers-only
posts need a follower's login. A login is per server ("mastodon:<server>"):
Sourcerer registers itself there as an app and the server's own "Authorize"
page, opened in the login window, hands out a read-only token (OAuth, with
the out-of-band redirect desktop apps use). The token goes with this
server's API requests only.
"""
import json
import logging
import re
import urllib.parse

import requests

from .. import accounts, config, net
from . import kinds, misskey

log = logging.getLogger(__name__)
KIND = "mastodon"
LABEL = "Mastodon"
OOB = "urn:ietf:wg:oauth:2.0:oob"
# write:follows and write:favourites for Follow and Like (v0.94): a login made before can only read and is asked to log in again when one is used.
SCOPES = "read write:follows write:favourites write:statuses"

_URL = re.compile(r"^https?://([^/\s]+)/(?:@|users/)([^/@?#\s]+)(?:@([^/?#\s]+))?", re.I)
# Sites whose profile links look like the fediverse's (/@name, /users/name)
# but are not -- pixiv's /users/123 was once taken for a Mastodon account, skeb's and postype's /@name were offered as one.
_NOT_FEDIVERSE = {"youtube.com", "tiktok.com", "medium.com", "threads.net", "threads.com",
                  "bsky.app", "linktr.ee", "pixiv.net", "deviantart.com", "x.com",
                  "twitter.com", "patreon.com", "instagram.com", "facebook.com",
                  "reddit.com", "tumblr.com", "artstation.com", "github.com",
                  "donmai.us", "e621.net", "e926.net", "gelbooru.com", "rule34.xxx", "yande.re",
                  "konachan.com", "konachan.net", "safebooru.org", "aibooru.online",
                  "skeb.jp", "postype.com", "substack.com", "archiveofourown.org"}
# What Add account offers to pick for a Mastodon login, beside the servers the cards read (server -> the name it goes by). Any other server is typed in.
KNOWN = {"mastodon.social": "mastodon.social", "pawoo.net": "Pawoo", "baraag.net": "Baraag", "aethy.com": "Aethy", "mstdn.jp": "mstdn.jp"}
PAGE = 40   # the API's maximum
FOLLOWING = 80   # the maximum of the account lists
MAX_FOLLOW_PAGES = 250   # 20 000 follows; a Link header that loops would never end


def _parse(url):
    m = _URL.match(url.strip())
    host = m.group(1).lower() if m else ""
    if not m or host in _NOT_FEDIVERSE or host.split(".", 1)[-1] in _NOT_FEDIVERSE:
        return None
    server, user, home = m.group(1), m.group(2), m.group(3)
    return (home or server), user


def match(url):
    return _parse(url) is not None


def normalize(url):
    """https://<server>/@<user>[@<home>], whatever page of the profile was given."""
    m = _URL.match(url.strip())
    return "https://%s/@%s%s" % (m.group(1), m.group(2), "@" + m.group(3) if m.group(3) else "")


def account_key(url):
    return "mastodon:" + _parse(url)[0].lower()


_dead = {}      # server -> the token it refused: not sent again (a new login is another token)


def _auth(server, force=False):
    data = accounts.secrets("mastodon:" + server.lower())
    if not data or (not force and _dead.get(server.lower()) == data["token"]):
        return None
    return {"Authorization": "Bearer " + data["token"]}


def _api(server, path, params=None):
    check = path == "accounts/verify_credentials"
    url, auth = "https://%s/api/v1/%s" % (server, path), _auth(server, force=check)
    try:
        try:
            return net.get_json(url, params, headers=auth)
        except requests.HTTPError as e:
            # A token the server took back makes even public reads a 401: read
            # as a visitor then. The account check says the login ran out. A
            # refused login is counted by net (three in a row rest the whole
            # server), so the token goes once only, not with every request.
            if not (auth and not check and e.response is not None and e.response.status_code == 401):
                raise
            _dead[server.lower()] = auth["Authorization"][7:]
            return net.get_json(url, params)
    except requests.HTTPError as e:
        # 401: a server whose API is for its users only (or a token it no
        # longer takes); 403 with a JSON answer: Pleroma's and Akkoma's way to
        # say the same. A 403 page is something else -- a bot check.
        r = e.response
        if r is not None and (r.status_code == 401 or (r.status_code == 403 and
                              "json" in r.headers.get("Content-Type", ""))):
            from . import LoginRequired
            raise LoginRequired("%s shows this to its logged-in users only" % server) from e
        raise


class NotMastodon(Exception):
    """The server answers a Misskey's way: misskey.py has learned it and reads it from now on."""


def _account(url):
    server, user = _parse(url)
    try:
        return server, _api(server, "accounts/lookup", {"acct": user})
    except requests.HTTPError as e:
        # A Misskey has no Mastodon API (404): a follow list of a Mastodon server names such accounts, and
        # their links look like any other. Found out once, then the link is recognised as Misskey.
        if e.response is not None and e.response.status_code == 404 and misskey.probe(server):
            raise NotMastodon(server) from e
        raise


# ---- logging in (Manage Accounts) ---------------------------------------------------

def server_of(text):
    """The server a typed name or link stands for: baraag.net, https://baraag.net/@a."""
    text = text.strip()
    parsed = _parse(text) if "/" in text.split("://", 1)[-1] else None
    return (parsed[0] if parsed else
            urllib.parse.urlparse(text if "://" in text else "https://" + text).hostname or "").lower()


def start_login(server):
    """Sourcerer as an app on the server (asked for afresh with every login,
    so a server that forgot it does not matter), then the URL of the page
    where the user lets it read: (url, finish(code))."""
    app = net.post_json("https://%s/api/v1/apps" % server, data={
        "client_name": "Sourcerer", "redirect_uris": OOB, "scopes": SCOPES,
        "website": "https://github.com/%s" % config.REPO})
    url = "https://%s/oauth/authorize?%s" % (server, urllib.parse.urlencode({
        "client_id": app["client_id"], "response_type": "code", "redirect_uri": OOB, "scope": SCOPES}))

    def finish(code):
        token = net.post_json("https://%s/oauth/token" % server, data={
            "grant_type": "authorization_code", "code": code, "client_id": app["client_id"],
            "client_secret": app["client_secret"], "redirect_uri": OOB, "scope": SCOPES})["access_token"]
        me = net.get_json("https://%s/api/v1/accounts/verify_credentials" % server,
                          headers={"Authorization": "Bearer " + token})
        accounts.save_token("mastodon:" + server, "login window", token=token,
                            user="@%s@%s" % (me.get("username", "?"), server),
                            client_id=app["client_id"], client_secret=app["client_secret"])
    return url, finish


def logout(key):
    """Take the token back on the server too (Settings there lists Sourcerer until then)."""
    data = accounts.load(key) or {}
    if not data.get("token") or not data.get("client_id"):
        return
    try:
        net.post_json("https://%s/oauth/revoke" % key.split(":", 1)[1], data={
            "client_id": data["client_id"], "client_secret": data["client_secret"], "token": data["token"]})
    except Exception as e:
        import logging
        logging.getLogger(__name__).info("%s: token not revoked: %s", key, net.reason(e))


def still_logged_in(key):
    server = key.split(":", 1)[1]
    try:
        _api(server, "accounts/verify_credentials")
        return True
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            return False
        raise
    except Exception as e:
        if e.__class__.__name__ == "LoginRequired":
            return False
        raise


def following(key):
    """(list name, pages) of the accounts the login follows, newest follow first."""
    server = key.split(":", 1)[1]
    me = _api(server, "accounts/verify_credentials")

    def pages():
        url, params, seen = "https://%s/api/v1/accounts/%s/following" % (server, me["id"]), {"limit": FOLLOWING}, set()
        while url and url not in seen and len(seen) < MAX_FOLLOW_PAGES:
            seen.add(url)
            found, url = net.get_json_next(url, params, headers=_auth(server))
            params = None                  # the Link header's address carries them
            if url and len(seen) >= MAX_FOLLOW_PAGES:
                log.warning("%s: the list of followed accounts was cut at %d pages", server, MAX_FOLLOW_PAGES)
            yield [{"url": a["url"], "name": re.sub(r":[\w+-]+:", "", a.get("display_name") or "").strip() or a.get("username", ""),
                    "avatar": "" if (a.get("avatar_static") or "").endswith("/missing.png") else a.get("avatar_static") or "",
                    "links": _links(a), "mentions": _mentions(a)}
                   for a in found if a.get("url")]
    yield "", pages()


def _links(account):
    """The accounts the profile declares in its fields (the ones it verified with rel=me too). Not its bio: that names
    friends and collaborators as often as itself."""
    from . import profile_links
    return profile_links([f.get("value") for f in account.get("fields") or []])


def _mentions(account):
    from . import bio_links
    return bio_links(account.get("note"))


def profile(url):
    from . import LoginRequired
    try:
        server, account = _account(url)
    except NotMastodon:
        return misskey.profile(url)
    except LoginRequired:
        mine = _through(url)
        if not mine:
            raise
        server, account = _parse(url)[0], _read(mine, "accounts/%s" % _their_id(mine, url))
    # Display names carry custom emoji as :shortcode:, which no folder should.
    name = re.sub(r":[\w+-]+:", "", account.get("display_name") or "").strip()
    avatar = account.get("avatar_static") or account.get("avatar") or ""
    return {"name": name or account.get("username") or "",
            "handle": "@%s@%s" % (account.get("username", ""), server),
            # An account without a picture gets the server's placeholder.
            "avatar": "" if avatar.endswith("/missing.png") else avatar,
            "links": _links(account), "mentions": _mentions(account)}


_ids = None          # "server/user" -> the account's id, kept in the settings (mastodon_ids)


def _remembered(server, user, new=None, forget=False):
    """An account's id, kept: a look used to ask accounts/lookup for it every time, half of all the requests Sourcerer made to a
    Mastodon server (the log of 2026-10-23: lookup 125, statuses 122 in six minutes). The id of an account does not change."""
    global _ids
    from .. import db
    key = "%s/%s" % (server.lower(), user.lower())
    if _ids is None:
        try:
            _ids = json.loads(db.get_setting("mastodon_ids") or "{}")
        except (ValueError, TypeError):
            _ids = {}
    if forget:
        if _ids.pop(key, None) is not None:
            db.set_setting("mastodon_ids", json.dumps(_ids))
    elif new:
        if _ids.get(key) != new:
            _ids[key] = new
            db.set_setting("mastodon_ids", json.dumps(_ids))
    return _ids.get(key)


def pages(url, after=None):
    """The account's posts with media, newest first. A server that shows them to its own users only (401) is read through the server of a Mastodon login of the
    user's (_through): what that server knows of the account -- it holds what reached it, not always the whole history."""
    from . import LoginRequired
    walk = _pages(url, None if after and after.startswith("via:") else after)
    try:
        first = next(walk)
    except StopIteration:
        return
    except LoginRequired:
        mine = _through(url)
        if not mine:
            raise
        yield from _pages_via(url, mine, after[4:] if after and after.startswith("via:") else None)
        return
    yield first
    yield from walk


def _through(url):
    """The server of a Mastodon login of the user's that can read this account for them: not the account's own server (its login is used there already), none without one."""
    host = _parse(url)[0].lower()
    if accounts.logged_in(account_key(url)):
        return None
    mine = _mine()
    return mine if mine and mine != host else None


def _read(server, path, params=None):
    """A read as the login of that server (token lane): a token it refused is a login that ran out."""
    from . import LoginRequired
    auth = _auth(server, force=True)
    if not auth:
        raise LoginRequired("log in to %s under Manage Accounts" % server)
    try:
        return net.get_json("https://%s/api/v1/%s" % (server, path), params, headers=auth)
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            raise LoginRequired("log in to %s again under Manage Accounts" % server) from e
        raise


_told = set()        # accounts said to be read through a login's server, once a run
_PARTITION = re.compile(r"/media_attachments/files/((?:\d+/)+)original/")


def _pages_via(url, mine, max_id=None):
    from . import Page
    server, user = _parse(url)
    key = "%s@%s" % (user, server)
    if key.lower() not in _told:
        _told.add(key.lower())
        log.info("Mastodon: %s shows @%s to its own users only; read through %s (the posts that server knows)", server, user, mine)
    account_id = _remembered(mine, key) or _their_id(mine, url)
    _remembered(mine, key, new=account_id)
    while True:
        statuses = _read(mine, "accounts/%s/statuses" % account_id, {
            "only_media": "true", "exclude_reblogs": "true", "limit": PAGE, "max_id": max_id})
        if not statuses:
            return
        page = Page(after="via:" + statuses[-1]["id"])
        for status in statuses:
            for media in status.get("media_attachments") or []:
                src = media.get("remote_url") or media.get("url")            # (the artist's own original first, the login server's copy otherwise)
                if media.get("type") in ("image", "gifv", "video", "audio") and src:
                    # The key the artist's own server would give it: its id is in the address (Mastodon writes it in groups of three digits), or the walk would be
                    # downloaded again the day that server answers. A file whose address says no id is keyed by the login's server's id.
                    own = _PARTITION.search(media.get("remote_url") or "")
                    page.append(_media(server, status, dict(media, id=str(int(own.group(1).replace("/", ""))) if own else "via:" + str(media["id"])), src))
        yield page
        max_id = statuses[-1]["id"]


def _pages(url, after=None):
    from . import Page
    server, user = _parse(url)
    known = _remembered(server, user)
    account_id = known
    if not known:
        try:
            server, account = _account(url)
        except NotMastodon:
            yield from misskey.pages(url)         # (a cursor of a Mastodon walk means nothing there)
            return
        account_id = account["id"]
        _remembered(server, user, new=account_id)
    max_id, first = after, True
    while True:
        try:
            statuses = _api(server, "accounts/%s/statuses" % account_id, {
                "only_media": "true", "exclude_reblogs": "true", "limit": PAGE, "max_id": max_id})
        except requests.HTTPError as e:
            if known and first and e.response is not None and e.response.status_code == 404:
                # The account moved or the id is stale: forgotten, asked for once more by name.
                _remembered(server, user, forget=True)
                server, account = _account(url)
                account_id = account["id"]
                _remembered(server, user, new=account_id)
                known = None
                continue
            raise
        first = False
        if not statuses:
            return
        page = Page(after=statuses[-1]["id"])
        for status in statuses:
            for media in status.get("media_attachments") or []:
                if media.get("type") not in ("image", "gifv", "video", "audio"):
                    continue
                src = media.get("url") or media.get("remote_url")
                if not src:
                    continue
                page.append(_media(server, status, media, src))
        yield page
        max_id = statuses[-1]["id"]


def _media(server, status, media, src):
    from . import Media
    url = urllib.parse.urljoin("https://%s/" % server, src)
    return Media(remote_key="mastodon:%s:%s" % (server.lower(), media["id"]),
                 url=url,
                 post_url=status.get("url") or status.get("uri") or "",
                 posted=status.get("created_at") or "",
                 name=str(media["id"]),
                 # The name the server stored the upload under -- the uploader's
                 # own name is not published by Mastodon.
                 filename=urllib.parse.unquote(urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]),
                 thumb=media.get("preview_url") or "", large=url,
                 video=media.get("type") in ("video", "gifv"),
                 mime=kinds.type_of(url) or ("audio/mpeg" if media.get("type") == "audio" else ""),
                 width=((media.get("meta") or {}).get("original") or {}).get("width") or 0,
                 height=((media.get("meta") or {}).get("original") or {}).get("height") or 0)


# ---- acting as the login: follow, like, boost, search (v0.94) ----------------------------------------
# Only what the user clicks: one request each, through the login's own lane. The artist's account may live on another server
# than the login; the login's server is asked for its own copy (its id there) by name or, failing that, by the address.

def _mine(prefer=""):
    """The server of a Mastodon login, the artist's own server first; None without one."""
    keys = [a["key"].split(":", 1)[1] for a in accounts.accounts() if a["key"].startswith("mastodon:") and a["logged_in"]]
    return prefer.lower() if prefer.lower() in keys else (keys[0] if keys else None)


def _call(server, method, path, params=None, version="v1"):
    """A request as the login. A login made for reading only answers 403 'outside the authorized scopes': it is asked to log in again."""
    from . import LoginRequired
    auth = _auth(server, force=True)
    if not auth:
        raise LoginRequired("log in to %s under Manage Accounts" % server)
    url = "https://%s/api/%s/%s" % (server, version, path)
    try:
        return net.post_json(url, data=params, headers=auth) if method == "POST" else net.get_json(url, params, headers=auth)
    except requests.HTTPError as e:
        r = e.response
        if r is not None and r.status_code in (401, 403):
            raise LoginRequired("log in to %s again under Manage Accounts, so Sourcerer may follow and like as you" % server) from e
        raise


def _their_id(server, url):
    """The artist's account id on the login's server."""
    host, user = _parse(url)
    acct = user if host.lower() == server else "%s@%s" % (user, host)
    try:
        return _call(server, "GET", "accounts/lookup", {"acct": acct})["id"]
    except requests.HTTPError:
        found = _call(server, "GET", "search", {"q": "@" + acct, "type": "accounts", "resolve": "true", "limit": 1}, version="v2").get("accounts") or []
        if not found:
            raise LookupError("%s does not know this account" % server)
        return found[0]["id"]


def relation(url):
    server = _mine(_parse(url)[0])
    if not server:
        return None
    rel = (_call(server, "GET", "accounts/relationships", {"id[]": _their_id(server, url)}) or [{}])[0]
    return {"following": bool(rel.get("following") or rel.get("requested")), "as": (accounts.load("mastodon:" + server) or {}).get("user", "")}


def follow(url, on):
    server = _mine(_parse(url)[0])
    if not server:
        return None
    rel = _call(server, "POST", "accounts/%s/%s" % (_their_id(server, url), "follow" if on else "unfollow"))
    return {"following": bool(rel.get("following") or rel.get("requested")), "as": (accounts.load("mastodon:" + server) or {}).get("user", "")}


_POST_ID = re.compile(r"^https?://([^/]+)/@[^/]+/(\d+)")


def _status(server, post_url):
    """The post as the login's server knows it (its own id, favourited, reblogged, the counts)."""
    m = _POST_ID.match(post_url or "")
    if m and m.group(1).lower() == server:
        return _call(server, "GET", "statuses/" + m.group(2))
    found = _call(server, "GET", "search", {"q": post_url, "type": "statuses", "resolve": "true", "limit": 1}, version="v2").get("statuses") or []
    if not found:
        raise LookupError("%s does not know this post" % server)
    return found[0]


def _reactions(st):
    return [{"id": "like", "label": "Favourite", "icon": "star", "on": bool(st.get("favourited")), "count": st.get("favourites_count") or 0},
            {"id": "boost", "label": "Boost", "icon": "repeat", "on": bool(st.get("reblogged")), "count": st.get("reblogs_count") or 0}]


def reactions(post_url):
    server = _mine(urllib.parse.urlsplit(post_url).hostname or "")
    return _reactions(_status(server, post_url)) if server else None


def react(post_url, what, on):
    server = _mine(urllib.parse.urlsplit(post_url).hostname or "")
    if not server:
        return None
    st = _status(server, post_url)
    verb = {"like": ("favourite", "unfavourite"), "boost": ("reblog", "unreblog")}[what][0 if on else 1]
    st = _call(server, "POST", "statuses/%s/%s" % (st["id"], verb))
    return _reactions(st.get("reblog") or st if what == "boost" and on else st)


def search(query):
    server = _mine()
    if not server:
        return []
    found = [a for a in _call(server, "GET", "search", {"q": query, "type": "accounts", "resolve": "true", "limit": 10}, version="v2").get("accounts") or []
             if a.get("url")]
    mine = set()                                  # an account says nothing of the login: whom it follows is a question of its own, one for all of them
    if found:
        try:
            mine = {r.get("id") for r in _call(server, "GET", "accounts/relationships", {"id[]": [a.get("id") for a in found]}) or []
                    if r.get("following") or r.get("requested")}
        except Exception as e:                    # (the results are worth showing without it)
            log.info("whom the login follows on %s: %s", server, net.reason(e))
    return [dict(_entry(a, server), following=a.get("id") in mine) for a in found]


def _entry(a, server):
    return {"url": a["url"], "name": re.sub(r":[\w+-]+:", "", a.get("display_name") or "").strip() or a.get("username", ""),
            "handle": "@" + a.get("acct", "") + ("" if "@" in a.get("acct", "") else "@" + server),
            "avatar": "" if (a.get("avatar_static") or "").endswith("/missing.png") else a.get("avatar_static") or "", "note": a.get("note") or "",
            "links": _links(a), "mentions": _mentions(a)}


def suggestions(server):
    """Whom the login's server suggests (/api/v2/suggestions: its staff's picks, accounts the login met, the server's popular ones)."""
    found = _call(server, "GET", "suggestions", {"limit": 40}, version="v2") or []
    return [_entry(s["account"], server) for s in found if isinstance(s, dict) and isinstance(s.get("account"), dict) and s["account"].get("url")]
