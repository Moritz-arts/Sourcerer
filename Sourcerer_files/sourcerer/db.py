"""SQLite: artists, their sources, every file ever seen, and settings.

One connection per call site and thread -- the server's request threads and the
sync thread each open their own, and WAL lets them read while one writes.
"""
import json
import os
import shutil
import sqlite3
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS artists (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    notes    TEXT NOT NULL DEFAULT '',
    created  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sources (
    id            INTEGER PRIMARY KEY,
    artist_id     INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    url           TEXT NOT NULL,
    kind          TEXT NOT NULL,
    -- 1 once a sync has walked the whole history; until then every sync
    -- pages to the end, so an interrupted first sync is finished later.
    complete      INTEGER NOT NULL DEFAULT 0,
    last_checked  TEXT,
    last_error    TEXT
);
-- Every file ever seen, kept or not: path is NULL for a byte-identical
-- duplicate. remote_key is per artist, not per source, so removing a source
-- and adding it again does not download everything a second time -- and a
-- file somebody deleted from the library is not brought back.
CREATE TABLE IF NOT EXISTS files (
    id          INTEGER PRIMARY KEY,
    artist_id   INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    source_id   INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    remote_key  TEXT NOT NULL,
    sha256      TEXT,
    path        TEXT,
    post_url    TEXT,
    posted      TEXT,
    created     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (artist_id, remote_key)
);
CREATE INDEX IF NOT EXISTS files_sha ON files (artist_id, sha256);
-- The page's counts (/api/state: files per card and per source) and the lookups by path or by sha alone
-- (sync._adopt, gallery._there) were full scans of this table: seconds each with a thousand cards.
CREATE INDEX IF NOT EXISTS files_source ON files (source_id, path);
CREATE INDEX IF NOT EXISTS files_artist_path ON files (artist_id, path);
CREATE INDEX IF NOT EXISTS files_path ON files (path);
CREATE INDEX IF NOT EXISTS files_sha_only ON files (sha256);
-- The files of deleted cards. A card made again for the same artist finds
-- them here (by remote_key) and takes over those still on disk instead of
-- downloading them a second time.
CREATE TABLE IF NOT EXISTS archive (
    remote_key  TEXT PRIMARY KEY,
    sha256      TEXT,
    path        TEXT,
    post_url    TEXT,
    posted      TEXT,
    phash       TEXT,
    width       INTEGER,
    height      INTEGER,
    size        INTEGER
);
-- Files that failed to download, per sync. After sync.GIVE_UP failures a file
-- no longer keeps its source from completing (which would walk its whole
-- history again on every sync).
CREATE TABLE IF NOT EXISTS failures (
    artist_id   INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    remote_key  TEXT NOT NULL,
    count       INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (artist_id, remote_key)
);
-- The newest posts of a source as the last look at it left them (snapshots.py): Browse opens
-- from this at once and checks the site meanwhile; cards count what is new from it.
CREATE TABLE IF NOT EXISTS snapshots (
    source_id   INTEGER PRIMARY KEY REFERENCES sources(id) ON DELETE CASCADE,
    fetched     TEXT NOT NULL,
    -- when the oldest posts in it were last seen on the site (older than fetched once a merge carried
    -- posts over): their links expire
    tail        TEXT,
    data        BLOB NOT NULL
);
-- The followed accounts a login's list has shown (follows.py), by profile URL: each becomes a card once,
-- so a card the user deleted or merged away does not come back with the next look at the list.
-- url is lower-cased (handles and user names do not care). avatar/headers: the profile picture the list named,
-- fetched later by a worker that survives a restart; tried: failed fetches.
CREATE TABLE IF NOT EXISTS followed (
    url      TEXT PRIMARY KEY,
    added    TEXT NOT NULL DEFAULT (datetime('now')),
    avatar   TEXT NOT NULL DEFAULT '',
    headers  TEXT NOT NULL DEFAULT '',
    tried    INTEGER NOT NULL DEFAULT 0
);
-- Two cards the user said are NOT the same artist: the merge dialogs offer them no more (a < b). Gone with either card, so a
-- row id that SQLite hands out again never inherits an answer; sync.merge moves a merged card's pairs to the card that stays.
CREATE TABLE IF NOT EXISTS apart (
    a  INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    b  INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
    PRIMARY KEY (a, b)
);
-- The accounts Merge sources offered and looked at (recommend.face), lower-cased: the profile picture, 128 px JPEG (NULL: it has none), or gone: the site
-- says there is no such account, so it is offered no more. Kept a month, so no site is asked for it at every look.
CREATE TABLE IF NOT EXISTS offered (
    url   TEXT PRIMARY KEY,
    data  BLOB,
    gone  INTEGER NOT NULL DEFAULT 0,
    at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""

# Columns added after the first version. A database made before them gets them
# at start, so nothing a user already has needs to be thrown away.
COLUMNS = {
    "artists": {
        # 'together': <artist>/ -- 'per_source': <artist>/<site>/
        "layout": "TEXT NOT NULL DEFAULT 'together'",
        # 'keep_all', 'best' (highest resolution wins) or 'master' (that source wins)
        "dedupe": "TEXT NOT NULL DEFAULT 'best'",
        "master_source_id": "INTEGER",
        "last_sync": "TEXT",
        "last_activity": "TEXT",          # last time something new arrived
        "last_new": "INTEGER NOT NULL DEFAULT 0",
        "last_failed": "INTEGER NOT NULL DEFAULT 0",
        "folder": "TEXT",                 # chosen on the card; NULL: <library>/<name>
        "avatar": "TEXT",                 # (v0.32 and older: a file name in Userdata/Avatars -- nothing is kept now)
        "avatar_url": "TEXT",             # where the site has the profile picture: the page shows it through /api/avatar
        "avatar_headers": "TEXT",         # JSON: what that address wants with the request (pixiv: a Referer)
        "avatar_checked": "TEXT",         # when the profile picture's address was last looked for
        "avatar_for": "TEXT",             # the address the kept file Userdata/Artists/<name>.jpg was made from (avatars.py); NULL: no file
        "avatar_file": "TEXT",            # the file name it was last saved under: a renamed card finds its picture by it
        "avatar_hash": "TEXT",            # the kept picture's difference hash (imaging.picture_hash): one artist's accounts often wear one picture
        "previews_at": "TEXT",            # (v0.32 and older: previews; unused)
        # 1: a sync that finds new posts downloads them too (sync alone only refreshes: it looks at the
        # sources and counts what is new). Cards made before this setting keep downloading: see init().
        "auto_download": "INTEGER NOT NULL DEFAULT 0",
        "pending": "INTEGER NOT NULL DEFAULT 0",   # new posts the last look found that are not downloaded
        # 1: made from a login's follows and not touched since -- it is only in the list. No look in the
        # background (the automatic refresh, the refresh at start) and not in "All artists" until the user does
        # something with the card (edits it, syncs it, turns auto-download on, merges it); opening it in Browse
        # reads it without clearing this.
        "listed": "INTEGER NOT NULL DEFAULT 0",
        "favorite": "INTEGER NOT NULL DEFAULT 0",   # 1: starred by the user (the list can put these first)
        "name_counter": "INTEGER NOT NULL DEFAULT 0",   # the last number a file of this artist was given when the names are numbered (sync._final_path)
    },
    "snapshots": {"tail": "TEXT"},
    "followed": {"login": "TEXT NOT NULL DEFAULT ''",      # the login whose list showed it (follows.drop_login); '' for rows made before v0.96
                 "own": "INTEGER NOT NULL DEFAULT 0"},     # 1: the account is on a card the user made, not the list (a logout leaves it there)
    "sources": {
        # 'ok', 'warn' (works with a catch: login, bot check, slow down) or 'error'
        "last_level": "TEXT",
        "walked": "TEXT",                 # when a sync last went through all of it
        "links": "TEXT",                  # JSON: the accounts its own profile names (sources.profile_links): who is the same artist
        "mentions": "TEXT",               # JSON: the accounts its bio names (sources.bio_links): only a suggestion that two cards are one artist
        "alias": "TEXT",                  # the name the site shows for the account: a card is named by its @name, this still finds it
        "pending": "INTEGER NOT NULL DEFAULT 0",   # its newest posts a look found that are not in the library
        "pending_keys": "TEXT",            # JSON: the remote_keys of those (at most sync.PENDING_KEYS), so a download from Browse can tell
        "latest": "TEXT",                  # when its newest post was made (UTC, "YYYY-MM-DD HH:MM:SS"), from the last look at it
        "looked_at": "TEXT",               # when it was last READ successfully (UTC): what a sweep's look gap counts from (sync._cooling)
        "posted": "INTEGER",               # how many posts the SITE says the account has, where the answer carries it anyway (sources.note_total): pixiv's works, X's media
        "seen": "INTEGER NOT NULL DEFAULT 0",   # the most posts of it any look has shown at once (the newest-posts snapshot): a floor for "images posted"
        "resume": "TEXT",                  # "<kind>:<cursor>": where a walk that stopped can go on, everything before it settled (sync._Frontier); NULL once complete
    },
    "files": {
        "phash": "TEXT",                  # imaging fingerprint; NULL for video
        "width": "INTEGER",
        "height": "INTEGER",
        "size": "INTEGER",
        "stamp": "REAL",                  # the time its saved file was given (sync._stamp): the order it was posted in, kept for the next run and for a file fetched again
        "adopted": "INTEGER NOT NULL DEFAULT 0",   # 1: the file was in the folder before Sourcerer took it over (sync._adopt): never deleted for a better copy
    },
    "archive": {
        "adopted": "INTEGER NOT NULL DEFAULT 0",   # (carried from files, so a card made again knows the file is the user's own)
    },
}


CONNECT_TRIES, CONNECT_WAIT = 5, 0.6      # a database that is there but cannot be opened is asked for again (below)


def connect():
    # "unable to open database file" is not only a missing folder: a virus scanner or a sync client (OneDrive) that holds the file for a moment says it too, and so does a
    # drive that wakes up. The busy timeout does not cover it, so a folder that is there is asked again; one that is not is an answer.
    for attempt in range(CONNECT_TRIES):
        try:
            con = sqlite3.connect(config.DB_PATH, timeout=30)
            break
        except sqlite3.OperationalError:
            if attempt == CONNECT_TRIES - 1 or not config.DB_PATH.parent.is_dir():
                raise
            time.sleep(CONNECT_WAIT)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init():
    config.USERDATA.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.executescript(SCHEMA)
        for table, columns in COLUMNS.items():
            have = {row[1] for row in con.execute("PRAGMA table_info(%s)" % table)}
            for name, decl in columns.items():
                if name not in have:
                    con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, decl))
        # Sync used to download; cards that exist now keep doing it (auto-download on), once.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'auto_download_migrated'").fetchone():
            con.execute("UPDATE artists SET auto_download = 1")
            con.execute("INSERT INTO settings (key, value) VALUES ('auto_download_migrated', '1')")
        _forget_what_was_kept(con)
        # What profiles name (sources.links) comes with the lists of followed accounts: read to their end once more.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'follow_links_v1'").fetchone():
            con.execute("DELETE FROM settings WHERE key LIKE 'follows_read:%'")
            con.execute("INSERT INTO settings (key, value) VALUES ('follow_links_v1', '1')")
        # What bios name (sources.mentions) comes with the lists too.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'follow_mentions_v1'").fetchone():
            con.execute("DELETE FROM settings WHERE key LIKE 'follows_read:%'")
            con.execute("INSERT INTO settings (key, value) VALUES ('follow_mentions_v1', '1')")
        # The summary line of each look says where every followed account went (follows._look); the fediverse lists are read to
        # their end once more, so the first line is a whole count -- the early stop at the first known page would hide the rest.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'follow_count_v1'").fetchone():
            con.execute("DELETE FROM settings WHERE key LIKE 'follows_read:mastodon:%' OR key LIKE 'follows_read:misskey:%'")
            con.execute("INSERT INTO settings (key, value) VALUES ('follow_count_v1', '1')")
        # A logout took a card the user had made by hand with it when the login followed that artist too (follows._drop). Rows from before
        # followed.own are told by time: the account's card existed more than a minute before the list met it -- the user's (or a twin's).
        if not con.execute("SELECT 1 FROM settings WHERE key = 'followed_own_v1'").fetchone():
            con.execute("UPDATE followed SET own = 1 WHERE EXISTS (SELECT 1 FROM sources s JOIN artists a ON a.id = s.artist_id "
                        "WHERE lower(s.url) = followed.url AND julianday(followed.added) - julianday(a.created) > 60.0 / 86400)")
            con.execute("INSERT INTO settings (key, value) VALUES ('followed_own_v1', '1')")
        # A card is named by its @name now (follows.card_name); the display name a one-account card had stays with that
        # account (a card of several accounts does not say which of them the name was).
        if not con.execute("SELECT 1 FROM settings WHERE key = 'aliases_v1'").fetchone():
            con.execute("UPDATE sources SET alias = (SELECT a.name FROM artists a WHERE a.id = sources.artist_id) WHERE alias IS NULL "
                        "AND artist_id IN (SELECT artist_id FROM sources GROUP BY artist_id HAVING COUNT(*) = 1)")
            con.execute("INSERT INTO settings (key, value) VALUES ('aliases_v1', '1')")
        # The speed settings were set to values worked out for the sites' limits (v0.33): whatever was chosen
        # before -- most of it just the old defaults saved by a change of another row -- is dropped, once.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'speed_defaults_v2'").fetchone():
            con.execute("DELETE FROM settings WHERE key IN ('parallel', 'per_host', 'pace_ms', 'login_gap')")
            con.execute("INSERT INTO settings (key, value) VALUES ('speed_defaults_v2', '1')")
        # One speed choice (net.PROFILES) replaced five settings: parallel downloads, connections per site, the pause between requests, the gap
        # between artists and the pace of files on a login. What somebody chose on purpose becomes the level that says the same -- by the word
        # (the gap's, else the files') or, for the numbers, by being as low as 'careful' is -- and the five keys go.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'speed_v1'").fetchone():
            old = {r[0]: r[1] for r in con.execute("SELECT key, value FROM settings WHERE key IN ('parallel', 'per_host', 'pace_ms', 'login_gap', 'login_pace')")}
            level = old.get("login_gap") or old.get("login_pace")
            if level not in ("careful", "normal", "fast"):
                low = any(str(old.get(k, "")).isdigit() and int(old[k]) <= most for k, most in (("per_host", 4), ("parallel", 8)))
                level = "careful" if low else None
            if level and level != "normal":
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('speed', ?)", (level,))
            con.execute("DELETE FROM settings WHERE key IN ('parallel', 'per_host', 'pace_ms', 'login_gap', 'login_pace')")
            con.execute("INSERT INTO settings (key, value) VALUES ('speed_v1', '1')")
        # A sweep leaves a source alone for a while after it was read (sync._cooling): the gap counts from looked_at, which only a successful
        # read sets -- a look that failed or met a resting site is no reason to wait. What was read before this existed counts from last_checked.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'looked_at_v1'").fetchone():
            con.execute("UPDATE sources SET looked_at = last_checked WHERE last_error IS NULL AND last_checked IS NOT NULL")
            con.execute("INSERT INTO settings (key, value) VALUES ('looked_at_v1', '1')")
        # X, Fanbox and Fantia counted the files of a page against their day's budget until v0.43; they count the requests gallery-dl
        # really made now. What the old unit spent today, and the rest it ended ("today's 1500 requests are done"), is dropped once.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'budget_units_v1'").fetchone():
            for key, test in (("spent", lambda v: True), ("paused", lambda v: str(v[1]).startswith("today's"))):
                row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
                try:
                    data = json.loads(row[0]) if row else None
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    for site in ("x", "fanbox", "fantia"):
                        if site in data and test(data[site]):
                            del data[site]
                    con.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(data), key))
            con.execute("INSERT INTO settings (key, value) VALUES ('budget_units_v1', '1')")
        # Fanbox became pixivFanbox (v0.80: other sites carry the name Fanbox too, so the key could not stay): every place that kept the old
        # key moves once. Not touched: files.remote_key ("fanbox:<post>:<file>") -- a key is forever, or every file would download again.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'pixivfanbox_v1'").fetchone():
            _rename_fanbox(con)
            con.execute("INSERT INTO settings (key, value) VALUES ('pixivfanbox_v1', '1')")
        # v0.101: Instagram's posts had no grid picture and were shown straight from its CDN, which refuses another site's page: the tiles
        # stayed empty. Their snapshots hold the old Media, so they are dropped once; the next opening lists the posts afresh.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'instagram_thumbs_v1'").fetchone():
            con.execute("DELETE FROM snapshots WHERE source_id IN (SELECT id FROM sources WHERE lower(url) LIKE '%instagram.com/%')")
            con.execute("INSERT INTO settings (key, value) VALUES ('instagram_thumbs_v1', '1')")
        # v0.81: pixivFanbox's follow list was read as a list and came back empty when the site wraps it (or flat entries): the look is asked again at the next start.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'pixivfanbox_follows_v1'").fetchone():
            con.execute("DELETE FROM settings WHERE key = 'follows_at:pixivfanbox' OR key LIKE 'follows_read:pixivfanbox:%'")
            con.execute("INSERT INTO settings (key, value) VALUES ('pixivfanbox_follows_v1', '1')")
        # v0.82: v0.81 rested a forum for six hours ("it let only a browser through") over a member with no gallery page; that rest is lifted once. A real bot check
        # asks for its rest again at the next look.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'forum_pause_v1'").fetchone():
            _lift_forum_rest(con)
            con.execute("INSERT INTO settings (key, value) VALUES ('forum_pause_v1', '1')")
        # v0.85: a refused page of a forum, a rest of v0.81 and a day's budget each put a site on the careful lane for a day; those stamps are lifted once.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'unfriendly_v2'").fetchone():
            _rename_json(con, "unfriendly", {}, drop=lambda v: True)
            con.execute("INSERT INTO settings (key, value) VALUES ('unfriendly_v2', '1')")
        # v0.91: every guard (net.GUARDS) is off until the user switches it on in Settings > Speed & safety, the daily limits included: a switch left on by an older
        # version's default is turned off once, and what the user switches on afterwards stays.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'guards_v1'").fetchone():
            con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('day_limits', '0')")
            con.execute("INSERT INTO settings (key, value) VALUES ('guards_v1', '1')")
        # v0.85: File names became a name (original / number) with a prefix and a suffix; the old choice 'dated' is the date as the prefix, an 'original' that was
        # chosen on purpose is no prefix (nothing chosen: the new default, the artist in front).
        if not con.execute("SELECT 1 FROM settings WHERE key = 'names_v1'").fetchone():
            old = con.execute("SELECT value FROM settings WHERE key = 'filenames'").fetchone()
            if old:
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('name_prefix', ?)", ("date" if old[0] == "dated" else "none",))
                con.execute("DELETE FROM settings WHERE key = 'filenames'")
            con.execute("INSERT INTO settings (key, value) VALUES ('names_v1', '1')")
        # v0.86: names_v1 turned an old 'original' into "no prefix", but that was only the default of its day, and the default is the artist in front: a prefix of 'none' with no suffix
        # (what names_v1 left) goes back to the default once. A date, a suffix or numbering -- anything else chosen -- stays. The one-time notice of the scans of v0.85 (gone with them) goes too.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'names_v2'").fetchone():
            row = lambda key: (con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone() or (None,))[0]
            if row("name_prefix") == "none" and row("name_suffix") in (None, "none"):
                con.execute("DELETE FROM settings WHERE key = 'name_prefix'")
            con.execute("DELETE FROM settings WHERE key LIKE 'scan_told:%'")
            con.execute("INSERT INTO settings (key, value) VALUES ('names_v2', '1')")
        # v0.86: a forum's attachment browser that does not page the way Sourcerer asked answers its second page with the first again, which read as the end of the list -- and the source
        # was then complete with one page ("20 files, the browser has 200"). The sources whose files came from an attachment browser (keys xenforo:<host>:a<id>) are walked to their
        # end again, once: a complete source stops at the first page it knows.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'forum_pages_v1'").fetchone():
            con.execute("UPDATE sources SET complete = 0 WHERE complete = 1 AND kind = 'xenforo' AND id IN "
                        "(SELECT source_id FROM files WHERE source_id IS NOT NULL AND remote_key LIKE 'xenforo:%:a%')")
            con.execute("INSERT INTO settings (key, value) VALUES ('forum_pages_v1', '1')")
        # v0.85: Automatic sync (on / off and its hours) became one choice, Automatic refresh (refresh_hours: 0 is off). A choice made on purpose is kept, the
        # hours as the nearest of the new ones; nothing chosen gets the new default, twelve hours.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'refresh_v1'").fetchone():
            on = con.execute("SELECT value FROM settings WHERE key = 'auto_sync'").fetchone()
            hours = con.execute("SELECT value FROM settings WHERE key = 'auto_hours'").fetchone()
            if on and on[0] != "1":
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('refresh_hours', '0')")
            elif on:
                try:
                    wanted = int(hours[0]) if hours else 6
                except ValueError:
                    wanted = 6
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('refresh_hours', ?)",
                            (str(min(config.REFRESH_CHOICES[1:], key=lambda h: abs(h - wanted))),))
            con.execute("DELETE FROM settings WHERE key IN ('auto_sync', 'auto_hours', 'next_auto', 'last_auto')")
            con.execute("INSERT INTO settings (key, value) VALUES ('refresh_v1', '1')")
        # v0.91: the default of Automatic refresh went from twelve hours to eight, the user's wish ("set it down to 8"): an install on twelve -- the old default, or a choice that cannot be told
        # from it -- moves to eight once; anything else that was chosen (off, 3, 6, a day, a week) stays.
        if not con.execute("SELECT 1 FROM settings WHERE key = 'refresh_8_v1'").fetchone():
            row = con.execute("SELECT value FROM settings WHERE key = 'refresh_hours'").fetchone()
            if not row or row[0] == "12":
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('refresh_hours', '8')")
            con.execute("INSERT INTO settings (key, value) VALUES ('refresh_8_v1', '1')")
    _move_fanbox_login()


def _rename_json(con, key, rename, drop=None):
    """The setting `key` is a JSON object: its entries named in `rename` ({old: new}) go under their new names, and the entries `drop(value)` says yes to are removed."""
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    try:
        data = json.loads(row[0]) if row else None
    except ValueError:
        return
    gone = [k for k, v in data.items() if drop and drop(v)] if isinstance(data, dict) else []
    if isinstance(data, dict) and (gone or any(old in data for old in rename)):
        for old, new in rename.items():
            if old in data and new not in data:
                data[new] = data[old]
            data.pop(old, None)
        for k in gone:
            data.pop(k, None)
        con.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(data), key))


def _lift_forum_rest(con):
    """Every site's rest that says "it let only a browser through" is lifted (once: v0.81 rested a forum for six hours over a member with no gallery page)."""
    _rename_json(con, "paused", {}, drop=lambda v: isinstance(v, list) and len(v) > 1 and v[1] == "it let only a browser through")


def _rename_fanbox(con):
    """Fanbox -> pixivFanbox everywhere the old key was stored: the cards' sources, the follow list's stamps, the day's requests and rests,
    the limit slider and what the page remembers about the site (hidden, folded)."""
    con.execute("UPDATE sources SET kind = 'pixivfanbox' WHERE kind = 'fanbox'")
    for stem in ("follows_seen:", "follows_at:", "follows_read:", "scan_told:"):
        for key, in con.execute("SELECT key FROM settings WHERE key = ? OR key LIKE ?", (stem + "fanbox", stem + "fanbox:%")).fetchall():
            con.execute("INSERT OR IGNORE INTO settings (key, value) SELECT ?, value FROM settings WHERE key = ?",
                        (stem + "pixivfanbox" + key[len(stem + "fanbox"):], key))
            con.execute("DELETE FROM settings WHERE key = ?", (key,))
    for key in ("spent", "paused", "tally", "unfriendly"):
        _rename_json(con, key, {"fanbox": "pixivfanbox"})
    _rename_json(con, "speed_tune", {"limit_fanbox": "limit_pixivfanbox"})
    row = con.execute("SELECT value FROM settings WHERE key = 'ui_prefs'").fetchone()
    try:
        prefs = json.loads(row[0]) if row else None
    except ValueError:
        prefs = None
    if isinstance(prefs, dict):
        for key in ("sourcerer.browse.hidden", "sourcerer.browse.folded"):
            if isinstance(prefs.get(key), str):
                try:
                    shown = json.loads(prefs[key])
                except ValueError:
                    continue
                if isinstance(shown, dict) and "Fanbox" in shown:
                    shown.setdefault("pixivFanbox", shown["Fanbox"])
                    del shown["Fanbox"]
                    prefs[key] = json.dumps(shown)
        con.execute("UPDATE settings SET value = ? WHERE key = 'ui_prefs'", (json.dumps(prefs),))


def _move_fanbox_login():
    """The saved Fanbox login is Accounts/pixivfanbox.json now (its `key` inside too). At every start, so Login files put back from
    before the rename (somebody's backup) work as well; a login made anew since is never overwritten."""
    old, new = config.USERDATA / "Accounts" / "fanbox.json", config.USERDATA / "Accounts" / "pixivfanbox.json"
    if not old.exists():
        return
    try:
        if not new.exists():
            data = json.loads(old.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data["key"] = "pixivfanbox"
                tmp = new.with_suffix(".tmp")
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # (readable by this user only, as accounts._write)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                os.replace(tmp, new)
        old.unlink()
    except (OSError, ValueError):
        pass


def _forget_what_was_kept(con):
    """Sourcerer keeps no pictures of its own: v0.32 and older kept a profile picture per artist (Userdata/Avatars) and
    small copies of each card's newest posts (Userdata/Previews, table previews). The cards are gone and the page
    shows a profile picture from the site's own address, through memory. Once: the address the follows list named
    is taken from `followed`, the cards without one look for it again at the next sync, and the folders go."""
    con.execute("DROP TABLE IF EXISTS previews")
    shutil.rmtree(config.PREVIEWS, ignore_errors=True)
    if con.execute("SELECT 1 FROM settings WHERE key = 'avatars_in_memory'").fetchone():
        return
    con.execute("UPDATE artists SET avatar_url = (SELECT f.avatar FROM followed f JOIN sources s ON lower(s.url) = f.url "
                "WHERE s.artist_id = artists.id AND f.avatar != '' ORDER BY f.rowid DESC LIMIT 1), "
                "avatar_headers = (SELECT NULLIF(f.headers, '') FROM followed f JOIN sources s ON lower(s.url) = f.url "
                "WHERE s.artist_id = artists.id AND f.avatar != '' ORDER BY f.rowid DESC LIMIT 1), "
                "avatar_checked = NULL WHERE avatar_url IS NULL")
    con.execute("UPDATE artists SET avatar_checked = datetime('now') WHERE avatar_url IS NOT NULL")
    con.execute("UPDATE artists SET avatar = NULL")
    shutil.rmtree(config.AVATARS, ignore_errors=True)       # (v0.32's folder, not the one avatars.py keeps now)
    con.execute("INSERT INTO settings (key, value) VALUES ('avatars_in_memory', '1')")


def get_setting(key, default=None):
    with connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row:
        return row["value"]
    return config.DEFAULTS.get(key) if default is None else default


def settings():
    with connect() as con:
        stored = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}
    return dict(config.DEFAULTS, **{k: v for k, v in stored.items() if k in config.DEFAULTS})


def refresh_hours():
    """Settings > Auto-download > Automatic refresh: the hours a source that was read is left alone, and how often the cards with auto-download are
    read on their own (0: Sourcerer reads nothing by itself). One of config.REFRESH_CHOICES; anything else is the default."""
    try:
        hours = int(get_setting("refresh_hours"))
    except (TypeError, ValueError):
        hours = -1
    return hours if hours in config.REFRESH_CHOICES else int(config.DEFAULTS["refresh_hours"])




def set_setting(key, value):
    with connect() as con:
        con.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (key, value))
