"""Pawchive (https://pawchive.pw/<service>/user/<id>): an archive of creators' posts from Patreon, pixivFanbox and SubscribeStar (v1.132).

Built like Kemono and listed the same way (_listed.py, as a visitor): a file is keyed by its hash, attachments come too. Two things differ:

- Its file servers refuse whatever calls itself a browser -- Sourcerer's usual User-Agent begins like one -- and say the rules in the refusal:
  an agent that names the program, one request a second, five downloads at once. HEADERS and net.HOSTS / net.ONE_LANE keep them.
- A post archived lately has its originals behind signed links of six hours; the hash still names the file. A link that ran out is asked of
  the site again (resolve), once per post. A post it holds only previews of is left out by gallery-dl: a small copy is never saved as the file.
"""
import functools
import re
import sys
import threading
import time

from . import _listed
from .. import config, net

KIND = "pawchive"
LABEL = "Pawchive"
HOME = "https://pawchive.pw"
SECTION = "pawchive"
_URL = re.compile(r"^https?://(?:www\.)?pawchive\.(?:pw|st)/(\w{2,20})/user/([\w.-]{1,60})(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "1.0-2.0", "metadata": False}
FIELDS = {"key": "{hash!j}", "post_url": '"https://pawchive.pw/{service}/user/{user}/post/{id}"', "thumb": '"https://img.pawchive.pw/thumbnail/data{path}"'}
HEADERS = {"User-Agent": "Sourcerer/%s (+https://github.com/%s)" % (config.VERSION, config.REPO)}
_HASH = re.compile(r"/([0-9a-f]{64})\b")
_RUNS_OUT = re.compile(r"[?&]e=(\d+)")
_asking = threading.Lock()
_SELF = sys.modules[__name__]


def match(url):
    m = _URL.match(url.strip())
    return bool(m and m.group(1).lower() not in ("api", "account"))


def _parts(url):
    m = _URL.match(url.strip())
    return m.group(1).lower(), m.group(2)


def normalize(url):
    return "%s/%s/user/%s" % ((HOME,) + _parts(url))


def profile(url):
    service, user = _parts(url)
    data = net.get_json("%s/api/v1/%s/user/%s/profile" % (HOME, service, user), headers=HEADERS)
    return {"name": data.get("name") or user, "handle": "%s/%s" % (service, user), "avatar": "%s/icons/%s/%s" % (HOME, service, user), "avatar_headers": HEADERS}


def _key(post_url, name):
    """The key of a file without a hash yet (still being archived): its post and its name."""
    return "%s_%s" % (post_url.rsplit("/", 1)[-1], name)


def _media(f):
    if not f["key"]:                           # (no hash: no small picture either)
        f = dict(f, key=_key(f["post_url"], "%s.%s" % (f.get("name"), f.get("ext"))), thumb="")
    return _listed.media(_SELF, f)


def pages(url):
    return _listed.pages(_SELF, normalize(url), make=_media)


@functools.lru_cache(maxsize=256)
def _links(post_url, _hour):
    """{key: address} of a post's files as the site links them now; {} when it cannot say. Kept for the hour: a post has hundreds of files."""
    try:
        post = net.get_json(post_url.replace(HOME, HOME + "/api/v1", 1), headers=HEADERS)
    except net.SlowDown:
        raise
    except Exception:
        return {}
    out = {}
    for f in [post.get("file") or {}] + (post.get("attachments") or []):
        found = _HASH.search(f.get("path") or "")
        address = f.get("temp_url") or ("" if f.get("preview_only") or not found else "https://file.pawchive.pw/data" + f["path"])
        if address:
            out[found.group(1) if found else _key(post_url, f.get("name"))] = address
    return out


def resolve(media):
    """(address, None) of a file whose signed link ran out: the site's new one. None: the listed address is good, or there is no other."""
    until = _RUNS_OUT.search(media.url)
    if not until or int(until.group(1)) - time.time() > 60:
        return None
    with _asking:                              # (a post's files are fetched side by side: one asks, the others read its answer)
        new = _links(media.post_url, int(time.time() // 3600)).get(media.remote_key.split(":", 1)[1])
    return (new, None) if new else None
