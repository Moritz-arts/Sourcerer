"""Profile pictures kept on disk: Userdata/Avatars/<artist id>.jpg, 128 px JPEG, about 6 KB each (v0.83).

The user's wish (2026-11-28): see the pictures from the first moment, load faster and steadier -- they are kept, looked for again
at most every DAYS days (when somebody looks at the card and the file is older: the old one is shown at once and replaced in the
background) or when one artist is refreshed on purpose (`stale`). This lifts v0.33's rule "no pictures of our own" for profile pictures
ONLY; thumbnails and previews of posts are still made in memory. A card's name is in the database already.

A picture goes with its card: `forget` when the card is deleted or merged away or one of its accounts is removed (the picture may have
been that account's), `prune` at every start for files no card owns, `security.wipe` on Reset. `artists.avatar_for` is the address the
file was made from: a changed address -- or a row id SQLite hands out again -- is no hit.
"""
import logging
import os
import time

from . import config, db

log = logging.getLogger(__name__)
DAYS = 7


def path(artist_id):
    return config.AVATARS / ("%d.jpg" % artist_id)


def read(artist_id, saved_for, url):
    """(JPEG bytes, age in days) of the file made from `url`, or None."""
    if not saved_for or saved_for != url:
        return None
    p = path(artist_id)
    try:
        age = (time.time() - p.stat().st_mtime) / 86400
        return p.read_bytes(), age
    except OSError:
        return None


def store(artist_id, url, data):
    """Keep the picture (atomically: a half-written file is never shown) and remember the address it came from."""
    config.AVATARS.mkdir(parents=True, exist_ok=True)
    p = path(artist_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_for = ? WHERE id = ?", (url, artist_id))


def stale(artist_id):
    """Look for this picture again at the next view (the old one is shown meanwhile): an artist refreshed on purpose."""
    try:
        os.utime(path(artist_id), (0, 0))
    except OSError:
        pass


def forget(artist_id):
    path(artist_id).unlink(missing_ok=True)
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_for = NULL WHERE id = ?", (artist_id,))


def prune():
    """Files no card owns (a card deleted while Sourcerer was closed, an interrupted write) go."""
    try:
        names = os.listdir(config.AVATARS)
    except OSError:
        return
    with db.connect() as con:
        owned = {str(r[0]) for r in con.execute("SELECT id FROM artists WHERE avatar_for IS NOT NULL")}
    gone = 0
    for name in names:
        stem, dot, ext = name.rpartition(".")
        if ext == "jpg" and stem in owned:
            continue
        try:
            (config.AVATARS / name).unlink()
            gone += 1
        except OSError:
            pass
    if gone:
        log.info("%d profile pictures of cards that are gone were removed", gone)
