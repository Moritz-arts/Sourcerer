"""Boorus: image boards that tag every picture, an artist's work under the artist's tag.

A source is a tag search as pasted from the site -- usually the artist's tag:
danbooru.donmai.us/posts?tags=wlop, gelbooru.com/index.php?page=post&s=list&tags=wlop,
yande.re/post?tags=wlop. An artist's page on a Danbooru-type site
(/artists/<id>) or one of its posts (/posts/<id>) is turned into that tag.

Three engines run nearly every booru, each with a JSON API of its own:

  danbooru  Danbooru and its forks: posts.json, paged with page=b<id>.
            e621 is a fork whose posts look different ("e621").
  gelbooru  Gelbooru 0.2: index.php?page=dapi, paged with the tag id:<N.
  moebooru  yande.re, konachan: post.json, paged with id:<N as well.

rule34.us is none of them and has no API ("rule34us"): its search pages are read
as HTML (id:<N too), and the page of a post names its file, asked for when the
file is fetched (resolve).

Every listing is newest first; the cursor is the lowest id seen, so posts
added meanwhile cannot shift a page. Files are the originals (file_url),
keyed by the post id -- "booru:<host>:<id>", forever.

Logins are a user name and the API key the site shows in its account
settings ("booru:<host>"). gelbooru.com and rule34.xxx answer their API only
with one; e621 leaves out the files of some posts without one; Danbooru and
Moebooru show logged-out visitors nearly everything. ATF Booru (a Danbooru fork)
logs in in a window instead (WINDOW_HOSTS): its session cookie goes with every
request to the site, files included, as a forum's does -- never a Basic header.
"""
import base64
import datetime
import functools
import html
import json
import re
import urllib.parse

import requests

from .. import accounts, config, net

KIND = "booru"
LABEL = "Booru"
MAX_NEW = 1000            # a big tag's first sync is spread over several
# Old posts get the artist's tag later (a missing tag added, an alias merged);
# they sit deep in the id order, where the early stop never looks.
FULL_WALK_DAYS = 7

ATF_HOST = "booru.allthefallen.moe"
ATF_LOGIN = "https://booru.allthefallen.moe/login?url=%2Fprofile"
# Boorus whose login is the site's own page in a window (accounts.kind "window"), not a key.
WINDOW_HOSTS = {ATF_HOST}

# host: (engine, name, login (None, "optional", "recommended", "required"),
#        where the API key is, API host if not the site's own)
BOORUS = {
    "danbooru.donmai.us": ("danbooru", "Danbooru", "optional", "https://danbooru.donmai.us/profile", None),
    "safebooru.donmai.us": ("danbooru", "Safebooru (Danbooru)", "optional",
                            "https://safebooru.donmai.us/profile", None),
    "aibooru.online": ("danbooru", "AIBooru", "optional", "https://aibooru.online/profile", None),
    # Logged out, ATF hides much of its posts; its login is a window (WINDOW_HOSTS), the API answers to the cookie.
    ATF_HOST: ("danbooru", "ATF Booru", "recommended", ATF_LOGIN, None),
    "e621.net": ("e621", "e621", "recommended", "https://e621.net/users/home", None),
    # e926 is e621 with rating:s forced -- and answers Python with a Cloudflare
    # challenge where e621.net does not: asked through e621's API.
    "e926.net": ("e621", "e926", None, None, "e621.net"),
    "gelbooru.com": ("gelbooru", "Gelbooru", "required",
                     "https://gelbooru.com/index.php?page=account&s=options", None),
    "rule34.xxx": ("gelbooru", "Rule 34", "required",
                   "https://rule34.xxx/index.php?page=account&s=options", "api.rule34.xxx"),
    "rule34.us": ("rule34us", "rule34.us", None, None, None),
    "safebooru.org": ("gelbooru", "Safebooru", None, None, None),
    "xbooru.com": ("gelbooru", "Xbooru", None, None, None),
    "tbib.org": ("gelbooru", "TBIB", None, None, None),
    "hypnohub.net": ("gelbooru", "Hypnohub", None, None, None),
    # Moebooru shows logged-out visitors everything a login would: no logins.
    "yande.re": ("moebooru", "yande.re", None, None, None),
    "konachan.com": ("moebooru", "Konachan", None, None, None),
    "konachan.net": ("moebooru", "Konachan (safe)", None, None, None),
    "sakugabooru.com": ("moebooru", "Sakugabooru", None, None, "www.sakugabooru.com"),   # bare: a 301
}
# Mirrors that share their posts' ids and files with another site: keyed as
# that site, so the same post is one file whichever of them a card lists.
SAME_POSTS = {"konachan.net": "konachan.com", "e926.net": "e621.net",
              "safebooru.donmai.us": "danbooru.donmai.us"}
LOGIN_SITES = [{"host": h, "name": b[1], "kind": "window" if h in WINDOW_HOSTS else "api_key"}
               for h, b in BOORUS.items() if b[2]]
_WHY = {"required": "%s answers its API only to an account's API key.",
        "recommended": "Logged out, %s leaves out the files of some posts."}
PAGE = {"danbooru": 200, "e621": 320, "gelbooru": 100, "moebooru": 100, "rule34us": 42}
# e621's artist category also holds notes about the post, not people.
_NOT_ARTISTS = {"conditional_dnp", "sound_warning", "unknown_artist", "anonymous_artist", "third-party_edit",
                "avoid_posting", "epilepsy_warning", "unknown_artist_signature"}
# Danbooru's artist tags often carry a qualifier: kantoku_(artist).
_QUALIFIER = re.compile(r"_\((?:artist|cosplayer)\)$")


def _host(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _site(url):
    """(host, engine) of a booru link; unknown hosts by the shape of the link."""
    host, parts = _host(url), urllib.parse.urlparse(url)
    if host in BOORUS:
        return host, BOORUS[host][0]
    query = urllib.parse.parse_qs(parts.query)
    if parts.path.endswith("/index.php") and query.get("page") == ["post"]:
        return host, "gelbooru"
    if parts.path.rstrip("/") == "/posts" and "tags" in query:
        return host, "danbooru"
    if parts.path.rstrip("/") == "/post" and "tags" in query:
        return host, "moebooru"
    return host, None


def match(url):
    host, engine = _site(url.strip())
    if not engine:
        return False
    path, query = urllib.parse.urlparse(url.strip()).path.rstrip("/"), _query(url)
    if engine in ("danbooru", "e621"):
        return (path == "/posts" and bool(query.get("tags"))) or \
            bool(re.fullmatch(r"/(?:posts|artists)/[^/]+", path))
    if engine == "gelbooru":
        return path.endswith("/index.php") and query.get("page") == "post" and \
            bool(query.get("tags") or (query.get("s") == "view" and query.get("id")))
    if engine == "rule34us":
        return bool(query.get("q") if query.get("r") == "posts/index" else query.get("r") == "posts/view" and query.get("id"))
    return path == "/post" and bool(query.get("tags"))


def _query(url):
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}


# Sort tags would replace the newest-first order the cursor walks along:
# order:/sort: are dropped (any order is the same search), a favourites' or
# pool's own order is refused -- without it, it would be another search.
_SORTS = ("order:", "sort:")
_OWN_ORDER = ("ordfav:", "ordpool:", "ordfavgroup:")


def _tags(url):
    us = _host(url) == "rule34.us"
    tags = [t for t in (_query(url).get("q" if us else "tags") or "").split() if not t.lower().startswith(_SORTS)]
    if any(t.lower().startswith(_OWN_ORDER) for t in tags):
        raise ValueError("Sourcerer walks a search newest first; ordfav: and ordpool: cannot be")
    if us and "~" in tags:                  # {a ~ b} with id:<N finds nothing there: the walk would end after its first page
        raise ValueError("Sourcerer cannot walk an \"or\" search on rule34.us: add each tag as a source of its own")
    return " ".join(tags)


def _search(url):
    """(host, engine, tags) of a stored source; ValueError when it is no tag search --
    an empty one would list every post on the site."""
    host, engine = _site(url)
    tags = _tags(url)
    if not tags:
        raise ValueError("Paste the artist's tag search from %s" % host)
    return host, engine, tags


def _search_url(host, engine, tags):
    q = urllib.parse.quote_plus(tags, safe=":()")
    if engine in ("danbooru", "e621"):
        return "https://%s/posts?tags=%s" % (host, q)
    if engine == "gelbooru":
        return "https://%s/index.php?page=post&s=list&tags=%s" % (host, q)
    if engine == "rule34us":
        return "https://%s/index.php?r=posts/index&q=%s" % (host, q)
    return "https://%s/post?tags=%s" % (host, q)


def normalize(url):
    """The tag search behind a link: an artist's page or a post becomes its artist's tag."""
    url = url.strip()
    host, engine = _site(url)
    path = urllib.parse.urlparse(url).path.rstrip("/")
    tags = _tags(url)
    m = re.fullmatch(r"/(posts|artists)/([^/]+)", path) if engine in ("danbooru", "e621") else None
    if m and not tags:
        tags = _artist_tag(host, engine, m.group(1), urllib.parse.unquote(m.group(2)))
    if engine == "rule34us" and not tags and _query(url).get("id"):
        found = re.search(r'<li class="artist-tag"[^>]*><a href="[^"]*;q=([^"]+)"', _us_page(r="posts/view", id=_query(url)["id"]))
        if not found:
            raise ValueError("That post names no artist; paste the artist's tag search instead")
        tags = urllib.parse.unquote_plus(html.unescape(found.group(1)))
    if not tags:
        raise ValueError("Paste the artist's tag search from %s" % host)
    return _search_url(host, engine, tags)


def _artist_tag(host, engine, what, ref):
    api = "https://%s/" % (BOORUS.get(host, (None,) * 5)[4] or host)      # e926: through e621.net
    if what == "artists":
        if not ref.isdigit():
            return ref
        return net.get_json(api + "artists/%s.json" % ref, headers=_auth_headers(host))["name"]
    post = net.get_json(api + "posts/%s.json" % ref, headers=_auth_headers(host))
    if engine == "e621":
        post = post.get("post") or post
        artists = [t for t in (post.get("tags") or {}).get("artist") or [] if t not in _NOT_ARTISTS]
    else:
        artists = (post.get("tag_string_artist") or "").split()
    if not artists:
        raise ValueError("That post names no artist; paste the artist's tag search instead")
    return artists[0]


# ---- finding a tag ---------------------------------------------------------------------

_TAG_KINDS = {"1": "Artist", "artist": "Artist", "3": "Series", "copyright": "Series", "4": "Character", "character": "Character"}


def find(host, query):
    """Tags of a booru named like `query`, artists first, then the most used: [{url, name, handle, kind, count}]. The site's own tag list or
    suggestions, which answer without a login; the sites on Gelbooru's old software do not say what kind a tag is (kind "")."""
    engine, api = BOORUS[host][0], BOORUS[host][4] or host
    tag = "_".join(query.lower().split())
    if len(tag) < 2:
        return []
    try:
        found = _tag_list(host, engine, api, tag)
    except ValueError as e:                    # no JSON: a page that checks the visitor (ATF Booru shows it to every guest)
        raise RuntimeError("%s showed a page of its own instead of its tags%s" % (
            BOORUS[host][1], ": log in to it under Manage Accounts" if host in WINDOW_HOSTS else "")) from e
    out = [{"url": _search_url(host, engine, name), "name": _QUALIFIER.sub("", name).replace("_", " "), "handle": name, "count": int(count),
            "kind": "" if kind is None else _TAG_KINDS.get(str(kind), "Tag")} for name, kind, count in ((html.unescape(n), k, c) for n, k, c in found) if int(count) > 0]
    return sorted(out, key=lambda t: (t["kind"] != "Artist", -t["count"]))


def _tag_list(host, engine, api, tag):
    """[(name, kind as the site says it, posts)]"""
    if engine in ("danbooru", "e621"):
        found = net.get_json("https://%s/tags.json" % api, {"search[name_matches]": "*%s*" % tag, "search[order]": "count", "limit": 30}, headers=_auth_headers(api))
        return [] if isinstance(found, dict) else [(t["name"], t["category"], t["post_count"]) for t in found]       # (e621's empty list is {"tags": []})
    if engine == "moebooru":
        return [(t["name"], t["type"], t["count"]) for t in net.get_json("https://%s/tag.json" % api, {"name": tag, "order": "count", "limit": 30})]
    if engine == "rule34us":
        return [(t["name"], t["category"], t["post_count"]) for t in net.get_json("https://rule34.us/index.php", {"r": "autocomplete/index", "term": tag})]
    if host == "gelbooru.com":
        return [(t["value"], t["category"], t["post_count"]) for t in
                net.get_json("https://gelbooru.com/index.php", {"page": "autocomplete2", "term": tag, "type": "tag_query", "limit": 30})]
    # Gelbooru's old software: "kantoku (1778)", the count is in the label
    return [(t["value"], None, (re.findall(r"\((\d+)\)$", t["label"]) or [0])[0]) for t in net.get_json("https://%s/autocomplete.php" % api, {"q": tag})]


# ---- logins ----------------------------------------------------------------------------

def account_key(url):
    host, engine = _site(url)
    return "booru:" + host if host in BOORUS and BOORUS[host][2] else None


def account_key_for_host(text):
    host = _host(text if "://" in text else "https://" + text.strip())
    if host not in BOORUS or not BOORUS[host][2]:
        raise ValueError(host)
    return "booru:" + host


def login_need(url):
    host, _engine = _site(url)
    need = BOORUS.get(host, (None, host, None))[2]
    if need not in _WHY:
        return None, ""
    return need, _WHY[need] % BOORUS[host][1]


def login_help(key):
    """What Manage Accounts shows next to a booru's login fields."""
    host = key.split(":", 1)[1]
    engine, name, need, page, _api = BOORUS[host]
    gel = engine == "gelbooru"
    return {"label": name, "help": page, "need": need,
            "user_label": "User ID" if gel else "User name",
            "key_hint": ("Paste the whole line \"&api_key=...&user_id=...\" from Options > API Access Credentials"
                         if gel else "API key")}


def _secrets(host):
    """A key login's user and key; None for a window login (its cookies go with every request by themselves: accounts.headers_for)."""
    return None if host in WINDOW_HOSTS else accounts.secrets("booru:" + host)


def _auth_headers(host, data=None):
    data = data or _secrets(host)
    engine = BOORUS.get(host, ("",))[0]
    # e621's rules: a descriptive User-Agent naming the project and the user,
    # nothing that looks like a browser (Sourcerer's own starts with Mozilla/5.0).
    out = {"User-Agent": "Sourcerer/%s (+https://github.com/%s%s)" % (
        config.VERSION, config.REPO, "; by %s on e621" % data["user"] if data else "")} \
        if engine == "e621" else {}
    if data and engine != "gelbooru":
        token = base64.b64encode(("%s:%s" % (data["user"], data["api_key"])).encode()).decode()
        out["Authorization"] = "Basic " + token
    return out or None


def counted(host):
    """Whether the requests made with this booru's key count against the day's limit: Gelbooru's engine sends the key as parameters (net's careful lane,
    a daily budget), the others as a Basic header -- a token lane, paced but not counted."""
    return BOORUS.get(host, ("",))[0] == "gelbooru"


def _auth_params(host, data=None):
    data = data or _secrets(host)
    if not data or BOORUS.get(host, ("",))[0] != "gelbooru":
        return {}
    return {"api_key": data["api_key"], "user_id": data["user"]}


def login(key, user, api_key):
    """Check a user name (Gelbooru: user id) and API key with the site, then keep them."""
    host = key.split(":", 1)[1]
    engine, name = BOORUS[host][:2]
    who = "user id" if engine == "gelbooru" else "user name"
    user, api_key = user.strip(), api_key.strip()
    if engine == "gelbooru" and "api_key=" in api_key:      # the line from the options page
        q = urllib.parse.parse_qs(api_key.lstrip("&?"))
        api_key = (q.get("api_key") or [""])[0]
        user = (q.get("user_id") or [user])[0]
    if not user or not api_key:
        raise ValueError("Enter your %s and API key." % who)
    if not _check(host, {"user": user, "api_key": api_key}):
        raise ValueError("%s did not accept this %s and API key." % (name, who))
    accounts.save_token(key, "API key", user=user, api_key=api_key)


def still_logged_in(key, cookies=None, base=None):
    """cookies: {name: value} to ask with instead of the saved login's (a cookies.txt before it is kept: accounts._site_greets)."""
    host = key.split(":", 1)[1]
    return _check(host, _secrets(host), cookies)


def _check(host, data, cookies=None):
    """Whether the site takes these credentials -- asked so that a wrong key fails. A window login's
    cookies are sent by net itself; a guest gets a session cookie too, so only the profile's id tells."""
    engine = BOORUS[host][0]
    headers = {"Cookie": "; ".join("%s=%s" % kv for kv in cookies.items())} if cookies else _auth_headers(host, data)
    try:
        if engine in ("danbooru", "e621"):     # a guest is a user without id; a wrong key is a 401
            return net.get_json("https://%s/%s.json" % (host, "profile" if engine == "danbooru" else "users/me"),
                                headers=headers).get("id") is not None
        _gelbooru(host, "", 0, 1, data)
        return True
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else 0
        if code == 403 and engine == "danbooru":
            raise ValueError("Danbooru took the key, but it may not read your profile: create one "
                             "without permissions or an IP list.") from e
        if code in (401, 403):
            return False
        raise
    except LookupError:                                  # "Missing authentication"
        return False


# ---- listing ---------------------------------------------------------------------------

def _needs_key(url, host):
    from . import LoginRequired
    if login_need(url)[0] == "required" and not _secrets(host):
        raise LoginRequired("%s needs an API key" % host)


def profile(url):
    """The artist as the tag names them, once the tag shows at least one post.
    from_link: the name is the link's own, not one the site states."""
    from . import LoginRequired
    host, engine, tags = _search(url)
    _needs_key(url, host)
    try:
        first = next(iter(_posts(host, engine, tags, None, 1)), None)
    except LookupError as e:
        raise LoginRequired(str(e)) from e
    if first is None:
        raise RuntimeError("nothing tagged %s on %s" % (tags, host))
    name = _QUALIFIER.sub("", tags.split()[0]).replace("_", " ")
    return {"name": name, "handle": "%s on %s" % (tags, BOORUS.get(host, (None, host))[1]), "avatar": "",
            "from_link": True}


def pages(url, after=None):
    from . import LoginRequired, Page
    host, engine, tags = _search(url)
    before = int(after) if after and after.isdigit() else None
    _needs_key(url, host)
    while True:
        try:
            posts = _posts(host, engine, tags, before, PAGE[engine])
        except LookupError as e:
            raise LoginRequired(str(e)) from e
        if not posts:
            return
        before = min(int(p["id"]) for p in posts)
        yield Page((m for m in (_media(host, engine, p) for p in posts) if m), after=before)


def _posts(host, engine, tags, before, limit):
    """One page of posts, newest first, all with an id below before."""
    if engine in ("danbooru", "e621"):
        api = BOORUS.get(host, (None,) * 5)[4] or host
        params = {"tags": tags + (" rating:s" if host == "e926.net" else ""), "limit": limit,
                  "page": "b%d" % before if before else None}
        if engine == "danbooru":       # only what a file needs: a fifth of the answer
            params["only"] = "id,created_at,md5,file_ext,file_url,large_file_url,image_width,image_height,media_asset"
        try:
            data = net.get_json("https://%s/posts.json" % api, params, headers=_auth_headers(host))
        except requests.HTTPError as e:
            # 422: more tags than an account may search for at once (Danbooru: 2).
            if e.response is not None and e.response.status_code == 422:
                raise RuntimeError("%s: %s" % (host, _message(e.response))) from e
            raise
        return (data.get("posts") or []) if isinstance(data, dict) else data
    if before:
        tags = "%s id:<%d" % (tags, before)
    if engine == "gelbooru":
        return _gelbooru(host, tags, 0, limit)
    if engine == "rule34us":
        return _us_posts(tags)
    api = BOORUS.get(host, (None,) * 5)[4] or host
    return net.get_json("https://%s/post.json" % api, {"tags": tags, "limit": limit}) or []


def _gelbooru(host, tags, pid, limit, data=None):
    api = BOORUS.get(host, (None, None, None, None, None))[4] or host
    params = dict({"page": "dapi", "s": "post", "q": "index", "json": 1, "tags": tags,
                   "pid": pid, "limit": limit}, **_auth_params(host, data))
    text, _final = net.get_text("https://%s/index.php" % api, params)
    text = text.strip()
    if not text:                                          # no posts: an empty answer, not []
        return []
    if not text.startswith(("[", "{")):
        # rule34.xxx: "Missing authentication. Go to api.rule34.xxx ..." (a JSON
        # string, or <error> in XML); others: <response success="false" reason="...">.
        reason = re.search(r'reason="([^"]*)"', text)
        msg = html.unescape(reason.group(1) if reason else re.sub(r"<[^>]+>", " ", text)).strip(' "')[:160]
        if re.search(r"authenticat|api.?key", msg, re.I):
            raise LookupError("%s: %s" % (host, msg))          # a login: pages() says so
        raise RuntimeError("%s: %s" % (host, msg))
    data = json.loads(text)
    if isinstance(data, dict):                            # gelbooru.com: {"@attributes": ..., "post": [...]}
        data = data.get("post") or []
    return [data] if isinstance(data, dict) else data


# ---- rule34.us: pages, no API ------------------------------------------------------------

_US_POST = re.compile(r'<a id="(\d+)"[^>]*><img\s[^>]*?src="([^"]+)"[^>]*?title="([^"]*)"')
_US_FILE = re.compile(r'<source src="([^"]+)"|<img src="(https?://[^"]+/images/[^"]+)"')


def _us_page(**params):
    return net.get_text("https://rule34.us/index.php", params)[0]


def _us_posts(tags):
    """A page of the search, always 42 posts: their ids, small pictures and tags -- neither the file nor its type nor a date."""
    text = _us_page(r="posts/index", q=tags)
    posts = [{"id": i, "thumb": html.unescape(thumb), "tags": html.unescape(title).split(", ")} for i, thumb, title in _US_POST.findall(text)]
    if not posts and "No results found" not in text:      # its "error loading this page" is a 200 as well, and not the list's end
        raise RuntimeError("rule34.us: the search page could not be read")
    return posts


@functools.lru_cache(maxsize=256)                         # the viewer, then the download: one request
def _us_file(post):
    found = _US_FILE.search(_us_page(r="posts/view", id=post))
    if not found:
        raise RuntimeError("rule34.us: the page of post %s names no file" % post)
    return html.unescape(found.group(1) or found.group(2))


def resolve(media):
    """(address, None) of a rule34.us file, which only its post's page names; None for every other booru: its listing gave the address."""
    m = re.fullmatch(r"booru:rule34\.us:(\d+)", media.remote_key)
    return (_us_file(m.group(1)), None) if m else None


def _us_media(p):
    from . import Media
    md5 = re.search(r"thumbnail_(\w+)\.", p["thumb"])
    # The tags tell a clip, mostly; one they do not name is found out by the viewer (galMarkVideo). A GIF is tagged "webm" now and then.
    tags = set(p["tags"])
    return Media(remote_key="booru:rule34.us:%s" % p["id"], url="", post_url="https://rule34.us/index.php?r=posts/view&id=%s" % p["id"],
                 posted="", name=p["id"], filename=md5.group(1) if md5 else "", thumb=p["thumb"],
                 video=bool(tags & {"video", "mp4", "webm"}) and not tags & {"gif", "animated gif"},
                 preview_headers={})                      # the file's address is not known here: the viewer asks Sourcerer for it


def _message(resp):
    try:
        return resp.json().get("message") or resp.reason
    except Exception:
        return resp.reason


def _media(host, engine, p):
    from . import Media
    if engine == "rule34us":
        return _us_media(p)
    if engine == "e621":
        f = p.get("file") or {}
        src, ext = f.get("url"), f.get("ext") or ""
    else:
        src, ext = p.get("file_url"), p.get("file_ext") or ""
        if engine == "danbooru" and ext == "zip":         # an ugoira's frames; the WebM is the animation
            src = p.get("large_file_url") or src
    if not src and p.get("directory") and p.get("image"):     # tbib's JSON names no file_url
        src = "/images/%s/%s" % (p["directory"], p["image"])
    if not src:                                           # hidden from this account, or deleted
        return None
    src = urllib.parse.urljoin("https://%s/" % host, src)
    # rule34.xxx's api-cdn sometimes answers with a hotlink page; its images
    # come from wimg. (gallery-dl does the same).
    if "//api-cdn.rule34.xxx/" in src and not src.lower().endswith((".mp4", ".webm")):
        src = src.replace("//api-cdn.rule34.xxx/", "//wimg.rule34.xxx/")
    post = (_search_url(host, engine, "").split("?")[0] + "/%s" % p["id"]) if engine != "gelbooru" else \
        "https://%s/index.php?page=post&s=view&id=%s" % (host, p["id"])
    if engine == "moebooru":
        post = "https://%s/post/show/%s" % (host, p["id"])
    name = urllib.parse.unquote(src.rsplit("/", 1)[-1].split("?")[0])
    same = SAME_POSTS.get(host, host)
    if engine == "moebooru":                              # "yande.re 1198217 every tag of the post.jpg"
        name = "%s %s%s" % (same, p["id"], name[name.rfind("."):] if "." in name else "")
    referer = {"Referer": "https://%s/" % host} if engine == "gelbooru" else None
    return Media(remote_key="booru:%s:%s" % (same, p["id"]), url=src, post_url=post,
                 # Not "change": the self-hosted Gelbooru 0.2 sites have no upload
                 # date, and the last edit is not one.
                 posted=_date(p.get("created_at")), name=str(p["id"]), filename=name,
                 # Gelbooru's file hosts want to know the page a file is linked from.
                 headers=referer, preview_headers=referer, **_previews(host, engine, p, src))


_VIDEO = (".mp4", ".webm", ".m4v", ".mov")


def _previews(host, engine, p, src):
    """The engine's own grid and viewer sizes; a video plays from its file. The grid never gets the
    150 px preview where the engine has a sample (Gelbooru, Moebooru, e621): upscaled into a tile it was
    the pixelated one. Where the sample is the viewer's picture too, it is fetched once."""
    full = lambda u: urllib.parse.urljoin("https://%s/" % host, u) if u else ""
    video = src.lower().split("?")[0].endswith(_VIDEO)
    if engine == "danbooru":
        sizes = {v.get("type"): v.get("url") for v in (p.get("media_asset") or {}).get("variants") or []}
        thumb, large = sizes.get("720x720") or sizes.get("360x360") or sizes.get("180x180"), \
            sizes.get("sample") or sizes.get("720x720")
        w, h = p.get("image_width"), p.get("image_height")
    elif engine == "e621":
        large = (p.get("sample") or {}).get("url")
        # No sample: the file is small enough not to need one (an e621 sample starts at 850 px).
        file = p.get("file") or {}
        small = file.get("url") if (file.get("size") or 1 << 30) < 700_000 and file.get("ext") in ("jpg", "png", "webp") else None
        thumb = large or small or (p.get("preview") or {}).get("url")
        w, h = file.get("width"), file.get("height")
    else:
        large = p.get("sample_url")
        thumb = large or p.get("preview_url")
        w, h = p.get("width"), p.get("height")
    return {"thumb": full(thumb), "large": src if video else full(large) or src, "video": video,
            "width": int(w or 0), "height": int(h or 0)}


def _date(value):
    """ISO date from what the engines send: ISO text, a Unix time, or
    Gelbooru's "Sat Oct 10 18:12:27 -0500 2026"."""
    if value in (None, ""):
        return ""
    if isinstance(value, (int, float)) or str(value).isdigit():
        return datetime.datetime.fromtimestamp(int(value), datetime.timezone.utc).isoformat()
    try:
        return datetime.datetime.strptime(value, "%a %b %d %H:%M:%S %z %Y").isoformat()
    except ValueError:
        return str(value)
