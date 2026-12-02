"""Instagram (https://www.instagram.com/<user>/): an account's posts -- pictures, the pictures of a carousel, clips (v0.94).

Instagram shows nothing to a visitor any more: the login (a window under Manage Accounts: the session cookie) is required.
Listing goes through gallery-dl (_gdl.py), slowly -- Instagram locks accounts that read like a program, more readily than any
other site here -- and the files come from its CDN (signed, public addresses), downloaded by Sourcerer through net.py without
the login. Nothing here writes to Instagram: no follow, no like (see social.py).

An account's pinned posts (up to three) stand first in its list, whatever their date: like pixivFanbox's, a pinned post older than the
posts after it is held to the end of the walk, or a complete source's early stop would end on a pinned post that is known.
"""
import html
import random
import re

from . import _gdl, kinds
from .. import accounts, net

KIND = "instagram"
LABEL = "Instagram"
HOME = "https://www.instagram.com"
LOGIN = ("required", "Instagram shows nothing to a visitor: log in under Manage Accounts.")
# Not a reserved first part of an address: /p/<post>, /reel/<clip>, /explore/, /stories/ ... are no account.
_NOT_USERS = {"p", "reel", "reels", "tv", "explore", "stories", "accounts", "direct", "about", "legal", "developer", "web", "api", "graphql"}
_URL = re.compile(r"^https?://(?:www\.)?instagram\.com/([A-Za-z0-9_.]{1,30})(?=[/?#]|$)", re.I)
# gallery-dl's own pace for Instagram is 6-12 s between requests; a gallery somebody waits for goes a little faster, never under 3 s.
OPTIONS = {"sleep-request": "6.0-12.0", "ratelimit": "abort", "videos": True, "previews": False}
OPEN_SLEEP = "3.0-6.0"
FIELDS = {"url": "{_url!j}", "post": "{post_shortcode!j}", "media": "{media_id!j}", "num": "{num!j}",
          "ext": "{extension!j}", "name": "{filename!j}", "date": '"{date:%Y-%m-%dT%H:%M:%SZ}"', "post_url": "{post_url!j}",
          "w": "{width!j}", "h": "{height!j}", "pinned": "{pinned!j}", "video": "{video_url!j}"}


def match(url):
    m = _URL.match(url.strip())
    return bool(m and m.group(1).lower() not in _NOT_USERS)


def _user(url):
    return _URL.match(url.strip()).group(1)


def account_key(url):
    return "instagram"


def normalize(url):
    return "%s/%s/" % (HOME, _user(url))


def account_name(url):
    return _user(url)


def _options():
    options = dict(OPTIONS, cookies=accounts.jar("instagram", fresh=True))
    if net.waiting():
        options["sleep-request"] = OPEN_SLEEP
    return options


def still_logged_in(key):
    """A member's front page names the viewer in its config; a visitor's offers the login form."""
    text, _final = net.get_text(HOME + "/")
    return '"viewerId":"' in text or '"viewer":{' in text


def profile(url):
    """The name and picture from the account's page: og:title is "Name (@user) • Instagram ...", og:image the profile picture."""
    user = _user(url)
    text, _final = net.get_text(normalize(url))
    title = re.search(r'<meta property="og:title" content="([^"]*)"', text)
    name = re.sub(r"\s*\(@[^)]*\).*$", "", title.group(1)).strip() if title else ""
    image = re.search(r'<meta property="og:image" content="([^"]*)"', text)
    return {"name": html.unescape(name) or user, "handle": "@" + user, "avatar": html.unescape(image.group(1)) if image else ""}


def _run(fn, *args):
    try:
        return fn(*args)
    except _gdl.Failed as e:
        text = str(e)
        if e.slow or "429" in text or "checkpoint" in text.lower() or "challenge" in text.lower():
            # A challenge or a rate limit: Instagram wants a person. The site rests for hours; asking on is how accounts are locked.
            net.stop(HOME, random.uniform(3, 6) * 3600, "Instagram asked Sourcerer to stop for a while",
                     "Instagram asked Sourcerer to stop for a while (open instagram.com in a browser once: it may ask you to confirm it is you)")
        if e.auth or "login" in text.lower() or "401" in text or "403" in text:
            from . import LoginRequired
            raise LoginRequired("Instagram: log in under Manage Accounts") from e
        raise


def _media(f):
    from . import Media
    video = bool(f.get("video")) and f["url"] == f.get("video")
    ext = (f.get("ext") or "").lower()
    return Media(remote_key="instagram:%s" % f["media"], url=f["url"], large=f["url"],
                 post_url=f.get("post_url") or "%s/p/%s/" % (HOME, f.get("post") or ""),
                 posted=f.get("date") or "", name="%s_%s" % (f.get("post") or f["media"], f.get("num") or 1),
                 filename="%s.%s" % (f["name"], ext) if f.get("name") and ext else "",
                 width=f.get("w") or 0, height=f.get("h") or 0,
                 **(kinds.typed("file." + ext) if ext else {"mime": "video/mp4" if video else "image/jpeg", "video": video}))


def pages(url):
    if not _gdl.available():
        raise RuntimeError("Instagram needs gallery-dl, which did not install: Settings > Repair")
    if not accounts.logged_in("instagram"):
        from . import LoginRequired
        raise LoginRequired("Instagram shows nothing to a visitor: log in under Manage Accounts")
    net._stopped(HOME)
    listing = _gdl.items(normalize(url) + "posts/", "instagram", _options(), FIELDS, site=HOME)
    held, seen_first = [], False          # pinned files older than the posts after them; whether an unpinned file came yet
    while True:
        net._stopped(HOME)
        try:
            batch = _run(next, listing)
        except StopIteration:
            break
        out = []
        for f in batch:
            # a clip that only plays from a stream manifest ("ytdl:") is no file to download
            if not f.get("url") or not f.get("media") or str(f["url"]).startswith("ytdl:"):
                continue
            if f.get("pinned") and not seen_first:
                held.append(f)
                continue
            if not seen_first:
                seen_first = True
                newer = [h for h in held if (h.get("date") or "") >= (f.get("date") or "")]      # a pinned post newer than the rest is in its place
                held = [h for h in held if h not in newer]
                out += [_media(h) for h in newer]
            out.append(_media(f))
        if out:
            yield out
    if held:
        yield [_media(f) for f in held]
