"""pixivFanbox (pixiv's patron site, FANBOX): https://<creator>.fanbox.cc or https://www.fanbox.cc/@<creator>.

Needs the login (FANBOXSESSID, a window under Manage Accounts: it goes through pixiv's login page): pixivFanbox
answers a visitor's request for a post with a 403. Sourcerer lists a creator itself through Fanbox's API (_own_items:
the pages of post.paginateCreator, post.info only for the posts the library lacks), on the login's own lane in net.py
-- its pace, its reading breaks, the day's net.BUDGETS[KIND]. gallery-dl (_gdl.py) is the fallback for when the
API's answers have a shape the own listing does not read (FALLBACK_KEPT). The files -- downloads.fanbox.cc, which
wants a Referer and the login's cookie -- are downloaded by Sourcerer itself through net.py. A post's cover is left
out (a cut of one of its pictures); embedded videos of other sites (YouTube...) are no files of Fanbox's.
"""
import datetime
import html as _html
import json
import logging
import os
import random
import re
import threading
import time
import urllib.parse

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
VERDICT_KEPT = 1800       # seconds a blocked walk's verdict holds for the next creators: the site is not asked again meanwhile (the same refusal for each)
FALLBACK_KEPT = 6 * 3600  # seconds gallery-dl lists the creators once Sourcerer's own listing could not read the API's answers
API = "https://api.fanbox.cc/"
_verdict = {"stamp": None, "at": 0.0, "text": "", "gdl": False}


class _Unfit(Exception):
    """An answer of the API whose shape the own listing does not read (nothing documents it): gallery-dl, which follows the site, lists instead."""
PLANS_KEPT = 600          # seconds the account's list of plans is kept: one request for every creator of a sweep
_plans = {"at": 0.0, "stamp": None, "fees": None}
_plans_mu, _kept_mu = threading.Lock(), threading.Lock()
FULL_WALK_DAYS = 7        # a complete creator is walked to its first post this often (sync._walk_again): the list pages only, post.info for an edited post -- edits come at any depth
FEED_KEPT = 600           # seconds the feed of the supported creators' newest posts is kept: one request for a whole sweep
_feed = {"at": 0.0, "stamp": None, "posts": None}
_feed_mu = threading.Lock()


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


def suggestions():
    """The creators pixivFanbox recommends (creator.listRecommended, the list its front page shows). Not documented and not run with a login here:
    read tolerantly (_entries), inside net.guess, and an answer nothing can be read from says so in the log."""
    from . import bio_links, profile_links
    with net.guess():
        body = net.get_json(API + "creator.listRecommended", headers={"Origin": HOME}).get("body")
    out = []
    for item in _entries(body):
        if not isinstance(item, dict) or not item.get("creatorId"):
            continue
        user = item["user"] if isinstance(item.get("user"), dict) else item
        out.append({"url": "https://%s.fanbox.cc" % item["creatorId"], "name": user.get("name") or item["creatorId"], "handle": "%s.fanbox.cc" % item["creatorId"],
                    "avatar": user.get("iconUrl") or "", "avatar_headers": HEADERS, "note": item.get("description") or "",
                    "links": profile_links(item.get("profileLinks")), "mentions": bio_links(item.get("description"))})
    if not out and body:
        log.warning("pixivFanbox: creator.listRecommended answered with %s, and no creator could be read from it", _shape(body))
        raise RuntimeError("pixivFanbox's suggestions could not be read")
    return out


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
            net.stop(HOME, random.uniform(1, 2) * 3600, "pixivFanbox asked Sourcerer to slow down", "pixivFanbox asked Sourcerer to slow down; it rests for a while")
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
            con.execute("UPDATE sources SET complete = 0, resume = NULL WHERE lower(url) = lower(?)", (url,))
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
    from . import LoginRequired
    if not accounts.logged_in(KIND):
        raise LoginRequired("pixivFanbox shows its posts only to a logged-in account")
    creator = _creator(url)
    net._stopped(HOME)
    if _held():
        raise RuntimeError(_held())               # (the last walk was blocked: asking again gets the same answer, a request each)
    limit = _fee_limit(creator)              # what the account pays this creator: posts that need more are left out without a request each (None: not known)
    _plan_changed(creator, limit, url)
    if not _gdl_now():
        unfit = yield from _walk(url, creator, limit, True)
        if not unfit:
            return
        if not _gdl.available():
            raise RuntimeError("%s, and gallery-dl, which would list instead, did not install: Settings > Repair" % unfit)
        log.warning("%s; gallery-dl lists the creators for now", unfit)
        _verdict.update(stamp=accounts.saved(KIND), at=time.time(), text="", gdl=True)
    elif not _gdl.available():
        raise RuntimeError("pixivFanbox: Sourcerer's own listing could not read the site's answers lately, and gallery-dl did not install: Settings > Repair")
    yield from _walk(url, creator, limit, False)


def _walk(url, creator, limit, own):
    """One walk of a creator's posts, newest first: Sourcerer's own listing (own), or gallery-dl's. The own walk returns a text when the API answered in a shape it
    does not read before anything was listed -- the caller then has gallery-dl list; any other failure is raised."""
    from . import Media
    skipped, closed = {}, {}                 # post -> why gallery-dl could not read it | post -> the fee it needs (left out: more than the plan)
    def warn(line):
        fee = _FEE.search(line)
        if fee:
            closed[fee.group(1)] = int(fee.group(2))
            return True                      # (counted and said once at the end, not one line per post)
        hit = _SKIP.search(line)
        if hit:
            skipped[hit.group(1)] = hit.group(2)
            if len(skipped) >= SKIP_LIMIT:
                return _gdl.STOP             # (the site refuses the posts: gallery-dl is ended HERE -- a creator whose posts it cannot read yields nothing, so the walk never saw a page
                                             # between two posts, asked every one (131 requests, all refused) and ended with "exit 4" before _unread could try Sourcerer's own request)
        return False                         # (the line is logged as ever)
    source = _own_items(url, creator, limit, closed) if own else _gdl.items(normalize(url), "fanbox", _options(limit), FIELDS, site=HOME, warn=warn)   # (its requests count against the day's budget)
    listing = _in_order(source)
    posts, files, locked, handed = set(), 0, {}, False      # what this walk read: posts with a file, files, posts that came with a cover only (post -> fee); anything listed yet
    try:
        while True:
            net._stopped(HOME)                 # spent or refused meanwhile: gallery-dl cannot see a pause
            try:
                batch = _run(next, listing)
            except StopIteration:
                break
            except _Unfit as e:
                if handed:                     # (gallery-dl would list the same posts again: the walk fails and the next look starts afresh)
                    raise RuntimeError(str(e)) from e
                return str(e)
            handed = True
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
    return None


def _probe(post):
    """One post asked for by Sourcerer itself -- the same honest request it makes of the lists, with the login -- once gallery-dl's were refused: ("works" | "blocked" |
    "login" | "error", what the answer looked like). The site's own answer tells a refused login from a block: its post requests answer 403 with a page of its own
    ("FANBOX -- Blocked: it cannot be accessed from your environment") for anything it does not take for a person, a visitor included, while the lists answer."""
    try:
        with net.guess():                      # (a 403 here is no verdict on the login)
            net.get_json(API + "post.info", {"postId": post}, headers={"Origin": HOME})
        return "works", ""
    except requests.HTTPError as e:
        return _classify(e)
    except Exception as e:                     # noqa: BLE001
        return "error", net.reason(e)


def _classify(e):
    """("blocked" | "login" | "error", what the answer looked like) of a refused request: the page's own words for a 403 that is an HTML page, the kind of JSON answer otherwise."""
    r = e.response
    if r is None:
        return "error", net.reason(e)
    html = r.text if "html" in (r.headers.get("Content-Type") or "").lower() else ""
    words = " ".join(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script).*?</\1>", " ", html)).split())[:100]
    said = net._describe(r) + (' ("%s")' % words if words else "")
    return ("blocked" if r.status_code == 403 and html else "login" if r.status_code in (401, 403) else "error"), said


def _held():
    """The verdict of a walk that was blocked lately (same login), or "": its creators are not tried again for VERDICT_KEPT."""
    if _verdict["text"] and _verdict["stamp"] == accounts.saved(KIND) and time.time() - _verdict["at"] < VERDICT_KEPT:
        return _verdict["text"]
    return ""


def _gdl_now():
    """Whether Sourcerer's own listing could not read the API's answers lately (same login): gallery-dl lists the creators meanwhile."""
    return bool(_verdict["gdl"] and _verdict["stamp"] == accounts.saved(KIND) and time.time() - _verdict["at"] < FALLBACK_KEPT)


def _unread(skipped):
    """gallery-dl asks every post for its body; when that fails it says "Skipping post" and goes on with the post's COVER only, which `pages` leaves
    out -- so a creator whose posts the site refused looked empty, with no error, and the source was counted as read to its end. A walk that lost
    SKIP_LIMIT posts (or every post) fails, with the site's words: rate limit rests the site, a refused login asks for a new one."""
    from . import LoginRequired
    why = next(iter(skipped.values()))
    low = " ".join(skipped.values()).lower()
    if "429" in low or "rate limit" in low or "too many" in low:
        net.stop(HOME, random.uniform(1, 2) * 3600, "pixivFanbox asked Sourcerer to slow down", "pixivFanbox asked Sourcerer to slow down; it rests for a while")
    if "401" in low or "403" in low:
        found, said = _probe(next(iter(skipped)))
        if found == "login":
            raise LoginRequired("pixivFanbox refused the posts (%s): log in again" % why[:120])
        if found == "works":                   # (the fallback is refused, Sourcerer's own requests are answered: the next look is its own listing again)
            _verdict.update(stamp=accounts.saved(KIND), at=time.time(), text="", gdl=False)
            raise RuntimeError("pixivFanbox refused gallery-dl's requests for posts (403), Sourcerer's own are answered: the next look lists the creator itself")
        text = {"blocked": "pixivFanbox blocks the requests for posts: 403 with a page of the site's own, for Sourcerer's request too (%s). It is not the login: the lists work, the posts do not" % said,
                }.get(found, "pixivFanbox refused the posts (%s), and Sourcerer's own request could not tell why (%s)" % (why[:100], said))
        log.warning("pixivFanbox: %s", text)
        _verdict.update(stamp=accounts.saved(KIND), at=time.time(), text=text, gdl=False)
        raise RuntimeError(text)
    raise RuntimeError("pixivFanbox could not read %d posts (%s); they are tried again at the next look" % (len(skipped), why[:160]))


_TOKEN = re.compile(r'"csrfToken"\s*:\s*"([0-9a-f]{16,})"')


def follow(url, on):
    """Follow or unfollow as the login, with the request the site's own page sends (`follow.create` / `follow.delete`, read from its script,
    2027-01-01; never run with a login here) and the token its page carries."""
    from . import LoginRequired
    origin = {"Origin": HOME}
    try:
        creator = net.get_json(API + "creator.get", {"creatorId": _creator(url)}, headers=origin)["body"]
        token = _TOKEN.search(_html.unescape(net.get_text(HOME + "/")[0]))
        if not token:
            raise RuntimeError("pixivFanbox's page holds no token to follow with")
        net.post_json(API + ("follow.create" if on else "follow.delete"), json={"creatorUserId": str(creator["user"]["userId"])},
                      headers=dict(origin, **{"X-CSRF-Token": token.group(1)}))
    except requests.HTTPError as e:
        try:
            said = e.response.json()["body"]["type"]
        except (AttributeError, KeyError, TypeError, ValueError):
            said = ""
        if said == ("already_followed" if on else "follow_already_deleted"):
            return
        if e.response is not None and e.response.status_code == 401:
            raise LoginRequired("pixivFanbox: log in again") from e
        raise


def _api(what, params=None):
    """A request of Sourcerer's own to FANBOX's API, as it makes the follow lists': its honest headers (Origin), the login's cookie, the lane's pace and the day's budget.
    what: an endpoint, or an address the site gave (a page of a creator's list) -- followed only on the API's own host, never where a page points."""
    url = what if what.startswith("https://") else API + what
    if urllib.parse.urlparse(url).hostname != "api.fanbox.cc":
        raise RuntimeError("pixivFanbox sent an address outside its API: not followed")
    try:
        return net.get_json(url, params, headers={"Origin": HOME})
    except requests.HTTPError as e:
        found, said = _classify(e)
        if found == "blocked":                 # (the site's own block page: said and remembered, not asked again creator by creator)
            text = "pixivFanbox blocks the requests for posts: 403 with a page of the site's own (%s). It is not the login" % said
            log.warning("pixivFanbox: %s", text)
            _verdict.update(stamp=accounts.saved(KIND), at=time.time(), text=text, gdl=False)
            raise RuntimeError(text) from e
        if found == "login":
            from . import LoginRequired
            raise LoginRequired("pixivFanbox refused the request (%s): log in again" % said) from e
        raise


def _int(value):
    return int(value) if str(value).lstrip("-").isdigit() else 0


def _utc(text):
    """A post's time as gallery-dl's listing prints it (UTC, 'Z'), or ''."""
    try:
        when = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        return (when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return ""


def _is_complete(url):
    """Whether the source was read to its end by an earlier sync: only then is a saved post the end of what is new -- and not when its weekly walk to the end is due
    (FULL_WALK_DAYS: a post edited deep in the list is only found that way)."""
    try:
        import sys
        from .. import db, sync
        with db.connect() as con:
            row = con.execute("SELECT complete, walked FROM sources WHERE lower(url) = lower(?)", (url,)).fetchone()
        return bool(row and row[0]) and not sync._walk_again(row, sys.modules[__name__])
    except Exception:                          # noqa: BLE001
        return False


def _saved(post):
    """Whether a post's files are in the library and still on disk, and none of them failed: nothing is asked of the site for it -- post.info is a request each, and a
    full walk of a creator asked it for every post there is."""
    try:
        from .. import db
        with db.connect() as con:
            rows = con.execute("SELECT path FROM files WHERE remote_key GLOB ? AND path IS NOT NULL", ("fanbox:%s:*" % post,)).fetchall()
            failed = con.execute("SELECT 1 FROM failures WHERE remote_key GLOB ? LIMIT 1", ("fanbox:%s:*" % post,)).fetchone()
        return bool(rows) and not failed and all(os.path.exists(r[0]) for r in rows)
    except Exception:                          # noqa: BLE001
        return False


def _edited(post, item):
    """A post whose files are saved: its `updatedDatetime` (UTC, gallery-dl's form) when the creator changed it since -- after its files were saved, or after the
    last read of an edit -- so post.info is asked again and what it added comes; False when it was not. An edit replaces or adds pictures, and the new ones have new keys."""
    updated, published = _utc(item.get("updatedDatetime")), _utc(item.get("publishedDatetime"))
    if not updated or updated <= published:
        return False
    try:
        from .. import db
        read = (json.loads(db.get_setting("fanbox_edits") or "{}") or {}).get(post)
        if not read:
            with db.connect() as con:
                saved = con.execute("SELECT MIN(created) FROM files WHERE remote_key GLOB ?", ("fanbox:%s:*" % post,)).fetchone()[0]
            read = saved.replace(" ", "T") + "Z" if saved else ""
    except (ValueError, TypeError, AttributeError):
        return False
    return updated if read and updated > read else False


def _read_edit(post, updated):
    """An edited post read again: its edit is not asked for twice (setting fanbox_edits, post -> the updatedDatetime that was read)."""
    from .. import db
    with _kept_mu:
        try:
            kept = json.loads(db.get_setting("fanbox_edits") or "{}")
        except (ValueError, TypeError):
            kept = {}
        kept = kept if isinstance(kept, dict) else {}
        kept[post] = updated
        db.set_setting("fanbox_edits", json.dumps(kept))


def unchanged(src):
    """A sweep's question before it reads a creator (sync.look): True when the feed of the newest posts of every creator the account supports -- one request for all of
    them, post.listSupporting -- reaches back past the source's last read and holds no post of this creator published or changed since. A creator the account does not
    support is not in that feed: it is read as ever, and so is every creator when the feed cannot be read or has a shape nothing here reads."""
    looked = (src["looked_at"] or "").replace(" ", "T") + "Z" if src["looked_at"] else ""
    creator = (_creator(src["url"]) or "").lower()
    fees = _plan_fees()
    if not (looked and creator and src["complete"] and fees and creator in fees):
        return False
    feed = _supporting()
    if not feed or not feed["oldest"] or feed["oldest"] > looked:
        return False                           # (the feed does not reach back to the last read: something may lie between)
    if any(max(published, updated) > looked for published, updated in feed["posts"].get(creator, ())):
        return False
    log.info("pixivFanbox %s: nothing in the supported creators' feed since its last read; not read", creator)
    return True


def _supporting():
    """{"oldest": the oldest post's time, "posts": {creator: [(published, updated), ...]}} of the feed of the supported creators' newest posts, kept FEED_KEPT per login; None
    when it cannot be read or an entry names no creator or time (the shape is the site's, written from other tools and not seen with a login)."""
    stamp = accounts.saved(KIND)
    with _feed_mu:
        if _feed["stamp"] == stamp and time.time() - _feed["at"] < FEED_KEPT:
            return _feed["posts"]
        feed = None
        try:
            with net.guess():                  # (a guess of ours: a 403 on it is no verdict on the login)
                body = net.get_json(API + "post.listSupporting", {"limit": 50}, headers={"Origin": HOME}).get("body")
            listed = next((body[k] for k in ("posts", "items") if isinstance(body.get(k), list)), None) if isinstance(body, dict) else body
            posts, times = {}, []
            for item in listed if isinstance(listed, list) else ():
                creator = str(item.get("creatorId") or "").lower() if isinstance(item, dict) else ""
                published = _utc(item.get("publishedDatetime")) if creator else ""
                if not published:
                    raise ValueError("an entry with no creator or time: %s" % _shape([item]))
                posts.setdefault(creator, []).append((published, _utc(item.get("updatedDatetime")) or published))
                times.append(published)
            feed = {"oldest": min(times), "posts": posts} if times else None
            if feed is None:
                log.info("pixivFanbox: post.listSupporting answered with %s, and no post could be read from it; every creator is read", _shape(body))
        except Exception as e:                 # noqa: BLE001
            log.info("pixivFanbox: the supported creators' feed could not be read (%s); every creator is read", net.reason(e))
        _feed.update(at=time.time(), stamp=stamp, posts=feed)
        return feed


def _post_files(info, item):
    """The files of a post as the dicts gallery-dl's listing prints (FIELDS), numbered as gallery-dl numbers them (cover, the pictures an old entry's html links, images, files:
    `num` is the key of a file with no id, and remote_key is forever), from post.info's answer: the images and files of a plain post; of an article those its blocks show, in
    their order (gallery-dl keeps no image a block does not show). Embedded videos of other sites are no files of FANBOX's, the cover is a cut of a picture of the post."""
    body = info.get("body") if isinstance(info.get("body"), dict) else {}
    post, user, date = str(info.get("id") or item.get("id")), str(info.get("creatorId") or item.get("creatorId") or ""), _utc(info.get("publishedDatetime") or item.get("publishedDatetime"))
    blocks = [b for b in body.get("blocks") or [] if isinstance(b, dict)]
    images = [i for i in body.get("images") or [] if isinstance(i, dict)]
    files = [f for f in body.get("files") or [] if isinstance(f, dict)]
    for maps, ask, into in ((body.get("imageMap"), "imageId", images), (body.get("fileMap"), "fileId", files)):
        if isinstance(maps, dict):
            into += [maps[k] for k in ([b[ask] for b in blocks if ask in b] if "blocks" in body else list(maps)) if isinstance(maps.get(k), dict)]
    page = body.get("html") if isinstance(body.get("html"), str) else ""
    linked = [{"originalUrl": _html.unescape(u)} for u in re.findall(r'href="([^"]*)"', page) if "fanbox.pixiv.net/images/entry" in u or "downloads.fanbox.cc" in u]
    linked += [{"originalUrl": _html.unescape(u)} for u in re.findall(r'data-src-original="([^"]*)"', page)]
    out, num = [], 1 if info.get("coverImageUrl") else 0
    for kind, items in (("image", linked + images), ("file", files)):
        for f in items:
            url = f.get("originalUrl") if kind == "image" else f.get("url")
            if not isinstance(url, str) or not url.startswith("https://"):
                continue
            stem, ext = os.path.splitext(urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1]))
            out.append({"url": url, "post": post, "num": num, "file": f.get("id"), "key": str(f.get("name") or stem) if kind == "file" else stem,
                        "ext": str(f.get("extension") or ext.lstrip(".")), "date": date, "user": user, "cover": False, "title": info.get("title"),
                        "w": f.get("width"), "h": f.get("height"), "locked": False, "fee": _int(info.get("feeRequired"))})
            num += 1
    return out


def _own_items(url, creator, limit, closed):
    """Sourcerer's own listing of a creator, newest first, in batches of the dicts gallery-dl's listing prints: the pages of post.paginateCreator, and post.info for the posts
    the library does not have (gallery-dl asked it for every post). A post the account's plan does not open (`isRestricted`, or dearer than `limit`) is left out without a
    request (closed: post -> fee), and so is one whose post.info comes without a body; a source that was read to its end stops at the first post it has saved
    (the early stop of sync._scan, which cannot see posts that are skipped here), but not at the creator's pinned post, which stands first whatever its date.
    An answer whose shape it does not read raises _Unfit, named by its kinds and field names (never a value): gallery-dl lists then."""
    complete = _is_complete(url)
    answer = _api("post.paginateCreator", {"creatorId": creator}).get("body")
    urls = answer.get("pageUrls") if isinstance(answer, dict) else answer
    if not isinstance(urls, list):
        raise _Unfit("pixivFanbox: post.paginateCreator answered with %s, and no list of pages could be read from it" % _shape(answer))
    for page_url in urls:
        net._stopped(HOME)
        body = _api(str(page_url)).get("body")
        listed = next((body[k] for k in ("posts", "items") if isinstance(body.get(k), list)), None) if isinstance(body, dict) else body
        if not isinstance(listed, list):
            raise _Unfit("pixivFanbox: a page of the creator's posts answered with %s, and no post could be read from it" % _shape(body))
        out, stop = [], False
        for item in listed:
            post = str(item.get("id") or "") if isinstance(item, dict) else ""
            if not post.isdigit():
                continue
            fee = _int(item.get("feeRequired"))
            if item.get("isRestricted") or (limit is not None and fee > limit):
                closed[post] = fee
                continue
            edit = _edited(post, item) if _saved(post) else None
            if edit is False:
                if complete and not item.get("isPinned"):
                    stop = True
                    break
                continue
            if edit:
                log.info("pixivFanbox %s: post %s was edited since its files were saved; it is read again", creator, post)
            try:
                got = _api("post.info", {"postId": post}).get("body")
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    log.info("pixivFanbox %s: post %s is listed but gone (404)", creator, post)
                    continue
                raise
            info = got.get("post") if isinstance(got, dict) and isinstance(got.get("post"), dict) else got
            if not isinstance(info, dict) or "body" not in info:
                raise _Unfit("pixivFanbox: post.info answered with %s, and no post could be read from it" % _shape(got))
            if info.get("body") is None:       # (the list called it open, the account may not read it after all: told with the closed ones)
                closed[post] = fee
                continue
            out += _post_files(info, item)
            if edit:
                _read_edit(post, edit)
        if out:
            yield out
        if stop:
            return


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
