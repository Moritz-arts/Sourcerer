"""The accounts a login follows, as artists in the list.

Logging in tells a site who you are, and the site knows whom you follow: Bluesky, Mastodon and
pixiv list that (`following(key)` in their modules, yielding (list name, pages of {"url", "name",
"avatar"})). Every followed account becomes a card -- once -- so the list fills itself and a source
needs no pasted link. Such a card is only *listed* (`artists.listed`): nothing reads its sites in
the background and nothing downloads until the user does something with it, because hundreds of
cards looked at by every sweep (the automatic refresh) would be hundreds of requests nobody asked for.
(A card is read when the user opens it, and by its own Refresh; Refresh follows reads none of them. All artists
shows them, from the snapshots those looks saved; it never asks a login site, gallery._Source.seed.)

What is added is remembered (`followed`, by lower-cased profile URL), so a card the user deleted
does not come back and a card merged into another is not made again. A list read to its end once
by this login is read again only up to its first page of known accounts: the newest follows come
first, and the rest would be the same requests again for nothing.

The same artist is often followed on several sites, as accounts of one name. Those are put on one
card as they come in (`_Twins`), and the cards that are already apart are combined (`combine`): a
name is the same when only what is no letter or digit differs (emoji, spaces, width, case), and the
accounts must be on different sites -- two accounts of one name on one site are more likely two people.

The lists are the sites' words, not ours: a link is taken only when it is a profile of the list's
own site (never another site's address, which could cost a request on a login), and a picture only
from a public https address. A card keeps the address of the account's picture (`artists.avatar_url`) and
nothing else: the page shows it through /api/avatar, in memory.
"""
import collections
import json
import logging
import random
import re
import threading
import time
import unicodedata
import urllib.parse

from . import accounts, avatars, db, net, sources, sync

log = logging.getLogger(__name__)
HOURS = (10, 14)             # between two looks at the lists, while Sourcerer runs
version = 0                  # counts the changes the page should reload for (cards made, combined)
RETRY_HOURS = 4              # a costly list that failed is looked at again after this, not at the next ten to fourteen hours
_retry = False               # a look of the last round failed
_bumped = 0.0
_lock = threading.Lock()     # combining the cards: one at a time
_adding = threading.Lock()   # cards made from a page: one page at a time (the lists themselves are read side by side)
_reading = {}                # a login's list is read once at a time: key -> lock
_told_empty = set()           # logins whose empty list was said once, this run


def _touch(force=False):
    """The page reloads its list when this moves: at most every few seconds while a long list is read."""
    global version, _bumped
    if force or time.monotonic() - _bumped > 4:
        _bumped = time.monotonic()
        version += 1


def _site(key):
    return next((s for s in sources.SITES if s.KIND == key.split(":", 1)[0]), None)


def keys():
    """The saved logins that still work and whose site lists follows."""
    return [a["key"] for a in accounts.accounts()
            if a["logged_in"] and a["state"] != "expired" and getattr(_site(a["key"]), "following", None)]


def _name(f, url):
    name = " ".join((f.get("name") or "").split())[:200]
    return name or urllib.parse.unquote(urllib.parse.urlparse(url).path.rstrip("/").rsplit("/", 1)[-1])


def _who(url):
    """What tells two accounts of one name apart: their handle -- on a forum the forum (and the member's name, where the address has one): a member
    number said nothing ("Artist (12117@forum.example)")."""
    parts = urllib.parse.urlsplit(url)
    if sources.kind_of(url) == "xenforo":
        member = handle_text(url)
        return "%s on %s" % (member, parts.hostname) if member else parts.hostname
    last = urllib.parse.unquote(parts.path.rstrip("/").rsplit("/", 1)[-1]).lstrip("@")
    if parts.hostname in ("bsky.app", "bsky.social"):
        return last
    if parts.hostname and parts.hostname.endswith("pixiv.net"):
        return "pixiv " + last
    return last if "@" in last else "%s@%s" % (last, parts.hostname)


def _unique(name, url, taken):
    """A card's folder is its name: two accounts called Mochi must not share one."""
    cand, n = name, 1
    while sync.safe_name(cand).lower() in taken:
        n += 1
        cand = "%s (%s)" % (name, _who(url)) + (" %d" % n if n > 2 else "")
    taken.add(sync.safe_name(cand).lower())
    return cand


def name_key(name):
    """A name without what is no letter or digit, in one case and width: "👹 Artist" is "Artist".
    (The page's `nameKey` in app.js does the same for its suggestions: keep them alike.)"""
    return "".join(ch for ch in unicodedata.normalize("NFKC", name or "").casefold() if ch.isalnum())


def _base_key(name):
    """The same without a "(handle)" at the end, which a card gets when another had its name."""
    return name_key(re.sub(r"\s*[(\[（【][^)\]）】]*[)\]）】]\s*$", "", name or ""))


HANDLE_MIN = 4                           # an account name shorter than this says too little to join two cards by it
STEM_MIN = 5                             # ... and one without its trailing digits says it only from here
HANDLE_KINDS = ("x", "instagram", "bluesky", "mastodon", "misskey", "patreon", "pixivfanbox", "deviantart",
                "artstation", "tumblr", "furaffinity", "itaku", "subscribestar", "inkbunny", "xenforo")     # sites whose address names the account, the best known first


_NOT_NAMES = {"index", "user", "users", "profile", "profiles", "members", "member", "u", "c", "media", "m", "creator"}


def handle_text(url):
    """The account's own name in its address, as written: "Artist" for mastodon.social/@Artist, x.com/Artist,
    bsky.app/profile/mewnet.bsky.social and mewnet.fanbox.cc -- what a display name ("Mew") is not. "" where the address
    names no account (pixiv's number, a booru's search, a forum routed through `index.php?media/users/name.12`, Patreon's
    `/user?u=1`, a Bluesky DID). `card_name` names the card by it."""
    kind = sources.kind_of(url)
    if kind not in HANDLE_KINDS:
        return ""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    # A forum that routes only through `index.php?` has the member in the query, not the path.
    where = parts.query if kind == "xenforo" and "/" in parts.query else parts.path
    last = host.split(".")[0] if host.endswith(".fanbox.cc") else \
        urllib.parse.unquote(where.rstrip("/").rsplit("/", 1)[-1])
    text = last.lstrip("@").split("@")[0]
    text = text if kind == "instagram" else text.split(".")[0]          # (an Instagram name may hold a dot: artist.name is not "artist")
    key = name_key(text)
    return text if key and not key.isdigit() and ":" not in last and text.lower() not in _NOT_NAMES else ""


def handle_key(url):
    """The account name as a name key -- the surest thing two accounts of one artist share when the display names differ
    (an artist known by several names). Short ones say nothing: "". (`handlesOf` in app.js is its twin for the merge
    dialog's suggestions.)"""
    key = name_key(handle_text(url))
    return key if len(key) >= HANDLE_MIN else ""


def stem_of(url):
    """(the account name without the digits at its end, whether it had none) -- @Artist, @artist_77 and
    @BlackMoon1985 are one artist's accounts when the number is only whatever was free on each site. None when too
    little is left (`STEM_MIN`)."""
    key = name_key(handle_text(url))
    stem = key.rstrip("0123456789")
    return (stem, stem == key) if len(stem) >= STEM_MIN else None


def card_name(urls, display=""):
    """What a card is called: the artist's @name -- the account name of its first account on a site that has one (HANDLE_KINDS
    in that order), else `display`, the name the site shows. Where several accounts agree on a name but for the digits at its
    end (@Artist, @artist_77), the name without them: the one the artist is known by."""
    ranked = sorted(urls, key=lambda u: HANDLE_KINDS.index(sources.kind_of(u)) if sources.kind_of(u) in HANDLE_KINDS else 99)
    found = [h for h in (handle_text(u) for u in ranked) if h]
    if not found:
        return display
    stems = {name_key(h).rstrip("0123456789") for h in found}
    if len(found) > 1 and len(stems) == 1 and len(next(iter(stems))) >= STEM_MIN:
        plain = next((h for h in found if name_key(h) in stems), None)         # one of them is the plain name already
        cut = re.sub(r"[\d_.\-\s]+$", "", found[0])
        return plain or (cut if name_key(cut) in stems else found[0])
    return found[0]


def _loads(text):
    try:
        out = json.loads(text) if text else []
    except ValueError:
        return []
    return [u for u in out if isinstance(u, str)] if isinstance(out, list) else []


NEAR_MIN = 5                             # names this long may be a letter apart and still be one name ("Artist", "Artisty")
HANDLE_SURE = 6                          # the same account name on two sites joins by itself from this length; a shorter one wants the display names too
PICTURE_SAME = 6                         # bits two picture hashes may differ by and be one picture (a site's own re-encoding moves a few)
MAX_ALIKE = 8                            # more cards whose names say "maybe" than this: the name is too common to confirm a join by (MAX_SHARERS in app.js)
PICTURE_ASKS = 40                        # pictures one combine may fetch to compare two cards (the rest at the next look)
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def _osa(a, b):
    """The edit distance of two strings, a swap of two neighbours counting as one."""
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def near(a, b):
    """Two name keys a letter apart -- one more, one less, another one, two swapped: "artist" and "artisty". From NEAR_MIN letters, and
    never names with CJK characters, where one character is another word. (`nearNames` in app.js is its twin.)"""
    return (a != b and min(len(a), len(b)) >= NEAR_MIN and abs(len(a) - len(b)) <= 1 and not _CJK.search(a + b)
            and not a.isdigit() and not b.isdigit() and _osa(a, b) == 1)


def _variants(key):
    """The key and the key with one letter left out: two keys a letter apart share one of them (an index, not a walk over every pair)."""
    if len(key) < NEAR_MIN or _CJK.search(key) or key.isdigit():
        return ()
    return {key} | {key[:i] + key[i + 1:] for i in range(len(key))}


def _bits(h):
    try:
        return int(h, 16)
    except (TypeError, ValueError):
        return None


class _Twins:
    """The cards by name and by account name, the kinds of site each has a source on, what the profiles and bios name and the
    pictures kept of them: who may take another account of the same artist. Read once for a look and kept up to date as it adds,
    not asked for every page.

    What joins by itself (v0.103 -- until then any display name in common did, and "Mochi" on pixiv joined another person's
    "Mochi" on X): a profile that names the other account (`sources.links`: pixiv's declared twitter, X's website field, a Mastodon
    field, pixivFanbox's links -- the artist's own word); the same account name on two sites (@mewnet), from HANDLE_SURE letters or
    with the display names agreeing too. A display name in common, a name that is the other's account name or a name a letter
    apart ("Artist", "Artisty") only *suggest* -- they join when something confirms them: the same profile picture (`avatar_hash`) or
    a bio of one that names the other's account. Never two accounts of one site, never two cards the user said are not the same
    (`apart`), whatever the evidence."""
    MIN = 3                                   # a shorter name says too little (and CJK names are short)

    def __init__(self, asks=0, cards=True):       # cards=False: begins empty (recommend.py joins its suggestions by the same rules)
        self.names, self.handles, self.kinds, self.listed, self.attached = {}, {}, {}, {}, 0
        self.owner, self.urls, self.declared, self.named_by, self.alias = {}, {}, {}, {}, {}
        self.keys, self.hkeys, self.close = {}, {}, {}  # card -> its name keys / account-name keys; variant -> cards (`near`)
        self.mentions, self.pictures, self.wearers, self.looked, self.asks = {}, {}, {}, set(), asks   # asks: pictures it may fetch (`_picture`)
        self.stems = {}                           # stem -> [(card, whether the account is the plain stem)]
        self.apart = set()
        if not cards:
            return
        with db.connect() as c:
            for r in c.execute("SELECT id, name, listed, avatar_hash FROM artists ORDER BY id"):
                self.register(r["id"], r["name"], bool(r["listed"]))
                self._wears(r["id"], r["avatar_hash"])
            for r in c.execute("SELECT artist_id, url, links, alias, mentions FROM sources"):
                self.attach(r["artist_id"], sources.kind_of(r["url"]), r["url"], _loads(r["links"]), r["alias"], _loads(r["mentions"]))
            self.apart = {(r[0], r[1]) for r in c.execute("SELECT a, b FROM apart")}

    def _wears(self, card, h):
        if _bits(h) is not None:
            self.pictures.setdefault(card, set()).add(h)
            self.wearers.setdefault(h, set()).add(card)

    def _name(self, artist_id, key):
        if len(key) >= self.MIN:
            self.names.setdefault(key, []).append(artist_id)
            self.keys.setdefault(artist_id, set()).add(key)
            for v in _variants(key):
                self.close.setdefault(v, set()).add(artist_id)

    def register(self, artist_id, name, listed):
        self.listed[artist_id] = listed
        self.kinds.setdefault(artist_id, set())
        for key in {name_key(name), _base_key(name)}:
            self._name(artist_id, key)

    def url_keys(self, url):
        """The names an account is found by: the name the site shows, its account name and that without the digits."""
        alias = self.alias.get(url) or ""
        return {k for k in (name_key(alias), _base_key(alias), handle_key(url)) if len(k) >= self.MIN}

    def attach(self, artist_id, kind, url=None, links=(), alias=None, mentions=()):
        self.kinds.setdefault(artist_id, set()).add(kind)
        if not url:
            return
        url = url.lower()
        self.owner[url] = artist_id
        self.urls.setdefault(artist_id, set()).add(url)
        if alias:
            self.alias[url] = alias
            for key in {name_key(alias), _base_key(alias)}:
                self._name(artist_id, key)
        handle = handle_key(url)
        if handle:
            self.handles.setdefault(handle, []).append(artist_id)
            self.hkeys.setdefault(artist_id, set()).add(handle)
        stem = stem_of(url)
        if stem:
            self.stems.setdefault(stem[0], []).append((artist_id, stem[1]))
        for link in links:
            self.declared.setdefault(artist_id, set()).add(link)
            self.named_by.setdefault(link, set()).add(artist_id)
        self.mentions.setdefault(artist_id, set()).update(mentions)

    def said(self, links, url, kinds, skip=()):
        """The cards that a profile says are the same artist -- the one named by `links` (an account's own), or naming
        `url` -- without a source of `kinds`."""
        ids = {self.owner[link] for link in links if link in self.owner} | self.named_by.get((url or "").lower(), set())
        return [i for i in sorted(ids) if i not in skip and not (self.kinds[i] & kinds)]

    def pick(self, ids):
        """The one card out of ids: a card the user made beats a listed one, and two of either make it unclear: None
        (an automatic join cannot be undone, so the lowest id is not a reason: three 'Mochi' are three artists)."""
        mine = [i for i in ids if not self.listed[i]]
        pool = mine or list(ids)
        return pool[0] if len(pool) == 1 else None

    def is_apart(self, a, b):
        return (min(a, b), max(a, b)) in self.apart

    def by_stem(self, url, name, kinds, skip=(), below=None):
        """The listed cards an account joins by its name without the digits -- the weakest evidence there is, so only
        where it is not likely two people: one of the two names is the plain one (@artist and @artist_77: the
        number is what was free on the other site) or the display names say the same too; never a card the user made
        (an automatic join cannot be undone); and only when exactly one card fits."""
        stem = stem_of(url or "")
        if not stem:
            return None
        said = {i for key in {name_key(name), _base_key(name)} if len(key) >= self.MIN for i in self.names.get(key, ())}
        found = {i for i, plain in self.stems.get(stem[0], ())
                 if i not in skip and self.listed.get(i) and (below is None or i < below) and not (self.kinds[i] & kinds)
                 and (plain != stem[1] or i in said)}
        return found.pop() if len(found) == 1 else None

    def sure_handle(self, names, handles, other):
        """Whether an account name is enough by itself: the same one on the other card from HANDLE_SURE letters, or a shorter one
        where the display names agree too (@mochi on two sites is often two people; @mochi who is "Mochi" on both is one)."""
        same = handles & self.hkeys.get(other, set())
        return any(len(h) >= HANDLE_SURE for h in same) or bool(same and names & self.keys.get(other, set()))

    def related(self, names, handles, other):
        """Whether the names say "maybe": a name in common, a name that is the other's account name, or names a letter apart."""
        mine, theirs = names | handles, self.keys.get(other, set()) | self.hkeys.get(other, set())
        return bool(mine & theirs) or any(near(x, y) for x in mine for y in theirs)

    def candidates(self, names, handles):
        """The cards whose names or account names may be this one's (`related` decides)."""
        found = set()
        for key in names | handles:
            found.update(self.names.get(key, ()))
            found.update(self.handles.get(key, ()))
            for v in _variants(key):
                found.update(self.close.get(v, ()))
        return found

    def mentioned(self, a, b):
        """A bio of one names an account of the other."""
        return bool(self.mentions.get(a, set()) & self.urls.get(b, set()) or self.mentions.get(b, set()) & self.urls.get(a, set()))

    def _picture(self, card):
        """The card's picture hashes -- a card without one kept asks `avatars.fingerprint`, which fetches only while this combine
        may still ask (`asks`: only a request counts, never a card that has no picture to fetch)."""
        if card not in self.looked:
            self.looked.add(card)
            h, asked = avatars.fingerprint(card, ask=self.asks > 0)
            self.asks -= asked
            self._wears(card, h)
        return {h for h in self.pictures.get(card, ()) if not self._default(h)}

    def _default(self, h):
        """A picture three cards wear is a site's default -- unless their names link them into one artist (one artist's pixiv, X
        and Bluesky often wear one picture). More than MAX_ALIKE cards are never one artist."""
        cards = sorted(self.wearers.get(h, ()))
        if len(cards) < 3:
            return False
        if len(cards) > MAX_ALIKE:
            return True
        group = cards[:1]
        for a in group:
            group += [b for b in cards if b not in group and self.related(self.keys.get(a, set()), self.hkeys.get(a, set()), b)]
        return len(group) < len(cards)

    def same_picture(self, a, b):
        return any(bin(_bits(x) ^ _bits(y)).count("1") <= PICTURE_SAME for x in self._picture(a) for y in self._picture(b))

    def confirmed(self, a, b):
        """Something besides the names says two cards are one artist: a bio names the other, or they wear the same picture."""
        return self.mentioned(a, b) or self.same_picture(a, b)

    def find(self, name, kinds, url=None, links=()):
        """The one card that takes an account called name (at url, naming links) with sources of these kinds, or None.
        An unsupported site never conflicts. Only what is sure by itself -- the name without its digits (`by_stem`) is, whatever
        else the names say: a name that only says "maybe" gets a card of its own, and `combine` -- after the look -- joins it when
        its picture or a bio confirms it."""
        kinds = kinds - {"unsupported"}
        said = self.said(links, url, kinds)
        if said:
            return self.pick(said)
        names = {k for k in (name_key(name), _base_key(name)) if len(k) >= self.MIN}
        handles = {handle_key(url or "")} - {""}
        sure = [i for i in sorted({i for h in handles for i in self.handles.get(h, ())})
                if not (self.kinds[i] & kinds) and self.sure_handle(names, handles, i)]
        return self.pick(sure) if sure else self.by_stem(url, name, kinds)

    def absorb(self, target, card):
        """The card went into target: its accounts, names, kinds, links and pictures are target's now."""
        self.kinds[target] |= self.kinds[card]
        self.listed[target] = self.listed[target] and self.listed[card]
        for url in self.urls.pop(card, ()):
            self.owner[url] = target
            self.urls.setdefault(target, set()).add(url)
            stem = stem_of(url)
            if stem:
                self.stems.setdefault(stem[0], []).append((target, stem[1]))
        for key in self.keys.pop(card, ()):
            self._name(target, key)
        for h in self.hkeys.pop(card, ()):
            self.handles.setdefault(h, []).append(target)
            self.hkeys.setdefault(target, set()).add(h)
        self.declared.setdefault(target, set()).update(self.declared.pop(card, ()))
        self.mentions.setdefault(target, set()).update(self.mentions.pop(card, ()))
        for h in self.pictures.pop(card, set()):
            self.wearers[h].discard(card)
            self._wears(target, h)
        for named in self.named_by.values():
            if card in named:
                named.discard(card)
                named.add(target)
        self.apart |= {(min(target, x), max(target, x)) for p in list(self.apart) if card in p for x in p if x not in (card, target)}


def _add(page, kind, public, twins=None, stats=None, login=""):
    """Cards for the accounts of a page not seen before; one that has a twin on another site joins its card
    instead. Returns (cards made, cards a follow joined to, page was all known).
    public: host -> whether it is a public one, kept for the whole look. twins: _Twins of the look.
    stats: a Counter that says where every account of the page went (_look logs it: "158 follows, 106 cards" must be explainable).
    login: the key of the login whose list it is, kept with each account (drop_login takes its cards when the login is removed)."""
    stats = collections.Counter() if stats is None else stats
    mine, blocked = [], 0
    for f in page:
        raw = f.get("url") or ""
        site = sources.site_for(raw)
        # Only a profile of the list's own site: normalising another site's address (a pixiv work's)
        # is a request, and a hostile server could name any host.
        # (a Mastodon list names Misskey accounts too: Mastodon follows across the fediverse)
        # (a Mastodon or Misskey list names accounts of the other kind too: the fediverse follows across both)
        if site and (site.KIND == kind or {kind, site.KIND} == {"mastodon", "misskey"}):
            host = urllib.parse.urlsplit(raw).hostname or ""
            if host not in public:
                public[host] = net.public_https(raw)
            if public[host]:
                mine.append((sources.normalize(raw), f))
            else:
                blocked += 1                                # not 'known': the walk goes on, and _look says so
                stats["not public: " + host] += 1
        else:                                               # a Pixelfed, a Lemmy, a bridged account: nothing Sourcerer reads
            stats["other site: " + (urllib.parse.urlsplit(raw).hostname or raw[:40] or "no address")] += 1
    made, joined, known = [], [], len(page) - len(mine) - blocked
    with db.connect() as con:
        have = {r[0].lower() for r in con.execute("SELECT url FROM sources")}
        taken = {sync.safe_name(r[0]).lower() for r in con.execute("SELECT name FROM artists")}
        for url, f in mine:
            key = url.lower()
            headers = f.get("avatar_headers")
            links = [u for u in (f.get("links") or []) if isinstance(u, str)]
            mentions = [u for u in (f.get("mentions") or []) if isinstance(u, str)]
            if not con.execute("INSERT OR IGNORE INTO followed (url, avatar, headers, login, own) VALUES (?, ?, ?, ?, ?)",     # (own: a card of the user's has it)
                               (key, f.get("avatar") or "", json.dumps(headers) if headers else "", login, int(key in have))).rowcount:
                if login:                                   # a row from before v0.96 learns whose list it is on
                    con.execute("UPDATE followed SET login = ? WHERE url = ? AND login = ''", (login, key))
                known += 1
                stats["known"] += 1
                if links:                                   # a card made before profiles' links were kept: it learns them here
                    con.execute("UPDATE sources SET links = ? WHERE lower(url) = ? AND links IS NULL", (json.dumps(links), key))
                if mentions:
                    con.execute("UPDATE sources SET mentions = ? WHERE lower(url) = ? AND mentions IS NULL", (json.dumps(mentions), key))
                continue
            if key in have:
                stats["has a card"] += 1
                continue                                    # a card of the user's has it already
            have.add(key)
            name, site_kind = _name(f, url), sources.kind_of(url)
            twin = twins.find(name, {site_kind}, url, links) if twins else None
            if twin and not con.execute("SELECT 1 FROM artists WHERE id = ?", (twin,)).fetchone():
                twin = None                                 # merged away by combine() since this look began: the account gets a card of its own
            picture = f.get("avatar") if isinstance(f.get("avatar"), str) and f["avatar"].startswith("https://") else None
            if twin:                                        # the same artist on another site: one card
                con.execute("INSERT INTO sources (artist_id, url, kind, links, mentions, alias) VALUES (?, ?, ?, ?, ?, ?)",
                            (twin, url, site_kind, json.dumps(links) if links else None, json.dumps(mentions) if mentions else None, name))
                if picture:
                    con.execute("UPDATE artists SET avatar_url = ?, avatar_headers = ? WHERE id = ? AND avatar_url IS NULL",
                                (picture, json.dumps(headers) if headers else None, twin))
                twins.attach(twin, site_kind, url, links, name, mentions)
                twins.attached += 1
                joined.append(twin)
                stats["joined an artist"] += 1
                continue
            artist_id = con.execute("INSERT INTO artists (name, listed, avatar_url, avatar_headers) VALUES (?, 1, ?, ?)",
                                    (_unique(card_name([url], name), url, taken), picture, json.dumps(headers) if headers and picture else None)).lastrowid
            con.execute("INSERT INTO sources (artist_id, url, kind, links, mentions, alias) VALUES (?, ?, ?, ?, ?, ?)",
                        (artist_id, url, site_kind, json.dumps(links) if links else None, json.dumps(mentions) if mentions else None, name))
            if twins:
                twins.register(artist_id, name, True)
                twins.attach(artist_id, site_kind, url, links, name, mentions)
            made.append(artist_id)
            stats["new card"] += 1
    if made or (twins and twins.attached):
        _touch()
    return made, joined, bool(page) and known == len(page)


# ---- the lists ------------------------------------------------------------------------

def _retry_soon(site, key):
    """A costly list that did not come whole is looked at again after RETRY_HOURS, not at the next ten to fourteen hours."""
    global _retry
    hours = getattr(site, "FOLLOWS_HOURS", 0)
    if hours:
        _retry = True                       # (whatever the guard says: a failed costly list is asked again within hours, never later)
    if hours and net.guard("follow_gap"):
        db.set_setting("follows_at:" + key, str(time.time() - max(0, hours - RETRY_HOURS) * 3600))


def _prime(page, kind, public):
    """The hosts of a page resolved before the page is added: _add runs under _adding, and a slow resolver would hold every other
    login's cards up (net.public_https asks the DNS)."""
    for f in page:
        raw = f.get("url") or ""
        site = sources.site_for(raw)
        if site and (site.KIND == kind or {kind, site.KIND} == {"mastodon", "misskey"}):
            host = urllib.parse.urlsplit(raw).hostname or ""
            if host not in public:
                public[host] = net.public_https(raw)


def _look(key):
    """One login's lists. Returns how many cards they made."""
    db.set_setting("follows_at:" + key, str(time.time()))
    db.set_setting("follows_seen:" + key, "0")        # until a look has read accounts, the next start looks again (look())
    site, label, total, public, twins, seen = _site(key), accounts.label(key), 0, {}, _Twins(), 0
    fallback, early, stats = False, False, collections.Counter()
    # A list read to its end by *this* login (a new login is another account, maybe) may stop early.
    stamp = accounts.saved(key) or "-"
    try:
        for name, pages, *note in site.following(key):
            cut = bool(note and note[0])              # (per list: Patreon's feed is not cut off because its memberships were)
            if cut:                                   # the site's own list did not come: what was taken instead, and why
                sync.event("warn", "%s: %s" % (label, note[0]))
                fallback = True
            done = "follows_read:%s:%s" % (key, name)
            for page in pages:
                seen += len(page)
                _prime(page, site.KIND, public)
                with _adding:                        # (the lists of several logins are read side by side, the cards made one look at a time)
                    made, _joined, all_known = _add(page, site.KIND, public, twins, stats, key)
                total += len(made)
                if all_known and not getattr(site, "WHOLE_FEED", False) and db.get_setting(done, "") == stamp:   # (a feed is ordered by time, not by when one followed: a new follow is on any page)
                    early = True
                    break                    # read to its end before: the rest is known
            else:
                if not cut:                           # a list that was cut off is not "read to its end": its tail is read at the next look
                    db.set_setting(done, stamp)
    except Exception as e:
        why = net.reason(e)
        if not getattr(e, "final", False):            # (a list that is empty for good -- an account that follows nobody -- is not asked again within hours)
            _retry_soon(site, key)                    # a failed look of a costly list: tried again after RETRY_HOURS (start())
        log.info("%s: the list of followed accounts stopped: %s", key, why)
        sync.event("warn", "%s: the list of followed accounts stopped (%s); the next look carries on" % (label, why))
    else:
        if fallback:                                  # a part of the list is no list: the full one is tried again soon, not after a day
            _retry_soon(site, key)
        elif seen:
            db.set_setting("follows_seen:" + key, str(seen))
        if not seen and key not in _told_empty:         # an empty list used to be silent, and "my follows are missing" left no trace
            _told_empty.add(key)
            sync.event("info", "%s: the site's list of followed accounts is empty" % label)
    bad = sorted(h for h, ok in public.items() if not ok)
    if bad:                                           # these accounts were dropped without a trace before
        sync.event("warn", "%s: accounts on %s were left out: the address does not resolve to a public https site "
                           "(a VPN, a proxy or a DNS filter?)" % (label, ", ".join(bad[:3])))
    if seen:                                          # where every account went: "158 follows, 106 cards" is explained by this line
        kinds = ("new card", "joined an artist", "has a card", "known")
        left = sorted((k, n) for k, n in stats.items() if k not in kinds)
        sync.event("info", "%s: %d followed account%s read: %s%s" % (
            label, seen, "" if seen == 1 else "s",
            ", ".join("%d %s" % (stats[k], k) for k in kinds if stats[k]) or "none new",
            ("; left out: " + ", ".join("%s (%d)" % kn for kn in left[:12]) +
             (" ..." if len(left) > 12 else "")) if left else "") + ("; stopped at the first page of known accounts" if early else ""))

    if total or twins.attached:
        _touch(True)
        sync.event("info", "%s: %d followed account%s added to the list%s" % (
            label, total + twins.attached, "" if total + twins.attached == 1 else "s",
            " (%d joined an artist they are the same as)" % twins.attached if twins.attached else ""))
    # The cards this look made are read by nobody: a card is read when somebody opens it (until v0.85 each new one was scanned once in the
    # background -- a hundred new follows were a hundred requests on a login, and a day's budget gone before anybody looked at an artist).
    return total


def combine(fetch=False):
    """Put the cards that are one artist together: every *listed* card (nobody has touched it) joins a card that is the
    same artist and has no source on the same site -- by what the profiles name, by an account name that is sure by itself,
    or by names that say "maybe" when the cards wear the same picture or a bio names the other (`_Twins`); else by the name
    without its digits (`by_stem`). The older listed card keeps the name when both are listed, a card the user made always does;
    two of the user's cards that fit are left to them (the merge dialog suggests it), and so is every pair the user said is not
    one artist. A card that is syncing is skipped until the next time. Returns how many cards went.
    fetch: merge nothing, only fetch (and keep) the pictures the pairs need, up to PICTURE_ASKS -- `look` does that before it
    takes `_adding`, so a slow picture server never holds the cards of another look back; the real run fetches nothing."""
    twins, gone, done = _Twins(PICTURE_ASKS if fetch else 0), set(), 0
    with db.connect() as con:
        listed = [r[0] for r in con.execute("SELECT id FROM artists WHERE listed = 1 ORDER BY id")]
        names = {r[0]: r[1] for r in con.execute("SELECT id, name FROM artists")}
    for card in listed:
        if card in gone:
            continue
        kinds = twins.kinds[card] - {"unsupported"}
        # An older listed card takes this one; a younger one is left to its own turn, when this one is its twin.
        fits = lambda i: i != card and i not in gone and not (twins.kinds[i] & kinds) and (not twins.listed[i] or i < card) \
            and not twins.is_apart(card, i)
        # What the profiles say: an account of this card names another card's, or the other way round.
        said = {twins.owner[link] for link in twins.declared.get(card, ()) if link in twins.owner}
        for url in twins.urls.get(card, ()):
            said |= twins.named_by.get(url, set())
        said = [i for i in sorted(said) if fits(i)]
        if said:
            target = twins.pick(said)
        else:
            mine, handles = twins.keys.get(card, set()), twins.hkeys.get(card, set())
            maybe = [i for i in sorted(twins.candidates(mine, handles)) if fits(i) and twins.related(mine, handles, i)]
            sure = [i for i in maybe if twins.sure_handle(mine, handles, i)] or \
                [i for i in maybe if len(maybe) <= MAX_ALIKE and twins.confirmed(card, i)]     # (a name many cards have says nothing, and costs pictures)
            target = twins.pick(sure)
            if target is None:       # the name without its digits (by_stem), also where the names said "maybe": it is sure by itself
                target = next((t for t in (twins.by_stem(u, names[card], kinds, {card} | gone, below=card)
                                           for u in sorted(twins.urls.get(card, ()))) if t and not twins.is_apart(card, t)), None)
        if fetch or target is None:
            continue
        try:
            sync.merge(target, card, auto=True)
        except (sync.Busy, KeyError, ValueError) as e:
            log.info("cards %d and %d not combined: %s", target, card, e)
            continue
        gone.add(card)
        done += 1
        twins.absorb(target, card)
    if done:
        _touch(True)
        sync.event("info", "%d duplicate card%s combined: the same artist's accounts on different sites" % (done, "" if done == 1 else "s"))
    return done


class _Names(collections.Counter):
    """The folder names of the cards, counted: `_unique` asks `in` and `add`, and a card being renamed leaves its own out."""
    def __contains__(self, key):
        return self[key] > 0

    def add(self, key):
        self[key] += 1


def rename_listed():
    """Every *listed* card that has nothing downloaded is called by its @name (`card_name`): its name -- and the folder
    that follows from it -- is free to change, and it follows the accounts a card gains by combining. A card with files
    keeps its name (listed is only cleared by an edit, a sync, auto-download or a merge: a picture saved in Browse leaves
    it listed, and a new name would split the artist over two folders), as does one the user touched. Returns how many
    were renamed."""
    done = 0
    with db.connect() as con:
        cards = con.execute("SELECT id, name FROM artists WHERE listed = 1 AND NOT EXISTS "
                            "(SELECT 1 FROM files f WHERE f.artist_id = artists.id AND f.path IS NOT NULL) ORDER BY id").fetchall()
        if not cards:
            return 0
        urls = {}
        for r in con.execute("SELECT artist_id, url FROM sources ORDER BY id"):
            urls.setdefault(r[0], []).append(r[1])
        taken = _Names(sync.safe_name(r[0]).lower() for r in con.execute("SELECT name FROM artists"))
        for card in cards:
            mine = urls.get(card["id"])
            want = card_name(mine, card["name"]) if mine else card["name"]
            if want == card["name"]:
                continue
            own = sync.safe_name(card["name"]).lower()
            taken[own] -= 1
            name = _unique(want, mine[0], taken)             # (adds the name it takes; the old one is free now)
            if name == card["name"]:
                continue
            if con.execute("UPDATE artists SET name = ? WHERE id = ? AND listed = 1", (name, card["id"])).rowcount:
                done += 1
            else:                                             # touched since: it keeps its name
                taken[sync.safe_name(name).lower()] -= 1
                taken[own] += 1
    if done:
        _touch(True)
    return done


_told_skipped = set()        # logins whose list waits, said once per run: a silent skip left "my follows are missing" with no trace


def _say_skipped(only):
    """A login that cannot be read right now says why in the log, once (an expired login, a site that rests)."""
    for a in accounts.accounts():
        key = a["key"]
        if (only and key not in only) or not getattr(_site(key), "following", None) or not a["logged_in"] or key in _told_skipped:
            continue
        why = "its login ran out -- log in again in Manage Accounts" if a["state"] == "expired" else \
            "the site rests for now" if net.paused(sync._site_url(key)) else ""
        if why:
            _told_skipped.add(key)
            sync.event("warn", "%s: the list of followed accounts waits: %s" % (a["label"], why))


def look(only=None, asked=False):
    """Every login's followed accounts (or those of the keys in only), each login in its own thread (X's list must not
    wait behind pixiv's, which takes minutes); then the cards that turn out to be one artist are combined. asked: somebody pressed
    Refresh follows -- a list that is left alone for its minimum between two looks says so in the activity log."""
    global _retry
    if db.get_setting("import_follows") == "1":
        _say_skipped(only)
        todo = []
        for key in only or keys():
            if net.paused(sync._site_url(key)):
                _retry = True                         # a rest ends within hours: ask again then, not after ten to fourteen
                continue
            hours = getattr(_site(key), "FOLLOWS_HOURS", 0) if net.guard("follow_gap") else 0      # a list that is costly to read is read less often
            # ... but only once it has given accounts: a look that found none (an older version's, a list that failed to
            # parse) must not hold the next one back for a day -- that was "X still shows nothing" after the fix came.
            gap = (hours * 3600 if int(db.get_setting("follows_seen:" + key, "0") or 0) else RETRY_HOURS * 3600) if hours else 0
            since = time.time() - float(db.get_setting("follows_at:" + key, "0") or 0)
            if gap and not only and since < gap:
                if asked:
                    sync.event("info", "%s: the accounts it follows were read %d hours ago; that list is read at most every %d hours" % (
                        getattr(_site(key), "LABEL", key), since // 3600, gap // 3600))
                continue
            todo.append(key)
        threads = [threading.Thread(target=_look_one, args=(key,), daemon=True, name="follows:" + key) for key in todo]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    with _lock:
        combine(fetch=True)                               # the pictures, before _adding: requests must not hold a look's new cards back
        with _adding:                                     # (never between two pages of a look that is still adding cards)
            combine()
            rename_listed()


def _look_one(key):
    with _reading.setdefault(key, threading.Lock()):
        try:
            _look(key)
        except Exception:
            log.exception("follows %s", key)


def look_async(only=None, asked=False):
    threading.Thread(target=look, args=(only, asked), daemon=True, name="follows").start()


def _after_login(key, how):
    if how in ("new", "renewed") and getattr(_site(key), "following", None):
        look_async([key])


accounts.CHANGED.append(_after_login)


def _between():
    """Seconds until the next look at the lists. They follow Automatic refresh's hours (v0.91, the user: "all in the interval I set"), drawn 0.85-1.2 times so it is no clock;
    with it off, the old ten to fourteen hours."""
    try:
        hours = db.refresh_hours()
    except Exception:
        hours = 0
    return (random.uniform(0.85, 1.2) * hours if hours else random.uniform(*HOURS)) * 3600


def start():
    """After the start's account check (sync.scheduler) -- an expired login is then known and
    skipped -- and every ten to fourteen hours. The look at the start is part of "Refresh at every start"
    (Settings > Auto-download): without it the first look comes with the schedule."""
    def run():
        time.sleep(random.uniform(90, 150))
        global _retry
        try:
            first = db.get_setting("scan_on_start") == "1"      # (the start's own look; without it the first comes with the schedule)
        except Exception:
            log.exception("follows")
            first = False
        while True:
            _retry = False
            try:
                if first:
                    look()
            except Exception:
                log.exception("follows")
            first = True
            began, wait = time.time(), _between()
            while time.time() - began < (RETRY_HOURS * 3600 if _retry else wait):     # (a look started by a login may ask for it meanwhile)
                time.sleep(60)
    threading.Thread(target=run, daemon=True, name="follows").start()


FEDIVERSE = ("mastodon", "misskey")


def _theirs(key, login, url, fediverse_alone):
    """Whether a followed account came from the login `key`: by the login kept with it, or -- a row from before v0.96, which kept none -- by the
    login its address needs, and for the fediverse (a list names accounts of every server) by being the only Mastodon / Misskey login there was."""
    if login:
        return login == key
    return sources.account_key(url) == key or (fediverse_alone and sources.kind_of(url) in FEDIVERSE)


def drop_login(key):
    """A login removed takes the cards its follow list made with it (the user, 2026-12-03: "when I remove an account, my follows should go too -- else it
    looks like a bug"). Returns (cards removed, cards that kept other accounts)."""
    kind = key.split(":", 1)[0]
    others = [a["key"] for a in accounts.accounts() if a.get("logged_in") and a["key"] != key]
    fediverse_alone = kind in FEDIVERSE and not any(k.split(":", 1)[0] in FEDIVERSE for k in others)
    return _drop(lambda login, url: _theirs(key, login, url, fediverse_alone), [key], accounts.label(key))


def drop_orphans():
    """Once (v0.97): the follow cards of logins removed before a logout took them along (v0.96) -- their cards stayed, and looked like a bug.
    A list row names its login (or, from before v0.96, is told by its address); a login with no file any more is gone. A fediverse row from before v0.96
    names no login: it goes only when no Mastodon or Misskey login is saved at all."""
    if db.get_setting("follows_orphans_v1"):
        return
    saved = {a["key"] for a in accounts.accounts() if accounts.load(a["key"])}
    fediverse = any(k.split(":", 1)[0] in FEDIVERSE for k in saved)
    with db.connect() as con:
        rows = con.execute("SELECT url, login FROM followed").fetchall()

    def owner(login, url):
        if login:
            return login
        if sources.kind_of(url) in FEDIVERSE:
            return "" if fediverse else "fediverse"
        return sources.account_key(url) or ""

    gone = sorted({o for o in (owner(r["login"], r["url"]) for r in rows) if o and o not in saved})
    if gone:
        _drop(lambda login, url: owner(login, url) in gone, [k for k in gone if k != "fediverse"], "logins removed earlier (%s)" % ", ".join(gone))
    db.set_setting("follows_orphans_v1", "1")


def _drop(mine_of, keys, label):
    """Takes away the accounts of a follow list (mine_of(login, url) says which rows are the list's) from the cards that hold them. A card with no
    downloaded file left with no account goes whole, as a deleted card does; a card that has files, or accounts of its own, keeps them and loses the
    list's accounts only (one with files keeps those too: what was downloaded is the user's). An account the user put on a card by hand stays where it
    is (followed.own: the list met it on such a card, or it was typed in later) -- a logout once deleted a card the user had made, with no download yet,
    because the login followed that artist too. The list's rows and stamps are forgotten, so logging in again reads the whole list and makes the cards afresh."""
    from . import avatars
    with db.connect() as con:
        rows = [r for r in con.execute("SELECT url, login, own FROM followed").fetchall() if mine_of(r["login"], r["url"])]
        mine = {r["url"] for r in rows}
        theirs = {r["url"] for r in rows if not r["own"]}           # an account on a card the user made stays: the list did not bring it
        kept_files = {r["artist_id"] for r in con.execute("SELECT DISTINCT artist_id FROM files WHERE path IS NOT NULL AND artist_id IS NOT NULL")}
        drop, cards = [], set()
        for s in con.execute("SELECT id, url, artist_id FROM sources").fetchall():
            if s["url"].lower() in theirs and s["artist_id"] not in kept_files:
                drop.append(s["id"])
                cards.add(s["artist_id"])
        gone = [a for a in cards if not con.execute("SELECT 1 FROM sources WHERE artist_id = ? AND id NOT IN (%s) LIMIT 1"
                                                     % ",".join("?" * len(drop)), [a] + drop).fetchone()]
    for a in gone:
        sync.cancel(a)
        avatars.forget(a)                         # (before the row goes: the card's name is what finds the file)
    with db.connect() as con:
        con.executemany("DELETE FROM sources WHERE id = ?", [(i,) for i in drop])
        for a in gone:
            con.execute("INSERT OR REPLACE INTO archive (remote_key, sha256, path, post_url, posted, phash, width, height, size, adopted) SELECT remote_key, sha256, "
                        "path, post_url, posted, phash, width, height, size, adopted FROM files WHERE artist_id = ? AND path IS NOT NULL", (a,))
            con.execute("DELETE FROM artists WHERE id = ?", (a,))
        con.executemany("DELETE FROM followed WHERE url = ?", [(u,) for u in mine])
        for key in keys:
            con.execute("DELETE FROM settings WHERE key IN (?, ?) OR key LIKE ?", ("follows_at:" + key, "follows_seen:" + key, "follows_read:%s:%%" % key))
    kept = len(cards) - len(gone)
    if mine:
        log.info("%s removed: %d card%s of its follow list went with it%s", label, len(gone),
                 "" if len(gone) == 1 else "s", "; %d kept its other accounts" % kept if kept else "")
    return len(gone), kept
