"""Newgrounds (https://<user>.newgrounds.com): an artist's art, every picture of a post (v0.119).

Listed through gallery-dl (_listed.py) as a visitor; the profile too, because Newgrounds shows a program it mistrusts its "NG Guard" page
instead (gallery-dl says so: open newgrounds.com in a browser once). Adult art needs a login and is not listed. Movies, games and audio are
no part of an artist's art and are left out.
"""
import re
import sys

from . import _listed

KIND = "newgrounds"
LABEL = "Newgrounds"
HOME = "https://www.newgrounds.com"
SECTION = "newgrounds"
# An account is its own subdomain; a post's link names it too (www.newgrounds.com/art/view/<user>/<title>).
_NOT_USERS = {"www", "api", "css", "img", "js", "uimg", "aicon", "art", "audio", "portal", "games", "movies", "help", "wiki"}
_URL = re.compile(r"^https?://(?:(?!www\.)([\w-]{1,40})\.newgrounds\.com|(?:www\.)?newgrounds\.com/art/view/([\w-]{1,40}))(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "1.0-2.0"}
# `_index` is the post's number, and "<number>_<nn>" for the further pictures of the post.
FIELDS = {"key": "{_index!j}", "post_url": "{post_url!j}", "w": "{width!j}", "h": "{height!j}"}
_SELF = sys.modules[__name__]


def match(url):
    m = _URL.match(url.strip())
    return bool(m and (m.group(1) or m.group(2)).lower() not in _NOT_USERS)


def _user(url):
    m = _URL.match(url.strip())
    return (m.group(1) or m.group(2)).lower()


def normalize(url):
    return "https://%s.newgrounds.com" % _user(url)


def account_name(url):
    return _user(url)


def profile(url):
    user = _user(url)
    artist = _listed.first(_SELF, normalize(url) + "/art").get("artist") or []
    return {"name": next((a for a in artist if a.lower() == user), user), "handle": "@" + user, "avatar": ""}


def pages(url):
    return _listed.pages(_SELF, normalize(url) + "/art")
