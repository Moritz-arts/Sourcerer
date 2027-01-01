"""Acting as the user's own login: follow and unfollow an artist, react to a post, look for an artist by name.

Reactions and the search are Mastodon's, Misskey's and Bluesky's only (v0.94): their APIs are made for a client with a token or an app
password and publish their limits. Following works on pixiv, pixivFanbox and X too (v1.133, the user's decision -- until then no cookie
login was ever written to): each module's follow() sends the one request the site's own page sends, once, through the login's careful lane.
None of the three was run against a real login here, so every refusal is passed on and the page offers the artist's own page instead. The
other cookie logins (Patreon, Instagram, Fantia, PoiPiku, the forums) have no request anybody here could check: the page opens the artist there.

Every call is one click of the user's: nothing here runs by itself or in a sweep."""

import concurrent.futures
import logging

from . import accounts, db, net
from .sources import bluesky, mastodon, misskey, normalize, pixiv, pixivfanbox, site_for, x

log = logging.getLogger(__name__)
SITES = {m.KIND: m for m in (bluesky, mastodon, misskey)}
BY_COOKIE = {m.KIND: m for m in (pixiv, pixivfanbox, x)}       # followed through the browser's login; their KIND is the login's key
FOLLOWS = {**SITES, **BY_COOKIE}
_clicked = {}               # an account of BY_COOKIE -> what the last click here made of it (until the next start: then the follow list knows it)


class Unsupported(ValueError):
    pass


def _site(url):
    site = site_for(url or "")
    if site is None or site.KIND not in FOLLOWS:
        raise Unsupported("%s accounts are followed on the site itself" % (site.LABEL if site else "These"))
    return site


def supported(url):
    site = site_for(url or "")
    return bool(site and site.KIND in FOLLOWS)


def followable():
    """The kinds of site that can be followed from here with the logins there are."""
    return {a["key"].split(":", 1)[0] for a in accounts.accounts() if a["logged_in"]} & set(FOLLOWS)


def _answer(got, site):
    if got is None:
        raise Unsupported("Log in to %s under Manage Accounts first" % site.LABEL)
    return got


def relation(url):
    """Whether the login follows the account. A cookie site is not asked -- an artist opened would be a request on the login each time: its
    list of follows, read anyway (follows.py), says it."""
    site = _site(url)
    if site.KIND not in BY_COOKIE:
        return _answer(site.relation(url), site)
    _answer(accounts.logged_in(site.KIND) or None, site)
    key = normalize(url).lower()
    if key not in _clicked:
        with db.connect() as con:
            return {"following": bool(con.execute("SELECT 1 FROM followed WHERE url = ? AND login IN (?, '')", (key, site.KIND)).fetchone()), "as": ""}
    return {"following": _clicked[key], "as": ""}


def follow(url, on):
    site = _site(url)
    if site.KIND in BY_COOKIE:
        _answer(accounts.logged_in(site.KIND) or None, site)
        net._stopped("https://" + accounts.SITES[site.KIND][2][0])      # (a site that rests is not written to either)
        with net.interactive(), net.guess():
            site.follow(url, bool(on))
        key = normalize(url).lower()
        _clicked[key] = bool(on)
        if not on:                                  # (a follow is not noted: the site's own list must find it new, that is what makes its card)
            with db.connect() as con:
                con.execute("DELETE FROM followed WHERE url = ? AND login IN (?, '')", (key, site.KIND))
        got = {"following": bool(on), "as": ""}
    else:
        got = _answer(site.follow(url, bool(on)), site)
    log.info("%s: %s %s", site.LABEL, "followed" if on else "unfollowed", url)
    return got


def _post_site(post_url, kind):
    """A post's site: the source's kind when the gallery says it (a Misskey note's address, /notes/<id>, names no account to know it by)."""
    site = SITES.get(kind) or _site(post_url)
    if site.KIND not in SITES:
        raise Unsupported("Reacting from Sourcerer works for Mastodon, Misskey and Bluesky")
    return site


def reactions(post_url, kind=None):
    """[] without a login of the site: the viewer then shows no reactions (it asks for every picture opened, a 400 each was noise)."""
    return _post_site(post_url, kind).reactions(post_url) or []


def react(post_url, what, on, kind=None):
    site = _post_site(post_url, kind)
    return _answer(site.react(post_url, what, bool(on)), site)


def search(query):
    """[{url, name, handle, avatar, site}] from every site with a login, side by side; a site that fails is left out (said in the log)."""
    query = (query or "").strip()
    if len(query) < 2:
        return []
    out = []
    with concurrent.futures.ThreadPoolExecutor(len(SITES)) as pool:
        asks = {pool.submit(m.search, query): m for m in SITES.values()}
        for ask, m in asks.items():
            try:
                out += [dict(r, site=m.LABEL) for r in ask.result() or []]
            except Exception as e:
                log.info("search on %s: %s", m.LABEL, net.reason(e))
    return out
