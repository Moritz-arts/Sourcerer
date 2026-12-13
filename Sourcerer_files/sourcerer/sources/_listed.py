"""What the sites gallery-dl lists as a visitor share (v0.119): ArtStation, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono, Inkbunny.

A site module says where an account's listing is (pages) and which of gallery-dl's fields are which (FIELDS, beside the ones every site has);
this turns the listing into Media, newest first, as deviantart.py does for its own. A file's remote_key is "<kind>:<key>", the module's `key`
field: one per file, never changed -- a new key downloads every file of the site again.
"""
import random
import re

from . import _gdl, kinds
from .. import net

# The fields every such site has; a module adds `key` and what else it knows: post_url, w, h, thumb.
FIELDS = {"url": "{_url!j}", "ext": "{extension!j}", "name": "{filename!j}", "date": '"{date:%Y-%m-%dT%H:%M:%SZ}"'}
_DATE = re.compile(r"^\d{4}-\d\d-\d\dT")        # (a listing without a date writes "None")


def _int(value):
    return int(value) if str(value).isdigit() else 0          # (Inkbunny's API writes its numbers as text)


def media(site, f):
    from . import Media
    ext = str(f.get("ext") or "").lower()
    typed = kinds.typed("file." + ext)
    thumb = str(f.get("thumb") or "")
    # (a small picture only for a picture: an attachment's -- a zip, a psd -- is a 404 the tile would show broken)
    thumb = thumb if thumb.startswith("https://") and typed["mime"].startswith("image/") else ""
    headers = getattr(site, "HEADERS", None)        # (a file host that wants a Referer: the gallery's pictures then come through Sourcerer too)
    return Media(remote_key="%s:%s" % (site.KIND, f["key"]), url=f["url"], large=f["url"], thumb=thumb, post_url=f.get("post_url") or "",
                 headers=headers, preview_headers=headers, posted=f["date"] if _DATE.match(str(f.get("date") or "")) else "", name=re.sub(r"\W", "_", str(f["key"]))[:40],
                 filename="%s.%s" % (f["name"], ext) if f.get("name") and ext else "", width=_int(f.get("w")), height=_int(f.get("h")), **typed)


def run(site, fn, *args):
    """fn(*args); a site that asked gallery-dl to slow down, or showed it a bot check, rests for an hour or two."""
    try:
        return fn(*args)
    except _gdl.Failed as e:
        if e.slow or "429" in str(e):
            net.stop(site.HOME, random.uniform(1, 2) * 3600, "%s asked Sourcerer to slow down" % site.LABEL,
                     "%s asked Sourcerer to slow down; it rests for a while" % site.LABEL)
        raise


def pages(site, url, fields=None, make=None, options=None):
    """Lists of Media from gallery-dl's listing of url. site: the module (KIND, LABEL, HOME, SECTION, OPTIONS, FIELDS); fields: what this
    listing adds to them; make(f): the Media of a file, where the site builds its own; options: gallery-dl's, beside the site's (a login's cookies)."""
    if not _gdl.available():
        raise RuntimeError("%s needs gallery-dl, which did not install: Settings > Repair" % site.LABEL)
    net._stopped(site.HOME)
    listing = _gdl.items(url, site.SECTION, dict(site.OPTIONS, **(options or {})), {**FIELDS, **site.FIELDS, **(fields or {})}, site=site.HOME)
    make = make or (lambda f: media(site, f))
    while True:
        net._stopped(site.HOME)
        try:
            batch = run(site, next, listing)
        except StopIteration:
            return
        # (a stream gallery-dl hands to yt-dlp, "ytdl:...", or a text, "text:...", is no file Sourcerer can fetch)
        out = [make(f) for f in batch if f.get("key") is not None and str(f.get("url") or "").startswith("https://")]
        if out:
            yield out


def first(site, url):
    """gallery-dl's fields of an account's first file ({} for an account with none); a missing account is gallery-dl's error. For a site whose
    pages ask for a browser: the check gallery-dl passes for the listing is the one the card's dot should show."""
    if not _gdl.available():
        raise RuntimeError("%s needs gallery-dl, which did not install: Settings > Repair" % site.LABEL)
    net._stopped(site.HOME)
    messages = run(site, _gdl.info, url, site.SECTION, dict(site.OPTIONS, **{"image-range": "1"}), 90, False, False, site.HOME)
    return next((m[-1] for m in messages if m and m[0] in (2, 3) and isinstance(m[-1], dict)), {})


def me(site):
    """The account name a name login saved (accounts.NAMED), or "" while there is none."""
    from .. import accounts
    return str((accounts.secrets(site.KIND) or {}).get("user") or "")


def follows(site, url, name=(), avatar=(), options=None):
    """(list name, pages) for follows.py: gallery-dl's list of the accounts at url (-j: a Queue message, [6, address, fields], per account).
    name, avatar: the fields that hold them, the first one set wins; a list that names only addresses gets the name from the card's address."""
    if not _gdl.available():
        raise RuntimeError("%s's list needs gallery-dl, which did not install: Settings > Repair" % site.LABEL)
    net._stopped(site.HOME)
    # (partial: a list that stops half way keeps the accounts read so far; the next look reads it again)
    messages = run(site, _gdl.info, url, site.SECTION, dict(site.OPTIONS, **(options or {})), 900, True, False, site.HOME)
    pick = lambda f, keys: next((str(f[k]) for k in keys if isinstance(f.get(k), str) and f[k]), "")
    out = [{"url": m[1], "name": pick(m[2], name), "avatar": pick(m[2], avatar)} for m in messages
           if len(m) > 2 and m[0] == 6 and isinstance(m[1], str) and m[1].startswith("https://") and isinstance(m[2], dict)]
    yield "", iter([out])
