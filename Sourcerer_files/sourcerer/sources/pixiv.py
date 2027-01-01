"""Pixiv. Public works need no login; R-18 works are listed only to a logged-in
account that has R-18 switched on in its pixiv settings -- logged out, pixiv
leaves them out of the list altogether, so nothing even fails.

Lists come from the JSON pixiv's own pages read (www.pixiv.net/ajax/...):
user/<id>/profile/all names every work id at once (higher id = newer),
user/<id>/profile/illusts gives up to 48 of them per request with date, type
and page count, illust/<id>/pages the original of every page. The originals
are on i.pximg.net, which answers 403 without a Referer from pixiv.

Asking /pages for every work while scanning would cost one request per work
before anything downloads, and again on every sync for works already saved.
So a work's files are only listed while scanning (its page count is known) and
the original's address is asked for when the file is fetched (Media.fetch).

pixiv's terms forbid "large numbers of actions within a short period": net.py
keeps www.pixiv.net at one request at a time, 2-3 s apart with a logged-in
account, pauses pixiv for hours at the first 429 and counts a day's budget;
MAX_NEW spreads a big first sync over several, and a chunk of works already
saved is not asked for again (SKIPS_KNOWN).
"""
import functools
import hashlib
import io
import logging
import os
import re
import threading
import urllib.parse

import requests

from .. import accounts, net

log = logging.getLogger(__name__)

KIND = "pixiv"
LABEL = "Pixiv"
MAX_NEW = 500
AJAX = "https://www.pixiv.net/ajax/"
REFERER = {"Referer": "https://www.pixiv.net/"}
# What pixiv's own page sends with its JSON requests -- a referrer and an
# Accept header, nothing that pretends to be a browser.
AJAX_HEADERS = dict(REFERER, Accept="application/json")
SKIPS_KNOWN = True       # sync passes the remote_keys it has: known chunks cost no request
PAGE = 48            # what pixiv's own profile page asks for; the endpoint refuses 200
LOGIN = ("recommended", "Logged out, pixiv leaves R-18 works out.")
UGOIRA = 2           # illustType: 0 illustration, 1 manga, 2 ugoira (animation)
_USER = re.compile(r"^https?://(?:www\.|touch\.)?pixiv\.net/(?:[a-z]{2}/)?"
                   r"(?:users/|u/|member(?:_illust)?\.php\?(?:[^#]*&)?id=)(\d+)", re.I)
_OTHER = re.compile(r"^https?://(?:(?:www\.)?pixiv\.net/(?:[a-z]{2}/)?artworks/(\d+)"
                    r"|pixiv\.me/([\w-]+))", re.I)


def match(url):
    url = url.strip()
    return bool(_USER.match(url) or _OTHER.match(url))


def account_key(url):
    return "pixiv"


def still_logged_in(key):
    try:
        return not net.get_json(AJAX + "user/extra?lang=en").get("error")
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (401, 403):
            return False
        raise


def _uid(url):
    return _USER.match(url.strip()).group(1)


def normalize(url):
    """https://www.pixiv.net/users/<id>, also from a work's link or a pixiv.me name."""
    m = _OTHER.match(url.strip())
    if m and m.group(1):
        uid = _ajax("illust/%s" % m.group(1))["userId"]
    elif m:
        uid = _uid(net.get_text(url)[1])                 # pixiv.me answers 301 -> /users/<id>
    else:
        uid = _uid(url)
    return "https://www.pixiv.net/users/%s" % uid


def _ajax(path, params=()):
    # A list of pairs, not a dict: ids[] repeats.
    pairs = list(params.items() if isinstance(params, dict) else params) + [("lang", "en")]
    try:
        data = net.get_json(AJAX + path + "?" + urllib.parse.urlencode(pairs), headers=AJAX_HEADERS)
    except requests.HTTPError as e:
        # An expired session answers 401 "An unknown error occurred".
        if e.response is not None and e.response.status_code == 401:
            from . import LoginRequired
            raise LoginRequired("pixiv: log in again") from e
        raise
    if data.get("error"):
        raise RuntimeError("pixiv: %s" % (data.get("message") or "request refused"))
    return data["body"]


FOLLOWING = 24         # what pixiv's own list asks for
MAX_FOLLOW_PAGES = 500   # 12 000 follows


def following(key):
    """(list name, pages) of the artists the login follows -- the public list and the private one."""
    from . import bio_links
    me = (accounts.jar("pixiv").get("PHPSESSID") or "").split("_", 1)[0]    # a member's session id starts with the user id
    if not me.isdigit():
        return

    def pages(rest):
        # By page, as pixiv's own list does: an empty page with more behind it (accounts left out)
        # must not end the list, and an offset that stood still would never end.
        for n in range(MAX_FOLLOW_PAGES):
            body = _ajax("user/%s/following" % me, {"offset": n * FOLLOWING, "limit": FOLLOWING, "rest": rest,
                                                    "tag": "", "acceptingRequests": 0})
            yield [{"url": "https://www.pixiv.net/users/%s" % u["userId"], "name": u.get("userName") or "",
                    "avatar": u.get("profileImageUrl") or "", "avatar_headers": REFERER,
                    "mentions": bio_links(u.get("userComment"))}
                   for u in body.get("users") or []]
            if (n + 1) * FOLLOWING >= (body.get("total") or 0):
                return
    yield "show", pages("show")
    yield "hide", pages("hide")


def suggestions():
    """The users pixiv's Discovery page recommends to the login (ajax/discovery/users), less those it follows. Written from the page's own requests,
    never run with a login here: a 403 is no verdict on the login (net.guess), and an answer whose shape does not fit says so in the log."""
    with net.guess():
        body = _ajax("discovery/users", {"limit": 30})
    users = body.get("users") if isinstance(body, dict) else None
    if not isinstance(users, list):
        log.warning("pixiv: discovery/users answered with %s, and no user could be read from it",
                    "an object with " + ", ".join(sorted(map(str, body))[:12]) if isinstance(body, dict) else type(body).__name__)
        raise RuntimeError("pixiv's suggestions could not be read")
    # The page shows a few works under every user it recommends, so the answer carries them: the pictures of the Recommended rows, at no request of their own.
    works, shown = {}, body.get("thumbnails")
    for w in (shown.get("illust") if isinstance(shown, dict) else None) or []:
        try:
            works.setdefault(str(w["userId"]), []).extend(_media(w))
        except Exception:                         # (an advert, a shape that does not fit: that one is left out)
            continue
    from . import bio_links
    return [{"url": "https://www.pixiv.net/users/%s" % u["userId"], "name": u.get("name") or u.get("userName") or str(u["userId"]),
             "handle": "pixiv.net/users/%s" % u["userId"], "avatar": u.get("imageBig") or u.get("image") or u.get("profileImageUrl") or "",
             "avatar_headers": REFERER, "note": u.get("comment") or "", "mentions": bio_links(u.get("comment")), "works": works.get(str(u["userId"]))}
            for u in users if isinstance(u, dict) and str(u.get("userId") or "").isdigit() and not (u.get("isFollowed") or u.get("following"))]


_TOKEN = re.compile(r'"token\\*"\s*:\s*\\*"([0-9a-f]{32})')


def follow(url, on):
    """Follow or unfollow as the login, with the request pixiv's own page sends (read from its script, 2027-01-01; never run with a login here)
    and the token that page carries. pixiv's page may add a score of its bot check to a follow: it is not made up here, so pixiv may refuse."""
    from . import LoginRequired
    uid, root = _uid(url), "https://www.pixiv.net/"
    text, _final = net.get_text(root + "en/", headers=REFERER)
    token = _TOKEN.search(text)
    if not token:
        raise RuntimeError("pixiv's page holds no token to follow with")
    path, data = ("bookmark_add.php", {"mode": "add", "type": "user", "user_id": uid, "tag": "", "restrict": "0", "format": "json"}) if on else \
                 ("rpc_group_setting.php", {"mode": "del", "type": "bookuser", "id": uid})
    try:
        got = net.post_json(root + path, data=data, headers=dict(AJAX_HEADERS, **{"x-csrf-token": token.group(1)}))
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            raise LoginRequired("pixiv: log in again") from e
        raise
    if got != [] if on else not (isinstance(got, dict) and str(got.get("user_id")) == uid):      # (what the page itself takes for a yes)
        raise RuntimeError("pixiv did not take it")


def profile(url):
    uid = _uid(url)
    user = _ajax("user/%s" % uid, {"full": 1})
    from . import bio_links, profile_links
    # `social` is what the artist declared (a twitter address, mostly): the surest sign of who else they are. Not the
    # comment, which names friends as often as the artist.
    return {"name": user.get("name") or uid, "handle": "pixiv.net/users/%s" % uid,
            "avatar": user.get("imageBig") or user.get("image") or "",
            "avatar_headers": REFERER,
            "links": profile_links(user.get("social"), user.get("webpage")),
            "mentions": bio_links(user.get("comment"))}


def pages(url, known=frozenset()):
    from . import note_total
    uid = _uid(url)
    every = _ajax("user/%s/profile/all" % uid)
    ids = sorted({int(i) for kind in ("illusts", "manga") for i in (every.get(kind) or {})},
                 reverse=True)
    note_total(url, len(ids))              # (the list names every work the artist has: the page's "images posted", at no request)
    for start in range(0, len(ids), PAGE):
        chunk = ids[start:start + PAGE]
        if known and all("pixiv:%s_p0" % i in known or "pixiv:%s_ugoira" % i in known for i in chunk):
            # Every work of this chunk is saved: no request for its details. The
            # scan sees a page of nothing new -- which is what it is.
            yield []
            continue
        works = _ajax("user/%s/profile/illusts" % uid, [("ids[]", i) for i in chunk] + [
            ("work_category", "illustManga"), ("is_first_page", int(start == 0))])["works"]
        page = []
        for wid in chunk:
            work = works.get(str(wid))
            if work:                              # deleted between the two requests
                page += _media(work)
        yield page


_MASTER = re.compile(r"^(https://i\.pximg\.net)/c/[^/]+/(?:img-master|custom-thumb)(/img/.+?_p)0_(?:square|custom)1200\.jpg$")


def _previews(work, n):
    """(grid, large) for page n, made from the listing's 250 px square: pixiv's
    own 540 px rendition (360 px was blocky once a tile was larger) and its 1200 px master.
    No request; the date in the path and the page number are the work's own. Both need pixiv's Referer."""
    m = _MASTER.match(work.get("url") or "")
    if not m:
        return work.get("url") or "", ""
    path = "%s%d_master1200.jpg" % (m.group(2), n)
    return m.group(1) + "/c/540x540_70/img-master" + path, m.group(1) + "/img-master" + path


def _media(work):
    from . import Media
    wid, post = work["id"], "https://www.pixiv.net/artworks/%s" % work["id"]
    posted = work.get("createDate") or ""         # 2026-10-09T13:00:15+09:00
    w, h = work.get("width") or 0, work.get("height") or 0
    if work.get("illustType") == UGOIRA:
        thumb, large = _previews(work, 0)
        return [Media(remote_key="pixiv:%s_ugoira" % wid, url="", post_url=post, posted=posted,
                      name="%s_ugoira" % wid, mime="image/webp", local=["%s*_ugoira.webp" % wid],
                      fetch=functools.partial(_fetch_ugoira, wid), thumb=thumb, large=large,
                      width=w, height=h, preview_headers=REFERER)]
    out = []
    for n in range(int(work.get("pageCount") or 1)):
        thumb, large = _previews(work, n)
        out.append(Media(remote_key="pixiv:%s_p%d" % (wid, n), url="", post_url=post, posted=posted,
                         name="%s_p%d" % (wid, n), local=["%s_p%d.*" % (wid, n), "%s-*_p%d.*" % (wid, n)],
                         fetch=functools.partial(_fetch_page, wid, n), thumb=thumb, large=large,
                         # The listing knows the first page's size only.
                         width=w if n == 0 else 0, height=h if n == 0 else 0, preview_headers=REFERER))
    return out


MAX_FRAMES, ANIMATION_SIDE = 400, 1280


def animation(media):
    """What the gallery's large view plays for an ugoira (pixiv's animation): one animated WebP made in memory from the
    ZIP pixiv hands out for viewing (img-original has a request per frame -- that is what a download uses). The
    still stays the grid's picture. None for any other work."""
    if not media.remote_key.endswith("_ugoira"):
        return None
    import zipfile
    from PIL import Image
    wid = media.remote_key.split(":", 1)[1].split("_")[0]
    meta = _ajax("illust/%s/ugoira_meta" % wid)
    if not meta or not meta.get("frames"):                  # (the v0.43 log: pixiv answered without a frame list)
        raise RuntimeError("pixiv: no frame list for this animation")
    data = net.fetch_bytes(meta.get("originalSrc") or meta["src"], limit=128 << 20, headers=REFERER)
    frames, delays = [], []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for f in meta["frames"][:MAX_FRAMES]:
            with Image.open(io.BytesIO(zf.read(f["file"]))) as img:
                img = img.convert("RGB")
            img.thumbnail((ANIMATION_SIDE, ANIMATION_SIDE))
            frames.append(img)
            delays.append(max(20, int(f["delay"])))        # (browsers play a frame under 20 ms as 100)
    out = io.BytesIO()
    frames[0].save(out, format="WEBP", save_all=True, append_images=frames[1:], duration=delays, loop=0, quality=85, method=4)
    return "image/webp", out.getvalue()


_lock = threading.Lock()


@functools.lru_cache(maxsize=256)
def _originals(wid):
    return tuple(p["urls"]["original"] for p in _ajax("illust/%s/pages" % wid))


def _original(wid, n):
    with _lock:            # one /pages request per work, though threads fetch its pages at once
        urls = _originals(wid)
    if n >= len(urls) or not urls[n]:
        raise RuntimeError("pixiv: page %d of work %s is gone" % (n, wid))
    return urls[n]


def _fetch_page(wid, n, folder, progress=None):
    url = _original(wid, n)
    part, sha, ext, _name = net.download(url, folder, "", progress, headers=REFERER)
    # The site's own name: 12345_p0.png, or 12345-<32 hex>_p0.jpg on newer works --
    # the hash cannot be guessed, so the name always comes from /pages.
    return part, sha, ext, url.rsplit("/", 1)[-1]


def _fetch_ugoira(wid, folder, progress=None):
    """The original frames as one lossless animated WebP with pixiv's delays.
    The ZIP pixiv offers holds recompressed frames; img-original has the real ones."""
    from PIL import Image
    meta = _ajax("illust/%s/ugoira_meta" % wid)
    # /pages names frame 0 with its real type; ugoira_meta's mime_type says jpeg for png and gif.
    base, _, ext = _original(wid, 0).rpartition("_ugoira0.")
    frames = []
    for i in range(len(meta["frames"])):
        data = net.fetch_bytes("%s_ugoira%d.%s" % (base, i, ext), limit=64 << 20, headers=REFERER)
        if progress:
            progress(len(data))
        frames.append(Image.open(io.BytesIO(data)))
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / (".%s.part" % os.urandom(6).hex())
    frames[0].save(part, format="WEBP", save_all=True, append_images=frames[1:], lossless=True,
                   duration=[f["delay"] for f in meta["frames"]], loop=0)
    return (part, hashlib.sha256(part.read_bytes()).hexdigest(), ".webp",
            "%s_ugoira.webp" % base.rsplit("/", 1)[-1])
