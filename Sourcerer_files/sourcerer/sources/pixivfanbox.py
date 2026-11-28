"""pixivFanbox (pixiv's patron site, FANBOX): https://<creator>.fanbox.cc or https://www.fanbox.cc/@<creator>.

Needs the login (FANBOXSESSID, a window under Manage Accounts: it goes through pixiv's login page): pixivFanbox
answers a visitor's request for a post with a 403. Listing goes through gallery-dl (_gdl.py), which
follows Fanbox's API; the files -- downloads.fanbox.cc, which wants a Referer and the login's cookie -- are
downloaded by Sourcerer itself through net.py. A post's cover is left out (a cut of one of its pictures);
embedded videos of other sites (YouTube...) are no files of Fanbox's.

A login is what gets banned: the listing is paced like X's (a random gap, a rate limit ends it and the site
rests), and the day's requests (counted from gallery-dl's log) count against net.BUDGETS[KIND].
"""
import json
import logging
import random
import re
import threading
import time

import requests

from . import _gdl, kinds
from .. import accounts, net

log = logging.getLogger(__name__)
KIND = "pixivfanbox"          # (not "fanbox": other sites carry that name too; the files keep the "fanbox:" key, remote_key is forever)
LABEL = "pixivFanbox"
HOME = "https://www.fanbox.cc"
FOLLOWS_HOURS = 11        # follows.py reads the list of followed accounts at most this often
LOGIN = ("required", "pixivFanbox shows its posts only to logged-in accounts.")
_RESERVED = {"www", "api", "downloads", "image", "assets", "help", "official", "blog", "fanbox", "payment"}
_URL = re.compile(r"^https?://(?:(?!www\.)([\w-]+)\.fanbox\.cc|(?:www\.)?fanbox\.cc/@([\w-]+))(?=[/?#]|$)", re.I)
OPTIONS = {"sleep-request": "2.0-4.0", "ratelimit": "abort", "embeds": False}
HEADERS = {"Referer": HOME + "/"}
FIELDS = {"url": "{_url!j}", "post": "{id!j}", "num": "{num!j}", "file": "{fileId!j}", "key": "{filename!j}",
          "ext": "{extension!j}", "date": '"{date:%Y-%m-%dT%H:%M:%SZ}"', "user": "{creatorId!j}",
          "cover": "{isCoverImage!j}", "title": "{title!j}", "w": "{width!j}", "h": "{height!j}",
          "locked": "{isRestricted!j}", "fee": "{feeRequired!j}"}      # (a post the account may not read comes with its cover only: said, not silent)
_told = set()             # (creator, posts) said in the activity log, once per run
_SKIP = re.compile(r"Skipping post (\d+) \((.*)\)\s*$")       # gallery-dl's word when it cannot read a post's body
_FEE = re.compile(r"Skipping post (\d+) \(feeRequired of (\d+) [<>] (\d+)\)")      # ... and when a post needs more than `fee-max` (the plan the account pays): no request was made for it
SKIP_LIMIT = 3            # posts it could not read before the walk is given up (the site is refusing, not one post gone)
PLANS_KEPT = 600          # seconds the account's list of plans is kept: one request for every creator of a sweep
_plans = {"at": 0.0, "stamp": None, "fees": None}
_plans_mu, _kept_mu = threading.Lock(), threading.Lock()


def _creator(url):
    m = _URL.match(url.strip())
    name = (m.group(1) or m.group(2)) if m else None
    return name if name and name.lower() not in _RESERVED else None


def match(url):
    return _creator(url) is not None


def account_key(url):
    return KIND


def normalize(url):
    return "https://%s.fanbox.cc" % _creator(url)


def _options(fee=None):
    """gallery-dl's options. fee: the most the account pays this creator, in yen. A post that needs more is closed to it (the list says `isRestricted`), and gallery-dl asks the site
    for the body of EVERY post -- a request each, 2-4 s apart, from the day's budget -- to find `body: null`; `fee-max` makes it leave those out without asking."""
    return dict(OPTIONS, cookies=accounts.jar(KIND, fresh=True), **({"fee-max": fee} if fee is not None else {}))


def still_logged_in(key):
    """The list of creators the account follows: a visitor is answered with a 400 (or 401/403)."""
    try:
        net.get_json("https://api.fanbox.cc/creator.listFollowing", headers={"Origin": HOME})
        return True
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (400, 401, 403):
            return False
        raise


def _entries(body):
    """The creators of a list answer. The API is not documented: a list, or an object that holds the list under one key (`creators`, `plans`)."""
    if isinstance(body, dict):
        for name in ("creators", "plans", "items"):
            if isinstance(body.get(name), list):
                return body[name]
        return next((v for v in body.values() if isinstance(v, list)), [])
    return body if isinstance(body, list) else []


def _shape(body):
    """What an answer looked like -- kinds and field names only, never a value of the account: the log's way to say that the site changed its answer."""
    if isinstance(body, dict):
        return "an object with " + ", ".join(sorted(str(k) for k in body)[:12])
    if isinstance(body, list):
        first = body[0] if body else None
        return "a list of %d%s" % (len(body), " (entries with " + ", ".join(sorted(str(k) for k in first)[:12]) + ")" if isinstance(first, dict) else "")
    return type(body).__name__


def following(key):
    """(list name, pages) of the creators the login follows and supports: [{"url", "name", "avatar"}]. The lists are the
    account's own (a visitor is answered with a 400). An entry is flat (`creatorId`, `name`, `iconUrl`) or carries a `user`."""
    def pages():
        seen = set()
        for endpoint, name in (("creator.listFollowing", "following"), ("plan.listSupporting", "supporting")):
            try:
                with net.guess(name == "supporting"):    # (the bonus list is a guess: a 403 on it is no verdict on the login)
                    body = net.get_json("https://api.fanbox.cc/" + endpoint, headers={"Origin": HOME}).get("body")
            except Exception:
                if name == "supporting":         # the second list is a bonus: its shape is the site's to change
                    break
                raise
            out, listed = [], _entries(body)
            for item in listed:
                if not isinstance(item, dict):
                    continue
                creator = item.get("creatorId") or ""
                user = item["user"] if isinstance(item.get("user"), dict) else item
                if creator and creator.lower() not in seen and _creator("https://%s.fanbox.cc" % creator):
                    seen.add(creator.lower())
                    from . import bio_links, profile_links
                    out.append({"url": "https://%s.fanbox.cc" % creator, "name": user.get("name") or creator,
                                "avatar": user.get("iconUrl") or "", "avatar_headers": HEADERS,
                                "links": profile_links(item.get("profileLinks")), "mentions": bio_links(item.get("description"))})
            if not out and name == "following":
                log.warning("pixivFanbox: %s answered with %s, and no creator could be read from it", endpoint, _shape(body))
            yield out
    yield "", pages()


def profile(url):
    from . import LoginRequired
    name = _creator(url)
    try:
        body = net.get_json("https://api.fanbox.cc/creator.get", {"creatorId": name}, headers={"Origin": HOME})["body"]
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code in (401, 403):
            raise LoginRequired("pixivFanbox: log in") from e
        raise
    user = body.get("user") or {}
    from . import bio_links, profile_links
    return {"name": user.get("name") or name, "handle": "%s.fanbox.cc" % name, "avatar": user.get("iconUrl") or "",
            "links": profile_links(body.get("profileLinks")), "mentions": bio_links(body.get("description"))}


def _run(fn, *args):
    from . import LoginRequired
    try:
        return fn(*args)
    except _gdl.Failed as e:
        if e.slow or "429" in str(e):
            net.pause(HOME, random.uniform(1, 2) * 3600, "pixivFanbox asked Sourcerer to slow down")
            raise net.SlowDown("pixivFanbox asked Sourcerer to slow down; it rests for a while") from e
        if e.auth or "403" in str(e):
            raise LoginRequired("pixivFanbox: log in" + (" again" if accounts.logged_in(KIND) else "")) from e
        raise


def _plan_fees():
    """What the account pays each creator it supports -- {creator (lower case): yen a month, the dearest of its plans} -- or None when that is not known: the list could not be
    read, is empty, or has an entry that names no creator or no fee (the shape is the site's, written from other tools). Not knowing leaves nothing out: every post is asked for, as before."""
    stamp = accounts.saved(KIND)
    with _plans_mu:
        if _plans["stamp"] == stamp and time.time() - _plans["at"] < PLANS_KEPT:
            return _plans["fees"]
        fees = None
        try:
            with net.guess():                  # (a guess of ours: a 403 on it is no verdict on the login)
                body = net.get_json("https://api.fanbox.cc/plan.listSupporting", headers={"Origin": HOME}).get("body")
            fees = {}
            for plan in _entries(body):
                creator = str(plan.get("creatorId") or "").lower() if isinstance(plan, dict) else ""
                fee = plan.get("fee") if isinstance(plan, dict) else None
                fee = int(fee) if isinstance(fee, str) and fee.isdigit() else fee
                if not creator or isinstance(fee, bool) or not isinstance(fee, int):
                    log.info("pixivFanbox: plan.listSupporting has an entry with no creator or fee (%s); every post is asked for", _shape([plan]))
                    fees = None
                    break
                fees[creator] = max(fees.get(creator, 0), fee)
        except Exception as e:                 # noqa: BLE001
            log.info("pixivFanbox: the plans the account pays for could not be read (%s); every post is asked for", net.reason(e))
        _plans.update(at=time.time(), stamp=stamp, fees=fees or None)
        return _plans["fees"]


def _fee_limit(creator):
    """The most the account pays this creator (0: it supports it with no plan), None when that is not known: nothing is then left out."""
    fees = _plan_fees()
    return None if fees is None else fees.get(creator.lower(), 0)


def _plan_changed(creator, limit, url):
    """A dearer plan opens posts that were closed. A source that is complete stops at its first known page, and those posts are older than what it has: it would never look at them, so it
    is walked to its end again at the next look."""
    if limit is None:
        return
    from .. import db
    with _kept_mu:
        try:
            kept = json.loads(db.get_setting("fanbox_plans") or "{}")
        except (ValueError, TypeError):
            kept = {}
        kept = kept if isinstance(kept, dict) else {}
        before = kept.get(creator.lower())
        if before == limit:
            return
        kept[creator.lower()] = limit
        db.set_setting("fanbox_plans", json.dumps(kept))
    if isinstance(before, int) and limit > before:
        with db.connect() as con:
            con.execute("UPDATE sources SET complete = 0 WHERE lower(url) = lower(?)", (url,))
        log.info("pixivFanbox %s: the plan went from %d to %d yen; the posts it opens are fetched at the next look", creator, before, limit)


def _in_order(batches):
    """The list's first post may be the creator's PINNED one. The site's first page (withPinned=true) puts it on top whatever its date, and gallery-dl's post.info drops the flag, so it is
    told by its date -- older than the post after it -- and its files go where that date belongs. Left on top, a known pinned post made `sync._scan` see a page with something known and stop
    there (a complete source ends at the first such page): the files beyond the first page that were new never came. Seen on the site's own list: 2026-09-29 first, then 2026-11-27."""
    first, held, state = [], [], "first"
    try:
        for batch in batches:
            out = []
            for f in batch:
                if state == "first":
                    if not first or f.get("post") == first[0].get("post"):
                        first.append(f)
                        continue
                    state = "rest"
                    a, b = first[0].get("date") or "", f.get("date") or ""
                    if a and b and a < b:
                        held = first
                        log.info("pixivFanbox: the first post of the list (%s) is older than the next, a pinned post: it is listed by its date", first[0].get("post"))
                    else:
                        out += first
                    first = []
                while held and f.get("date") and (held[0].get("date") or "") >= f["date"]:
                    out += held
                    held = []
                out.append(f)
            if out:
                yield out
        if first or held:
            yield first + held
    finally:
        batches.close()


def pages(url):
    from . import LoginRequired, Media
    if not _gdl.available():
        raise RuntimeError("pixivFanbox needs gallery-dl, which did not install: Settings > Repair")
    if not accounts.logged_in(KIND):
        raise LoginRequired("pixivFanbox shows its posts only to a logged-in account")
    creator = _creator(url)
    net._stopped(HOME)
    limit = _fee_limit(creator)              # what the account pays this creator: posts that need more are left out without a request each (None: not known)
    _plan_changed(creator, limit, url)
    skipped, closed = {}, {}                 # post -> why gallery-dl could not read it | post -> the fee it needs (left out: more than the plan)
    def warn(line):
        fee = _FEE.search(line)
        if fee:
            closed[fee.group(1)] = int(fee.group(2))
            return True                      # (counted and said once at the end, not one line per post)
        hit = _SKIP.search(line)
        if hit:
            skipped[hit.group(1)] = hit.group(2)
        return False                         # (the line is logged as ever)
    listing = _in_order(_gdl.items(normalize(url), "fanbox", _options(limit), FIELDS, site=HOME, warn=warn))       # (its requests count against the day's budget)
    posts, files, locked = set(), 0, {}      # what this walk read: posts with a file, files, posts that came with a cover only (post -> fee)
    try:
        while True:
            net._stopped(HOME)                 # spent or refused meanwhile: gallery-dl cannot see a pause
            try:
                batch = _run(next, listing)
            except StopIteration:
                break
            for f in batch:
                if f.get("cover") and f.get("locked") and f.get("post"):
                    locked[f["post"]] = f.get("fee") or 0
            found = [f for f in batch if f.get("url") and not f.get("cover") and "fanbox" in f["url"]]
            posts.update(f["post"] for f in found)
            files += len(found)
            yield [Media(remote_key="fanbox:%s:%s" % (f["post"], f.get("file") or "n%s" % f["num"]), url=f["url"],
                         post_url="%s/@%s/posts/%s" % (HOME, f.get("user") or creator, f["post"]),
                         posted=f.get("date") or "", name="%s_%s" % (f["post"], f["num"]),
                         filename="%s.%s" % (f["key"], f["ext"]) if f.get("key") and f.get("ext") else "",
                         headers=HEADERS, large=f["url"], width=f.get("w") or 0, height=f.get("h") or 0,
                         preview_headers=HEADERS, **kinds.typed(f.get("ext")))        # (a clip, a sound or a plain attachment is no picture)
                   for f in found]
            if len(skipped) >= SKIP_LIMIT:
                break                          # the site is refusing the posts: asking on only spends the day's requests
    finally:
        listing.close()
        _say(url, creator, posts, files, {p: fee for p, fee in {**locked, **closed}.items() if p not in posts}, skipped, limit)
    if skipped and (len(skipped) >= SKIP_LIMIT or not posts):
        _unread(skipped)


def _unread(skipped):
    """gallery-dl asks every post for its body; when that fails it says "Skipping post" and goes on with the post's COVER only, which `pages` leaves
    out -- so a creator whose posts the site refused looked empty, with no error, and the source was counted as read to its end. A walk that lost
    SKIP_LIMIT posts (or every post) fails now, with the site's words: rate limit rests the site, a refused login asks for a new one."""
    from . import LoginRequired
    why = next(iter(skipped.values()))
    low = " ".join(skipped.values()).lower()
    if "429" in low or "rate limit" in low or "too many" in low:
        net.pause(HOME, random.uniform(1, 2) * 3600, "pixivFanbox asked Sourcerer to slow down")
        raise net.SlowDown("pixivFanbox asked Sourcerer to slow down; it rests for a while")
    if "401" in low or "403" in low:
        raise LoginRequired("pixivFanbox refused the posts (%s): log in again" % why[:120])
    raise RuntimeError("pixivFanbox could not read %d posts (%s); they are tried again at the next look" % (len(skipped), why[:160]))


def _say(url, creator, posts, files, locked, skipped=None, limit=None):
    """What a walk found, in the log -- 'my Fanbox shows only what pixiv has' must be answerable: a post only a supporter may read comes with its cover and
    nothing else (gallery-dl says it at debug level), so such posts are counted and told once per run, with the plan they need and the plan the account has (limit)."""
    log.info("pixivFanbox %s: %d files of %d posts%s%s", creator, files, len(posts), "; %d posts need a plan this account does not have" % len(locked) if locked else "",
             "; %d posts could not be read" % len(skipped) if skipped else "")
    if locked and (creator, len(locked)) not in _told:
        _told.add((creator, len(locked)))
        fee = min((int(f) for f in locked.values() if str(f).isdigit() and int(f) > 0), default=0)
        plan = ("; the account has no plan with %s" % creator if limit == 0 else "; the account's plan with %s is %d yen" % (creator, limit) if limit else
                "; they open when the account supports the creator")
        text = "pixivFanbox: %d posts of %s are for supporters%s -- skipped%s" % (len(locked), creator, " (from %d yen)" % fee if fee else "", plan)
        try:
            from .. import db, sync
            with db.connect() as con:
                row = con.execute("SELECT a.id, a.name FROM sources s JOIN artists a ON a.id = s.artist_id WHERE s.url = ? LIMIT 1", (normalize(url),)).fetchone()
            sync.event("info", text, {"id": row["id"], "name": row["name"]} if row else None)
        except Exception:
            log.exception("pixivFanbox: the card of a link")
