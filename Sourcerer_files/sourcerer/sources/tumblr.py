"""Tumblr (https://www.tumblr.com/<blog>, or https://<blog>.tumblr.com): a blog's own posts, every picture and clip in them (v0.119).

Read through Tumblr's old read API (/api/read/json on the blog's own address), which needs no key: gallery-dl asks the newer API with a key
shared by all its users, whose day was used up when it was tried. Reblogs of other blogs are left out -- they are another artist's. A
picture comes as the largest copy the post names (2048 px at most); a larger original is asked for when the file downloads, the way
gallery-dl does it: its "s99999x99999" address answers with a page that names the original's. Blogs on a domain of their own and blogs
shown to logged-in members only are not read.
"""
import datetime
import functools
import html
import json
import logging
import re

from . import kinds
from .. import net

log = logging.getLogger(__name__)

KIND = "tumblr"
LABEL = "Tumblr"
HOME = "https://www.tumblr.com"
PAGE = 50                      # the read API's maximum
_NOT_USERS = {"www", "api", "assets", "static", "media", "va", "ve", "vt", "dashboard", "explore", "search", "tagged", "settings", "login", "register",
              "about", "help", "policy", "docs", "privacy", "new", "inbox", "likes", "following", "communities", "reblog", "safe-mode", "oauth", "apps",
              "support", "blog", "tags", "post", "premium", "live", "abuse", "security", "engineering", "changes", "developers", "embed"}
_URL = re.compile(r"^https?://(?:(?:www\.)?tumblr\.com/(?:blog/(?:view/)?)?([\w-]{1,32})|(?!www\.)([\w-]{1,32})\.tumblr\.com)(?=[/?#]|$)", re.I)
# A picture: 64.media.tumblr.com/<hash>/<id>/s<w>x<h>/<name>.<ext> -- the first part names the picture whatever the size; an old one
# 64.media.tumblr.com/<hash>/tumblr_<id>_1280.jpg. A clip: va.media.tumblr.com/tumblr_<id>.mp4.
_PICTURE = re.compile(r"https://\d+\.media\.tumblr\.com/([0-9a-f]{16,40})/[^\s\"'<>\\]+?\.(?:jpe?g|png|gif|gifv|webp|pnj)", re.I)
_CLIP = re.compile(r"https://v[a-z]\.media\.tumblr\.com/(tumblr_\w+)\.mp4", re.I)
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SIZE = re.compile(r"/s(\d+)x(\d+)(?:_c1)?/")
_BODIES = ("regular-body", "photo-caption", "answer", "video-player", "video-caption", "link-description", "quote-text", "audio-caption")


def match(url):
    m = _URL.match(url.strip())
    return bool(m and (m.group(1) or m.group(2)).lower() not in _NOT_USERS)


def _blog(url):
    m = _URL.match(url.strip())
    return (m.group(1) or m.group(2)).lower()


def normalize(url):
    return "%s/%s" % (HOME, _blog(url))


def account_name(url):
    return _blog(url)


def _read(blog, start, num=PAGE):
    """The read API's answer: JavaScript ("var tumblr_api_read = {...};") around the JSON."""
    text, _final = net.get_text("https://%s.tumblr.com/api/read/json" % blog, params={"start": start, "num": num})
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def profile(url):
    blog = _blog(url)
    info = _read(blog, 0, 1).get("tumblelog") or {}
    return {"name": html.unescape(info.get("title") or "") or blog, "handle": "@" + blog,
            "avatar": "https://api.tumblr.com/v2/blog/%s.tumblr.com/avatar/128" % blog}


def _attr(tag, name):
    m = re.search(r'\b%s="([^"]*)"' % name, tag)
    return html.unescape(m.group(1)) if m else ""


def _pictures(post):
    """(largest address, smaller address, width, height) of each picture of a post, in its order: a photo post's photos, then the pictures in
    its text (a post of today's editor is text with pictures in it)."""
    out = []
    for photo in post.get("photos") or ([post] if post.get("photo-url-1280") else []):
        big = photo.get("photo-url-1280") or ""
        out.append((big, photo.get("photo-url-500") or big, photo.get("width") or 0, photo.get("height") or 0))
    for key in _BODIES:
        for tag in _IMG.findall(str(post.get(key) or "")):
            sizes = [s.strip().rsplit(" ", 1)[0] for s in _attr(tag, "srcset").split(",") if s.strip()]
            src = _attr(tag, "src")
            big = sizes[-1] if sizes else src
            small = next((s for s in sizes if "/s640x" in s), src)
            try:
                w, h = int(_attr(tag, "data-orig-width") or 0), int(_attr(tag, "data-orig-height") or 0)
            except ValueError:
                w = h = 0
            out.append((big, small, w, h))
    return [p for p in out if _PICTURE.match(p[0])]


def _original(url, folder, progress):
    """The picture beyond 2048 px: its "s99999x99999" address, asked for as a page, names the original's (signed) address. The 2048 px
    copy when that fails."""
    try:
        page, _final = net.get_text(_SIZE.sub("/s99999x99999/", url, 1), headers={"Accept": "text/html,*/*;q=0.8"})
        found = re.search(r'" src="(https://\d+\.media\.tumblr\.com/[^"]+)"', page)
        if found:
            return net.download(html.unescape(found.group(1)), folder, progress=progress)
    except Exception as e:                       # the copy we have is still a good file
        log.info("Tumblr: no original of %s: %s", url, net.reason(e))
    return net.download(url, folder, progress=progress)


def _media(post, blog):
    from . import Media
    try:
        posted = datetime.datetime.fromtimestamp(int(post["unix-timestamp"]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, TypeError, ValueError):
        posted = ""
    out, seen = [], set()
    for big, small, w, h in _pictures(post):
        key = _PICTURE.match(big).group(1)
        if key in seen:
            continue
        seen.add(key)
        size = _SIZE.search(big)
        larger = size and size.group(1) == "2048" and (w > 2048 or h > 3072)
        out.append(Media(remote_key="tumblr:%s" % key, url=big, large=big, thumb=small, post_url=post.get("url") or "", posted=posted,
                         name="%s_%d" % (post.get("id"), len(out) + 1), filename=big.rsplit("/", 1)[-1], width=w, height=h,
                         fetch=functools.partial(_original, big) if larger else None, **kinds.typed(big)))
    for key in _BODIES:
        for clip in _CLIP.finditer(str(post.get(key) or "").replace("\\/", "/")):
            if clip.group(1) in seen:
                continue
            seen.add(clip.group(1))
            out.append(Media(remote_key="tumblr:%s" % clip.group(1), url=clip.group(0), large=clip.group(0), post_url=post.get("url") or "",
                             posted=posted, name="%s_%d" % (post.get("id"), len(out) + 1), filename=clip.group(1) + ".mp4", mime="video/mp4", video=True))
    return out


def _own(post, blog):
    """Not a reblog of another blog's post (a blog's reblog of its own is its own)."""
    root = str(post.get("reblogged-root-name") or post.get("reblogged-from-name") or "").lower()
    return not root or root == blog


def pages(url):
    blog = _blog(url)
    start = 0
    while True:
        data = _read(blog, start)
        posts = data.get("posts") or []
        out = [m for post in posts if _own(post, blog) for m in _media(post, blog)]
        if out:
            yield out
        start += len(posts)
        if not posts or start >= int(data.get("posts-total") or 0):
            return
