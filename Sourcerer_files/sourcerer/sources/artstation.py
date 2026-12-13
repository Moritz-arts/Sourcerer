"""ArtStation (https://www.artstation.com/<user>, or the portfolio https://<user>.artstation.com): an artist's projects, every picture (v0.119).

Listed through gallery-dl (_listed.py) as a visitor. ArtStation's pages sit behind a bot check that lets a browser through: gallery-dl passes
it, Sourcerer's own requests do not -- so the profile comes from gallery-dl too. The files come from ArtStation's CDN, which needs no such
pass: the largest size first ("8k", which is the original where that is smaller), then 4k and large -- gallery-dl's order, asked for when
the file downloads. Embedded clips and 3D views are left out.
"""
import functools
import re
import sys

import requests

from . import _listed
from .. import net

KIND = "artstation"
LABEL = "ArtStation"
HOME = "https://www.artstation.com"
SECTION = "artstation"
PROFILE = HOME + "/%s"                     # an account's address, from its name (a name login: accounts.NAMED)
# Not an account: the site's own pages under www.artstation.com/<first part>, and its own subdomains.
_NOT_USERS = {"artwork", "artists", "search", "learning", "marketplace", "jobs", "prints", "challenges", "contests", "blogs", "about", "guidelines",
              "users", "projects", "studios", "community", "magazine", "channels", "subscribe", "pro", "messages", "notifications", "cart", "settings",
              "login", "signup", "api", "feed", "explore", "albums", "www", "cdn", "cdna", "cdnb", "cdnc", "help", "support", "learn", "app"}
_URL = re.compile(r"^https?://(?:(?:www\.)?artstation\.com/([\w-]{1,60})|(?!www\.)([\w-]{1,60})\.artstation\.com)(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "1.0-2.0", "videos": False, "external": False, "mviews": False}
FIELDS = {"key": "{asset[id]!j}", "post_url": "{permalink!j}", "w": "{asset[width]!j}", "h": "{asset[height]!j}", "thumb": "{asset[image_url]!j}"}
_SIZE = re.compile(r"/(?:8k|4k|large)/")
_SELF = sys.modules[__name__]            # (what _listed is handed: this module)


def match(url):
    m = _URL.match(url.strip())
    return bool(m and (m.group(1) or m.group(2)).lower() not in _NOT_USERS)


def _user(url):
    m = _URL.match(url.strip())
    return m.group(1) or m.group(2)


def normalize(url):
    return "%s/%s" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    user = _user(url)
    info = _listed.first(_SELF, normalize(url)).get("userinfo") or {}
    return {"name": info.get("full_name") or user, "handle": "@" + user, "avatar": info.get("medium_avatar_url") or ""}


def _fetch(urls, folder, progress):
    """The first size the CDN has (a picture older than the 8k size has none of it)."""
    for n, url in enumerate(urls):
        try:
            return net.download(url, folder, progress=progress)
        except requests.HTTPError as e:
            if n == len(urls) - 1 or getattr(e.response, "status_code", 0) not in (403, 404):
                raise


def _media(f):
    m = _listed.media(_SELF, f)
    if _SIZE.search(m.url):
        m.fetch = functools.partial(_fetch, [_SIZE.sub("/%s/" % size, m.url, 1) for size in ("8k", "4k", "large")])
    # (the grid's picture: "large" is the screen-sized one, "medium" the smaller copy every picture has)
    m.large = str(f.get("thumb") or "") or m.url
    m.thumb = m.large.replace("/large/", "/medium/", 1) if "/large/" in m.large else m.thumb
    return m


def pages(url):
    return _listed.pages(_SELF, normalize(url), make=_media)


def following(key):
    """The accounts the name login follows: its public list (/<user>/following), what a visitor sees too."""
    user = _listed.me(_SELF)
    if user:
        yield from _listed.follows(_SELF, "%s/%s/following" % (HOME, user), ("full_name", "username"), ("medium_avatar_url",))
