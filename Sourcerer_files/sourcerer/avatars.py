"""Profile pictures kept on disk: Userdata/Artists/<artist name>.jpg, 128 px JPEG, about 6 KB each (v0.83; the folder was Avatars and the files <artist id>.jpg until v0.89).

The user's wish (2026-11-28): see the pictures from the first moment, load faster and steadier -- they are kept, looked for again
at most every DAYS days (when somebody looks at the card and the file is older: the old one is shown at once and replaced in the
background) or when one artist is refreshed on purpose (`stale`). This lifts v0.33's rule "no pictures of our own" for profile pictures
ONLY; thumbnails and previews of posts are still made in memory. A card's name is in the database already.

**A file is named for its artist** (the user, 2026-11-30: "named after the artist, not numbered"): the name as a folder would have it (`sync.safe_name`);
two cards with one name (or names that only differ in what a file name cannot hold) would share a file, so each of them gets its id behind the name
("Mew (7).jpg") for as long as they share it. A card that is renamed keeps its picture: `artists.avatar_file` is the name the file was last saved under,
and the next view -- or the start (`prune`) -- moves it to the name the card has now. So no caller needs to know about renames.

A picture goes with its card: `forget` when the card is deleted or merged away (BEFORE its row is deleted: the name is what finds the file) or one of its
accounts is removed (the picture may have been that account's), `prune` at every start for files no card owns, `security.wipe` on Reset.
`artists.avatar_for` is the address the file was made from: a changed address -- or a row id SQLite hands out again -- is no hit.
"""
import collections
import logging
import os
import threading
import time

from . import config, db

log = logging.getLogger(__name__)
DAYS = 7
_names = {"sig": None, "stems": {}}
_lock = threading.Lock()


def _stems():
    """{card id: file name without the extension}, as the cards are named now (rebuilt when a card was made, deleted or renamed: the signature is every name, a few KB, so a rename to a name of the same length is seen too)."""
    from . import sync                       # (sync imports this module)
    with db.connect() as con:
        sig = hash(tuple(con.execute("SELECT COUNT(*), COALESCE(SUM(id), 0), COALESCE(group_concat(name, char(31)), '') FROM artists").fetchone()))
        with _lock:
            if sig == _names["sig"]:
                return _names["stems"]
        rows = con.execute("SELECT id, name FROM artists ORDER BY id").fetchall()
    stems = {r["id"]: sync.safe_name(r["name"]) for r in rows}
    alike = collections.Counter(s.lower() for s in stems.values())       # (lower case: Windows and macOS do not tell "Mew" and "mew" apart)
    for i, s in list(stems.items()):
        if alike[s.lower()] > 1:
            stems[i] = "%s (%d)" % (s, i)
    with _lock:
        _names["sig"], _names["stems"] = sig, stems
    return stems


def path(artist_id):
    return config.ARTISTS / ("%s.jpg" % (_stems().get(artist_id) or artist_id))


def _settle(artist_id):
    """A renamed card's file moves to its new name (the name it was saved under is in `avatar_file`). True when something moved."""
    p = path(artist_id)
    with db.connect() as con:
        row = con.execute("SELECT avatar_file FROM artists WHERE id = ?", (artist_id,)).fetchone()
    old = row and row["avatar_file"]
    if not old or old == p.name or not (config.ARTISTS / old).is_file():
        return False
    try:
        os.replace(config.ARTISTS / old, p)
    except OSError:
        return False
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_file = ? WHERE id = ?", (p.name, artist_id))
    return True


def read(artist_id, saved_for, url):
    """(JPEG bytes, age in days) of the file made from `url`, or None."""
    if not saved_for or saved_for != url:
        return None
    for _ in (0, 1):
        p = path(artist_id)
        try:
            age = (time.time() - p.stat().st_mtime) / 86400
            return p.read_bytes(), age
        except OSError:
            if not _settle(artist_id):               # (not there under its name: maybe under the name it had)
                return None
    return None


def store(artist_id, url, data):
    """Keep the picture (atomically: a half-written file is never shown) and remember the address it came from."""
    config.ARTISTS.mkdir(parents=True, exist_ok=True)
    p = path(artist_id)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_for = ?, avatar_file = ? WHERE id = ?", (url, p.name, artist_id))


def stale(artist_id):
    """Look for this picture again at the next view (the old one is shown meanwhile): an artist refreshed on purpose."""
    try:
        os.utime(path(artist_id), (0, 0))
    except OSError:
        pass


def drop(artist_id):
    """The files of this card, under the name it has and the one it was saved under. Not the database: a caller in a transaction of its own
    clears `avatar_for` / `avatar_file` itself (a second connection writing here would wait for it)."""
    path(artist_id).unlink(missing_ok=True)
    with db.connect() as con:
        row = con.execute("SELECT avatar_file FROM artists WHERE id = ?", (artist_id,)).fetchone()
    if row and row["avatar_file"]:
        (config.ARTISTS / row["avatar_file"]).unlink(missing_ok=True)


def forget(artist_id):
    drop(artist_id)
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_for = NULL, avatar_file = NULL WHERE id = ?", (artist_id,))


def _legacy():
    """v0.89 and older: Userdata/Avatars/<artist id>.jpg. Each file moves to its artist's name; the folder goes."""
    old = config.USERDATA / "Avatars"
    if not old.is_dir():
        return
    stems = _stems()
    config.ARTISTS.mkdir(parents=True, exist_ok=True)
    for name in os.listdir(old):
        stem, _dot, ext = name.rpartition(".")
        try:
            if ext == "jpg" and stem.isdigit() and int(stem) in stems and not (config.ARTISTS / ("%s.jpg" % stems[int(stem)])).exists():
                os.replace(old / name, config.ARTISTS / ("%s.jpg" % stems[int(stem)]))
            else:
                (old / name).unlink()
        except OSError:
            pass
    try:
        old.rmdir()
    except OSError:
        pass


def prune():
    """The start: pictures from the old folder move over, a renamed card's file moves to its name, and files no card owns (a card deleted while
    Sourcerer was closed, an interrupted write) go."""
    _legacy()
    try:
        names = os.listdir(config.ARTISTS)
    except OSError:
        return
    with db.connect() as con:
        owned = [r[0] for r in con.execute("SELECT id FROM artists WHERE avatar_for IS NOT NULL")]
    for i in owned:
        _settle(i)
    stems = _stems()
    keep = {"%s.jpg" % stems[i] for i in owned if i in stems}
    gone = 0
    for name in names:
        if name in keep:
            continue
        try:
            (config.ARTISTS / name).unlink()
            gone += 1
        except OSError:
            pass
    if gone:
        log.info("%d profile pictures of cards that are gone were removed", gone)
