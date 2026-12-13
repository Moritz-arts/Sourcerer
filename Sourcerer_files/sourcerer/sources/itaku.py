"""Itaku (https://itaku.ee/profile/<user>): an artist's gallery (v0.119).

Listed through gallery-dl (_listed.py) as a visitor; the profile is Itaku's own API (/api/user_profiles/<user>/), which needs no login.
What Itaku shows logged-in members only is not listed.
"""
import re
import sys

from . import _listed
from .. import net

KIND = "itaku"
LABEL = "Itaku"
HOME = "https://itaku.ee"
SECTION = "itaku"
PROFILE = HOME + "/profile/%s"             # an account's address, from its name (a name login: accounts.NAMED)
_URL = re.compile(r"^https?://(?:www\.)?itaku\.ee/profile/([\w.-]{1,60})", re.I)
OPTIONS = {"sleep-request": "1.0-2.0"}
FIELDS = {"key": "{id!j}", "post_url": '"https://itaku.ee/images/{id}"', "thumb": "{image_xl!j}"}
_SELF = sys.modules[__name__]


def match(url):
    return bool(_URL.match(url.strip()))


def _user(url):
    return _URL.match(url.strip()).group(1)


def normalize(url):
    return "%s/profile/%s" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    user = _user(url)
    data = net.get_json("%s/api/user_profiles/%s/" % (HOME, user))
    return {"name": data.get("displayname") or user, "handle": "@" + user, "avatar": data.get("avatar_md") or data.get("avatar") or ""}


def pages(url):
    return _listed.pages(_SELF, normalize(url) + "/gallery")


def following(key):
    """The accounts the name login follows: its public list, what a visitor sees too."""
    user = _listed.me(_SELF)
    if user:
        yield from _listed.follows(_SELF, "%s/profile/%s/following" % (HOME, user), ("displayname", "owner_username"), ("avatar_md",))
