"""SubscribeStar (https://www.subscribestar.com/<user>, https://subscribestar.adult/<user>): a creator's posts, every file in them (v0.119).

Listed through gallery-dl (_listed.py): the posts a creator shows everyone, and with a login (Manage Accounts, a login window) the posts
of the tiers it subscribes to as well -- gallery-dl gets the login's cookies. SubscribeStar shows no list of followed creators. Files come from SubscribeStar's CDN through signed addresses that run out after a while: a listing is downloaded soon after it
was read, so a gallery left open for a day may show some of them broken until it is opened again.
"""
import html
import re
import sys

from . import _listed
from .. import accounts, net

KIND = "subscribestar"
LABEL = "SubscribeStar"
HOME = "https://www.subscribestar.com"
SECTION = "subscribestar"
LOGIN = ("recommended", "Logged out, only public posts come; a subscriber's posts need the login.")
# Not an account: the site's own pages under subscribestar.<tld>/<first part>.
_NOT_USERS = {"posts", "feed", "login", "signup", "join", "search", "explore", "discover", "about", "faq", "help", "terms", "privacy", "pages",
              "creators", "settings", "subscriptions", "notifications", "messages", "wallet", "payments", "guidelines", "contact", "blog", "users"}
_URL = re.compile(r"^https?://(?:www\.)?subscribestar\.(com|adult)/([\w-]{1,60})(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "1.0-2.0"}
FIELDS = {"key": "{id!j}", "w": "{width!j}", "h": "{height!j}", "thumb": "{preview_url!j}"}
_SELF = sys.modules[__name__]


def match(url):
    m = _URL.match(url.strip())
    return bool(m and m.group(2).lower() not in _NOT_USERS)


def _root(url):
    """The creator's site: .adult has no www."""
    return "https://www.subscribestar.com" if _URL.match(url.strip()).group(1).lower() == "com" else "https://subscribestar.adult"


def _user(url):
    return _URL.match(url.strip()).group(2)


def account_key(url):
    return KIND


def normalize(url):
    return "%s/%s" % (_root(url), _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    """The name from the page's title ("<name> on SubscribeStar.com"), the picture from its avatar addresses."""
    user = _user(url)
    text, _final = net.get_text(normalize(url), headers={"Cookie": "18_plus_agreement_generic=true"})
    title = re.search(r"<title>([^<]*)</title>", text)
    name = re.sub(r"\s+on SubscribeStar\.\w+\s*$", "", html.unescape(title.group(1))).strip() if title else ""
    avatar = re.search(r"https://[\w.-]+/uploads/users/\d+/avatars/[^\"'\s&]+-380x380[^\"'\s&]*", text)
    return {"name": name or user, "handle": "@" + user, "avatar": avatar.group(0) if avatar else ""}


def pages(url):
    jar = accounts.jar(KIND, fresh=True) if accounts.logged_in(KIND) else {}
    return _listed.pages(_SELF, normalize(url), fields={"post_url": '"%s/posts/{post_id}"' % _root(url)}, options={"cookies": jar} if jar else None)
