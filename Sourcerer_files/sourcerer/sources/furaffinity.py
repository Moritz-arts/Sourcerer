"""FurAffinity (https://www.furaffinity.net/user/<user>/): an artist's gallery (v0.119).

Listed through gallery-dl (_listed.py) as a visitor; the profile too, because FurAffinity sits behind a bot check that gallery-dl passes
where Sourcerer's own requests may not. A visitor sees the works rated General: mature and adult works need a login and are not listed.
Scraps and favourites are no part of the gallery and are left out.
"""
import re
import sys

from . import _listed

KIND = "furaffinity"
LABEL = "FurAffinity"
HOME = "https://www.furaffinity.net"
SECTION = "furaffinity"
PROFILE = HOME + "/user/%s/"               # an account's address, from its name (a name login: accounts.NAMED)
_URL = re.compile(r"^https?://(?:www\.|sfw\.)?furaffinity\.net/(?:user|gallery|scraps|favorites|journals)/([^/?#\s]{1,60})", re.I)
OPTIONS = {"sleep-request": "1.0-2.0", "external": False}
FIELDS = {"key": "{id!j}", "post_url": '"https://www.furaffinity.net/view/{id}/"', "w": "{width!j}", "h": "{height!j}", "thumb": "{thumbnail!j}"}
_SELF = sys.modules[__name__]


def match(url):
    return bool(_URL.match(url.strip()))


def _user(url):
    return _URL.match(url.strip()).group(1).lower()


def normalize(url):
    return "%s/user/%s/" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    user = _user(url)
    f = _listed.first(_SELF, "%s/gallery/%s/" % (HOME, user))
    # (every account's picture is at a.furaffinity.net/<user>.gif: no request of its own)
    return {"name": f.get("artist") or user, "handle": "@" + user, "avatar": "https://a.furaffinity.net/%s.gif" % user}


def pages(url):
    return _listed.pages(_SELF, "%s/gallery/%s/" % (HOME, _user(url)))


def following(key):
    """The accounts the name login watches: its public watch list, addresses only (the name comes from the address, the picture is every
    account's own address at a.furaffinity.net)."""
    user = _listed.me(_SELF)
    if not user:
        return
    for name, pages in _listed.follows(_SELF, "%s/watchlist/by/%s/" % (HOME, user.lower())):
        yield name, ([dict(f, avatar="https://a.furaffinity.net/%s.gif" % _user(f["url"])) if match(f["url"]) else f for f in page] for page in pages)
