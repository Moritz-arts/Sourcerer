"""Kemono (https://kemono.cr/<service>/user/<id>): an archive of creators' posts from Patreon, pixivFanbox, Fantia and others (v0.119).

Listed through gallery-dl (_listed.py) as a visitor; the profile is Kemono's own API, which answers a program only with "Accept: text/css"
(gallery-dl does the same). A file is keyed by its hash, which Kemono names it by: the same file in two posts, or a post archived again,
is one file. Every file of a post comes, attachments too (a zip, a psd), as from pixivFanbox. The older addresses (kemono.su, kemono.party)
are stored as kemono.cr, the one the site answers on now.
"""
import re
import sys

from . import _listed
from .. import net

KIND = "kemono"
LABEL = "Kemono"
HOME = "https://kemono.cr"
SECTION = "kemono"
_URL = re.compile(r"^https?://(?:www\.)?kemono\.(?:cr|su|party)/(\w{2,20})/user/([\w.-]{1,60})(?=[/?#]|$)", re.I)
# "original": gallery-dl hands out Kemono's 640 px copies of the pictures otherwise, and no attachment at all.
OPTIONS = {"sleep-request": "1.0-2.0", "original": True, "revisions": False, "comments": False, "dms": False, "announcements": False}
FIELDS = {"key": "{hash!j}", "post_url": '"https://kemono.cr/{service}/user/{user}/post/{id}"', "thumb": '"https://img.kemono.cr/thumbnail/data{path}"'}
_SELF = sys.modules[__name__]


def match(url):
    m = _URL.match(url.strip())
    return bool(m and m.group(1).lower() not in ("api", "data", "thumbnail", "icons", "banners", "account", "discord"))


def _parts(url):
    m = _URL.match(url.strip())
    return m.group(1).lower(), m.group(2)


def normalize(url):
    return "%s/%s/user/%s" % ((HOME,) + _parts(url))


def profile(url):
    service, user = _parts(url)
    data = net.get_json("%s/api/v1/%s/user/%s/profile" % (HOME, service, user), headers={"Accept": "text/css"})
    return {"name": data.get("name") or user, "handle": "%s/%s" % (service, user), "avatar": "https://img.kemono.cr/icons/%s/%s" % (service, user)}


def pages(url):
    return _listed.pages(_SELF, normalize(url))


def following(key):
    """The creators the login keeps as favourites (Kemono has no follows): its own list, read with the login's cookies."""
    from .. import accounts
    if not accounts.logged_in(KIND):
        return
    for name, pages in _listed.follows(_SELF, HOME + "/account/favorites/artists", ("name",), options={"cookies": accounts.jar(KIND, fresh=True)}):
        yield name, ([dict(f, avatar="https://img.kemono.cr/icons/%s/%s" % _parts(f["url"])) if match(f["url"]) else f for f in page] for page in pages)
