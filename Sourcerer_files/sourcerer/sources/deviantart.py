"""DeviantArt (https://www.deviantart.com/<user>, or the old https://<user>.deviantart.com): an artist's gallery (v0.106).

Listed through gallery-dl (_gdl.py), which asks DeviantArt's own API with its public client -- a visitor's token, no login of the user's.
Every deviation comes as the largest picture DeviantArt shows, never the "download" original (`original: False`): the public client's
originals answer "Free download limit reached" after a few files. Journals and literature are no files and are left out, and so are
mature deviations (they need a logged-in account). The files come from DeviantArt's CDN (signed, public addresses), fetched by net.py.
"""
import html
import logging
import random
import re

from . import _gdl, kinds
from .. import net

log = logging.getLogger(__name__)

KIND = "deviantart"
LABEL = "DeviantArt"
HOME = "https://www.deviantart.com"
# Not an account: the site's own pages under www.deviantart.com/<first part>.
_NOT_USERS = {"about", "join", "users", "tag", "search", "watch", "notifications", "settings", "core-membership", "developers", "team", "shop",
              "daily-deviations", "popular", "topic", "groups", "status-update", "forum", "journal", "art", "deviation", "submit", "studio", "chat"}
_URL = re.compile(r"^https?://(?:(?:www\.)?deviantart\.com/([A-Za-z0-9-]{1,30})|(?!www\.)([A-Za-z0-9-]{1,30})\.deviantart\.com)(?=[/?#]|$)", re.I)
# gallery-dl's own API client; one listing at a time (sync.GDL_KINDS), its requests 1-2 s apart. "journals": none -- a journal is a text, no file.
OPTIONS = {"sleep-request": "1.0-2.0", "journals": "none", "original": False, "previews": False}
FIELDS = {"url": "{_url!j}", "id": "{index!j}", "num": "{num!j}", "ext": "{extension!j}", "name": "{filename!j}", "date": '"{date:%Y-%m-%dT%H:%M:%SZ}"',
          "post_url": "{url!j}", "w": "{target[width]!j}", "h": "{target[height]!j}", "thumb": "{preview[src]!j}"}


def match(url):
    m = _URL.match(url.strip())
    return bool(m and (m.group(2) or m.group(1).lower() not in _NOT_USERS))


def _user(url):
    m = _URL.match(url.strip())
    return m.group(1) or m.group(2)


def normalize(url):
    return "%s/%s" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def profile(url):
    """The name and picture from the account's page: og:title is "<user> on DeviantArt", og:image the picture."""
    user = _user(url)
    text, _final = net.get_text(normalize(url))
    title = re.search(r'<meta property="og:title" content="([^"]*)"', text)
    image = re.search(r'<meta property="og:image" content="([^"]*)"', text)
    name = re.sub(r"\s+on DeviantArt\s*$", "", html.unescape(title.group(1))).strip() if title else ""
    return {"name": name or user, "handle": "@" + user, "avatar": html.unescape(image.group(1)) if image else ""}


def _run(fn, *args):
    try:
        return fn(*args)
    except _gdl.Failed as e:
        if e.slow or "429" in str(e):
            net.stop(HOME, random.uniform(1, 2) * 3600, "DeviantArt asked Sourcerer to slow down", "DeviantArt asked Sourcerer to slow down; it rests for a while")
        raise


def _media(f):
    from . import Media
    ext = str(f.get("ext") or "").lower()
    num = f.get("num") if isinstance(f.get("num"), int) else 0
    thumb = f.get("thumb") if str(f.get("thumb") or "").startswith("https://") else ""
    return Media(remote_key="deviantart:%s%s" % (f["id"], ":%d" % num if num > 1 else ""), url=f["url"], large=f["url"], thumb=thumb,
                 post_url=f.get("post_url") or "", posted=f.get("date") or "", name="%s_%s" % (f["id"], num or 1),
                 filename="%s.%s" % (f["name"], ext) if f.get("name") and ext else "",
                 width=f.get("w") or 0, height=f.get("h") or 0, **kinds.typed("file." + ext))


def pages(url):
    if not _gdl.available():
        raise RuntimeError("DeviantArt needs gallery-dl, which did not install: Settings > Repair")
    net._stopped(HOME)
    listing = _gdl.items(normalize(url) + "/gallery", "deviantart", dict(OPTIONS), FIELDS, site=HOME)
    while True:
        net._stopped(HOME)
        try:
            batch = _run(next, listing)
        except StopIteration:
            return
        # (a literature deviation is an HTML page: no picture, no clip)
        out = [_media(f) for f in batch if f.get("url") and f.get("id") and str(f["url"]).startswith("https://")
               and kinds.type_of("file." + str(f.get("ext") or "")).split("/")[0] in ("image", "video", "audio")]
        if out:
            yield out
