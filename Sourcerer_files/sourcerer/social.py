"""Acting as the user's own login, on the sites whose API is made for it (v0.94): follow and unfollow an artist, react to a post,
look for an artist by name. Mastodon, Misskey and Bluesky only -- each answers a client with a token or an app password and
publishes its limits. The cookie logins (X, pixiv, Patreon, the forums ...) are left out on purpose: a write through a browser's
session is what gets an account flagged, and nothing here may cost the user an account.

Every call is one click of the user's: nothing here runs by itself or in a sweep."""

import concurrent.futures
import logging

from . import net
from .sources import bluesky, mastodon, misskey, site_for

log = logging.getLogger(__name__)
SITES = {m.KIND: m for m in (bluesky, mastodon, misskey)}


class Unsupported(ValueError):
    pass


def _site(url):
    site = site_for(url or "")
    if site is None or site.KIND not in SITES:
        raise Unsupported("Following and reacting from Sourcerer work for Mastodon, Misskey and Bluesky")
    return site


def supported(url):
    site = site_for(url or "")
    return bool(site and site.KIND in SITES)


def _answer(got, site):
    if got is None:
        raise Unsupported("Log in to %s under Manage Accounts first" % site.LABEL)
    return got


def relation(url):
    site = _site(url)
    return _answer(site.relation(url), site)


def follow(url, on):
    site = _site(url)
    got = _answer(site.follow(url, bool(on)), site)
    log.info("%s: %s %s", site.LABEL, "followed" if on else "unfollowed", url)
    return got


def _post_site(post_url, kind):
    """A post's site: the source's kind when the gallery says it (a Misskey note's address, /notes/<id>, names no account to know it by)."""
    return SITES[kind] if kind in SITES else _site(post_url)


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
