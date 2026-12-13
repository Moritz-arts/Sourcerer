"""Inkbunny (https://inkbunny.net/<user>): an artist's gallery, every file of a submission (v0.119).

Listed through gallery-dl (_listed.py), which asks Inkbunny's API as its guest: the works rated General. Mature and adult works need a
login and are not listed. Scraps are no part of the gallery and are left out. The profile is the account's page.
"""
import html
import re
import sys

from . import _listed
from .. import net

KIND = "inkbunny"
LABEL = "Inkbunny"
HOME = "https://inkbunny.net"
SECTION = "inkbunny"
PROFILE = HOME + "/%s"                     # an account's address, from its name (a name login: accounts.NAMED)
# Not an account: a submission (/s/), a journal (/j/) and the site's own pages under inkbunny.net/<first part>.
_NOT_USERS = {"s", "j", "gallery", "scraps", "login", "register", "search", "help", "about", "people", "journals", "pools", "faq", "rules",
              "submissionsviewall", "usersviewall", "api", "files", "thumbnails", "images"}
_URL = re.compile(r"^https?://(?:www\.)?inkbunny\.net/(?:(?:gallery|scraps)/)?(\w{1,40})(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "1.0-2.0"}
FIELDS = {"key": "{file_id!j}", "post_url": '"https://inkbunny.net/s/{submission_id}"', "w": "{full_size_x!j}", "h": "{full_size_y!j}",
          "thumb": "{thumbnail_url_huge_noncustom!j}"}
HEADERS = {"Referer": HOME + "/"}           # its file host refuses a request without one (403), the pictures of a profile too
_SELF = sys.modules[__name__]


def match(url):
    m = _URL.match(url.strip())
    return bool(m and m.group(1).lower() not in _NOT_USERS)


def _user(url):
    return _URL.match(url.strip()).group(1)


def normalize(url):
    return "%s/%s" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    """The account's page ("<user> < Profile | Inkbunny ..."); a missing account is sent to an error page instead."""
    user = _user(url)
    text, _final = net.get_text(normalize(url))
    title = re.search(r"<title>([^<]*)</title>", text)
    if not title or "&lt; Profile" not in title.group(1):
        raise RuntimeError("Inkbunny has no account %s" % user)
    name = html.unescape(title.group(1)).split(" < ", 1)[0].strip()
    avatar = re.search(r"https://[\w.]+\.metapix\.net/usericons/large/[^\"'\s]+", text)
    return {"name": name or user, "handle": "@" + user, "avatar": avatar.group(0) if avatar else "", "avatar_headers": HEADERS}


def pages(url):
    return _listed.pages(_SELF, "%s/gallery/%s" % (HOME, _user(url)))


_WATCHING = re.compile(r"watchlist_process\.php\?mode=watching&(?:amp;)?user_id=(\d+)")


def following(key):
    """The accounts the name login watches: the public watch list, which is asked for by the account's number -- its profile page links it."""
    user = _listed.me(_SELF)
    if not user:
        return
    text, _final = net.get_text("%s/%s" % (HOME, user))
    number = _WATCHING.search(text)
    if not number:
        raise RuntimeError("Inkbunny's page of %s links no watch list" % user)
    yield from _listed.follows(_SELF, "%s/watchlist_process.php?mode=watching&user_id=%s" % (HOME, number.group(1)))
