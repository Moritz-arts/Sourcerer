"""The program's own checks: what the code promises, against made-up sites, on a copy of the program (so no Userdata is written into the repository).

    python .github/checks.py          (needs: pip install flask requests pillow gallery-dl)

Run by .github/workflows/checks.yml on every pull request, and by hand before pushing a change to what is checked here:

* a XenForo forum without the Media Gallery, whose attachment numbers differ from their data ids: the viewer and a sync get the attachment the
  post's page names, a guess is checked against the file's md5, nothing wrong is shown, cached or saved (sources/xenforo.py: resolve);
* a forum's attachment browser with more than one page: asked for page 2 in the form the forum pages by (its own links, `page-N` or `?page=N`, behind `index.php?` too), the end of the
  walk in the log, a walk that never got past page 1 although the forum names more pages is an error, and sources complete with one page are walked again once (xenforo.py:
  _attachment_pages, _pager; db.py: forum_pages_v1);
* a media gallery's tiles: the small picture of each, not an avatar, not another picture's (gdl_run.py: tile_thumb);
* the speed choice: the table, the pace of a login's files and pages, the lanes' concurrency, what an old settings table becomes, the settings API (net.py,
  db.py, server.py);
* the sliders under the levels and the daily limits (net.py: clean_tune, _row, day_limit, server.py: /api/speed);
* what a refused file does to a site (net.py: _refusal): one file is one refusal and it takes eight different ones in a row, a refused page or list still
  takes three;
* a site whose server is down answers 502 / 504: two in a row and it rests (a few minutes, twice as long each time it is still down, no careful lane afterwards), nobody waits out
  its Retry-After with the site's lane held; a blip is retried; the day's tally of a forum behind index.php? names the route (net.py: gateway, _endpoint);
* file downloads stop at 85 % of a site's day budget and leave the rest to Browse: refused without pausing the site, said once a day, never for a picture somebody saves from Browse
  (net.py: _keep_for_browse);
* what a card already has (sync.py: _saved_keys): asked for by name, a file whose folder was deleted is fetched again, one missing from a folder that is
  still there stays deleted, a sweep and an offline library fetch nothing again; a saved file gets its post's date, and where the site gave none the
  listing's order among the posts around it (a cut-off run carries on below what it saved, a file fetched again gets its old time), the images of one post
  apart; restamp and "Put files in upload order" (sync._stamp, _timeline, _ordered, restamp);
* files with a login go several at once, a new one started every `files` seconds (net.py: _Polite bulk lane, login_files), one at a time on a site that said a word;
* a sync that was stopped (the connection dropped, Cancel, a crash) is carried on: what was saved stays, the source is walked again, a dropped connection is not counted against
  a file, a cut-off file is no file, leftover .part files are cleaned; the automatic sync queues the cards with auto-download and is due after Sourcerer was closed
  for days (sync.py: _sync_artist, _fetch, _auto_due, enqueue);
* a file whose connection drops is carried on from the byte it stopped at, and only when the site says it is still the same file (net.py: _stream, _rest_of);
* the apps fetch a newer gallery-dl than the one they were built with (sources/_gdl.py: _fetch_newest, _newer; gdl_run.py: probe): checked, tried out, and only then used;
* a full disk is not the files' fault: no site is asked for a file there is no room for, the rest of the sync waits, nothing is counted towards giving up; one file
  too big for what is left does not stop the others (net.py: _room, no_room; sync.py: _fetch);
* file names (sync.py: naming, _final_path, _local_names): the site's own name or a number, the artist or the date in front of it or behind it; the old settings move over;
* numbered names count from the oldest file up: a run reads the whole list of what is new first (not streamed), numbers it oldest first -- the posts in the order they were made, the images of a post in its own
  order --, goes on from the last number, and a capped sweep takes the oldest (sync.py: _by_age, _numbers, _hold_rest);
* Automatic refresh (Settings > Auto-download: off, 3 / 6 / 8 / 12 hours, a day, a week; eight by default) is the one time that says how long a sweep leaves a source
  alone (sync.py: _cooling) and how long an artist opened on its own is shown from its snapshot (gallery.py: fresh_artist); a card asked for by name is never held back;
* there is no Refresh all: /api/sync wants an artist, the accounts every login follows are asked from Manage Accounts (server.py: refresh_follows -> follows.look_async);
* starting with Windows in the background (autostart.py, server.focus, desktop._staying, _announce), and its icon in the notification area (tray.py, server.tray_follow);
* nothing reads a card made from a login's follows in the background: a sweep takes the cards with auto-download only (sync.enqueue), and the first look of a new card waits for somebody to open it;
* gallery.picture for a site with no resolver (the booru-like case the forum fix must not change).
* a forum's videos, animated WebPs and crops (xenforo._media, net.fetch_picture / sniff, gallery.picture, server.py): the type comes from the extension and
  from the file's first bytes when the server says only octet-stream, a clip is held to a larger limit than a picture and kept apart in memory, a video with
  no poster has no tile picture, a clip is served in ranges (206), the whole picture of a cropped tile is the original.

A failing check starts with FAIL and makes the exit code 1.
"""
import copy
import hashlib
import http.server
import io
import json
import pathlib
import re
import shutil
import socketserver
import sys
import tempfile
import threading
import time
import types

REPO = pathlib.Path(__file__).resolve().parents[1]
WORK = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-checks-"))
shutil.copytree(REPO / "Sourcerer_files" / "sourcerer", WORK / "Sourcerer_files" / "sourcerer", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(REPO / "Sourcerer_files" / "static", WORK / "Sourcerer_files" / "static")
shutil.copy(REPO / "Sourcerer_files" / "VERSION", WORK / "Sourcerer_files" / "VERSION")
sys.path.insert(0, str(WORK / "Sourcerer_files"))

from PIL import Image                                                        # noqa: E402

from sourcerer import db, gallery, gdl_run, net, server                      # noqa: E402
from sourcerer.sources import Media, kinds, mastodon, poipiku, xenforo                                 # noqa: E402

FAILS = []


def check(ok, text, extra=None):
    print(("ok    " if ok else "FAIL  ") + text + ("" if ok else "   <- %r" % (extra,)), flush=True)
    if not ok:
        FAILS.append(text)


def jpeg(color, size):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG", quality=90)
    return out.getvalue()


def serve(handler):
    class Threaded(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
    srv = Threaded(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % srv.server_address[1]


db.init()
# Every guard is off by default (v0.91); the checks of the guards' behaviour run with all of them on, as the program did before, and `guard_checks` looks at each one on and off.
db.set_setting("day_limits", "1")
db.set_setting("guards", json.dumps([k for k in net._GUARD_KEYS if k != "day_limits"]))
net.apply_settings()
net._store = lambda key: None            # (the day's tally and rests are kept in the database: not for these checks)
net._flush = lambda: None


# ---- a forum without the Media Gallery: attachment ids are not data ids ----------------------------------------------------------------------

ORIG = {9001: (101, "a.jpg", jpeg((220, 30, 30), (640, 480))), 9002: (102, "b.jpg", jpeg((30, 200, 30), (640, 480))),
        9003: (103, "c.jpg", jpeg((30, 30, 220), (640, 480)))}                    # attachment id -> (data id, file name, the file)
STRANGERS = {101: jpeg((230, 230, 20), (640, 480)), 102: jpeg((20, 230, 230), (640, 480)), 103: jpeg((230, 20, 230), (640, 480))}   # what a data id is as an attachment id
MD5 = {a: hashlib.md5(v[2]).hexdigest() for a, v in ORIG.items()}
THUMBS = {v[0]: jpeg(c, (64, 48)) for v, c in zip(ORIG.values(), [(220, 30, 30), (30, 200, 30), (30, 30, 220)])}
POST_OF = {9001: 501, 9002: 501, 9003: 502}
MODE = {"anchors": True, "same_ids": False, "inline501": False, "hits": []}


def small(att):
    data, _name, _orig = ORIG[att]
    return "/data/attachments/%d/%d-%s.jpg" % (data // 1000, data, MD5[att])


def thread_page():
    def post(pid, atts, inline=()):
        out = '<span class="u-anchorTarget" id="post-%d"></span><article class="message" id="js-post-%d"><time datetime="2024-0%d-01T10:00:00+0000">x</time>' % (pid, pid, pid - 500)
        for a in atts if MODE["anchors"] else ():
            out += ('<li class="file"><a class="file-preview js-lbImage" href="/attachments/%s.%d/" target="_blank">\n<img src="%s" alt="%s"></a></li>'
                    % (ORIG[a][1].replace(".", "-"), a, small(a), ORIG[a][1]))
        for a in inline:
            out += ('<div class="bbImageWrapper js-lbImage" data-src="/attachments/%s.%d/"><img src="/attachments/%s.%d/" alt="%s" class="bbImage"></div>'
                    % (ORIG[a][1].replace(".", "-"), a, ORIG[a][1].replace(".", "-"), a, ORIG[a][1]))
        return out + "</article>"
    first = post(501, [], inline=[9001, 9002]) if MODE["inline501"] else post(501, [9001, 9002])      # (inline: no tile names the data, only the picture's name does)
    return "<html><body>" + first + post(502, [], inline=[9003]) + "</body></html>"


class Forum(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype="text/html", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path
        MODE["hits"].append(path)
        if path.startswith("/index.php?media/"):
            return self.reply(404, b"no gallery here")
        if re.match(r"/members/tester\.12/attachment-browser/(page-\d+/)?$", path):
            tiles = "".join('<a href="/posts/%d/"><img src="%s" alt="%s"></a>\n' % (POST_OF[a], small(a), ORIG[a][1]) for a in (9003, 9002, 9001))
            return self.reply(200, ("<html><body>%s</body></html>" % tiles if "page-" not in path else "<html></html>").encode())
        m = re.match(r"/posts/(\d+)/$", path)
        if m:
            return self.reply(303, b"", headers=[("Location", "/threads/art.7/post-%s" % m.group(1))])
        if path.startswith("/threads/art.7/"):
            return self.reply(200, thread_page().encode())
        m = re.match(r"/attachments/(?:[^/]*\.)?(\d+)/?$", path)
        if m:
            a = int(m.group(1))
            if MODE["same_ids"]:                                  # a forum whose numbers agree: the data id IS the attachment id
                for data, _n, orig in ORIG.values():
                    if data == a:
                        return self.reply(200, orig, "image/jpeg")
            if a in ORIG:
                return self.reply(200, ORIG[a][2], "image/jpeg")
            if a in STRANGERS:
                return self.reply(200, STRANGERS[a], "image/jpeg")
            return self.reply(404, b"gone")
        m = re.match(r"/data/attachments/\d+/(\d+)-[0-9a-f]+\.jpg$", path)
        if m and int(m.group(1)) in THUMBS:
            return self.reply(200, THUMBS[int(m.group(1))], "image/jpeg")
        self.reply(404, b"?")


def forum_checks():
    base = serve(Forum)

    def forget():
        xenforo._attachments.clear()
        xenforo._unsettled.clear()
        xenforo._read_posts.clear()
        gallery._cache.clear()
        MODE["hits"].clear()

    forget()
    xenforo._gallery_route.clear()
    items = [m for page in xenforo.pages(base + "/members/tester.12/") for m in page]
    check(len(items) == 3, "an attachment browser's three tiles are three items", len(items))
    by_data = {m.remote_key.rpartition(":a")[2]: m for m in items}
    check(set(by_data) == {"101", "102", "103"}, "keyed by the data id, as they always were (remote_key is forever)", sorted(by_data))
    a = by_data["101"]
    check(a.url.endswith("/attachments/101/"), "the listed address is the data id as an attachment id (the wrong one)", a.url)

    url, test = xenforo.resolve(a)                                 # the post's page names the attachment
    check(url.endswith("/attachments/a-jpg.9001/") and test is None, "resolve gives the attachment's own address", (url, test))
    check(net.fetch_picture(url)[1] == ORIG[9001][2], "and it serves the right file")
    check(net.fetch_picture(a.url)[1] != ORIG[9001][2], "the old address served another member's file (the bug)")
    check(xenforo.resolve(by_data["102"])[0].endswith("/attachments/b-jpg.9002/") and len([h for h in MODE["hits"] if h.startswith("/threads/")]) == 1,
          "the post's other attachment comes from the same page")

    forget()                                                       # a sync resolves many files at once: one read of a post's page answers them all
    answers = []
    start = threading.Barrier(len(items))

    def ask(m):
        start.wait()
        answers.append(xenforo.resolve(m)[0])
    workers = [threading.Thread(target=ask, args=(m,)) for m in items]
    [w.start() for w in workers]
    [w.join() for w in workers]
    pages = [h for h in MODE["hits"] if h.startswith(("/threads/", "/posts/"))]
    check(len(answers) == 3 and 1 <= len([h for h in pages if h.startswith("/threads/")]) <= 2,
          "files asked for at once cost a read of a page for all of them (three files, two posts), not one each", pages)
    forget()
    MODE["inline501"] = True                                       # two pictures shown inline in one post: the one read names both (by their names), the second is no guess
    got = [xenforo.resolve(by_data[k])[0] for k in ("101", "102")]
    MODE["inline501"] = False
    check(got[0].endswith("/attachments/a-jpg.9001/") and got[1].endswith("/attachments/b-jpg.9002/")
          and len([h for h in MODE["hits"] if h.startswith("/threads/")]) == 1, "two inline pictures of a post are both named by one read of its page", got)
    forget()
    MODE["anchors"] = False                                        # a page that does not name them: the post is read once, not once per attachment
    for m in (by_data["101"], by_data["102"]):
        try:
            xenforo.resolve(m)
        except Exception:
            pass
    check(len([h for h in MODE["hits"] if h.startswith("/threads/")]) == 1, "a post whose page names nothing is not read again for its next attachment",
          [h for h in MODE["hits"] if h.startswith("/threads/")])
    MODE["anchors"] = True
    forget()

    order = {m.remote_key.rpartition(":a")[2]: i for i, m in enumerate(items)}       # the gallery's large view, mid and grid picture
    gallery._galleries["forum"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=xenforo), m) for m in items], seen=0)
    check(gallery.picture("forum", order["101"], "large")[1] == ORIG[9001][2], "gallery.picture(large) is the right file")
    check(gallery.picture("forum", order["101"], "mid")[1] == ORIG[9001][2], "gallery.picture(mid) is the right file")
    check(gallery.picture("forum", order["101"], "thumb")[1] == THUMBS[101], "gallery.picture(thumb) is the forum's small copy")

    MODE["anchors"] = False                                        # a page that names nothing: the data id is tried, and refused when it is another file
    forget()
    got = xenforo.resolve(by_data["101"])
    check(got[1] is not None and got[0].endswith("/attachments/101/"), "no anchor and an md5 in the small copy: the data id, with a check", got)
    try:
        gallery.picture("forum", order["101"], "large")
        shown = "shown"
    except Exception as e:
        shown = str(e)
    check("another file" in shown, "the check refuses another member's file in the viewer", shown)
    check(not any(str(k[0]).endswith("/attachments/101/") for k in gallery._cache), "and nothing wrong is kept for a download to find")
    MODE["hits"].clear()
    for _ in range(3):
        try:
            gallery.picture("forum", order["101"], "large")
        except Exception:
            pass
    fetched = [h for h in MODE["hits"] if h.startswith(("/attachments/", "/threads/"))]
    check(len([h for h in fetched if h.startswith("/attachments/")]) == 0 and len([h for h in fetched if h.startswith("/threads/")]) == 0,
          "a viewer opened again does not fetch the wrong original or the page again", fetched)
    forget()
    gallery._cache[(base + "/attachments/101/", "")] = ("image/jpeg", STRANGERS[101])     # the guessed address, kept for another item it was right for
    try:
        gallery.picture("forum", order["101"], "large")
        shown = "shown"
    except Exception as e:
        shown = str(e)
    check("another file" in shown, "a picture kept by its address for another item is checked for this one too (the cache is every gallery's)", shown)
    forget()
    got = xenforo.resolve(by_data["103"])                          # a picture shown inline at full size: found by its name in its own post
    check(got[0].endswith("/attachments/c-jpg.9003/") and got[1] is None, "an inline picture is found by its name in its own post", got)

    forget()                                                       # a page that names an attachment on another host: never gone to
    real = thread_page
    globals()["thread_page"] = lambda: real().replace('href="/attachments/a-jpg.9001/"', 'href="http://169.254.169.254/attachments/a-jpg.9001/"')
    try:
        got = xenforo.resolve(a)
    finally:
        globals()["thread_page"] = real
    check(got[0].startswith(base) and got[1] is not None, "an address on another host is not followed (the data id is tried, with its check)", got)

    MODE["same_ids"] = True                                        # a forum whose numbers agree still works: the md5 passes
    forget()
    check(gallery.picture("forum", order["101"], "large")[1] == ORIG[9001][2], "equal numbers and no anchors: the data id's file passes its md5")
    MODE["same_ids"] = False
    MODE["anchors"] = True

    forget()                                                       # a download, sync's way
    folder = pathlib.Path(tempfile.mkdtemp(dir=WORK))
    url, test = xenforo.resolve(a)
    part, _sha, _ext, _name = net.download(url, folder)
    check(part.read_bytes() == ORIG[9001][2], "a download saves the right file")
    MODE["anchors"] = False
    forget()
    url, test = xenforo.resolve(a)
    part, _sha, _ext, _name = net.download(url, folder)
    try:
        test(part)
        verdict = "accepted"
    except RuntimeError:
        verdict = "refused"
    check(verdict == "refused", "a download of another member's file is refused by its check")
    MODE["anchors"] = True


# ---- a forum's attachment browser with more than one page: how it is paged is not known beforehand ------------------------------------------------

PAGED = {"pages": 3, "per": 4, "form": "path", "other": "repeat", "pager": False, "hits": []}


class PagedForum(http.server.BaseHTTPRequestHandler):
    """A forum without the Media Gallery whose attachment browser (member tester.12) has PAGED["pages"] pages of PAGED["per"] files. It pages one way only,
    PAGED["form"] -- "path" (`page-N`), "query" (`?page=N`, `&page=N` behind index.php?) or "none" -- and answers the other the way PAGED["other"] says: the first page
    again ("repeat") or a 404. Past the end it answers with the last page, as a real forum does; with PAGED["pager"] its pages link to each other the way it pages."""
    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype="text/html"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def tile(self, g):
        data = 5000 + g
        return '<a href="/posts/%d/"><img src="/data/attachments/%d/%d-%032x.jpg" alt="p%d.jpg"></a>\n' % (9000 - g, data // 1000, data, data, g)

    def do_GET(self):
        PAGED["hits"].append(self.path)
        if self.path.startswith("/index.php?media/"):
            return self.reply(404, b"no gallery here")
        m = re.match(r"^(/index\.php\?|/)members/tester\.12/attachment-browser/(.*)$", self.path)
        if not m:
            return self.reply(404, b"?")
        indexphp, tail = m.group(1) != "/", m.group(2).replace("&amp;", "&")
        number, form = 1, None
        for pattern, kind in ((r"page-(\d+)$", "path"), (r"(?:\?|&)page=(\d+)$", "query")):
            found = re.match(pattern, tail)
            if found:
                number, form = int(found.group(1)), kind
        if tail and not form:
            return self.reply(404, b"?")
        if form and form != PAGED["form"]:
            if PAGED["other"] == "404":
                return self.reply(404, b"no such page")
            number = 1                                              # a form it does not know: the first page again
        number = min(number, PAGED["pages"])                         # past the end: the last page
        per = PAGED["per"]
        links = ""
        if PAGED["pager"]:                                           # (a forum that pages no way still links as if it did)
            for n in range(2, PAGED.get("claim", PAGED["pages"]) + 1):
                if PAGED["form"] in ("path", "none"):
                    href = "/%smembers/tester.12/attachment-browser/page-%d" % ("index.php?" if indexphp else "", n)
                else:
                    href = "/members/tester.12/attachment-browser/?page=%d" % n if not indexphp else "/index.php?members/tester.12/attachment-browser/&amp;page=%d" % n
                links += '<li class="pageNav-page"><a href="%s">%d</a></li>' % (href, n)
        body = "".join(self.tile((number - 1) * per + i) for i in range(per))
        if PAGED.get("more"):                                        # a "load more" link of some other kind
            body += '<a href="/members/tester.12/attachment-browser/?before=%d">More</a>' % (5000 + number * per)
        self.reply(200, ("<html><head><link rel=\"stylesheet\" href=\"/css.php?css=public\"></head><body>%s<ul class=\"pageNav-main\">%s</ul></body></html>"
                         % (body, links)).encode())


def forum_paging_checks():
    """2026-11-29: "it fetched about 20 files from a forum whose attachment browser has over 200". Sourcerer asked for page 2 as `page-2` (`&page=2` behind index.php?);
    a forum that pages another way answered with the first page again, which read as the end of the list -- and the source was then complete with one page. The form the
    forum's own links use is taken, the other form is asked once when page 2 brings nothing before a form was proved, and a walk that ends before a page its links name
    is an error, never "complete"."""
    import logging
    base = serve(PagedForum)
    records = []

    class Catch(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())
    catch = Catch()
    xenforo.log.addHandler(catch)
    old_level = xenforo.log.level
    xenforo.log.setLevel(logging.INFO)

    def walk(member_url, **mode):
        PAGED.pop("claim", None)
        PAGED.update({"pages": 3, "per": 4, "form": "path", "other": "repeat", "pager": False, "more": False}, **mode)
        PAGED["hits"].clear()
        records.clear()
        xenforo._gallery_route.clear()
        xenforo._page_style.clear()
        got, error = [], None
        try:
            for page in xenforo.pages(member_url):
                got += page
        except RuntimeError as e:
            error = str(e)
        return got, error, [h for h in PAGED["hits"] if "attachment-browser" in h]
    try:
        friendly, indexphp = base + "/members/tester.12/", base + "/index.php?members/tester.12/"
        got, error, hits = walk(friendly)
        check(len(got) == 12 and len({m.remote_key for m in got}) == 12 and error is None, "a forum paged by page-N: all twelve files of three pages", (len(got), error))
        check(xenforo._page_style.get(xenforo._host(friendly)) == "path" and not [h for h in hits if "page=" in h], "... asked the usual way only, and the way that worked is remembered", (hits, xenforo._page_style))
        check(any("12 files on 3 pages" in r for r in records), "... and the log says how the walk ended", records)

        got, error, hits = walk(friendly, form="query")                      # the forum answers page-2 with the first page again
        check(len(got) == 12 and error is None, "a forum paged by ?page=N, asked page-2 first: the first page again is no end, the other form finds the rest (it was 4 of 12)", (len(got), error, hits))
        check(xenforo._page_style.get(xenforo._host(friendly)) == "query" and any("paged by ?page=N" in r for r in records), "... and what worked is remembered and logged", (xenforo._page_style, records))
        got, error, hits = walk(friendly, form="query", other="404")         # ... or with a 404
        check(len(got) == 12 and error is None, "the same with a 404 for page-2", (len(got), error, hits))
        got, error, hits = walk(indexphp, form="path")                       # index.php?: &page=2 is the usual form there
        check(len(got) == 12 and error is None, "behind index.php? the other way round: a forum that pages by page-N is found too", (len(got), error, hits))

        got, error, hits = walk(friendly, form="query", pager=True)          # the forum's own links say how it pages
        check(len(got) == 12 and error is None and not [h for h in hits if "page-" in h], "a page that links to the others by ?page=N: that form is asked at once, page-2 never", (len(got), hits))
        got, error, hits = walk(indexphp, form="query", pager=True)
        check(len(got) == 12 and error is None and len(hits) == 4, "... also behind index.php? (&amp; in the links)", (len(got), hits))

        # what an earlier walk of the forum found to work is the first thing asked
        xenforo._page_style[xenforo._host(friendly)] = "query"
        PAGED.update({"pages": 1, "form": "query", "other": "repeat", "pager": False})
        PAGED["hits"].clear()
        got = [m for page in xenforo.pages(friendly) for m in page]
        hits = [h for h in PAGED["hits"] if "attachment-browser" in h]
        check(len(got) == 4 and len(hits) == 2 and hits[1].endswith("?page=2"), "a member with one page, on a forum known to page by ?page=N: two requests, no second form tried", hits)

        # nothing to be found: the forum names pages and pages none of them -- not the end, and not "complete"
        got, error, hits = walk(friendly, form="none", pager=True)
        check(len(got) == 4 and error and "name 3 pages" in error and "ended after 1" in error, "a forum whose pages answer the first page for every form, with links to three: an error, not the end", (len(got), error))
        # a pager that counts more pages than the browser serves, once the way of asking has worked: the forum's own count -- a warning in the log, the end of the list
        got, error, hits = walk(friendly, pages=2, form="path", pager=True, claim=5)
        check(len(got) == 8 and error is None and any("name 5 pages" in r and "ended after 2" in r for r in records), "a pager that names five pages of a browser that has two: the end, with a line in the log", (len(got), error, records))
        # a member with one page and no links: the end, said without alarm, at the price of the other form asked once
        got, error, hits = walk(friendly, pages=1)
        check(len(got) == 4 and error is None and len(hits) == 3, "a member with one page: the end, three requests (page 2 and its other form are asked once)", (len(got), error, hits))
        got, error, hits = walk(friendly, pages=1, per=0)
        check(got == [] and error is None and len(hits) == 1, "a member with nothing: one request", (got, hits))
        # a forum that pages some way nobody has seen (a "load more" link): one page of a good many files says how its links look, so the next change can be made from the log
        got, error, hits = walk(friendly, pages=1, per=12, more=True)
        check(len(got) == 12 and error is None and any("1 page" in r and "its links to itself: /members/tester.N/attachment-browser/?before=N" in r for r in records),
              "one page of twelve files and a link that is none of the known forms: the log shows the link's shape", records)
        got, error, hits = walk(friendly, pages=1, per=4, more=True)
        check(not [r for r in records if "its links to itself" in r], "... a short page says nothing of it", records)
    finally:
        xenforo.log.removeHandler(catch)
        xenforo.log.setLevel(old_level)
        xenforo._page_style.clear()
        xenforo._gallery_route.clear()

    # sources whose files came from an attachment browser were complete with one page: walked to the end again, once
    with db.connect() as con:
        con.execute("DELETE FROM settings WHERE key = 'forum_pages_v1'")
        con.execute("INSERT INTO artists (id, name) VALUES (950, 'Paged A')")
        for sid, kind, complete, key in ((951, "xenforo", 1, "xenforo:forum.test:a5001"), (952, "xenforo", 1, "xenforo:forum.test:77"),
                                         (953, "pixiv", 1, "pixiv:1_p0"), (954, "xenforo", 0, "xenforo:forum.test:a5002")):
            con.execute("INSERT INTO sources (id, artist_id, url, kind, complete) VALUES (?, 950, ?, ?, ?)", (sid, "https://forum.test/%d" % sid, kind, complete))
            con.execute("INSERT INTO files (artist_id, source_id, remote_key) VALUES (950, ?, ?)", (sid, key))
    db.init()
    with db.connect() as con:
        state = {r[0]: r[1] for r in con.execute("SELECT id, complete FROM sources WHERE id BETWEEN 951 AND 954")}
        con.execute("UPDATE sources SET complete = 1 WHERE id = 951")
    db.init()
    with db.connect() as con:
        again = con.execute("SELECT complete FROM sources WHERE id = 951").fetchone()[0]
        con.execute("DELETE FROM artists WHERE id = 950")
    check(state == {951: 0, 952: 1, 953: 1, 954: 0}, "a complete forum source with files from an attachment browser is walked again, a gallery's and another site's stay complete", state)
    check(again == 1, "... once: a second start leaves what the new walk settled", again)


# ---- a media gallery's tiles ------------------------------------------------------------------------------------------------------------------

def tile_checks():
    page = '''<div class="itemList">
<div class="itemList-item js-inlineModContainer" data-author="x">
  <a href="/media/first-one.123/"><span class="xfmgThumbnail"><img class="xfmgThumbnail-image" src="/data/xfmg/thumbnail/0/123-aaaa.jpg" alt="first"></span></a>
  <div><span class="avatar"><img src="/data/avatars/s/0/12.jpg"></span><time class="u-dt" datetime="2024-05-01T12:00:00+0000">May 1</time></div>
</div>
<div class="itemList-item js-inlineModContainer" data-author="y">
  <div><span class="avatar avatar--s"><img src="/data/avatars/s/0/13.jpg" class="avatar-u13-s"></span></div>
  <a href="/media/second.124/"><img class="lazyload" data-src="/data/xfmg/thumbnail/0/124-bbbb.jpg" src="data:image/gif;base64,R0lGOD"></a>
  <time datetime="2024-05-02T12:00:00+0000">May 2</time>
</div>
<div class="itemList-item js-inlineModContainer" data-author="z"><a href="/media/third.125/">no picture here</a></div>
</div><footer><time datetime="2030-01-01T00:00:00+0000"></time><img src="/styles/logo.png"></footer>'''
    dates, thumbs = {}, {}
    gdl_run.tile_dates(page, dates, thumbs)
    check(thumbs.get("first-one.123") == "/data/xfmg/thumbnail/0/123-aaaa.jpg", "a tile's picture, not the avatar after it", thumbs)
    check(thumbs.get("second.124") == "/data/xfmg/thumbnail/0/124-bbbb.jpg", "a lazy-loading tile: data-src, the avatar before it skipped", thumbs)
    check(len(thumbs) == 2 and "third.125" not in dates, "a tile with no picture gives none; the footer's logo is nobody's", (thumbs, dates))
    check(dates.get("first-one.123", "").startswith("2024-05-01") and dates.get("second.124", "").startswith("2024-05-02"), "the dates are still read", dates)
    plain = {}
    gdl_run.tile_dates(page, plain)
    check(len(plain) == 2, "without thumbs it is as it was")
    f = {"id": "123", "thumb": "/data/xfmg/thumbnail/0/123-aaaa.jpg"}
    check(xenforo._tile_thumb("https://forum.example", f) == "https://forum.example/data/xfmg/thumbnail/0/123-aaaa.jpg", "an address on the forum")
    check(xenforo._tile_thumb("https://forum.example", {"id": "124", "thumb": "/data/avatars/s/0/13.jpg"}) == "", "an avatar is not the picture's own")
    check(xenforo._tile_thumb("https://forum.example", {"id": "12", "thumb": "/data/xfmg/thumbnail/0/123-aaaa.jpg"}) == "", "another id's picture is not this one's (12 is not 123)")
    check(xenforo._tile_thumb("https://forum.example", {"id": "123", "thumb": None}) == "", "null: none")
    check(xenforo._tile_thumb("https://forum.example", {"id": "123", "thumb": "http://127.0.0.1/x/123-a.jpg"}) == "", "a page never sends Sourcerer into the machine")


# ---- the speed choice -------------------------------------------------------------------------------------------------------------------------

def speed_checks():
    need = {"parallel", "per_host", "pause", "gap", "pace", "files", "login_files", "every", "rest", "look", "preview", "browse"}
    check(set(net.PROFILES) == {"careful", "normal", "fast"} and all(set(p) == need for p in net.PROFILES.values()), "three levels, each says everything")
    n = net.PROFILES["normal"]
    check((n["parallel"], n["per_host"], n["pause"], n["gap"]) == (24, 32, 0.1, (3, 15)), "normal is what the settings were (24 at once, 32 per site, 0.1 s, a gap of 3-15 s)")
    net.configure(speed="nonsense")
    check(net.profile() is net.PROFILES["normal"], "an unknown word changes nothing")

    site_url = "https://forum.example/attachments/1/"
    site = net.site_of(site_url)
    net._state["unfriendly"], net._state["paused"], net._state["spent"] = {}, {}, {}
    net.configure(speed="careful")
    check(net._rhythm(site_url, True)[0] == 2.0, "careful files: LOGIN_PACE")
    net.configure(speed="normal")
    got = net._rhythm(site_url, True)
    check(got[0] == 0.2 and got[1] == (150, 300) and got[2] == (6, 20), "normal files: a new one every 0.2 s, a rest of 6-20 s every 150-300", got)
    check(net._rhythm(site_url, False)[0] == 2.0, "a page keeps LOGIN_PACE whatever is chosen")
    net.configure(speed="fast")
    got = net._rhythm(site_url, True)
    check(got[0] == 0.1 and got[1] is None, "fast files: a new one every 0.1 s, no rest", got)
    net._state["unfriendly"][site] = time.time() + 3600
    got = net._rhythm(site_url, True)
    check(got[0] == 2.0 and got[1] == (20, 40), "a site that said a word is read carefully even under fast", got)
    net._state["unfriendly"].clear()
    net._fast.add(site)
    net.configure(speed="careful")
    check(net._rhythm(site_url, True)[0] == 1.0, "careful keeps what a quiet forum has earned")
    net.configure(speed="careful", tune={"files": 3.0})
    check(net._rhythm(site_url, True)[0] == 3.0, "a files slider the user moved rules a quiet forum too")
    net.configure(speed="careful", tune={})
    net._fast.clear()

    saved, jitter, pace = copy.deepcopy(net.PROFILES), net.JITTER, net.LOGIN_PACE           # the lanes in time: seconds shrunk tenfold, the ratios are the point
    for p in net.PROFILES.values():
        for k in ("pause", "pace", "files", "look"):
            p[k] /= 10
        p["preview"], p["browse"] = (p["preview"][0], p["preview"][1] / 10), (p["browse"][0], p["browse"][1] / 10)
    net.JITTER, net.LOGIN_PACE = (1.0, 1.0), 0.2

    def lane(url, n, hold, **kw):
        login, starts, live, peak, lock = kw.pop("login", True), [], [0], [0], threading.Lock()
        t0 = time.monotonic()

        def one():
            with net._Polite(url, login, **kw):
                with lock:
                    starts.append(time.monotonic() - t0)
                    live[0] += 1
                    peak[0] = max(peak[0], live[0])
                time.sleep(hold)
                with lock:
                    live[0] -= 1
        threads = [threading.Thread(target=one) for _ in range(n)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        return sorted(starts), peak[0]

    def fresh(name):
        net._hosts.clear()
        net.configure(speed=name)

    try:
        fresh("normal")
        starts, peak = lane(site_url, 16, 0.3, browse=True)
        check(peak == 12, "normal: pictures from a login site twelve at once (a browser asks for a page's pictures all at once)", (peak, starts[-1]))
        pause, net.PROFILES["normal"]["pause"] = net.PROFILES["normal"]["pause"], 1.0
        fresh("normal")
        starts, peak = lane(site_url, 6, 0.05, browse=True)
        net.PROFILES["normal"]["pause"] = pause
        check(starts[-1] < 0.5, "... and no pause between them: the level's pause between requests is not the pictures' (it held a grid to ten a second)", starts)
        fresh("careful")
        starts, peak = lane(site_url, 9, 0.3, browse=True)
        check(peak == 3, "careful: three at once", peak)
        fresh("normal")
        check(lane("https://cdn.example/a.jpg", 16, 0.3, login=False, preview=True)[1] == 12, "normal: pictures from a host with no login twelve at once")
        fresh("careful")
        check(lane("https://cdn.example/a.jpg", 12, 0.3, login=False, preview=True)[1] == 4, "careful: four at once (what it was)")
        net.HOSTS["downloads.fanbox.cc"] = (2, 0.05)
        fresh("fast")
        check(lane("https://downloads.fanbox.cc/images/a.jpg", 6, 0.4, browse=True)[1] == 2, "fast: Fanbox's file host keeps its own two at once")
        for name, at_once, apart in (("careful", 1, 0.2), ("normal", 4, 0.02), ("fast", 6, 0.01)):
            fresh(name)
            starts, peak = lane(site_url, 8, 0.15, bulk=True)
            gaps = [b - a for a, b in zip(starts, starts[1:])]
            check(peak == at_once and all(g >= apart - 0.01 for g in gaps),
                  "%s: files with a login %d at once, a new one at least %.2f s after the last START" % (name, at_once, apart), (peak, gaps))
        net.HOSTS["slow.example"] = (2, 0.06)                           # a host that keeps a pace three times the level's (0.02 s shrunk): its rests come after a third of the files
        fresh("normal")
        lane("https://slow.example/a.jpg", 1, 0.01, bulk=True)
        lane(site_url, 1, 0.01, bulk=True)
        own, quick = [e["break"] for k, e in net._hosts.items() if k[0] == "slow.example" and k[-1]], [e["break"] for k, e in net._hosts.items() if k[0] == "forum.example" and k[-1]]
        check(own and 50 <= own[0] <= 100 and quick and 150 <= quick[0] <= 300, "normal: a host with a slower pace of its own rests after fewer files, a free one after 150-300", (own, quick))
        fresh("normal")                                                  # v0.69 made files "several at once" and measured it on fast only: normal stayed at a file a second
        starts, peak = lane(site_url, 24, 0.02, bulk=True)
        mean = (starts[-1] - starts[0]) / (len(starts) - 1)
        check(mean <= 0.033, "normal: files with a login are not held to less than three a second (seconds shrunk tenfold)", (mean, peak))
        fresh("careful")
        starts, peak = lane(site_url, 4, 0.05, bulk=True)
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        check(peak == 1 and all(g >= 0.2 + 0.04 for g in gaps), "careful: one file at a time, the gap counted from the END of the last one", (peak, gaps))
        fresh("fast")
        lane(site_url, 1, 0.01, login=True)                              # (pages and lists keep the one-at-a-time lane of their own)
        starts, peak = lane(site_url, 4, 0.1)
        check(peak == 1, "fast: pages and lists with a login are still one at a time", peak)
        net._state["unfriendly"][site] = time.time() + 3600
        fresh("fast")
        starts, peak = lane(site_url, 4, 0.05, bulk=True)
        check(peak == 1, "a site that said a word is read one file at a time, whatever is chosen", peak)
        net._state["unfriendly"].clear()
        net.HOSTS["slow.example"] = (2, 0.05)
        fresh("fast")
        starts, peak = lane("https://slow.example/a.jpg", 6, 0.15, bulk=True)
        check(peak == 2, "a touchy host keeps its own two at once", peak)
        net.HOSTS["www.pixiv.net"] = (1, 1.5)
        for name in ("careful", "normal", "fast"):
            fresh(name)
            look = net.PROFILES[name]["look"]
            starts, _peak = lane("https://www.pixiv.net/ajax/x", 3, 0.02, first=True)
            gaps = [b - a for a, b in zip(starts, starts[1:])]
            check(all(look - 0.02 <= g <= look + 0.5 for g in gaps), "%s: a page somebody waits for goes every ~%.2f s (the profile's, not pixiv's own 1.5 s)" % (name, look), gaps)
    finally:
        net.PROFILES.clear()
        net.PROFILES.update(saved)
        net.JITTER, net.LOGIN_PACE = jitter, pace
        net._hosts.clear()
    net.configure(speed="normal")


# ---- a refused file is about that file, a refused page about the login ------------------------------------------------------------------------

def refusal_checks():
    """2026-11-03: three attachments of one post, behind a permission, answered 403 in a row and "it refused the login three times in a row"
    rested a forum for hours while the login worked."""
    class Refusing(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            number = self.path.rstrip("/").rpartition("/")[2]
            if self.path.startswith("/attachments/") and number.isdigit() and int(number) >= 100:
                body, code, kind = jpeg((10, 120, 10), (32, 24)), 200, "image/jpeg"
            elif self.path.startswith("/xf/"):                     # XenForo's own page, rendered by the application: this member may not view it
                body, code, kind = b'<html id="XF" lang="en-US" data-app="public" data-template="error"><head><title>Oops! We ran into some problems. | Forum</title></head><body>No permission</body></html>', 403, "text/html"
            else:                                                  # the forum's own error page, as a member without the permission sees it
                body, code, kind = b"<html><head><title>Oops! We ran into some problems. | Forum</title></head><body>No permission</body></html>", 403, "text/html"
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    base = serve(Refusing)
    site, folder = net.site_of(base), pathlib.Path(tempfile.mkdtemp(dir=WORK))
    saved = (copy.deepcopy(net.PROFILES), net.JITTER, net.LOGIN_PACE, net.accounts.headers_for)
    net.accounts.headers_for = lambda url, *args, **kwargs: {"Cookie": "session=made-up"}          # the made-up forum is a login's site
    net.JITTER, net.LOGIN_PACE = (1.0, 1.0), 0.0
    for p in net.PROFILES.values():
        p["files"], p["look"], p["pause"], p["pace"] = 0.0, 0.0, 0.0, 0.0

    def fresh():
        net._refused.clear()
        net._hosts.clear()
        net._state["paused"], net._state["unfriendly"] = {}, {}

    def asked(path, page=False):
        try:
            net.get_json(base + path) if page else net.download(base + path, folder)
        except Exception:
            return "refused"
        return "served"

    try:
        fresh()
        for _ in range(5):
            asked("/attachments/7/")
        check(net.paused(base) is None, "one refused file, asked again and again, is one refusal", net.paused(base))
        for n in range(1, 8):
            asked("/attachments/%d/" % n)
        check(net.paused(base) is None, "seven different refused files do not rest the site", net.paused(base))
        check(not net._stored("unfriendly").get(site), "a refused file is no word about how Sourcerer behaves", net._stored("unfriendly"))
        asked("/attachments/8/")
        got = net.paused(base)
        check(got is not None and "8 files in a row" in got[1], "the eighth different one does, and says what it was", got)
        net.lift(base)
        check(net.paused(base) is None, "a login saved anew ends it")

        fresh()
        for n in range(1, 4):
            asked("/attachments/%d/" % n)
        check(asked("/attachments/200/") == "served", "a file that comes through is served as before")
        for n in range(4, 11):
            asked("/attachments/%d/" % n)
        check(net.paused(base) is None, "a file that came through starts the count afresh", net.paused(base))

        fresh()
        for n in range(3):
            asked("/list/%d" % n, page=True)
        got = net.paused(base)
        check(got is not None and "the login three times" in got[1], "three refused pages still rest the site: that is the login's verdict", got)
        check(net._stored("unfriendly").get(site), "...and a refused page that is no forum's own page is a word: the careful lane")

        # v0.85: the forum's own "you may not view this" is about that page. One, read for a member's picture, put a whole forum on the careful lane for a day: its files
        # were read one at a time, eight seconds apart (the user's log of 2026-11-28)
        fresh()
        for n in range(5):
            asked("/xf/%d" % n, page=True)
        check(net.paused(base) is None and not net._stored("unfriendly").get(site),
              "a page the forum itself refuses (XenForo's own error page) rests nothing and puts the forum on no careful lane", (net.paused(base), net._stored("unfriendly")))
        for n in range(5, 9):
            asked("/xf/%d" % n, page=True)
        got = net.paused(base)
        check(got is not None and "8 files in a row" in got[1], "...eight different ones in a row still rest it (something is wrong with the login)", got)
        fresh()
        net.pause(base, 60, "today's 3000 " + net.BUDGET_REST)
        check(not net._stored("unfriendly").get(site), "the day's budget is Sourcerer's own limit, no word of the site's: tomorrow is not read carefully for it")
        net.pause(base, 60, "it asked Sourcerer to slow down")
        check(net._stored("unfriendly").get(site), "a rest the site began still is one")
        check(net.FRIENDLY_REST <= 6 * 3600, "a word is a reason for a few hours of care, not a day")
        # the stamps the old rules left are lifted once
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key = 'unfriendly_v2'")
            con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('unfriendly', ?)", (json.dumps({"forum.example": time.time() + 80000, "other.example": time.time() + 5}),))
        db.init()
        with db.connect() as con:
            left = json.loads(con.execute("SELECT value FROM settings WHERE key = 'unfriendly'").fetchone()[0])
            marked = con.execute("SELECT 1 FROM settings WHERE key = 'unfriendly_v2'").fetchone()
        check(left == {} and marked, "a day on the careful lane that an old rule stamped is lifted once", left)
    finally:
        net.PROFILES.clear()
        net.PROFILES.update(saved[0])
        net.JITTER, net.LOGIN_PACE, net.accounts.headers_for = saved[1], saved[2], saved[3]
        fresh()


# ---- a site whose server is down answers 502: it rests, nobody waits out its Retry-After --------------------------------------------------------

def gateway_checks():
    """2026-11-29, the user's log: a forum answered nearly every page with 502 and "Retry-After: 60" for hours (46 of 50 requests, the front page too). Each request waited
    it out three times -- 3.5 minutes with the site's lane held, for every request that queued behind it -- so nothing from that forum loaded and a sweep spent minutes per card.
    Two such answers in a row and the site rests (a few minutes, twice as long each time it is still down); one is a blip and is retried; an answer that went through ends the count."""
    from sourcerer import sync
    state = {"code": 502, "seq": [], "hits": []}

    class Gate(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            state["hits"].append(self.path)
            code = state["seq"].pop(0) if state["seq"] else state["code"]
            self.send_response(code)
            if code >= 500:
                self.send_header("Retry-After", "1")
            self.send_header("Content-Length", "1")
            self.end_headers()
            self.wfile.write(b"x")
    base = serve(Gate)
    site = net.site_of(base)

    def clean():
        net._stored("paused").pop(site, None)
        net._stored("unfriendly").pop(site, None)
        net._down.pop(site, None)
        state["hits"].clear()
        state["seq"].clear()
        state["code"] = 502

    def ask(path="/a"):
        began = time.time()
        try:
            net.get_text(base + path)
            return "answered", time.time() - began
        except net.SlowDown as e:
            return str(e), time.time() - began
        except Exception as e:
            return e.__class__.__name__, time.time() - began
    sync._log.clear()
    clean()
    try:
        said, took = ask()
        rest = net.paused(base)
        check("answers 502" in said and "down or busy" in said and len(state["hits"]) == 2 and took < 6,
              "two 502 in a row: the second is no reason to wait again -- the site rests, after one wait of its Retry-After (it was three, with the lane held)", (said, len(state["hits"]), round(took, 1)))
        check(rest is not None and "it answers 502" in rest[1] and 100 < rest[0] - time.time() < 160, "... a rest of a couple of minutes, that says why", rest)
        said, took = ask("/b")
        check("rests until" in said and len(state["hits"]) == 2 and took < 1, "every request after it fails at once, nothing is asked of the site", (said, len(state["hits"]), round(took, 1)))
        check(net._stored("unfriendly").get(site) is None, "a server that is down said nothing against Sourcerer: no careful lane afterwards", net._stored("unfriendly"))
        check(len([e for e in sync._log if "it answers 502" in e["text"]]) == 1, "the activity log says it once", [e["text"] for e in sync._log])
        # the day's tally of a forum that routes through index.php? says what the requests were (it was "/forum/index.php 5894": pages? files?)
        check(net._endpoint("https://forum.example/forum/index.php?media/artist-name.12345/full") == "/forum/index.php?media/full"
              and net._endpoint("https://forum.example/forum/index.php?members/john.123/following/&page=2") == "/forum/index.php?members/following"
              and net._endpoint("https://forum.example/forum/index.php?attachments/12345/") == "/forum/index.php?attachments"
              and net._endpoint("https://forum.example/index.php") == "/index.php" and net._endpoint("https://x.com/i/api/graphql/abc/UserMedia?variables=1") == "/i/api/graphql/abc/UserMedia"
              and net._endpoint("https://forum.example/forum/index.php?page=2") == "/forum/index.php", "a forum behind index.php? is tallied by the words of its route, not as one kind of request")
        check(net._endpoint("https://forum.example/forum/data/xfmg/thumbnail/1234/12345-b5b1c0d8ccfa27b7acdc0f0edb3e4a91.jpg") == "/forum/data/xfmg/thumbnail/#/#-#.jpg"
              and net._endpoint("https://forum.example/attachments/feedback/") == "/attachments/feedback/" and net._endpoint("https://a.example/avatars/deadbeef.png") == "/avatars/deadbeef.png",
              "a hash in a path is one kind of request (a forum's thumbnails), a word of hex letters is not", [net._endpoint(u) for u in (
                  "https://forum.example/forum/data/xfmg/thumbnail/1234/12345-b5b1c0d8ccfa27b7acdc0f0edb3e4a91.jpg", "https://a.example/avatars/deadbeef.png")])

        net._stored("paused")[site][0] = time.time() - 1                       # (the rest is over)
        state["hits"].clear()
        said, took = ask("/c")
        rest = net.paused(base)
        check("answers 502" in said and len(state["hits"]) == 1 and took < 1 and rest is not None and 220 < rest[0] - time.time() < 320,
              "the first answer after the rest renews it, twice as long: a site that is still down is asked once, not waited for", (said, len(state["hits"]), round(took, 1), rest))
        check(len([e for e in sync._log if "it answers 502" in e["text"]]) == 1, "... and a renewed rest is not said again", [e["text"] for e in sync._log])

        net._stored("paused")[site][0] = time.time() - 1
        state["code"] = 200
        said, took = ask("/d")
        check(said == "answered" and net._down.get(site) is None, "an answer that went through ends the count", (said, net._down.get(site)))
        state["seq"][:] = [502, 200]                                           # a blip: one 502, then it answers
        said, took = ask("/e")
        check(said == "answered" and net.paused(base) is None and took > 0.9, "one 502 is a blip: retried after its Retry-After, the site does not rest", (said, round(took, 1), net.paused(base)))
        state["seq"][:] = [502, 200, 502, 200]                                 # ... and blips with an answer between never add up
        ask("/f")
        ask("/g")
        check(net.paused(base) is None, "blips with an answer between them never make a rest", net.paused(base))
        state["code"] = 504
        clean()
        state["code"] = 504
        said, took = ask("/h")
        check("answers 504" in said and net.paused(base) is not None, "a 504 counts as a 502 does", said)
    finally:
        clean()
        sync._log.clear()


def reserve_checks():
    """2026-11-29, the user's log: one artist's downloads (a file every seven seconds, all night) spent 5900 of a forum's 6000 requests of the day; at 16:57 Browse had shown 28
    pictures and then nothing -- the forum rested until tomorrow, "artists do not load, not even those I did not download". File downloads stop at 85 % of the day's budget (the site
    is not paused: Browse has the rest), the activity log says so once a day, and a picture somebody saves from Browse is never refused."""
    from sourcerer import sync
    site, today = "reserve.forum.example", time.strftime("%Y-%m-%d")
    url = "https://%s/forum/index.php?media/x.12345/full" % site
    saved_limits = dict(net._limits["tune"])
    sync._log.clear()
    net._noticed.clear()
    try:
        net._limits["tune"]["limit_other"] = 200
        spent = net._stored("spent")
        spent[site] = [today, 169]
        refused = []
        try:
            net._keep_for_browse(url)
        except net.SlowDown as e:
            refused.append(str(e))
        check(not refused, "a download below 85 % of the day's budget goes on (169 of 200)")
        spent[site] = [today, 170]
        try:
            net._keep_for_browse(url)
        except net.SlowDown as e:
            refused.append(str(e))
        check(len(refused) == 1 and "stop for today at 85 %" in refused[0] and "200 requests" in refused[0] and "kept for Browse" in refused[0], "... and is refused from 85 % on, with the reason", refused)
        check(net.paused(url) is None, "the site is not paused: Browse goes on with the rest of the day")
        try:
            net._keep_for_browse(url)
        except net.SlowDown:
            pass
        check(len([e for e in sync._log if "kept for Browse" in e["text"]]) == 1, "the activity log says it once a day, not once per file", [e["text"] for e in sync._log])
        try:
            net._keep_for_browse(url, True)
            ok = True
        except net.SlowDown:
            ok = False
        check(ok, "a picture somebody saves from Browse is never refused (it is Browse's own)")
        try:
            with net._Polite(url, True, bulk=True):
                ok = True
        except net.SlowDown:
            ok = False
        check(not ok, "the bulk lane of a download says no at its door, before any waiting")
        net._limits["tune"]["limit_other"] = 400                                     # the user raised the limit: room again
        try:
            net._keep_for_browse(url)
            ok = True
        except net.SlowDown:
            ok = False
        check(ok, "a raised limit gives the downloads room again")
        spent[site] = ["2000-01-01", 199]                                            # yesterday's count is nobody's
        try:
            net._keep_for_browse(url)
            ok = True
        except net.SlowDown:
            ok = False
        check(ok, "yesterday's count does not stop today's downloads")
    finally:
        net._limits["tune"].clear()
        net._limits["tune"].update(saved_limits)
        net._stored("spent").pop(site, None)
        net._noticed.clear()
        sync._log.clear()


# ---- the sliders under the levels, and the daily limits ----------------------------------------------------------------------------------------

def budget_checks():
    """2026-11-28: the user raised the day's limit and the site still rested until tomorrow ("today's 3000 requests are done"): the rest was stored with the limit of that
    moment, so the manage-accounts row said it and the gallery's pictures failed with it. A rest the budget began ends when the limit has room again; no other rest does."""
    client = server.app.test_client()
    client.put("/api/speed", json={"reset": "limits"})
    net._state["unfriendly"], net._state["paused"], net._state["spent"] = {}, {}, {}
    url = "https://forum.example/attachments/1/"
    site = net.site_of(url)
    client.put("/api/speed", json={"tune": {"limit_other": 200}})
    net.spend(url, 200)
    got = net.paused(url)
    check(got is not None and "today's 200 requests are done" in got[1], "a site that spent the day's budget rests until tomorrow", got)
    check([p["site"] for p in net.pauses()] == [site], "...and the window's list of rests says so", net.pauses())
    client.put("/api/speed", json={"tune": {"limit_other": 400}})
    check(net.paused(url) is None and not net.pauses(), "a raised limit ends that rest at once", (net.paused(url), net.pauses()))
    net.spend(url, 1)
    check(net.paused(url) is None, "...and the next request does not begin it again")
    net.spend(url, 199)
    got = net.paused(url)
    check(got is not None and "today's 400 requests are done" in got[1], "...until the new limit is reached", got)

    net._state["paused"].clear()
    net.pause(url, 3600, "it refused the login three times in a row")
    client.put("/api/speed", json={"tune": {"limit_other": 800}})
    check(net.paused(url) is not None, "a rest of another kind (a refused login) is not ended by a limit")
    net._state["paused"].clear()
    net._state["spent"][site] = ["2000-01-01", 100]
    net.pause(url, 3600, "today's 100 " + net.BUDGET_REST)
    check(net.paused(url) is not None, "a rest that began on another day runs out by itself, as drawn (a limit says nothing of yesterday's count)")
    net._state["paused"].clear()
    net._state["spent"].clear()
    client.put("/api/speed", json={"reset": "limits"})


def meter_checks():
    """2026-11-28: Manage Accounts draws a bar per login -- what was asked today against the day's limit, whatever the user set. Only a login whose requests are counted gets one
    (a cookie login, Gelbooru's key in the parameters; not a token or a Basic header, which are paced but not counted), and the limit is the one in force now."""
    from sourcerer import accounts
    client = server.app.test_client()
    client.put("/api/speed", json={"reset": "limits"})
    net._state["unfriendly"], net._state["paused"], net._state["spent"] = {}, {}, {}
    cookies = lambda domain, **kv: [{"name": k, "value": v, "domain": domain, "path": "/", "expires": 0} for k, v in kv.items()]
    login = lambda key, **fields: accounts._write(key, dict({"key": key, "saved": accounts._now(), "how": "test", "state": "ok", "checked": accounts._now(), "why": ""}, **fields))
    keys = ["x", "xenforo:forum.example", "booru:gelbooru.com", "booru:danbooru.donmai.us", "bluesky"]
    rows = lambda: {a["key"]: a for a in client.get("/api/accounts").get_json()["accounts"]}
    try:
        login("x", cookies=cookies("x.com", auth_token="t", ct0="c"))
        login("xenforo:forum.example", cookies=cookies("forum.example", xf_user="1,a"), base="https://forum.example")
        login("booru:gelbooru.com", user="u", api_key="k")
        login("booru:danbooru.donmai.us", user="u", api_key="k")
        login("bluesky", refresh="r", access="a")
        net.spend("https://x.com/i/api/graphql/abc/UserMedia", 120)
        net.spend("https://forum.example/index.php", 30)
        net.spend("https://gelbooru.com/index.php", 5)
        got = rows()
        check(all(k in got and got[k]["logged_in"] for k in keys), "the made-up logins are listed", sorted(got))
        check(got["x"]["usage"]["used"] == 120 and got["x"]["usage"]["budget"] == 600, "a cookie login shows what it spent against its default limit", got["x"].get("usage"))
        check(got["xenforo:forum.example"]["usage"]["used"] == 30 and got["xenforo:forum.example"]["usage"]["budget"] == 3000,
              "a forum's bar counts that forum's own requests against the limit of the other sites", got["xenforo:forum.example"].get("usage"))
        check(got["booru:gelbooru.com"]["usage"]["used"] == 5 and got["booru:gelbooru.com"]["usage"]["budget"] == 3000, "so does a booru whose key goes in the parameters")
        check("usage" not in got["booru:danbooru.donmai.us"] and "usage" not in got["bluesky"],
              "a login whose requests are not counted (a Basic header, a token) gets no bar", (got["booru:danbooru.donmai.us"].get("usage"), got["bluesky"].get("usage")))

        client.put("/api/speed", json={"tune": {"limit_x": 150, "limit_other": 4000}})
        got = rows()
        check(got["x"]["usage"]["budget"] == 150 and got["xenforo:forum.example"]["usage"]["budget"] == 4000 and got["booru:gelbooru.com"]["usage"]["budget"] == 4000
              and got["x"]["usage"]["used"] == 120, "the bars follow the limits as they are set now, the count stays", [got[k]["usage"] for k in keys[:3]])
        net.spend("https://x.com/i/api/graphql/abc/UserMedia", 30)
        got = rows()
        check(got["x"]["usage"]["used"] == 150 and got["x"]["usage"]["budget"] == 150 and got["x"]["rest"] and "150 requests are done" in got["x"]["rest"]["why"],
              "a limit that is reached shows as full, and the site's rest says why", (got["x"]["usage"], got["x"]["rest"]))
        client.put("/api/speed", json={"tune": {"limit_x": 300}})
        got = rows()
        check(got["x"]["usage"]["budget"] == 300 and got["x"]["rest"] is None, "...and a raised limit empties the bar's red and ends the rest at once", (got["x"]["usage"], got["x"]["rest"]))
        net._state["spent"]["x"] = ["2000-01-01", 99]
        check(rows()["x"]["usage"]["used"] == 0, "yesterday's count is not today's")
    finally:
        for key in keys:
            try:
                accounts._path(key).unlink()
            except OSError:
                pass
        net._state["paused"].clear()
        net._state["spent"].clear()
        client.put("/api/speed", json={"reset": "limits"})


def _day_on(speed):
    """The daily limits' switch as Settings shows it: their entry in the guards."""
    return next(g["on"] for g in speed["guards"] if g["key"] == "day_limits")


def no_limit_checks():
    """2026-11-29, the user: "can I get rid of the request limits? ... if there is no need for a limit, I don't want one in Sourcerer either" (a forum's 3000 raised to 6k and 8k, a
    pixiv that would never say a day's limit was reached). The daily limits are Sourcerer's own caution, so they have a switch: off, requests are still counted (the bars in Manage
    Accounts and the log) but nothing rests for the budget, downloads keep no share for Browse, and a rest the budget began ends at once. What a site says itself stays."""
    from sourcerer import accounts
    client = server.app.test_client()
    client.put("/api/speed", json={"reset": "limits"})
    client.put("/api/settings", json={"day_limits": "1"})
    net._state["unfriendly"], net._state["paused"], net._state["spent"], net._state["tally"] = {}, {}, {}, {}
    x_url, forum = "https://x.com/i/api/graphql/abc/UserMedia", "https://forum.example/index.php"
    cookies = lambda domain, **kv: [{"name": k, "value": v, "domain": domain, "path": "/", "expires": 0} for k, v in kv.items()]
    login = lambda key, **fields: accounts._write(key, dict({"key": key, "saved": accounts._now(), "how": "test", "state": "ok", "checked": accounts._now(), "why": ""}, **fields))
    row = lambda key: {a["key"]: a for a in client.get("/api/accounts").get_json()["accounts"]}[key]
    try:
        login("x", cookies=cookies("x.com", auth_token="t", ct0="c"))
        speed = client.get("/api/state").get_json()["speed"]
        check(_day_on(speed) is True and net.guard("day_limits") and net.day_limit("x") == 600, "the daily limits are on by default", _day_on(speed))
        client.put("/api/speed", json={"tune": {"limit_x": 150}})
        net.spend(x_url, 150)
        got = net.paused(x_url)
        check(got is not None and "today's 150 requests are done" in got[1], "with the limits on, a site that spent its day rests", got)

        resp = client.put("/api/settings", json={"day_limits": "0"})
        check(resp.status_code == 200 and _day_on(resp.get_json()["speed"]) is False and db.get_setting("day_limits") == "0", "the switch is a setting, kept in the database", resp.status_code)
        check(net.paused(x_url) is None and not net.pauses(), "switching off ends a rest the budget began, at once", (net.paused(x_url), net.pauses()))
        check(net.day_limit("x") == 0 and net.day_limit("pixiv") == 0 and net.day_limit("forum.example") == 0, "no site has a limit now (0 is never)")
        check(resp.get_json()["speed"]["values"]["limit_x"] == 150, "the sliders keep their values for the day the switch goes on again", resp.get_json()["speed"]["values"].get("limit_x"))

        net.spend(x_url, 5000)
        net.spend(forum, 9000)
        check(net.paused(x_url) is None and net.paused(forum) is None, "off, a site is never rested for its budget, however far the count goes")
        check(net.usage("x")["used"] == 5150 and net.usage("x")["budget"] == 0 and net.usage(net.site_of(forum))["used"] == 9000, "...the count goes on", (net.usage("x"), net.usage(net.site_of(forum))))
        got = row("x")
        check(got["usage"]["used"] == 5150 and got["usage"]["budget"] == 0 and got["rest"] is None, "Manage Accounts gets the count and no limit (the page draws the number only)", got.get("usage"))
        try:
            net._keep_for_browse("https://forum.example/attachments/1/")
            ok = True
        except net.SlowDown:
            ok = False
        check(ok, "downloads keep no share of the day for Browse when there is no day to share")
        text = net._tally_text("x", [time.strftime("%Y-%m-%d"), {"UserMedia": [5150, 0]}])
        check("5150" in text and "allowed" not in text, "the log's tally line says no limit", text)

        net.pause(x_url, 3600, "it refused the login three times in a row")
        client.put("/api/settings", json={"day_limits": "0"})
        check(net.paused(x_url) is not None, "a rest of another kind (a refusal) is not ended by the switch")
        net._state["paused"].clear()

        net._limits["limits"] = True
        net.apply_settings()
        check(not net.guard("day_limits"), "the choice is read back from the database at the next start")
        client.put("/api/settings", json={"day_limits": "1"})
        net.spend(x_url, 1)
        got = net.paused(x_url)
        check(net.guard("day_limits") and got is not None and "today's 150 requests are done" in got[1], "switched on again, the count that went on decides: the site rests at once", got)
        check(client.put("/api/settings", json={"day_limits": "maybe"}).status_code == 400, "no other word is taken")
    finally:
        accounts_path = accounts._path("x")
        try:
            accounts_path.unlink()
        except OSError:
            pass
        client.put("/api/settings", json={"day_limits": "1"})
        client.put("/api/speed", json={"reset": "limits"})
        net._state["paused"].clear()
        net._state["spent"].clear()
        net._state["tally"].clear()


def tune_checks():
    client = server.app.test_client()
    client.put("/api/speed", json={"reset": "limits"})
    client.put("/api/settings", json={"speed": "normal"})
    net._state["unfriendly"], net._state["paused"], net._state["spent"] = {}, {}, {}
    state = client.get("/api/state?speed=full").get_json()["speed"]
    names = {k["key"] for k in state["knobs"]}
    want = {"parallel", "per_host", "login_files", "pause", "pace", "files", "every", "rest", "gap_min", "gap_max", "look", "preview_n", "browse_n",
            "limit_pixiv", "limit_patreon", "limit_x", "limit_pixivfanbox", "limit_fantia", "limit_poipiku", "limit_instagram", "limit_other"}
    check(names == want, "every important value has a slider, and every daily limit", sorted(names ^ want))
    check(state["level"] == "normal" and not state["tuned"] and state["values"]["parallel"] == 24 and state["values"]["limit_x"] == 600,
          "the sliders start at the level's own values and the default limits", state["values"])
    check(all(k["low"] <= state["levels"][lv][k["key"]] <= k["high"] for lv in state["levels"] for k in state["knobs"]), "every level lies inside every slider's range")
    check(all(abs(k["step"] * round(state["levels"][lv][k["key"]] / k["step"]) - state["levels"][lv][k["key"]]) < 1e-9 for lv in state["levels"] for k in state["knobs"]),
          "... and on its step, so a level's value shows exactly")

    got = client.put("/api/speed", json={"tune": {"parallel": 10, "files": 3, "every": 0, "gap_min": 5, "gap_max": 9, "preview_n": 3, "limit_x": 100}}).get_json()["speed"]
    row = net.profile()
    check(got["tuned"] and got["limits_changed"] and got["level"] == "normal" and row["parallel"] == 10 and row["files"] == 3.0 and row["every"] is None
          and tuple(row["gap"]) == (5.0, 9.0) and tuple(row["preview"]) == (3, 0.0), "moved sliders are laid over the level's row", row)
    check(row["per_host"] == 32 and row["look"] == 0.5 and row["pace"] == 2.0 and tuple(row["browse"]) == (12, 0.0), "and everything else stays the level's")
    check(net.day_limit("x") == 100 and net.day_limit("pixiv") == 1500 and net.day_limit("forum.example") == 3000, "a daily limit is the user's, the others stay the defaults")
    url = "https://forum.example/attachments/1/"
    check(net._rhythm(url, True)[0] == 3.0 and net._rhythm(url, True)[1] is None, "the files slider paces the files, and no breaks", net._rhythm(url, True))
    check(net._rhythm(url, False)[0] == 2.0, "pages keep their own pace")

    client.put("/api/speed", json={"tune": {"pace": 0.5, "files": 0.1}})
    check(net._rhythm(url, False)[0] == 0.5 and net._rhythm(url, True)[0] == 0.1, "fast sliders are honoured while the site says nothing")
    net._state["unfriendly"][net.site_of(url)] = time.time() + 3600
    got = (net._rhythm(url, False), net._rhythm(url, True))
    check(all(g[0] == net.LOGIN_PACE and g[1] == net.READ_EVERY for g in got), "a site that said a word is read carefully whatever the sliders say", got)
    net._state["unfriendly"].clear()
    client.put("/api/speed", json={"tune": {"every": 30}})
    got = net._rhythm(url, True)
    check(got[1] == (30, 60) and got[2], "breaks asked for on a level that had none last what the usual ones do", got)

    client.put("/api/speed", json={"reset": "sliders"})
    check(set(net.tuning()) == {"limit_x"} and net.profile() is net.PROFILES["normal"], "reset takes the sliders back to the level and keeps the limits", net.tuning())
    got = client.put("/api/speed", json={"tune": {"parallel": 999, "pace": 99, "per_host": 24, "pause": 0.1}}).get_json()["speed"]["values"]
    client.put("/api/speed", json={"tune": {"pace": None}})
    check(got["parallel"] == 64 and got["pace"] == 10 and got["per_host"] == 24 and "pause" not in net.tuning(),
          "a value is clamped into its range; one that equals the level's is no change", (got, net.tuning()))
    before = net.tuning()
    check(client.put("/api/speed", json={"tune": {"files": "soon"}}).status_code == 400 and net.tuning() == before, "a value that is no number is refused and changes nothing")
    guards_before = net.stored_guards()
    check(client.put("/api/speed", json={"guards": {"rests": "rests" not in guards_before}, "tune": {"files": "soon"}}).status_code == 400
          and net.stored_guards() == guards_before, "a refused call writes nothing, not even the guards it carried")
    brief = client.get("/api/state").get_json()["speed"]
    check("knobs" not in brief and "guards" in brief and "values" in brief, "/api/state leaves the fixed slider tables out unless asked for them", sorted(brief))
    client.put("/api/speed", json={"tune": {"gap_min": 20, "gap_max": 5}})
    check(net.profile()["gap"] == (20, 20) and net.tuning().get("gap_max") == 20, "a gap's end below its start is raised where the page sees it", net.tuning())
    client.put("/api/speed", json={"tune": {"gap_min": None, "gap_max": None}})
    check(client.put("/api/speed", json={"tune": {"nonsense": 1}}).status_code == 400 and client.put("/api/speed", json={"tune": [1]}).status_code == 400,
          "an unknown slider and a wrong shape are refused")
    client.put("/api/speed", json={"tune": {"parallel": None}})
    check("parallel" not in net.tuning(), "null takes one slider back")

    client.put("/api/speed", json={"tune": {"parallel": 12}})
    client.put("/api/settings", json={"speed": "fast"})
    check(net.profile() is net.PROFILES["fast"] and net.tuning() == {"limit_x": 100}, "choosing a level takes the sliders back and keeps the limits", net.tuning())
    net._limits["tune"], net._limits["row"] = {}, None
    net.apply_settings()
    check(net.tuning() == {"limit_x": 100} and net.profile() is net.PROFILES["fast"], "what was moved is read back from the database at the next start", net.tuning())
    client.put("/api/settings", json={"speed": "normal"})

    net._state["spent"], net._state["paused"] = {}, {}
    for _ in range(99):
        net.spend("https://x.com/home")
    check(net.paused("https://x.com/") is None, "99 requests of a limit of 100 rest nothing")
    net.spend("https://x.com/home")
    got = net.paused("https://x.com/")
    check(got is not None and "today's 100 requests" in got[1], "the 100th ends the day, with the user's figure", got)
    client.put("/api/speed", json={"reset": "limits"})
    check(net.day_limit("x") == 600 and not net.tuning(), "the limits can be reset too")
    net._state["spent"], net._state["paused"] = {}, {}


def settings_checks():
    # 2026-11-28: a new setting's checkbox took the id of the library folder's field ($("set-library") then found the text input first, and its setting did nothing)
    import collections
    ids = re.findall(r'\sid="([^"]+)"', (REPO / "Sourcerer_files" / "static" / "index.html").read_text(encoding="utf-8"))
    ids = [i for i in ids if not i.startswith(("i-", "l-"))]                # (the icon sprite's symbols are no controls)
    check(not [k for k, v in collections.Counter(ids).items() if v > 1], "every id of the page is used once", [k for k, v in collections.Counter(ids).items() if v > 1])

    def scenario(old):
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('speed', 'speed_v1', 'parallel', 'per_host', 'pace_ms', 'login_gap', 'login_pace')")
            for k, v in old.items():
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
        db.init()
        with db.connect() as con:
            left = {r[0] for r in con.execute("SELECT key FROM settings WHERE key IN ('parallel', 'per_host', 'pace_ms', 'login_gap', 'login_pace')")}
        return db.get_setting("speed"), left
    for old, want in (({}, "normal"), ({"login_gap": "careful"}, "careful"), ({"login_gap": "fast"}, "fast"), ({"login_pace": "fast"}, "fast"),
                      ({"login_gap": "normal"}, "normal"), ({"per_host": "2"}, "careful"), ({"parallel": "4", "pace_ms": "500"}, "careful"),
                      ({"parallel": "24", "per_host": "32", "pace_ms": "100"}, "normal"), ({"login_gap": "bogus"}, "normal")):
        got, left = scenario(old)
        check(got == want and not left, "old settings %s become %r, and the five keys go" % (old or "(none)", want), (got, left))
    db.set_setting("speed", "fast")
    db.init()
    check(db.get_setting("speed") == "fast", "a second start keeps the choice")
    client = server.app.test_client()
    got = client.get("/api/settings").get_json()
    check(got["settings"]["speed"] == "fast" and set(got["speed"]["levels"]) == {"careful", "normal", "fast"} and "parallel" not in got["settings"],
          "the settings API says the one choice and the table", sorted(got["settings"]))
    check(client.put("/api/settings", json={"speed": "careful"}).status_code == 200 and net.profile() is net.PROFILES["careful"], "choosing careful reaches net at once")
    check(client.put("/api/settings", json={"speed": "warp"}).status_code == 400, "an unknown level is refused")
    check(client.put("/api/settings", json={"parallel": "8"}).status_code == 400, "the old keys are gone")
    check(client.put("/api/settings", json={"show_days": "1"}).status_code == 400 and "show_days" not in client.get("/api/settings").get_json()["settings"],
          "Show days is gone: By date always draws the days")
    state = client.get("/api/state?speed=full").get_json()
    check(bool(state.get("speed", {}).get("knobs")) and state["settings"]["speed"] == "careful", "/api/state carries them for the page")
    client.put("/api/settings", json={"speed": "normal"})


# ---- gallery.picture for a site that needs no resolver ----------------------------------------------------------------------------------------

def gallery_checks():
    files = {"/small.jpg": jpeg((200, 10, 10), (80, 60)), "/big.jpg": jpeg((10, 200, 10), (1600, 1200))}

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = files.get(self.path)
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)

    def item(**kw):
        fields = dict(remote_key="k", url=base + "/big.jpg", post_url="p", posted="", name="n", thumb=base + "/small.jpg", large=base + "/big.jpg", preview_headers={})
        fields.update(kw)
        return Media(**fields)
    items = [item(), item(thumb=""), item(thumb=base + "/gone.jpg"), item(thumb="", large="")]
    gallery._galleries["cdn"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=types.SimpleNamespace()), m) for m in items], seen=0)
    check(gallery.picture("cdn", 0, "thumb")[1] == files["/small.jpg"], "a site's small copy is the grid picture")
    check(gallery.picture("cdn", 0, "large")[1] == files["/big.jpg"], "large is the large")
    made = gallery.picture("cdn", 1, "thumb")
    check(made[0] == "image/jpeg" and made[1] != files["/big.jpg"] and len(made[1]) < 20000, "no small copy: one is made from the original", len(made[1]))
    check(gallery.picture("cdn", 2, "thumb")[1] == files["/big.jpg"], "a small copy that is not there: the original will do")
    check(gallery.picture("cdn", 3, "large")[1] == files["/big.jpg"], "no large address: the url")


def media_checks():
    def webp(frames):
        out = io.BytesIO()
        pics = [Image.new("RGB", (64, 48), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))][:frames]
        pics[0].save(out, "WEBP", save_all=frames > 1, append_images=pics[1:], duration=80, loop=0)
        return out.getvalue()
    clip = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + bytes(range(256)) * 40
    files = {"/clip.mp4": (clip, "application/octet-stream"), "/loop.webp": (webp(3), "application/octet-stream"), "/still.webp": (webp(1), "image/webp"),
             "/wide.jpg": (jpeg((10, 120, 200), (1200, 400)), "image/jpeg"), "/crop.jpg": (jpeg((10, 120, 200), (200, 200)), "image/jpeg"),
             "/noise": (bytes(range(256)) * 20, "application/octet-stream"), "/page": (b"<html>no</html>", "text/html"),
             "/huge.mp4": (b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (41 << 20), "video/mp4"),
             "/big.zip": (b"PK\x03\x04" + b"\x00" * (60 << 20), "application/octet-stream"),
             "/big.mp4": (b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (60 << 20), "video/mp4"),
             "/song.mp3": (b"ID3\x04\x00\x00" + bytes(range(256)) * 20, "application/octet-stream"),
             "/photo.heic": (b"\x00\x00\x00\x18ftypheic" + bytes(range(256)) * 20, "application/octet-stream")}
    sent = {}

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            got = files.get(self.path)
            if got is None:
                self.send_response(404)
                self.end_headers()
                return
            sent[self.path] = 0                      # (before anything is sent: the reader may leave on the headers)
            self.send_response(200)
            self.send_header("Content-Type", got[1])
            self.send_header("Content-Length", str(len(got[0])))
            self.end_headers()
            try:
                for at in range(0, len(got[0]), 1 << 16):         # (in chunks: what a reader that gave up never received is counted)
                    self.wfile.write(got[0][at:at + (1 << 16)])
                    sent[self.path] += 1 << 16
                    time.sleep(0.001)                # (so a reader that has left is noticed within a few chunks, not after the kernel's buffers are full)
            except ConnectionError:                  # (a reader that gave up on a file above its limit)
                pass
    base = serve(Cdn)

    check([xenforo._type_of(x) for x in ("mp4", "Movie.WEBM", ".gif", "x.webp", "a.b.mov", "", None, "xyz")] ==
          ["video/mp4", "video/webm", "image/gif", "image/webp", "video/quicktime", "", "", ""], "a forum file's type comes from its extension")
    check([kinds.type_of(x) for x in ("a.mp3", "b.ZIP", "c.psd", "d.heic", "e.tif", "f.m2ts")] ==
          ["audio/mpeg", kinds.FILE, kinds.FILE, "image/heic", "image/tiff", "video/mp2t"], "sounds, plain files and more formats are told by their extension")
    check(kinds.typed("x.mp4") == {"mime": "video/mp4", "video": True} and kinds.typed("x.mp3")["video"] and not kinds.typed("x.png")["video"] and
          kinds.typed(None) == {"mime": "", "video": False}, "Fanbox and Fantia files get their type from the name (a sound plays in the clip's player)")
    check(mastodon._media("m.example", {"url": "https://m.example/@a/1", "created_at": ""}, {"id": "1", "type": "audio", "url": "https://m.example/f/1"},
                          "https://m.example/f/1").mime == "audio/mpeg", "a Mastodon sound is typed as one")
    m = xenforo._media("https://forum.example", "forum.example", {"id": "5", "url": "https://forum.example/media/x.5/full", "ext": "mp4",
                                                                   "thumb": "/data/xfmg/thumbnail/0/5-ab.jpg"})
    check(m.video and m.mime == "video/mp4" and m.crop and m.preview_headers == {}, "a media gallery's clip is a video, its poster a crop", m)
    m = xenforo._media("https://forum.example", "forum.example", {"id": "6", "url": "https://forum.example/media/y.6/full", "ext": "webp"})
    check(not m.video and m.mime == "image/webp" and not m.crop, "a WebP is no video; no thumbnail, no crop", m)
    check(net.sniff(files["/clip.mp4"][0]) == "video/mp4" and net.sniff(files["/loop.webp"][0]) == "image/webp" and net.sniff(b"nothing") == "" and
          net.sniff(b"\x1a\x45\xdf\xa3" + b"\0" * 12) == "video/webm" and net.sniff(b"\x00\x00\x00\x18ftypavif" + b"\0" * 4) == "image/avif" and
          net.sniff(files["/photo.heic"][0]) == "image/heic" and net.sniff(files["/song.mp3"][0]) == "audio/mpeg" and
          net.sniff(b"\x00\x00\x00\x18ftypM4A " + b"\0" * 4) == "audio/mp4", "the first bytes tell a picture, a clip and a sound apart (a HEIC is no clip)")
    got = net.fetch_picture(base + "/loop.webp")
    check(got[0] == "image/webp" and got[1] == files["/loop.webp"][0], "a WebP sent as octet-stream is accepted and named by its bytes", got[0])
    got = net.fetch_picture(base + "/clip.mp4")
    check(got[0] == "video/mp4", "a clip sent as octet-stream is a video", got[0])
    for path, why in (("/noise", "octet-stream that is nothing known"), ("/page", "an HTML page")):
        try:
            net.fetch_picture(base + path)
            check(False, "refused: " + why)
        except RuntimeError as e:
            check("sent no picture" in str(e), "refused: " + why, str(e))
    got = net.fetch_picture(base + "/huge.mp4")
    check(got[0] == "video/mp4" and len(got[1]) > 40 << 20, "a video above a picture's limit is still fetched", got[0])
    try:
        net.fetch_picture(base + "/huge.mp4", video_limit=1 << 20)
        check(False, "a video is held to its own limit")
    except ValueError:
        check(True, "a video is held to its own limit")
    try:
        net.fetch_picture(base + "/big.zip")
        check(False, "a zip sent as octet-stream is refused")
    except net.NoPicture:
        check(sent.get("/big.zip", 0) < 30 << 20, "... from its first bytes: the 60 MB behind them are not downloaded", sent.get("/big.zip"))
    try:
        net.fetch_picture(base + "/big.mp4", allow_video=False)
        check(False, "a clip is refused where a still is wanted")
    except net.NoPicture:
        check(sent.get("/big.mp4", 0) < 30 << 20, "a clip is refused where a still is wanted, before its body is read", sent.get("/big.mp4"))
    try:
        net.fetch_picture(base + "/clip.mp4", allow_video=False)
        check(False, "an octet-stream clip is refused where a still is wanted")
    except net.NoPicture:
        check(True, "an octet-stream clip is refused where a still is wanted")
    try:
        net.fetch_picture(base + "/loop.webp", limit=100)
        check(False, "a generic picture is held to the caller's limit")
    except ValueError:
        check(True, "a generic picture is held to the caller's limit (an avatar's, an icon's), not to a clip's")
    got = net.fetch_picture(base + "/song.mp3")
    check(got[0] == "audio/mpeg", "a sound is accepted for the viewer", got[0])
    check(imaging_animated(files["/loop.webp"][0]) and not imaging_animated(files["/still.webp"][0]) and not imaging_animated(b"junk"),
          "an animated WebP is told from a still one")

    def item(**kw):
        fields = dict(remote_key="k", url=base + "/wide.jpg", post_url="p", posted="", name="n", thumb="", large=base + "/wide.jpg", preview_headers={})
        fields.update(kw)
        return Media(**fields)
    site = types.SimpleNamespace()
    items = [item(url=base + "/clip.mp4", large=base + "/clip.mp4", video=True, mime="video/mp4"),                       # 0: a video with no poster
             item(url=base + "/loop.webp", large=base + "/loop.webp", mime="image/webp"),                                # 1: animated, no small copy
             item(url=base + "/still.webp", large=base + "/still.webp", mime="image/webp"),                              # 2: still, no small copy
             item(thumb=base + "/crop.jpg", crop=True),                                                                  # 3: a crop of a wide picture
             item(url=base + "/clip.mp4", large=base + "/clip.mp4", thumb=base + "/crop.jpg", video=True, crop=True),    # 4: a video with a poster
             item(url=base + "/clip.mp4", large=base + "/clip.mp4"),                                                     # 5: a clip nobody called one
             item(url=base + "/big.zip", large=base + "/big.zip", mime=kinds.FILE),                                      # 6: a plain attachment
             item(url=base + "/song.mp3", large=base + "/song.mp3", mime="audio/mpeg"),                                  # 7: a sound
             item(url=base + "/wide.jpg", thumb=base + "/crop.jpg", crop=True, remote_key="saved")]                      # 8: a crop that is in the library
    before = (gallery._cached_video[0], gallery._cached[0])          # (other groups leave their galleries' pictures in memory)
    gallery._galleries["vid"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=site), m) for m in items], seen=0)
    try:
        gallery.picture("vid", 0, "thumb")
        check(False, "a video with no poster has no picture")
    except gallery.NoPicture:
        check(True, "a video with no poster has no picture")
    check(gallery.picture("vid", 0, "large")[0] == "video/mp4", "... and plays from its own address")
    got = gallery.picture("vid", 1, "thumb")
    check(got[0] == "image/webp" and got[1] == files["/loop.webp"][0], "an animated WebP is shown as the file when it has no small copy", got[0])
    got = gallery.picture("vid", 2, "thumb")
    check(got[0] == "image/jpeg", "a still WebP gets a small picture made from it", got[0])
    check(gallery.picture("vid", 3, "thumb")[1] == files["/crop.jpg"][0], "a crop's grid picture is the forum's small copy")
    asked = []
    real = net.fetch_picture
    net.fetch_picture = lambda *a, **kw: (asked.append(kw), real(*a, **kw))[1]
    try:
        whole = gallery.picture("vid", 3, "whole")
        check(asked and not asked[0].get("first") and asked[0].get("allow_video") is False, "the whole picture of a tile is no priority request and no clip", asked)
        asked.clear()
        gallery.picture("vid", 3, "large")
        check(asked and asked[0].get("first") and asked[0].get("allow_video"), "the viewer's own fetch is", asked)
    finally:
        net.fetch_picture = real
    shape = Image.open(io.BytesIO(whole[1])).size
    check(whole[0] == "image/jpeg" and shape == (gallery.WHOLE, gallery.WHOLE // 3) and len(whole[1]) < len(files["/wide.jpg"][0]),
          "the whole picture laid over a crop is a screen-sized copy in the picture's own shape, not the original", shape)
    check(gallery.picture("vid", 3, "whole") is gallery.picture("vid", 3, "whole"), "... kept apart from the original (asked once)")
    check(gallery.picture("vid", 4, "thumb")[1] == files["/crop.jpg"][0], "a video's poster is its small copy")
    gallery.picture("vid", 5, "large")
    check(gallery._cached_video[0] >= len(clip) and gallery._cached[0] >= len(files["/wide.jpg"][0]), "videos and pictures are counted apart",
          (gallery._cached_video[0], gallery._cached[0]))
    kept = (gallery._cached_video[0], gallery._cached[0])
    gallery._forget("vid")
    check((gallery._cached_video[0], gallery._cached[0]) == kept and kept != before,
          "a closed gallery's clips and pictures stay for the next opening (kept by address, within the memory's budgets)", (kept, before))
    gallery._galleries["vid"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=site), m) for m in items], seen=0)
    for n, why in ((5, "an untyped clip asked for as a grid picture"), (6, "a zip asked for as a grid picture"), (7, "a sound asked for as a grid picture")):
        sent.clear()
        try:
            gallery.picture("vid", n, "thumb")
            check(False, why + " is refused")
        except net.NoPicture:
            check(max(sent.values() or [0]) < 30 << 20, why + " is refused without downloading it", dict(sent))
    gallery.picture("vid", 5, "large")
    try:
        gallery.picture("vid", 5, "thumb")
        check(False, "a clip the viewer cached is not handed to the grid as a picture")
    except net.NoPicture:
        check(True, "a clip the viewer cached is not handed to the grid as a picture")
    gallery._forget("vid")
    gallery._galleries.pop("vid", None)

    # the items a page gets
    g = gallery._Gallery.__new__(gallery._Gallery)
    g.id, g.saved, g.told = "vid", {}, {}
    row = {"id": 1}
    src = types.SimpleNamespace(label="XenForo", kind="xenforo", host="forum.example", row=row, site=site, artist={"id": 7, "name": "Artist A"})
    g.items = {n + 1: (src, m) for n, m in enumerate(items)}
    g.saved = {(7, "saved"): {"id": 99, "path": "/x/y.jpg", "width": 1200, "sha256": "ab" * 32}}
    g._there = lambda r: True
    got = {n: g.item(n) for n in g.items}
    check(got[1]["video"] and got[1]["thumb"] == "", "a clip with no poster: no tile picture is asked for", got[1])
    check(got[4]["crop"] and got[4]["whole"].endswith("/4/whole") and "crop" not in got[1], "a cropped tile says where its whole picture is")
    check("crop" not in got[5] and "crop" not in got[6] and "crop" not in got[3], "a clip (typed or not) and a picture with no small copy have no crop to unfold")
    check(got[8]["video"] and got[8]["thumb"] == "", "a sound is played, and has no tile picture", got[8])
    check(got[7]["thumb"] == "" and not got[7]["video"] and "crop" not in got[7], "a plain attachment has no tile picture, no crop and no player", got[7])
    check(got[9]["saved"] and "crop" not in got[9] and "whole" not in got[9] and got[9]["thumb"].startswith("/api/thumb/99"),
          "a downloaded picture shows the library's thumbnail, in its own shape: no crop, no whole picture to ask the forum for", got[9])

    # a page of items handed out: the grid pictures that go through Sourcerer are fetched at once, not when the page gets to them
    def fake(name, path):
        files[path] = (jpeg((200, 10, 10), (64, 48)), "image/jpeg")
        return types.SimpleNamespace(items={1: (types.SimpleNamespace(site=site), item(thumb=base + path, remote_key=name))}, seen=0,
                                     lock=threading.Lock(), sources=[], since=None, state=lambda: [], window_over=lambda: False,
                                     more=lambda n: [{"id": 1, "thumb": "/api/gallery/%s/1/thumb" % name}])
    gallery._galleries["pre"], gallery._galleries["gone"] = fake("pre", "/pre.jpg"), fake("gone", "/gone.jpg")
    gallery.more("pre", 1)
    gallery._ahead.put(("gone", 1))                                  # (an artist the page has left)
    for _ in range(100):
        if (base + "/pre.jpg", "") in gallery._cache:
            break
        time.sleep(0.05)
    time.sleep(0.3)
    check((base + "/pre.jpg", "") in gallery._cache, "the grid's pictures are fetched as soon as a page of items is handed out")
    check("/gone.jpg" not in sent, "... only for the gallery the page shows", sorted(sent))
    for name in ("pre", "gone"):
        gallery._galleries.pop(name, None)

    # served in ranges, and "whole" is a size
    client = server.app.test_client()
    gallery._galleries["vid2"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=site), items[5])], seen=0)
    r = client.get("/api/gallery/vid2/0/large", headers={"Range": "bytes=4-11"})
    check(r.status_code == 206 and r.data == clip[4:12] and r.headers.get("Content-Range") == "bytes 4-11/%d" % len(clip), "a clip is served in ranges", (r.status_code, r.headers))
    r = client.get("/api/gallery/vid2/0/large")
    check(r.status_code == 200 and r.headers.get("Accept-Ranges") == "bytes" and r.data == clip and r.headers["Content-Type"].startswith("video/mp4"),
          "... and whole with the range promised", (r.status_code, r.headers))
    gallery._galleries["vid3"] = types.SimpleNamespace(items=[(types.SimpleNamespace(site=site), items[0])], seen=0)
    check(client.get("/api/gallery/vid3/0/thumb").status_code == 404, "a video with no poster answers 404, not 502")
    check(client.get("/api/gallery/vid2/0/whole").status_code == 404 and client.get("/api/gallery/vid2/0/bogus").status_code == 404,
          "a clip is no whole picture (404); other sizes are not sizes")
    for name in ("vid2", "vid3"):
        gallery._forget(name)
        gallery._galleries.pop(name, None)


def imaging_animated(data):
    from sourcerer import imaging
    return imaging.animated(data)


# ---- PoiPiku: a visitor's 640 px copy, a member's original ------------------------------------------------------------------------------------

def poipiku_checks():
    from sourcerer import accounts, sources
    for url in ("https://poipiku.com/2/", "https://poipiku.com/2/13202427.html", "http://www.poipiku.com/2", "https://poipiku.com/IllustListPcV.jsp?PG=1&ID=2&KWD="):
        check(sources.kind_of(url) == "poipiku" and poipiku.normalize(url) == "https://poipiku.com/2/", "a PoiPiku link is the artist's page: " + url)
    for url in ("https://poipiku.com/", "https://poipiku.com/MyHomePcV.jsp?ID=-1", "https://poipiku.com/IllustListPcV.jsp?PG=0&ID=-1", "https://poipiku.com.evil.example/2/"):
        check(sources.kind_of(url) != "poipiku", "...but not " + url)
    check(sources.account_key("https://poipiku.com/2/") == "poipiku" and accounts.account_for("https://poipiku.com/f/x") == "poipiku", "a PoiPiku link names the login")
    check(accounts.SITES["poipiku"][3]({"POIPIKU_LK": ""}) is False and accounts.SITES["poipiku"][3]({"POIPIKU_LK": "abc"}) is True,
          "a visitor's empty POIPIKU_LK is no login")
    guest = poipiku._media({"url": "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png_640.jpg", "post": "13202427", "num": 1, "user": "2"})
    check(guest.remote_key == "poipiku:13202427:1" and guest.filename == "013202411_YJMjMxhKf_640.jpg" and guest.mime == "image/jpeg"
          and guest.thumb == "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png_360.jpg" and guest.post_url == "https://poipiku.com/2/13202427.html",
          "a visitor's copy is named for what it is and gets the site's small rendition", guest)
    member = poipiku._media({"url": "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png", "post": "13202427", "num": 1, "user": "2"})
    check(member.remote_key == guest.remote_key and member.filename == "013202411_YJMjMxhKf.png" and member.mime == "image/png"
          and member.thumb == guest.thumb and member.large == member.url, "a member's original has the same key, its own name and the same small rendition", member)
    signed = "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png?Expires=1893456000&Signature=aB-c~d_e&Key-Pair-Id=K2ABC"
    mine = poipiku._media({"url": signed, "post": "13202427", "num": 1, "user": "2"})
    check(mine is not None and mine.url == signed and mine.large == signed and mine.remote_key == guest.remote_key and mine.filename == "013202411_YJMjMxhKf.png"
          and mine.mime == "image/png" and mine.thumb == guest.thumb, "a member's signed original (a query on the address) is kept, named without the signature, its small rendition is unsigned", mine)
    for icon in ("https://cdn.poipiku.com/img/publish_pass.png", "https://cdn.poipiku.com/assets/img/x.png", "https://evil.example/000000002/a.png", ""):
        check(poipiku._media({"url": icon, "post": "1", "num": 1, "user": "2"}) is None, "an icon or a foreign address is no file of the artist: " + icon)

    # a signed link runs out while its file waits (a sync lists everything first, the gallery shows hour-old snapshots): resolve() asks the site for the post's links again, once per post,
    # only for a link that is running low, and falls back to the listed link; renew() is net's hook for a signed file that was refused
    import time as _time
    link = lambda n, left, sig: "https://cdn.poipiku.com/000000002/013202427_%s.png?Expires=%d&Signature=%s&Key-Pair-Id=K2ABC" % (n, _time.time() + left, sig)
    old_link, live_link = (lambda n: link(n, -60, "old")), (lambda n: link(n, 3600, "new"))
    check(poipiku.resolve(mine) is None and poipiku.resolve(guest) is None and poipiku.resolve(member) is None,
          "a link with time left, an original with no signature and a visitor's copy are fetched as listed: no request")
    check(poipiku._thumb("https://cdn.poipiku.com/user_img02/000000002/013202411_YJMjMxhKf.jpeg") == "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.jpeg_360.jpg",
          "the small rendition is the site's own, under cdn.poipiku.com/<nine digits>/, wherever the original is served from")
    check(poipiku._thumb("https://img.poipiku.com/000000002/013202411_YJMjMxhKf.jpeg") == "https://img.poipiku.com/000000002/013202411_YJMjMxhKf.jpeg_360.jpg",
          "a file listed on img.poipiku.com keeps its host for the small rendition")
    org = poipiku._media({"url": "https://img-org.poipiku.com/000000002/013202411_YJMjMxhKf.png?Expires=1893456000&Signature=aB-c~d_e&Key-Pair-Id=K2ABC", "post": "13202427", "num": 1, "user": "2"})
    check(org is not None and org.remote_key == "poipiku:13202427:1" and org.filename == "013202411_YJMjMxhKf.png" and org.thumb == "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png_360.jpg",
          "a member's original on img-org.poipiku.com is listed (a listing of a logged-in account found nothing there), its small rendition is the public one on cdn.", org and (org.filename, org.thumb))
    check(accounts.account_for("https://img-org.poipiku.com/000000002/x.png") is None and "img-org.poipiku.com" in net.RENEWERS and poipiku._IDS.match(org.url),
          "... it carries no login (public, signed), and a signed link of it is renewed like the others")
    check(accounts.account_for("https://cdn.poipiku.com/000000002/x.png") is None and accounts.account_for("https://img.poipiku.com/x") is None and accounts.account_for("https://poipiku.com/f/x") == "poipiku",
          "the login's cookie goes to the site, not to the picture hosts: they serve public renditions and signed links, and with a cookie every thumbnail spent the day's budget")
    posted, answer = [], {}
    real_post = net.post_read

    def detail(url, json=None, headers=None, data=None):
        posted.append((url, dict(data), dict(headers), getattr(net._local, "guess", False)))
        if "error" in answer:
            return {"result": 0, "html": "", "error_code": -2}
        return {"html": '<img src="https://cdn.poipiku.com/img/lock.png"><a><img src="%s"><img src="%s">' % (live_link("AAA").replace("&", "&amp;"), live_link("BBB"))}
    net.post_read = detail
    try:
        poipiku._fresh.clear(); poipiku._failed.clear()
        expired = [poipiku._media({"url": old_link(n), "post": "13202427", "num": i, "user": "2"}) for i, n in ((2, "AAA"), (3, "BBB"))]
        one, two = poipiku.resolve(expired[0]), poipiku.resolve(expired[1])
        check(one and one[0] == live_link("AAA") and two and two[0] == live_link("BBB") and one[1] is None and len(posted) == 1,
              "an expired link is replaced by the site's new one, and the other file of the post takes it from the same answer", (one, two, len(posted)))
        check(posted[0][0] == "https://poipiku.com/f/ShowIllustDetailF.jsp" and posted[0][1] == {"ID": "2", "TD": "13202427", "AD": "-1", "PAS": ""}
              and posted[0][2]["Referer"] == "https://poipiku.com/2/13202427.html" and "LANG=en" in posted[0][2]["Cookie"] and posted[0][3] is True,
              "...with the post's own detail request, as the listing makes it, and as a guess lane (its 403 is no verdict on the login)", posted)
        check(poipiku.renew(old_link("AAA")) == live_link("AAA") and len(posted) == 2, "a refused file's link is replaced by asking again: what was kept for the post is not believed", len(posted))
        check(poipiku.renew("https://cdn.poipiku.com/000000002/013202427_AAA.png") is None, "a file with no signature has nothing to renew")
        # the site cannot give one (the login ran out, the post changed): the listed link is used, and the site is not asked again for the post for a while
        poipiku._fresh.clear(); poipiku._failed.clear(); posted.clear(); answer["error"] = 1
        check(poipiku.resolve(expired[0]) is None and poipiku.resolve(expired[1]) is None and len(posted) == 1,
              "no new link to be had: the listed one goes out as it is, and the site is asked once for the post, not once per file", len(posted))
        try:
            poipiku.renew(old_link("AAA"))
            raised = False
        except RuntimeError as e:
            raised = "no new link" in str(e)
        check(raised and len(posted) == 1, "...and a refused file's renewal says it, without asking again")
        # a login that ran out fails every post alike: after SITE_AFTER posts the site is left alone, not asked once per post
        poipiku._fresh.clear(); poipiku._failed.clear(); poipiku._site_off = 0.0; posted.clear(); answer["error"] = 1
        sig = lambda post: "https://cdn.poipiku.com/000000002/%09d_AAA.png?Expires=1&Signature=s&Key-Pair-Id=K" % post
        for post in (13202401, 13202402, 13202403):
            try:
                poipiku._link(sig(post))
            except RuntimeError:
                pass
        try:
            poipiku._link(sig(13202404))
            raised = False
        except RuntimeError as e:
            raised = "several posts" in str(e)
        check(len(posted) == 3 and raised, "three posts without a new link stop the whole site for a while: the fourth is not even asked", (len(posted), raised))
        poipiku._site_off = 0.0
        answer.clear(); poipiku._fresh.clear(); poipiku._failed.clear(); posted.clear()
        stale = old_link("ZZZ")
        try:
            poipiku._link(stale)
            raised = False
        except RuntimeError as e:
            raised = "no new link for this file" in str(e)
        check(raised, "a post that no longer names the file raises: nothing else is saved in its place")
    finally:
        net.post_read = real_post
        poipiku._fresh.clear(); poipiku._failed.clear(); poipiku._site_off = 0.0

    # net: a FILE refused with 403 on a signed link is asked for again once with the link the site gives now; a signed link counts by its path in the refusals
    class Signed(http.server.BaseHTTPRequestHandler):
        hits = []

        def log_message(self, *args):
            pass

        def do_GET(self):
            Signed.hits.append(self.path)
            ok = "Signature=new" in self.path
            body, kind = (jpeg((10, 120, 10), (32, 24)), "image/jpeg") if ok else (b"<Error><Code>AccessDenied</Code></Error>", "text/xml")
            self.send_response(200 if ok else 403)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Signed)
    folder = pathlib.Path(tempfile.mkdtemp(dir=WORK))
    host = net.urllib.parse.urlparse(base).hostname
    net.RENEWERS[host] = lambda url: url.replace("Signature=old", "Signature=new")
    try:
        got = net.download(base + "/000000002/a.png?Expires=1&Signature=old", folder)
        check(got[2] == ".jpg" and [h.partition("?")[2][-13:] for h in Signed.hits] == ["Signature=old", "Signature=new"], "a signed file that is refused is asked for again once, with the new link", Signed.hits)
        Signed.hits.clear()
        net.RENEWERS[host] = lambda url: None
        try:
            net.download(base + "/000000002/a.png?Expires=1&Signature=old", folder)
            refused = False
        except Exception as e:
            refused = "403" in net.reason(e)
        check(refused and len(Signed.hits) == 1, "...and when the site has no new link the refusal stands, asked once", Signed.hits)
        Signed.hits.clear()
        net.RENEWERS[host] = lambda url: url.replace("Signature=old", "Signature=older")
        try:
            net.download(base + "/000000002/a.png?Expires=1&Signature=old", folder)
        except Exception:
            pass
        check(len(Signed.hits) == 2, "...a new link that is refused too is not chased: one more try, no more", Signed.hits)
    finally:
        net.RENEWERS.pop(host, None)
    net._refused.clear()
    net._state["paused"] = {}
    for n in range(12):
        net._refusal("https://cdn.poipiku.com/000000002/a.png?Expires=1&Signature=s%d" % n, False, True)
    check(net.paused("https://cdn.poipiku.com/x") is None, "one file refused again and again with a new signature each time is one file, not a run of refusals")
    net._refused.clear()
    for n in range(net.FILE_REFUSALS):
        net._refusal("https://cdn.poipiku.com/000000002/%d.png?Expires=1&Signature=s" % n, False, True)
    check(net.paused("https://cdn.poipiku.com/x") is not None, "...while different files in a row still rest the site")
    net._refused.clear()
    net._state["paused"] = {}

    # the accounts a login follows: the authors of the Following feed (the cards of the public pages), paged by PG
    def card(uid, name, avatar="profile_20200101000000.jpeg"):
        return ('<div class="IllustThumb"><a class="IllustUser" href="/%s/"><img class="IllustUserThumb" src="https://cdn.poipiku.com/%09d/%s_120.jpg" alt="%s" decoding="async"/>'
                '<h2 class="IllustUserName">%s</h2></a><a class="IllustThumbImg" href="/%s/9.html"></a></div>' % (uid, int(uid), avatar, name, name, uid))

    def feed(page, cards, nxt):
        bar = "".join('<span class="PageBarItemFrame"><a class="BtnBase PageBarItem" href="/MyHomePcV.jsp?PG=%d">x</a></span>' % n for n in nxt)
        return "<html><body><section>%s</section><nav class=\"PageBar\">%s</nav></body></html>" % ("".join(cards), bar)

    pages_of = {0: feed(0, [card("2", "Artist A"), card("2", "Artist A"), card("3", "Artist &amp; B", "default_user.jpg")], [0, 1]),
                1: feed(1, [card("3", "Artist &amp; B", "default_user.jpg"), card("4", "Artist C")], [0, 1, 2]),
                2: feed(2, [card("4", "Artist C")], [1, 2])}
    asked, real = [], net.get_text
    net.get_text = lambda url, params=None, headers=None: (asked.append(dict(params or {})), (pages_of.get((params or {}).get("PG"), ""), url))[1]
    try:
        (name, pages), = list(poipiku.following("poipiku"))
        got = [a for page in pages for a in page]
        check([a["url"] for a in got] == ["https://poipiku.com/2/", "https://poipiku.com/3/", "https://poipiku.com/4/"] and name == ""
              and [a["name"] for a in got] == ["Artist A", "Artist & B", "Artist C"] and [p["PG"] for p in asked] == [0, 1, 2],
              "the Following feed is read page by page to the end, an author once, names unescaped", (got, asked))
        check(got[0]["avatar"] == "https://cdn.poipiku.com/000000002/profile_20200101000000.jpeg_120.jpg" and got[1]["avatar"] == "",
              "an author's own picture is the avatar, the default picture is none", got)
        pages_of.clear()
        pages_of[0] = "<html><body><a class=\"BtnBase LoginButton\" href=\"/LoginFormEmailPcV.jsp\">Login</a></body></html>"
        try:
            list(list(poipiku.following("poipiku"))[0][1])
            raised = False
        except RuntimeError as e:
            raised = "log in again" in str(e)
        check(raised, "a feed that shows the login page is an expired login, said plainly")
        pages_of[0] = feed(0, [], [])
        check(not [a for _n, pages in poipiku.following("poipiku") for page in pages for a in page], "a login that follows nobody gives an empty list, no error")
        pages_of[0] = feed(0, [card("5", "Artist D")], [0])
        asked.clear()
        check([a["url"] for _n, pages in poipiku.following("poipiku") for page in pages for a in page] == ["https://poipiku.com/5/"] and len(asked) == 1,
              "no link to a next page: the walk ends there, it never goes on by a guess", asked)
    finally:
        net.get_text = real

    # the Following feed is a LIST (a post header per post, the emoji keyboard below), not the grid of the public pages: read from a real post page's markup
    def item(uid, name, avatar="profile_20200101000000.jpeg"):
        return ('<div class="IllustItem  Upload" id="IllustItem_%s0"><div class="IllustItemUser"><a class="IllustItemUserThumb" href="/%s/" style="background-image:url(\'https://cdn.poipiku.com/%09d/%s_120.jpg\')"></a>'
                '<h2 class="IllustItemUserName"><a href="/%s/">%s</a></h2><span class="BtnBase UserInfoCmdFollow UserInfoCmdFollow_%s">x</span></div>'
                '<a class="IllustItemThumb" href="javascript:void(0)"><img class="IllustItemThumbImg" src="https://cdn.poipiku.com/%09d/1_640.jpg"/></a></div>' % (uid, uid, int(uid), avatar, uid, name, uid, int(uid)))
    list_pages = {0: feed(0, [item("2", "Artist A"), item("3", "Artist &amp; B", "default_user.jpg"), item("2", "Artist A")], [0, 1]), 1: feed(1, [item("4", "Artist C")], [0, 1])}
    asked, real = [], net.get_text
    net.get_text = lambda url, params=None, headers=None: (asked.append(dict(params or {})), (list_pages.get((params or {}).get("PG"), ""), url))[1]
    try:
        (_n, pages), = list(poipiku.following("poipiku"))
        got = [a for page in pages for a in page]
        check([(a["url"], a["name"]) for a in got] == [("https://poipiku.com/2/", "Artist A"), ("https://poipiku.com/3/", "Artist & B"), ("https://poipiku.com/4/", "Artist C")]
              and got[0]["avatar"] == "https://cdn.poipiku.com/000000002/profile_20200101000000.jpeg_120.jpg" and got[1]["avatar"] == "" and [p["PG"] for p in asked] == [0, 1],
              "the Following feed as a list (a post header per post) is read like the grid: authors once, names, avatars from the background image", (got, asked))
    finally:
        net.get_text = real

    # a post its artist closed with a password: gallery-dl says "Password is incorrect." for each, also when none was given. The password is kept per account and goes into the
    # listing; what stays closed is counted and said once, and the card dialog gets both
    from sourcerer import sync as _sync
    page_url = "https://poipiku.com/2/"
    shut = ("[poipiku][warning] 13698066: 'Password is incorrect.'", "[poipiku][warning] 13692369: 'Password is incorrect.'", "[poipiku][warning] no 'POIPIKU_LK' cookie set")
    given = {}
    closed = list(shut)

    def listing(url, section, options, fields, **kw):
        given["options"] = options
        given["taken"] = [kw["warn"](line) for line in closed]
        yield [{"url": "https://cdn.poipiku.com/000000002/013202411_YJMjMxhKf.png_640.jpg", "post": "13202427", "num": 1, "user": "2"}]
    real_items = poipiku._gdl.items
    poipiku._gdl.items = listing
    try:
        _sync._log.clear()
        batches = list(poipiku.pages(page_url))
        said = [e["text"] for e in _sync._log]
        check(len(batches) == 1 and "passwords" not in given["options"] and given["taken"] == [True, True, False],
              "a listing without a password gives gallery-dl none, and takes over the warnings about closed posts (not the others)", (given, said))
        check(len(said) == 1 and "2 posts are protected by a password and skipped (13698066, 13692369)" in said[0] and "Enter the artist's password on the card" in said[0],
              "the posts a password closes are said once, with what to do", said)
        check(poipiku.protections()(page_url) == {"password": "", "locked": 2}, "...and counted for the card dialog", poipiku.protections()(page_url))
        list(poipiku.pages(page_url))
        check(len(_sync._log) == 1, "a look that finds the same posts closed does not say it again", [e["text"] for e in _sync._log])

        check(poipiku.set_password(page_url, " hunter2 ") is True and poipiku.password_of(page_url) == "hunter2" and poipiku.set_password(page_url, "hunter2") is False,
              "the artist's password is kept per account (trimmed); the same one again is no change")
        check(poipiku.protections()(page_url)["locked"] == 0, "a new password forgets what was counted: it is unknown until the next look")
        list(poipiku.pages(page_url))
        said = [e["text"] for e in _sync._log]
        check(given["options"].get("passwords") == "hunter2" and len(said) == 2 and "The password saved on the card does not open them." in said[1],
              "the password goes to gallery-dl as its own option, and a password that opens nothing is said so", (given["options"], said))

        closed.clear()
        list(poipiku.pages(page_url))
        check(poipiku.protections()(page_url) == {"password": "hunter2", "locked": 0} and len(_sync._log) == 2, "a password that opens everything leaves nothing counted and nothing said")
        check(poipiku.set_password(page_url, "") is True and poipiku.password_of(page_url) == "", "an empty one forgets it")
    finally:
        poipiku._gdl.items = real_items
    try:
        import inspect
        from gallery_dl.extractor import poipiku as gdl_poipiku
        check('"passwords"' in inspect.getsource(gdl_poipiku.PoipikuExtractor._init), "gallery-dl still reads the option `passwords` (the name this version of Sourcerer hands the password over by)")
    except ImportError:
        pass

    # ... and the card: its save carries the passwords of its PoiPiku links, the state gives them back, a changed one makes the account walk everything again
    real_background = server._background
    server._background = lambda fn, *a, **k: None
    try:
        client = server.app.test_client()
        link = "https://poipiku.com/77/"
        aid = client.post("/api/artists", json={"name": "Artist PW", "sources": ["poipiku.com/77", "https://x.com/someone"], "passwords": {"poipiku.com/77": " pw77 ", "https://x.com/someone": "no"}}).get_json()["id"]

        def source():
            return next(s for a in client.get("/api/state").get_json()["artists"] if a["id"] == aid for s in a["sources"] if s["url"] == link)
        check(source().get("password") == "pw77" and poipiku.password_of(link) == "pw77", "the card's save keeps the artist's password for its PoiPiku link, and the state gives it back", source())
        check(poipiku.password_of("https://poipiku.com/78/") == "" and not any(v == "no" for v in poipiku._setting(poipiku.PASSWORDS).values()),
              "...another account's is not touched, and a link of another site keeps none")
        with db.connect() as con:
            sid = con.execute("SELECT id FROM sources WHERE artist_id = ? AND url = ?", (aid, link)).fetchone()[0]
            con.execute("UPDATE sources SET complete = 1 WHERE id = ?", (sid,))
            con.execute("INSERT INTO snapshots (source_id, fetched, data) VALUES (?, '2026-01-01 00:00:00', x'00')", (sid,))
        client.put("/api/artists/%d" % aid, json={"name": "Artist PW", "sources": [link, "https://x.com/someone"], "passwords": {link: "pw77"}})
        with db.connect() as con:
            same = (con.execute("SELECT complete FROM sources WHERE id = ?", (sid,)).fetchone()[0], con.execute("SELECT COUNT(*) FROM snapshots WHERE source_id = ?", (sid,)).fetchone()[0])
        check(same == (1, 1), "the same password sent again changes nothing: the source stays complete, its snapshot stays", same)
        client.put("/api/artists/%d" % aid, json={"name": "Artist PW", "sources": [link, "https://x.com/someone"], "passwords": {link: "other"}})
        with db.connect() as con:
            changed = (con.execute("SELECT complete FROM sources WHERE id = ?", (sid,)).fetchone()[0], con.execute("SELECT COUNT(*) FROM snapshots WHERE source_id = ?", (sid,)).fetchone()[0])
        check(source().get("password") == "other" and changed == (0, 0),
              "a changed password makes the next look walk everything (the source is no longer complete) and drops its snapshot, which lacks the posts it opens", (source(), changed))
        client.put("/api/artists/%d" % aid, json={"name": "Artist PW", "sources": [link], "passwords": {link: ""}})
        check("password" not in source(), "an empty password in the dialog forgets it", source())
    finally:
        server._background = real_background

    # a follow made after the first look: its last post can be on any page of a feed ordered by time, so the next look walks the whole feed (never stops at a page of
    # known accounts) and Refresh all right after the first look still reads it (no minimum between looks)
    from sourcerer import follows, sync
    first = {0: feed(0, [card("2", "Artist A"), card("3", "Artist B")], [0, 1]), 1: feed(1, [card("4", "Artist C")], [0, 1])}
    second = {0: first[0], 1: feed(1, [card("4", "Artist C"), card("9", "Artist N")], [0, 1])}
    pages_of, saved = first, (follows.keys, accounts.label, accounts.saved, sync.enqueue, net.public_https, net.get_text)
    follows.keys, accounts.label, accounts.saved, sync.enqueue = (lambda: ["poipiku"]), (lambda k: "PoiPiku"), (lambda k: "t1"), (lambda *a, **k: 0)
    net.public_https = lambda url: True
    net.get_text = lambda url, params=None, headers=None: (pages_of.get((params or {}).get("PG"), ""), url)
    try:
        db.set_setting("import_follows", "1")

        def cards_of(url):
            with db.connect() as con:
                return con.execute("SELECT COUNT(*) FROM sources WHERE url = ?", (url,)).fetchone()[0]
        follows.look()
        check(all(cards_of("https://poipiku.com/%s/" % n) == 1 for n in (2, 3, 4)) and cards_of("https://poipiku.com/9/") == 0, "the first look makes a card of every author of the feed")
        pages_of = second
        follows.look()
        check(cards_of("https://poipiku.com/9/") == 1, "a follow whose post is on the second page of the feed is found by the next look, not skipped as 'known'")
    finally:
        follows.keys, accounts.label, accounts.saved, sync.enqueue, net.public_https, net.get_text = saved


def resume_checks():
    import os
    from sourcerer import sources, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-resume-"))
    folder = root / "Artist R"
    folder.mkdir()
    N, GOOD = 30, 12
    state = {"drop": True}

    def picture(n):
        return jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64, 48))

    class Cdn(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def finish(self):
            try:
                super().finish()
            except ConnectionError:                  # (the connection this handler closed on purpose)
                pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            if (state["drop"] and n >= GOOD) or n == 999:           # the connection is gone / closes in the middle of a file
                body = picture(1)
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(body) * 2 if n == 999 else len(body)))
                self.end_headers()
                if n == 999:
                    self.wfile.write(body)
                self.close_connection = True
                self.connection.close()
                return
            body = picture(n)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)

    def pages(url):
        for first in range(0, N, 10):                                     # three pages of ten, newest first
            yield [Media(remote_key="r%d" % n, url="%s/%d.jpg" % (base, n), post_url="p", posted="", name="n%d" % n, filename="") for n in range(first, first + 10)]
    fake = types.SimpleNamespace(KIND="fake", LABEL="Fakesite", match=lambda url: url.startswith("https://fake.test/"), pages=pages, profile=lambda url: {})
    sources.SITES.insert(0, fake)
    retries, net.RETRIES = net.RETRIES, 1
    try:
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = 21")
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (21, 'Artist R', ?, 'together', 'keep_all', 1, 0)", (str(folder),))
            con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (21, 21, 'fake', 'https://fake.test/r', 1)")    # (read to its end by an earlier sync)
        old = folder / ".aaaaaaaaaaaa.part"
        old.write_bytes(b"x")
        os.utime(old, (time.time() - 7200, time.time() - 7200))
        fresh = folder / ".bbbbbbbbbbbb.part"
        fresh.write_bytes(b"x")
        sync._sync_artist(21)                                              # the connection drops after the first files
        with db.connect() as con:
            saved = con.execute("SELECT COUNT(*) FROM files WHERE artist_id = 21 AND path IS NOT NULL").fetchone()[0]
            complete = con.execute("SELECT complete FROM sources WHERE id = 21").fetchone()[0]
            counted = con.execute("SELECT COUNT(*) FROM failures WHERE artist_id = 21").fetchone()[0]
        check(0 < saved < N, "an interrupted sync keeps what it saved and not more", saved)
        check(complete == 0, "... and leaves the source to be walked again (its early stop would skip what was never saved)", complete)
        check(counted == 0, "a connection that dropped is not counted against the files (they are not given up on)", counted)
        check(not old.exists() and fresh.exists(), "the leftover of a cut-off download is cleaned up, one that is being written is not")
        check(not [f for f in folder.glob(".*.part") if f != fresh], "no unfinished file stays behind")
        state["drop"] = False
        sync._sync_artist(21)                                              # later: the connection is back
        with db.connect() as con:
            files = [r[0] for r in con.execute("SELECT path FROM files WHERE artist_id = 21 AND path IS NOT NULL")]
            complete = con.execute("SELECT complete FROM sources WHERE id = 21").fetchone()[0]
        check(len(files) == N and all(os.path.isfile(f) for f in files), "the next sync downloads the files that are missing, all %d are there" % N, len(files))
        check(complete == 1, "... and the source is complete again")
        # a file that was cut off in the middle is no file
        try:
            net.download("%s/999.jpg" % base, folder)
            check(False, "a connection that closes in the middle of a file is an error")
        except Exception:
            check(not [f for f in folder.glob(".*.part") if f != fresh], "a connection that closes in the middle of a file is an error, no part of it is kept")
    finally:
        net.RETRIES = retries
        sources.SITES.remove(fake)

    # automatic sync: what it queues, and when
    sync._running.pop(21, None)                                            # (the worker takes a card out of this when it is done; the test ran it by hand)
    queued_before = list(sync._queue)
    spawn, sync._spawn = sync._spawn, lambda: None
    try:
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (31, 32, 33, 34)")
            for i, (name, auto, listed, last) in enumerate((("Auto", 1, 0, "datetime('now')"), ("Manual", 0, 0, "datetime('now')"),
                                                            ("Listed auto", 1, 1, "datetime('now')"), ("Never read", 0, 1, "NULL"))):
                con.execute("INSERT INTO artists (id, name, auto_download, listed, last_sync) VALUES (?, ?, ?, ?, %s)" % last, (31 + i, name, auto, listed))
        sync._queue.clear()
        sync.enqueue(auto=True)
        queued, modes = set(sync._queue), dict(sync._modes)
        check(21 in queued and 31 in queued, "automatic sync queues the cards with auto-download", sorted(queued))
        check(time.monotonic() - sync._swept < 5, "a sweep that queued cards is remembered: the automatic sync due minutes later is skipped")
        check(32 not in queued and 33 not in queued, "... and not the ones without it, nor a card that is only listed")
        check(34 not in queued and modes.get(31) is None, "... and not a listed card that was never read either: nothing reads a follow in the background (v0.86), the cards with auto-download download", (sorted(queued), modes))
        sync._queue.clear()
        client = server.app.test_client()
        client.post("/api/artists/33/auto-download", json={"on": True})
        with db.connect() as con:
            listed = con.execute("SELECT listed FROM artists WHERE id = 33").fetchone()[0]
        sync.enqueue(auto=True)
        check(listed == 0 and 33 in sync._queue, "switching auto-download on takes a listed card into the routine", (listed, sorted(sync._queue)))
    finally:
        sync._spawn = spawn
        sync._queue.clear()
        sync._queue.extend(queued_before)
        sync._modes.clear()
        sync._auto.clear()
    now = time.time()
    saved_settings = {k: db.get_setting(k) for k in ("refresh_hours", "next_auto")}
    try:
        db.set_setting("refresh_hours", "6")
        db.set_setting("next_auto", str(now + 3600))
        check(not sync._auto_due(now), "automatic refresh waits for its time")
        db.set_setting("next_auto", str(now - 5 * 86400))                  # (Sourcerer was closed for days)
        check(sync._auto_due(now), "... and is due as soon as Sourcerer runs after it was closed for days")
        nxt = float(db.get_setting("next_auto"))
        check(now + 6 * 3600 * 0.85 - 1 <= nxt <= now + 6 * 3600 * 1.2 + 1 and not sync._auto_due(now), "... then the next one is set hours ahead", nxt - now)
        db.set_setting("next_auto", "")                                    # (a first start, or the hours were just changed: the start's own refresh covers now)
        first = sync._auto_due(now)
        kept = float(db.get_setting("next_auto") or 0)
        check(not first and now + 6 * 3600 * 0.85 - 1 <= kept <= now + 6 * 3600 * 1.2 + 1, "no time kept yet: the first refresh falls due hours from now, not at once", (first, kept - now))
        db.set_setting("refresh_hours", "0")
        db.set_setting("next_auto", str(now - 100))
        check(not sync._auto_due(now), "switched off, it never starts")
    finally:
        for k, v in saved_settings.items():
            db.set_setting(k, v or "")


# ---- what a card already has, and the date of a saved file ------------------------------------------------------------------------------------

def sweep_checks():
    """2026-11-28: a source that never became complete (a few files that never came) was read page by page to its very first post at every start -- minutes on a big forum
    artist, with other cards waiting. A sweep (the scan at start, the automatic sync, Refresh all) takes what is new: it stops at the first known post; a download asked for on the card
    still walks the whole history, and a source with nothing saved is walked to its end as ever."""
    from sourcerer import sources, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-sweep-"))
    reads = []

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            body = jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64, 48))
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)

    def pages(url):
        for first in range(0, 30, 10):                                    # three pages of ten, newest first
            reads.append((url, first))
            yield [Media(remote_key="s%d" % n, url="%s/%d.jpg" % (base, n), post_url="p", posted="", name="n%d" % n, filename="") for n in range(first, first + 10)]
    fake = types.SimpleNamespace(KIND="fake", LABEL="Sweepsite", match=lambda url: url.startswith("https://sweep.test/"), pages=pages, profile=lambda url: {})
    sources.SITES.insert(0, fake)
    try:
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (41, 42, 43, 44)")
            for aid, name, complete, known in ((41, "Sweep A", 0, 10), (42, "Sweep B", 1, 10), (43, "Sweep C", 0, 0), (44, "Sweep D", 0, 0)):
                folder = root / name
                folder.mkdir()
                con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (?, ?, ?, 'together', 'keep_all', 1, 0)", (aid, name, str(folder)))
                con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (?, ?, 'fake', ?, ?)", (aid, aid, "https://sweep.test/%d" % aid, complete))
                for n in range(known):                                    # (the newest ten are saved already)
                    path = folder / ("s%d.jpg" % n)
                    path.write_bytes(jpeg((n, n, n), (8, 8)))
                    con.execute("INSERT INTO files (artist_id, source_id, remote_key, sha256, path) VALUES (?, ?, ?, ?, ?)", (aid, aid, "s%d" % n, "h%d" % n, str(path)))

        def count(aid):
            with db.connect() as con:
                return (con.execute("SELECT COUNT(*) FROM files WHERE artist_id = ? AND path IS NOT NULL", (aid,)).fetchone()[0],
                        con.execute("SELECT complete FROM sources WHERE artist_id = ?", (aid,)).fetchone()[0])
        reads.clear()
        sync._sync_artist(41, auto=True)
        check(len(reads) == 1 and count(41) == (10, 0), "a sweep stops an incomplete source at its first known post: one page, nothing old downloaded, still not complete", (reads, count(41)))
        reads.clear()
        sync._sync_artist(42, auto=True)
        check(len(reads) == 1 and count(42) == (10, 1), "... as a complete source always did", (reads, count(42)))
        reads.clear()
        sync._sync_artist(43, auto=True)
        check(len(reads) == 3 and count(43) == (30, 1), "a source with nothing saved has no known post to stop at: a sweep walks it to its end, and it is complete then", (reads, count(43)))
        reads.clear()
        sync._sync_artist(41)                                              # the card's own Download / Refresh: the whole history
        check(len(reads) == 3 and count(41) == (30, 1), "a download asked for on the card walks the whole history and completes the source", (reads, count(41)))
        reads.clear()
        sync._sync_artist(42, mode="download")                             # Download whole artist on a complete source whose older posts are missing
        check(len(reads) == 3 and count(42) == (30, 1), "Download whole artist walks a complete source to its end and gets the older posts it lacks", (reads, count(42)))
        reads.clear()
        sync._sync_artist(42, mode="download")                             # pressed again: every page again, nothing fetched twice
        check(len(reads) == 3 and count(42) == (30, 1), "... and on every press: a second one reads every page again and saves nothing twice", (reads, count(42)))
        # a backlog is not downloaded in one go by a sweep: SWEEP_FILES of it, the rest held for the next sweep, which walks on (nothing is complete until it is all there)
        real_cap, sync.SWEEP_FILES = sync.SWEEP_FILES, 12
        try:
            sync._sync_artist(44, auto=True)
            with db.connect() as con:
                held = con.execute("SELECT COUNT(*) FROM failures WHERE artist_id = 44").fetchone()[0]
                pending = con.execute("SELECT pending FROM artists WHERE id = 44").fetchone()[0]
            check(count(44) == (12, 0) and held == 18 and pending == 18, "a sweep downloads the newest SWEEP_FILES of a backlog, holds the rest, and the source stays incomplete", (count(44), held, pending))
            sync._sync_artist(44, auto=True)
            check(count(44) == (24, 0), "the next sweep walks on (held files mean unfinished, so no early stop) and takes the next ones", count(44))
            sync._sync_artist(44, auto=True)
            with db.connect() as con:
                held = con.execute("SELECT COUNT(*) FROM failures WHERE artist_id = 44").fetchone()[0]
            check(count(44) == (30, 1) and held == 0, "the last sweep gets the rest, nothing is held, and the source is complete", (count(44), held))
        finally:
            sync.SWEEP_FILES = real_cap
    finally:
        sources.SITES.remove(fake)
        with db.connect() as con:
            for table in ("files", "sources", "failures"):
                con.execute("DELETE FROM %s WHERE artist_id IN (41, 42, 43, 44)" % table)
            con.execute("DELETE FROM artists WHERE id IN (41, 42, 43, 44)")
        for aid in (41, 42, 43, 44):
            sync._running.pop(aid, None)


def review_checks():
    """2026-11-28, the review of the first start-scan change and the log of a real start."""
    from sourcerer import accounts
    from sourcerer.sources import x as xsrc

    def quiet():                                                     # (no site paused, nothing said against Sourcerer)
        net._state["paused"], net._state["unfriendly"] = {}, {}
    # 1. a refused file counts by its address, signed or not: a forum that routes through index.php? names its file in the query
    check(net._unsigned("https://cdn.poipiku.com/1/a.png?Expires=1&Signature=s&Key-Pair-Id=K") == "https://cdn.poipiku.com/1/a.png"
          and net._unsigned("https://f.example/forum/index.php?attachments/12/") == "https://f.example/forum/index.php?attachments/12/"
          and net._unsigned("https://f.example/x.php?a=1&Signature=s&b=2") == "https://f.example/x.php?a=1&b=2", "only a signed link's signature is cut from the address of a refused file")
    net._refused.clear()
    quiet()
    try:
        for n in range(net.FILE_REFUSALS - 1):
            net._refusal("https://forum.example/forum/index.php?attachments/%d/" % n, False, True)
        check(net.paused("https://forum.example/") is None, "seven different files of a forum that routes through index.php? are not yet a run of refusals")
        net._refusal("https://forum.example/forum/index.php?attachments/99/", False, True)
        check(net.paused("https://forum.example/") is not None, "... the eighth rests the forum: its files are not one file")
        # 2. a kind of request with a small window of its own (X's timelines) is left alone before it is empty, not at 3 left
        quiet()
        reset = str(int(time.time() + 600))
        net.announce("https://x.com/i/api/graphql/x/UserPhotoTimeline", {"x-rate-limit-limit": "50", "x-rate-limit-remaining": "30", "x-rate-limit-reset": reset}, "UserPhotoTimeline")
        check(net.paused("https://x.com") is None, "X with most of its window left is not rested")
        net.announce("https://x.com/i/api/graphql/x/UserPhotoTimeline", {"x-rate-limit-limit": "50", "x-rate-limit-remaining": "5", "x-rate-limit-reset": reset}, "UserPhotoTimeline")
        rest = net.paused("https://x.com")
        check(rest is not None and 600 < rest[0] - time.time() < 760 and "nearly used up" in rest[1], "X with 5 of 50 left rests until its window reopens, before 429 and not at 3 left", rest)
        quiet()
        net.announce("https://m.example/api/v1/x", {"X-RateLimit-Limit": "300", "X-RateLimit-Remaining": "2", "X-RateLimit-Reset": reset}, "")
        check(net.paused("https://m.example") is None, "a site whose window is one for all requests (Mastodon's) is waited for by window_wait, not rested")
        # 3. the log says what lane a forum is read on
        entry = ["d", {"/forum/index.php": [60, 0]}]
        net._fast.add("lane.example")
        check(net._tally_text("lane.example", entry).endswith("; quiet lane"), "the tally names the quiet lane")
        net._fast.discard("lane.example")
        net._clean["lane.example"] = 5
        check("careful lane (5 of %d quiet requests" % net.FRIENDLY_AFTER in net._tally_text("lane.example", entry), "... and the careful one, with how far it is from the quiet one")
        net._clean.pop("lane.example", None)
        check(net._tally_text("plain.example", entry).endswith("(/forum/index.php 60)"), "... and nothing for a site with no such lane")
    finally:
        net._refused.clear()
        quiet()
        net._fast.discard("lane.example")
        net._clean.pop("lane.example", None)

    # 4. a forum's avatars and thumbnails carry the login: a forum for members only answers a visitor with a 403 (v0.79's "sent no picture" for every card)
    key = "xenforo:pub.example"
    accounts._write(key, {"key": key, "saved": accounts._now(), "how": "test", "state": "ok", "checked": accounts._now(), "why": "", "base": "https://pub.example/forum",
                          "cookies": [{"name": "xf_user", "value": "1,a", "domain": "pub.example", "path": "/", "expires": 0}]})
    try:
        check(accounts.account_for("https://pub.example/forum/data/avatars/m/1/2.jpg") == key and accounts.account_for("https://pub.example/forum/data/xfmg/thumbnail/1/2-x.jpg") == key
              and accounts.headers_for("https://pub.example/forum/data/avatars/m/1/2.jpg"), "a forum's avatars and gallery thumbnails carry its login (a forum for members only refuses a visitor)")
        check(accounts.account_for("https://pub.example/forum/index.php?members/1/") == key and accounts.account_for("https://pub.example/forum/data/attachments/0/1-x.jpg") == key,
              "... so do its pages and its attachment copies")
        check(accounts.account_for("https://cdn.poipiku.com/1/a.png") is None, "PoiPiku's picture hosts still carry none")
    finally:
        accounts._path(key).unlink(missing_ok=True)

    # 4b. a member the Media Gallery does not know has no page there (404): nothing to list and nothing else asked (v0.81 read the attachment browser, whose error page rested the forum)
    from sourcerer.sources import _gdl
    forum = serve(Forum)
    real_uses, real_items = xenforo._uses_media_gallery, _gdl.items

    def no_page(*args, **kw):
        raise _gdl.Failed("HttpError: '404 Not Found' for '%s/media/users/tester.12/'" % forum)
        yield                                                      # (a generator, like gallery-dl's listing)
    xenforo._uses_media_gallery, _gdl.items = (lambda url: True), no_page
    try:
        MODE["hits"].clear()
        got = [m for page in xenforo.pages(forum + "/members/tester.12/") for m in page]
        check(got == [] and not [h for h in MODE["hits"] if "attachment-browser" in h] and net.paused(forum + "/") is None,
              "a member the gallery does not know (404 on its page) has nothing to list: no warning, no other page asked, no rest", (got, MODE["hits"]))
    finally:
        xenforo._uses_media_gallery, _gdl.items = real_uses, real_items

    con = db.connect()                                               # the rest v0.81 put on a forum is lifted once; another site's rest stays
    try:
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('paused', ?)",
                    (json.dumps({"forum.example": [time.time() + 999, "it let only a browser through"], "other.example": [time.time() + 999, "it asked Sourcerer to slow down"]}),))
        db._lift_forum_rest(con)
        left = json.loads(con.execute("SELECT value FROM settings WHERE key = 'paused'").fetchone()[0])
        con.execute("DELETE FROM settings WHERE key = 'paused'")
        con.commit()
    finally:
        con.close()
    check(list(left) == ["other.example"], "v0.82 lifts the rest 'it let only a browser through' and no other", left)

    # 5. no line per picture while a site rests: a quiet 503, and no "failed" memory for an avatar
    client = server.app.test_client()
    real_picture = gallery.picture

    def resting(*a, **k):
        raise net.SlowDown("Forum rests until 02:26")
    gallery.picture = resting
    try:
        check(client.get("/api/gallery/rest1/0/thumb").status_code == 503, "a picture of a site that rests answers 503 (and the log does not say it once per picture)")
    finally:
        gallery.picture = real_picture

    # 6. X is listed by the account's id once it is known: UserByRestId allows 500 per window, UserByScreenName 150
    saved = (xsrc._ids, xsrc._gdl.available, xsrc._gdl.items, accounts.logged_in)
    seen = []
    try:
        db.set_setting("x_ids", "{}")
        xsrc._ids = None
        check(xsrc._remembered("Artist_A") is None and xsrc._remembered("Artist_A", "12345") == "12345" and xsrc._remembered("artist_a") == "12345"
              and xsrc._remembered("Artist_A", "no") == "12345", "X: an account's id is kept by its name, only a number is believed")
        xsrc._gdl.available, accounts.logged_in = (lambda: True), (lambda key: True)
        xsrc._gdl.items = lambda url, *a, **k: (seen.append(url), iter([]))[1]
        list(xsrc.pages("https://x.com/Artist_A"))
        list(xsrc.pages("https://x.com/Artist_B"))
        check(seen == ["https://x.com/id:12345/media", "https://x.com/Artist_B/media"], "X: a known account is listed by its id, an unknown one by its name", seen)
    finally:
        xsrc._ids, xsrc._gdl.available, xsrc._gdl.items, accounts.logged_in = saved
        db.set_setting("x_ids", "{}")


def fanbox_checks():
    """v0.80: Fanbox is pixivFanbox. Its key, label and module carry the new name, and what the old key kept in Userdata moves once."""
    import json
    from sourcerer import accounts, sources
    from sourcerer.sources import pixivfanbox
    check(pixivfanbox.KIND == "pixivfanbox" and pixivfanbox.LABEL == "pixivFanbox", "the site is pixivFanbox, kind pixivfanbox")
    check(sources.kind_of("https://artist.fanbox.cc") == "pixivfanbox" and accounts.key_for("https://artist.fanbox.cc/posts/1") == "pixivfanbox",
          "an address of the site finds the new kind and the new login")
    check(net.site_of("https://api.fanbox.cc/post.info") == "pixivfanbox" and "pixivfanbox" in net.BUDGETS and net.day_limit("pixivfanbox") == net.BUDGETS["pixivfanbox"],
          "the day's requests and rests of the site are counted under the new key")
    con = db.connect()
    try:
        con.execute("INSERT INTO artists (name) VALUES ('Artist A')")
        aid = con.execute("SELECT max(id) FROM artists").fetchone()[0]
        con.execute("INSERT INTO sources (artist_id, url, kind) VALUES (?, 'https://artist.fanbox.cc', 'fanbox')", (aid,))
        for key, value in (("follows_seen:fanbox", "3"), ("follows_read:fanbox:following", "stamp"), ("follows_seen:pixiv", "1"),
                           ("spent", json.dumps({"fanbox": ["d", 5], "x": ["d", 1]})), ("paused", json.dumps({"fanbox": [1, "why"]})),
                           ("speed_tune", json.dumps({"limit_fanbox": 123, "pace": 4})),
                           ("ui_prefs", json.dumps({"sourcerer.browse.hidden": json.dumps({"Fanbox": True, "X": True}), "sourcerer.view": "gallery"}))):
            con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
        db._rename_fanbox(con)
        con.commit()
        get = lambda k: (con.execute("SELECT value FROM settings WHERE key = ?", (k,)).fetchone() or [None])[0]   # noqa: E731
        check(con.execute("SELECT kind FROM sources WHERE artist_id = ?", (aid,)).fetchone()[0] == "pixivfanbox", "a card's Fanbox source takes the new kind")
        check(get("follows_seen:pixivfanbox") == "3" and get("follows_read:pixivfanbox:following") == "stamp" and get("follows_seen:fanbox") is None
              and get("follows_read:fanbox:following") is None and get("follows_seen:pixiv") == "1", "the follow list's stamps move, other sites' stay", get("follows_seen:pixivfanbox"))
        check(json.loads(get("spent")) == {"pixivfanbox": ["d", 5], "x": ["d", 1]} and json.loads(get("paused")) == {"pixivfanbox": [1, "why"]},
              "the day's count and the rest move under the new key")
        check(json.loads(get("speed_tune")) == {"limit_pixivfanbox": 123, "pace": 4}, "the limit the slider was moved to is kept")
        prefs = json.loads(get("ui_prefs"))
        check(json.loads(prefs["sourcerer.browse.hidden"]) == {"pixivFanbox": True, "X": True} and prefs["sourcerer.view"] == "gallery", "a hidden site stays hidden under its new name")
        db._rename_fanbox(con)                                       # (once more: nothing left to move, nothing breaks)
        check(json.loads(get("spent")) == {"pixivfanbox": ["d", 5], "x": ["d", 1]}, "moving twice changes nothing")
        con.execute("DELETE FROM artists WHERE id = ?", (aid,))
        con.commit()
    finally:
        con.close()
    # the follow list: the site's answer is not documented -- a list of entries with a `user`, a flat list, or one wrapped in an object
    flat = {"creatorId": "artist-a", "name": "Artist A", "iconUrl": "https://img.example/a.png", "userId": "1"}
    nested = {"creatorId": "artist-b", "user": {"name": "Artist B", "iconUrl": "https://img.example/b.png"}}
    answers = {"fanbox/creator.listFollowing": {"body": [nested, flat]}, "fanbox/plan.listSupporting": {"body": {"plans": [dict(nested, creatorId="artist-c")]}}}
    real = net.get_json
    net.get_json = lambda url, *a, **k: answers["fanbox/" + url.rsplit("/", 1)[1]]
    try:
        got = [acc for _name, pages in pixivfanbox.following("pixivfanbox") for page in pages for acc in page]
        check([a["url"] for a in got] == ["https://artist-b.fanbox.cc", "https://artist-a.fanbox.cc", "https://artist-c.fanbox.cc"]
              and [a["name"] for a in got] == ["Artist B", "Artist A", "Artist B"],
              "the follow list is read from entries with a user, flat entries and a list wrapped in an object", [(a["url"], a["name"]) for a in got])
        check(got and got[1]["avatar"] == "https://img.example/a.png" and got[0]["avatar"] == "https://img.example/b.png", "... with the picture of either kind")
        answers["fanbox/creator.listFollowing"] = {"body": {"creators": [flat]}}
        got = [acc for _name, pages in pixivfanbox.following("pixivfanbox") for page in pages for acc in page]
        check(got and got[0]["url"] == "https://artist-a.fanbox.cc", "a list wrapped under `creators` is read too")
        shapes = []
        import logging
        class Catch(logging.Handler):
            def emit(self, record):
                shapes.append(record.getMessage())
        handler = Catch()
        pixivfanbox.log.addHandler(handler)
        answers["fanbox/creator.listFollowing"] = {"body": {"total": 3, "weird": "x"}}
        got = [acc for _name, pages in pixivfanbox.following("pixivfanbox") for page in pages for acc in page]
        pixivfanbox.log.removeHandler(handler)
        check(not [a for a in got if a["url"] != "https://artist-c.fanbox.cc"] and any("an object with total, weird" in s for s in shapes),
              "an answer nothing can be read from is named in the log by its kind and field names", shapes)
    finally:
        net.get_json = real
    # v0.104: Sourcerer's own listing is the main path, gallery-dl the fallback -- the checks of gallery-dl's walk below ask it as if the own listing had not read the API lately
    def via_gdl():
        pixivfanbox._verdict.update(stamp=accounts.saved("pixivfanbox"), at=time.time(), gdl=True)
    # a post only a supporter may read comes with its cover and nothing else: it is counted and told, the posts with files are listed as ever
    from sourcerer import sync
    from sourcerer.sources import _gdl
    def listing(*args, **kw):
        yield [{"url": "https://downloads.fanbox.cc/images/post/1/a.jpeg", "post": "1", "num": 1, "file": "f1", "key": "a", "ext": "jpeg", "user": "artist-a", "locked": False, "fee": 0},
               {"url": "https://downloads.fanbox.cc/images/post/2/c.jpeg", "post": "2", "num": 0, "cover": True, "locked": True, "fee": 500, "user": "artist-a"},
               {"url": "https://downloads.fanbox.cc/images/post/3/c.jpeg", "post": "3", "num": 0, "cover": True, "locked": True, "fee": 1000, "user": "artist-a"}]
    said, real = [], (_gdl.items, _gdl.available, accounts.logged_in, sync.event)
    _gdl.items, _gdl.available, accounts.logged_in, sync.event = listing, (lambda: True), (lambda key: True), (lambda level, text, artist=None: said.append(text))
    pixivfanbox._told.clear()
    via_gdl()
    try:
        got = [m for page in pixivfanbox.pages("https://artist-a.fanbox.cc") for m in page]
    finally:
        _gdl.items, _gdl.available, accounts.logged_in, sync.event = real
    check([m.remote_key for m in got] == ["fanbox:1:f1"], "only a post with a file is listed (a cover is a cut of one of its pictures)", [m.remote_key for m in got])
    check(len(said) == 1 and "2 posts of artist-a are for supporters" in said[0] and "from 500 yen" in said[0], "posts for supporters are told once, with the plan they need", said)
    # gallery-dl asks every post for its body, and when that fails it says "Skipping post" and yields the COVER only: that used to look like an empty creator
    # (and a source read to its end). A walk that lost posts fails with the site's words, and one that lost three stops asking.
    def refused(reason, n, with_file=False):
        def gen(*args, **kw):
            for i in range(n):
                kw["warn"]("[fanbox][warning] Skipping post %d (HttpError: '%s' for 'https://api.fanbox.cc/post.info?postId=%d')" % (100 + i, reason, 100 + i))
            yield [{"url": "https://downloads.fanbox.cc/images/post/1/c%d.jpeg" % i, "post": str(100 + i), "num": 0, "cover": True, "locked": False, "fee": 0, "user": "artist-a"} for i in range(n)] + \
                  ([{"url": "https://downloads.fanbox.cc/images/post/1/a.jpeg", "post": "1", "num": 1, "file": "f1", "key": "a", "ext": "jpeg", "user": "artist-a", "locked": False, "fee": 0}] if with_file else [])
        return gen

    def walk(gen):
        _gdl.items = gen
        net._state["paused"] = {}
        if pixivfanbox._verdict["text"]:
            pixivfanbox._verdict["gdl"] = True           # (a held verdict keeps the login it was given for)
        else:
            via_gdl()
        try:
            return [m for page in pixivfanbox.pages("https://artist-a.fanbox.cc") for m in page], None
        except Exception as e:                                           # noqa: BLE001
            return [], e
        finally:
            _gdl.items = listing
    import requests as _rq

    def answers(code, kind, body):
        """net.get_json as a site that refuses: raises the HTTPError of an answer with this status, content type and body."""
        def fn(url, params=None, headers=None):
            resp = _rq.Response()
            resp.status_code, resp._content, resp.encoding, resp.url = code, body.encode("utf-8"), "utf-8", url
            resp.headers["Content-Type"] = kind
            resp.headers["Server"] = "cloudflare"
            raise _rq.HTTPError("%d" % code, response=resp)
        return fn
    block_page = '<html><head><title>FANBOX</title><style>a{}</style></head><body>ブロックされました あなたの環境からはFANBOXにアクセスできません。 &copy; pixiv</body></html>'
    real_probe_get, real_saved = net.get_json, accounts.saved
    _gdl.items, _gdl.available, accounts.logged_in, sync.event = listing, (lambda: True), (lambda key: True), (lambda level, text, artist=None: said.append(text))
    try:
        got, err = walk(refused("429 Too Many Requests", 3))
        check(isinstance(err, net.SlowDown) and net.paused("https://www.fanbox.cc") is not None, "posts refused with a 429: the site rests and the walk fails, it is not an empty creator", err)
        net.get_json = answers(403, "application/json", '{"error": "forbidden"}')
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        got, err = walk(refused("403 Forbidden", 3))
        check(err is not None and type(err).__name__ == "LoginRequired", "posts refused with a 403 and a JSON answer to Sourcerer's own request ask for a new login", err)
        # the log of 2026-11-28: every post of two creators answered 403 to gallery-dl, the lists and the follows answered 200 -- "log in again" was no answer
        net.get_json = answers(403, "text/html; charset=UTF-8", block_page)
        got, err = walk(refused("403 Forbidden", 3))
        check(type(err).__name__ == "RuntimeError" and "blocks the requests for posts" in str(err) and "ブロックされました" in str(err) and "not the login" in str(err),
              "posts refused with the site's own block page, for Sourcerer's request too, are no login problem: the page's words are in the message", err)
        calls = []
        _gdl.items = lambda *a, **k: calls.append(1) or listing()
        got, err = walk(_gdl.items)
        check(not calls and err is not None and "blocks the requests for posts" in str(err), "the next creator is not tried on gallery-dl again: three requests each, all refused", (calls, err))
        accounts.saved = lambda key: "a new login"
        got, err = walk(refused("403 Forbidden", 3))
        accounts.saved = real_saved
        check(err is not None and "blocks the requests for posts" in str(err), "a new login is tried afresh (and, blocked again, says so again)", err)
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        got, err = walk(refused("500 Server Error", 1))
        check(isinstance(err, RuntimeError) and "could not read 1 posts" in str(err) and "500 Server Error" in str(err), "a creator whose only post could not be read is no empty creator", err)
        got, err = walk(refused("500 Server Error", 1, with_file=True))
        check(err is None and [m.remote_key for m in got] == ["fanbox:1:f1"], "one lost post among others is logged, the others are listed", (err, [m.remote_key for m in got]))
    finally:
        _gdl.items, _gdl.available, accounts.logged_in, sync.event = real
        net.get_json, accounts.saved = real_probe_get, real_saved
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        net._state["paused"] = {}
    # gallery-dl refused, Sourcerer's own request answered: it lists the creator itself -- pages of post.paginateCreator, post.info only for posts the library lacks
    import urllib.parse as _up

    def img(post, name, ext="png"):
        return {"id": name, "originalUrl": "https://downloads.fanbox.cc/images/post/%s/%s.%s" % (post, name, ext), "extension": ext, "width": 10, "height": 20}

    def post_of(post, date, body, **more):
        return {"body": {"post": dict({"id": post, "title": "Post " + post, "creatorId": "artist-a", "feeRequired": 0, "publishedDatetime": date, "body": body}, **more)}}
    infos = {"9": post_of("9", "2026-09-29T16:00:00+09:00", {"images": [img("9", "i9")]}),
             "8": post_of("8", "2026-11-27T18:48:17+09:00", {"images": [img("8", "a8"), img("8", "b8", "jpeg")]}),
             "7": post_of("7", "2026-11-20T17:00:00+09:00", {"blocks": [{"type": "p", "text": "words"}, {"type": "image", "imageId": "b"}, {"type": "image", "imageId": "a"}, {"type": "file", "fileId": "f1"}],
                                                             "imageMap": {"a": img("7", "a"), "b": img("7", "b", "jpeg"), "c": img("7", "unused")},
                                                             "fileMap": {"f1": {"id": "f1", "url": "https://downloads.fanbox.cc/files/post/7/f1.zip", "name": "extras", "extension": "zip"}}}),
             "5": post_of("5", "2026-10-02T10:00:00+09:00", {"images": [img("5", "i5")]}),
             "4": post_of("4", "2026-09-01T10:00:00+09:00", {"images": [img("4", "i4")]})}
    listed = {"1": [{"id": "9", "isPinned": True, "isRestricted": False, "feeRequired": 0}, {"id": "8", "isRestricted": False, "feeRequired": 0}, {"id": "7", "isRestricted": False, "feeRequired": 0},
                    {"id": "6", "isRestricted": True, "feeRequired": 1000}],
              "2": [{"id": "5", "isRestricted": False, "feeRequired": 0}, {"id": "4", "isRestricted": False, "feeRequired": 0}]}
    seen, foreign = [], []

    def own_api(url, params=None, headers=None):
        seen.append((url, dict(params or {}), dict(headers or {})))
        path = _up.urlparse(url).path.lstrip("/")
        if path == "post.paginateCreator":
            return {"body": {"pageUrls": ["https://api.fanbox.cc/post.listCreator?creatorId=artist-a&page=1", "https://api.fanbox.cc/post.listCreator?creatorId=artist-a&page=2"] + foreign}}
        if path == "post.listCreator":
            return {"body": {"posts": listed[_up.parse_qs(_up.urlparse(url).query)["page"][0]]}}
        if path == "post.info":
            return infos.get((params or {}).get("postId"), {"body": {"post": None}})
        raise AssertionError("an address nobody asked for: " + url)
    with db.connect() as con:
        con.execute("DELETE FROM artists WHERE id = 81")
        con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (81, 'Own A', ?, 'together', 'keep_all', 1, 0)", (str(WORK),))
        con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (81, 81, 'pixivfanbox', 'https://artist-a.fanbox.cc', 0)")
    saved_file = pathlib.Path(WORK) / "i5.png"
    saved_file.write_bytes(b"x")

    def own_walk(refuse=True, api=None):
        said_own, calls = [], []
        def gdl(*a, **k):
            calls.append(1)
            if refuse:
                yield from refused("403 Forbidden", 3)(*a, **k)
            else:
                yield []
        old = (_gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json)
        _gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json = gdl, (lambda: True), (lambda key: True), (lambda level, text, artist=None: said_own.append(text)), api or own_api
        seen.clear()
        pixivfanbox._told.clear()
        try:
            return [m for page in pixivfanbox.pages("https://artist-a.fanbox.cc") for m in page], None, calls, said_own
        except Exception as e:                                           # noqa: BLE001
            return [], e, calls, said_own
        finally:
            _gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json = old
    try:
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        with db.connect() as con:
            con.execute("INSERT INTO files (artist_id, source_id, remote_key, sha256, path) VALUES (81, 81, 'fanbox:5:i5', 'h5', ?)", (str(saved_file),))
        got, err, calls, said_own = own_walk()
        keys = [m.remote_key for m in got]
        check(err is None and calls == [] and not pixivfanbox._verdict["gdl"], "Sourcerer lists the creator itself: gallery-dl is not asked", (err, calls, keys))
        check(keys == ["fanbox:8:a8", "fanbox:8:b8", "fanbox:7:b", "fanbox:7:a", "fanbox:7:f1", "fanbox:9:i9", "fanbox:4:i4"],
              "...the posts' files in the order their blocks show them (an image no block shows is left out), the pinned post by its date", keys)
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(asked_info == ["9", "8", "7", "4"], "post.info is asked for the posts the library lacks only (not the closed 6, not the saved 5)", asked_info)
        check(all(h == {"Origin": "https://www.fanbox.cc"} for u, p, h in seen), "its requests carry the site's own headers only: Origin, no browser's", [h for u, p, h in seen][:2])
        check(len(said_own) == 1 and "1 posts of artist-a are for supporters (from 1000 yen)" in said_own[0], "a closed post is told, as with gallery-dl", said_own)
        first = [m for m in got if m.remote_key == "fanbox:7:f1"][0]
        check(first.filename == "extras.zip" and first.posted == "2026-11-20T08:00:00Z" and first.post_url.endswith("/@artist-a/posts/7"), "a file keeps its name, a post its time in UTC and its address", (first.filename, first.posted))
        got, err, calls, said_own = own_walk()
        check(err is None and calls == [] and [m.remote_key for m in got][:2] == ["fanbox:8:a8", "fanbox:8:b8"], "the next creator is listed by Sourcerer at once: gallery-dl is not asked", (err, calls))
        # nothing a page says is an address Sourcerer goes to: a page of the list that names another host ends the walk (what it holds would be missing from a source then called complete)
        foreign.append("https://evil.example/post.listCreator?page=9")
        got, err, calls, said_own = own_walk()
        check(type(err).__name__ == "RuntimeError" and "outside its API" in str(err) and not any("evil.example" in u for u, p, h in seen),
              "an address outside the API is not followed, and the walk says so instead of ending as if it were whole", (err, [u for u, p, h in seen][-2:]))
        foreign.clear()
        # a source read to its end stops at the first post it has saved, but not at the pinned post (it stands first whatever its date)
        with db.connect() as con:
            con.execute("UPDATE sources SET complete = 1, walked = datetime('now') WHERE id = 81")     # (walked lately: the weekly walk to the end is not due)
            con.execute("INSERT INTO files (artist_id, source_id, remote_key, sha256, path) VALUES (81, 81, 'fanbox:9:i9', 'h9', ?)", (str(saved_file),))
        got, err, calls, said_own = own_walk()
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(err is None and asked_info == ["8", "7"] and [m.remote_key for m in got] == ["fanbox:8:a8", "fanbox:8:b8", "fanbox:7:b", "fanbox:7:a", "fanbox:7:f1"],
              "a complete source stops at the first saved post, the saved pinned post on top does not stop it, and nothing older is asked for", (err, asked_info))
        # v0.106: a saved post the creator edited since (updatedDatetime) is read again, once; its new picture comes
        with db.connect() as con:
            con.executemany("INSERT INTO files (artist_id, source_id, remote_key, sha256, path, created) VALUES (81, 81, ?, ?, ?, '2026-11-28 00:00:00')",
                            [("fanbox:8:a8", "h8a", str(saved_file)), ("fanbox:8:b8", "h8b", str(saved_file))])
        listed["1"][1].update(publishedDatetime="2026-11-27T18:48:17+09:00", updatedDatetime="2026-12-01T10:00:00+09:00")
        infos["8"]["body"]["post"]["body"]["images"].append(img("8", "c8"))
        db.set_setting("fanbox_edits", "")
        got, err, calls, said_own = own_walk()
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(err is None and asked_info == ["8", "7"] and "fanbox:8:c8" in [m.remote_key for m in got], "a saved post edited after its files were saved is read again, and its new picture is listed", (err, asked_info))
        got, err, calls, said_own = own_walk()
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(err is None and asked_info == [], "...once: the next walk stops at it as at any saved post", (err, asked_info))
        with db.connect() as con:
            con.execute("UPDATE sources SET walked = '2026-01-01 00:00:00' WHERE id = 81")
        got, err, calls, said_own = own_walk()
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(err is None and asked_info == ["7", "4"], "a complete source whose weekly walk is due goes to its first post (an edit may be anywhere); saved posts cost no post.info", (err, asked_info))
        with db.connect() as con:
            con.execute("UPDATE sources SET walked = datetime('now') WHERE id = 81")
            con.execute("DELETE FROM files WHERE remote_key IN ('fanbox:8:a8', 'fanbox:8:b8')")
        for k in ("publishedDatetime", "updatedDatetime"):
            listed["1"][1].pop(k)
        infos["8"]["body"]["post"]["body"]["images"].pop()
        db.set_setting("fanbox_edits", "")
        saved_file.unlink()
        with db.connect() as con:
            con.execute("UPDATE sources SET complete = 0 WHERE id = 81")
        got, err, calls, said_own = own_walk()
        asked_info = [p["postId"] for u, p, h in seen if u.endswith("post.info")]
        check(err is None and asked_info == ["9", "8", "7", "5", "4"], "a saved post whose file is gone from the disk is asked for again", asked_info)
        # a post the list calls open whose post.info comes without a body is told with the closed ones; a post gone since the list (404) is passed over
        infos["8"]["body"]["post"]["body"] = None
        def own_gone(url, params=None, headers=None):
            if url.endswith("post.info") and (params or {}).get("postId") == "7":
                return answers(404, "application/json", '{"error": "not found"}')(url, params, headers)
            return own_api(url, params, headers)
        got, err, calls, said_own = own_walk(api=own_gone)
        check(err is None and [m.remote_key for m in got] == ["fanbox:5:i5", "fanbox:9:i9", "fanbox:4:i4"] and len(said_own) == 1 and "2 posts of artist-a are for supporters" in said_own[0],
              "a post with no body is a closed post, a post gone since the list is passed over, the rest is listed", (err, [m.remote_key for m in got], said_own))
        infos["8"]["body"]["post"]["body"] = {"images": [img("8", "a8"), img("8", "b8", "jpeg")]}
        # v0.104: the API is not documented -- an answer the own listing cannot read hands the creator to gallery-dl, and gallery-dl keeps it for FALLBACK_KEPT
        def own_odd(url, params=None, headers=None):
            if url.endswith("post.paginateCreator"):
                seen.append((url, dict(params or {}), dict(headers or {})))
                return {"body": {"pages": "elsewhere"}}
            return own_api(url, params, headers)
        got, err, calls, said_own = own_walk(refuse=False, api=own_odd)
        check(err is None and calls == [1] and pixivfanbox._gdl_now(), "an answer the own listing cannot read: gallery-dl lists the creator instead", (err, calls))
        got, err, calls, said_own = own_walk(refuse=False, api=own_odd)
        check(err is None and calls == [1] and not [u for u, p, h in seen if "paginateCreator" in u], "...and the next creators too, without asking the API in a way it does not read", (err, calls, seen))
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        def own_odd_later(url, params=None, headers=None):
            if "post.listCreator" in url and "page=2" in url:
                return {"body": {"weird": 1}}
            return own_api(url, params, headers)
        got, err, calls, said_own = own_walk(refuse=False, api=own_odd_later)
        check(type(err).__name__ == "RuntimeError" and "no post could be read" in str(err) and "weird" in str(err) and calls == [] and not pixivfanbox._gdl_now(),
              "an answer it cannot read after files were listed fails the walk (gallery-dl would list them again), named by its field names", (err, calls))
        # Sourcerer's own request for a post is refused with the site's block page: said, and remembered
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        def own_blocked(url, params=None, headers=None):
            if url.endswith("post.info"):
                return answers(403, "text/html; charset=UTF-8", block_page)(url, params, headers)
            return own_api(url, params, headers)
        got, err, calls, said_own = own_walk(api=own_blocked)
        check(type(err).__name__ == "RuntimeError" and "blocks the requests for posts" in str(err) and pixivfanbox._held() and not pixivfanbox._verdict["gdl"] and calls == [],
              "the site's block page for Sourcerer's own request is said and remembered, not tried again creator by creator", err)
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        got, err, calls, said_own = own_walk(api=lambda url, params=None, headers=None: answers(403, "application/json", '{"error": "forbidden"}')(url, params, headers))
        check(type(err).__name__ == "LoginRequired" and calls == [], "a JSON refusal of the creator's list asks for a new login", err)
    finally:
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
        with db.connect() as con:
            con.execute("DELETE FROM files WHERE artist_id = 81")
            con.execute("DELETE FROM sources WHERE artist_id = 81")
            con.execute("DELETE FROM artists WHERE id = 81")
    # the own listing numbers a post's files as gallery-dl does (cover, the pictures an old entry's html links, images, files): a file with no id is keyed
    # by its number, and remote_key is forever -- gallery-dl's own code is asked for its numbers here, in-process (a check, nothing of it ships)
    try:
        from gallery_dl.extractor import fanbox as gdl_fanbox
    except ImportError:
        gdl_fanbox = None
    if gdl_fanbox:
        import html as _html
        entry = {"id": "3", "creatorId": "artist-a", "feeRequired": 0, "publishedDatetime": "2020-01-02T03:04:05+09:00", "type": "entry", "title": "Old",
                 "coverImageUrl": "https://pixiv.pximg.net/c/1200x630_90_a2_g5/fanbox/public/images/post/3/cover/c.jpeg",
                 "body": {"html": '<p><a href="https://downloads.fanbox.cc/images/post/3/x.jpeg?a=1&amp;b=2"><img src="t.jpeg"></a> <a href="https://example.org/">a link</a></p>'
                                  '<img data-src-original="https://fanbox.pixiv.net/images/entry/3/y.png">',
                          "images": [img("3", "i3")], "files": [{"id": "f3", "url": "https://downloads.fanbox.cc/files/post/3/f3.pdf", "name": "notes", "extension": "pdf"}]}}
        fake = types.SimpleNamespace(_meta_user=False, _meta_plan=False, _meta_comments=False, embeds=False, parse_datetime_iso=lambda s: s,
                                     _sort_map=lambda body, key, ids: gdl_fanbox.FanboxExtractor._sort_map(None, body, key, ids))
        for info in (entry, dict(infos["7"]["body"]["post"], type="article"), dict(infos["8"]["body"]["post"], type="image")):
            body, post = gdl_fanbox.FanboxExtractor._extract_post(fake, copy.deepcopy(info))
            theirs = [(p["num"], p.get("fileId"), _html.unescape(url)) for _msg, url, p in gdl_fanbox.FanboxExtractor._get_urls_from_post(fake, body, post) if not p["isCoverImage"]]
            ours = [(f["num"], f["file"], f["url"]) for f in pixivfanbox._post_files(copy.deepcopy(info), {})]
            check(ours == theirs, "post %s: the own listing's files carry gallery-dl's numbers and ids" % info["id"], (ours, theirs))
    # v0.85: gallery-dl asks post.info of EVERY post, the ones the account's plan does not open too (a request each, 2-4 s apart): `fee-max` leaves them out. The list of plans is the
    # site's, written from other tools, so anything unreadable means "not known" and nothing is left out.
    asked, answer = [], {"body": {"plans": [{"creatorId": "artist-a", "fee": 500}, {"creatorId": "Artist-B", "fee": "1000"}, {"creatorId": "artist-b", "fee": 300}]}}

    def get_plans(url, *a, **k):
        asked.append(url)
        if isinstance(answer, Exception):
            raise answer
        return answer
    real_get, real_saved = net.get_json, accounts.saved
    net.get_json = get_plans

    def fresh_plans():
        pixivfanbox._plans.update(at=0.0, stamp=None, fees=None)
        asked.clear()
    try:
        fresh_plans()
        check(pixivfanbox._fee_limit("artist-a") == 500 and pixivfanbox._fee_limit("ARTIST-B") == 1000 and pixivfanbox._fee_limit("artist-c") == 0 and len(asked) == 1,
              "the plan with a creator is the dearest of its plans, a creator the account does not support costs it nothing, one request serves every creator", (asked, pixivfanbox._plans["fees"]))
        accounts.saved = lambda key: "another login"
        pixivfanbox._fee_limit("artist-a")
        check(len(asked) == 2, "a new login asks again", asked)
        accounts.saved = real_saved
        for text, bad in (("an empty list (the account supports nobody, or the answer changed)", {"body": []}), ("an entry with no fee", {"body": [{"creatorId": "artist-a"}]}),
                          ("an entry with no creator", {"body": [{"creatorId": "artist-a", "fee": 500}, {"fee": 300}]}), ("a request that failed", OSError("down")), ("nothing readable", {"body": {"x": 1}})):
            fresh_plans()
            answer = bad
            check(pixivfanbox._fee_limit("artist-a") is None, "not known, nothing left out: " + text, pixivfanbox._plans["fees"])
        answer = {"body": {"plans": [{"creatorId": "artist-a", "fee": 500}]}}
        check("fee-max" not in pixivfanbox._options(None) and pixivfanbox._options(500)["fee-max"] == 500 and pixivfanbox._options(0)["fee-max"] == 0,
              "gallery-dl is told to leave out what the plan does not open, only when the plan is known (a creator with no plan: 0)")

        # a walk: closed posts are counted and told, not asked for, not mistaken for posts the site refused
        def closed_walk(*args, **kw):
            seen.update(args[2])
            for post, fee in (("101", 800), ("102", 1000), ("103", 1000)):
                check(kw["warn"]("[fanbox][warning] Skipping post %s (feeRequired of %d > 500)" % (post, fee)) is True, "the line of a post left out for its fee is taken over, not logged one by one")
            yield [{"url": "https://downloads.fanbox.cc/images/post/1/a.jpeg", "post": "1", "num": 1, "file": "f1", "key": "a", "ext": "jpeg", "user": "artist-a", "locked": False, "fee": 0}]
        seen, said = {}, []
        _gdl.items, _gdl.available, accounts.logged_in, sync.event = closed_walk, (lambda: True), (lambda key: True), (lambda level, text, artist=None: said.append(text))
        pixivfanbox._told.clear()
        fresh_plans()
        via_gdl()
        try:
            got = [m for page in pixivfanbox.pages("https://artist-a.fanbox.cc") for m in page]
        finally:
            _gdl.items, _gdl.available, accounts.logged_in, sync.event = real
        check(seen.get("fee-max") == 500 and [m.remote_key for m in got] == ["fanbox:1:f1"], "the walk hands gallery-dl the plan, and lists what it opens", (seen.get("fee-max"), [m.remote_key for m in got]))
        check(len(said) == 1 and "3 posts of artist-a are for supporters (from 800 yen)" in said[0] and "plan with artist-a is 500 yen" in said[0],
              "three posts left out for their fee are told once, with the plan they need and the plan the account has -- and are no 'posts the site refused'", said)
        # a dearer plan opens posts that were closed: a complete source would never look at them again, so it is walked to its end
        with db.connect() as con:
            con.execute("INSERT INTO artists (name) VALUES ('Artist A')")
            aid = con.execute("SELECT max(id) FROM artists").fetchone()[0]
            con.execute("INSERT INTO sources (artist_id, url, kind, complete) VALUES (?, 'https://artist-a.fanbox.cc', 'pixivfanbox', 1)", (aid,))
        def complete():
            with db.connect() as con:
                return con.execute("SELECT complete FROM sources WHERE artist_id = ?", (aid,)).fetchone()[0]
        db.set_setting("fanbox_plans", "{}")
        pixivfanbox._plan_changed("artist-a", 500, "https://artist-a.fanbox.cc")
        pixivfanbox._plan_changed("artist-a", 300, "https://artist-a.fanbox.cc")
        pixivfanbox._plan_changed("artist-a", 300, "https://artist-a.fanbox.cc")
        check(complete() == 1, "the first time a plan is seen, and a cheaper plan, leave a complete source alone")
        pixivfanbox._plan_changed("artist-a", 1000, "https://ARTIST-A.fanbox.cc")
        check(complete() == 0 and json.loads(db.get_setting("fanbox_plans")) == {"artist-a": 1000}, "a dearer plan has the source walked to its end again, and the plan is kept")
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = ?", (aid,))
    finally:
        net.get_json, accounts.saved = real_get, real_saved
        _gdl.items, _gdl.available, accounts.logged_in, sync.event = real
        fresh_plans()
    # the creator's pinned post stands first in the list whatever its date (the site's first page: withPinned=true); gallery-dl's post.info does not say it is pinned, so its date does
    def item(post, date, num=1):
        return {"post": post, "num": num, "file": "f%s%d" % (post, num), "key": "k", "ext": "jpeg", "user": "artist-a", "url": "https://downloads.fanbox.cc/images/post/%s/%d.jpeg" % (post, num),
                "date": date, "cover": False, "locked": False, "fee": 0}

    def feed(*batches):
        for b in batches:
            yield b
    order = lambda batches: [(i["post"], i["num"]) for b in pixivfanbox._in_order(feed(*batches)) for i in b]       # noqa: E731
    pinned = [item("9", "2026-09-29T07:00:00Z", 1), item("9", "2026-09-29T07:00:00Z", 2)]
    page = [item("8", "2026-11-27T09:48:17Z"), item("7", "2026-11-20T08:00:00Z"), item("6", "2026-10-01T02:00:00Z"), item("5", "2026-09-18T01:00:00Z"), item("4", "2026-09-01T01:00:00Z")]
    check(order([pinned + page[:3], page[3:]]) == [("8", 1), ("7", 1), ("6", 1), ("9", 1), ("9", 2), ("5", 1), ("4", 1)], "a pinned post older than the post after it is listed where its date belongs",
          order([pinned + page[:3], page[3:]]))
    check(order([pinned[:1], pinned[1:] + page[:2], page[2:]]) == order([pinned + page[:2], page[2:]]) and order([pinned[:1], page]) == [("8", 1), ("7", 1), ("6", 1), ("9", 1), ("5", 1), ("4", 1)],
          "... also when its files come in two batches, or are the only ones of the batch")
    new_top = [item("10", "2026-11-28T09:00:00Z")]
    check(order([new_top + page]) == [("10", 1)] + [(i["post"], 1) for i in page], "a post pinned that is the newest one stays on top")
    check(order([page]) == [(i["post"], 1) for i in page] and order([pinned]) == [("9", 1), ("9", 2)] and order([]) == [], "a list in order, a creator with one post and an empty list are left as they are")
    check(order([pinned + page[:1], [item("3", "2026-10-02T00:00:00Z")]]) == [("8", 1), ("3", 1), ("9", 1), ("9", 2)] and order([pinned + [dict(item("8", ""), date=None)], page[1:]])[0] == ("9", 1),
          "an item with no date never moves a post, and nothing is lost when the list ends before the date is reached")
    # ... and why it matters: a complete source stops at the first page with something known -- the pinned post, known and on top, ended the walk after page one
    from sourcerer import sync as _sync
    known = {"fanbox:9:f91", "fanbox:4:f41"}
    def listing2(*args, **kw):
        yield [item("9", "2026-09-29T07:00:00Z")] + [item("8", "2026-11-27T09:48:17Z", n) for n in (1, 2, 3)] + [item("7", "2026-11-20T08:00:00Z", n) for n in (1, 2, 3)]
        yield [item("6", "2026-10-01T02:00:00Z", n) for n in (1, 2, 3)] + [item("5", "2026-09-18T01:00:00Z", n) for n in (1, 2, 3)] + [item("4", "2026-09-01T01:00:00Z")]
    _gdl.items, _gdl.available, accounts.logged_in = listing2, (lambda: True), (lambda key: True)
    answer = {"body": {"plans": [{"creatorId": "artist-a", "fee": 500}]}}
    net.get_json = get_plans
    fresh_plans()
    via_gdl()
    try:
        site = types.SimpleNamespace(pages=pixivfanbox.pages, LABEL="pixivFanbox")
        fresh, walked, capped, listed = _sync._scan({"id": 0, "url": "https://artist-a.fanbox.cc", "complete": 1, "artist_id": 0}, site, known, {"found": 0})
    finally:
        _gdl.items, _gdl.available, accounts.logged_in = real[:3]
        net.get_json = real_get
        fresh_plans()
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
    got = sorted({m.remote_key.split(":")[1] for m in fresh})
    check(got == ["5", "6", "7", "8"] and walked, "a complete source reads past a known pinned post: the new files on the second page are fetched, it stops at the first page whose posts are older and known", (got, walked))
    folder = db.config.USERDATA / "Accounts"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fanbox.json").write_text(json.dumps({"key": "fanbox", "saved": "S", "cookies": [{"name": "FANBOXSESSID", "value": "v", "domain": ".fanbox.cc", "path": "/"}]}), encoding="utf-8")
    db._move_fanbox_login()
    mine = accounts.load("pixivfanbox")
    check(mine and mine["key"] == "pixivfanbox" and mine["saved"] == "S" and not (folder / "fanbox.json").exists() and accounts.logged_in("pixivfanbox"),
          "the saved login moves to the new name and still counts", mine)
    (folder / "fanbox.json").write_text(json.dumps({"key": "fanbox", "saved": "OLD", "cookies": []}), encoding="utf-8")
    db._move_fanbox_login()                                          # (an old backup put back must not replace a login made since)
    check(accounts.load("pixivfanbox")["saved"] == "S" and not (folder / "fanbox.json").exists(), "an old login file never replaces the new one")
    (folder / "pixivfanbox.json").unlink()


def avatar_checks():
    """v0.83: a profile picture is kept on disk (avatars.py): fetched once, shown from the file afterwards, looked for again after a week in
    the background (the old one shown meanwhile), gone with its card."""
    from sourcerer import avatars
    colour, hits = {"c": (200, 30, 30)}, []

    class Srv(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            hits.append(self.path)
            buf = io.BytesIO()
            Image.new("RGB", (300, 200), colour["c"]).save(buf, "PNG")
            body = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Srv)
    real_public = net.public_https
    net.public_https = lambda url: url.startswith(base) or real_public(url)    # (a made-up site on this machine: the public-address check would refuse it)
    with db.connect() as con:
        con.execute("INSERT INTO artists (name, avatar_url) VALUES ('Pictured A', ?)", (base + "/a.png",))
        aid = con.execute("SELECT max(id) FROM artists").fetchone()[0]
    client = server.app.test_client()
    first = client.get("/api/avatar/%d" % aid)
    check(first.status_code == 200 and first.mimetype == "image/jpeg" and avatars.path(aid).exists() and len(hits) == 1,
          "the first view fetches the picture and keeps it on disk", (first.status_code, len(hits)))
    again = client.get("/api/avatar/%d" % aid)
    check(again.status_code == 200 and again.data == first.data and len(hits) == 1, "the next views come from the file: the site is not asked again", len(hits))
    with db.connect() as con:
        con.execute("UPDATE artists SET avatar_url = ? WHERE id = ?", (base + "/b.png", aid))
    client.get("/api/avatar/%d" % aid)
    check(len(hits) == 2, "a changed address is fetched again", hits)
    colour["c"] = (30, 30, 200)
    avatars.stale(aid)                                               # (what a week of age, or a Refresh on this artist, does)
    old = client.get("/api/avatar/%d" % aid)
    for _ in range(100):
        if len(hits) >= 3:
            break
        time.sleep(0.05)
    time.sleep(0.3)
    new = client.get("/api/avatar/%d" % aid)
    check(old.data == first.data or old.data != new.data, "a stale picture is shown at once", len(old.data))
    check(len(hits) == 3 and new.data != old.data and (time.time() - avatars.path(aid).stat().st_mtime) < 60,
          "... and replaced in the background: the next view shows the new one", (len(hits), new.data == old.data))
    check(avatars.read(aid, base + "/b.png", base + "/other.png") is None, "a file made from another address is no hit")
    # v0.90: the file is named for the artist, not numbered; a renamed card keeps its picture (no new request); two cards of one name never share a file
    check(avatars.path(aid).name == "Pictured A.jpg" and avatars.path(aid).parent.name == "Artists", "the file is named for the artist, in Userdata/Artists", avatars.path(aid))
    before = len(hits)
    with db.connect() as con:
        con.execute("UPDATE artists SET name = 'Pictured B' WHERE id = ?", (aid,))
    moved = client.get("/api/avatar/%d" % aid)
    check(moved.status_code == 200 and avatars.path(aid).name == "Pictured B.jpg" and avatars.path(aid).exists() and not (avatars.path(aid).parent / "Pictured A.jpg").exists()
          and len(hits) == before, "a renamed card's picture moves to its new name without asking the site again", (moved.status_code, len(hits) - before))
    with db.connect() as con:
        con.execute("INSERT INTO artists (name) VALUES ('pictured b')")
        twin = con.execute("SELECT max(id) FROM artists").fetchone()[0]
    check(avatars.path(aid).name == "Pictured B (%d).jpg" % aid and avatars.path(twin).name == "pictured b (%d).jpg" % twin,
          "two cards that share a name (case aside) get their id behind it: no file is shared", (avatars.path(aid).name, avatars.path(twin).name))
    again2 = client.get("/api/avatar/%d" % aid)
    check(again2.status_code == 200 and again2.data == moved.data and len(hits) == before and avatars.path(aid).exists(), "... and the picture follows its card", len(hits) - before)
    check(client.delete("/api/artists/%d" % twin).status_code == 200 and avatars.path(aid).name == "Pictured B.jpg", "the name is free again when the other card goes")
    again3 = client.get("/api/avatar/%d" % aid)
    check(again3.data == moved.data and len(hits) == before and avatars.path(aid).exists(), "... the picture comes back to the plain name", len(hits) - before)
    config_dir = avatars.config.ARTISTS
    old_dir = avatars.config.USERDATA / "Avatars"                    # v0.89 and older: Avatars/<artist id>.jpg
    old_dir.mkdir(parents=True, exist_ok=True)
    kept = avatars.path(aid).read_bytes()
    avatars.path(aid).unlink()
    (old_dir / ("%d.jpg" % aid)).write_bytes(kept)
    (old_dir / "98765.jpg").write_bytes(b"x")
    avatars.prune()
    check(avatars.path(aid).read_bytes() == kept and not old_dir.exists(), "the start moves the old numbered pictures to their artists' names and removes the old folder")
    check(client.delete("/api/artists/%d" % aid).status_code == 200 and not avatars.path(aid).exists(), "the picture goes with the card")
    (config_dir / "98765.jpg").write_bytes(b"x")
    (config_dir / "5.tmp").write_bytes(b"x")
    avatars.prune()
    check(not (config_dir / "98765.jpg").exists() and not (config_dir / "5.tmp").exists(), "files no card owns are removed at the start")
    net.public_https = real_public
    net._public[("held.invalid", 443)] = (False, float("inf"))
    net._public[("stale.invalid", 443)] = (False, 0)
    check(not net.public_https("https://held.invalid/a.png") and net.public_https("https://stale.invalid/a.png") and not net.public_https("http://stale.invalid/a.png"),
          "a host's public-address verdict is kept a while, not for the run: a private answer of a hotel's network does not stay (a name that does not resolve is let through, plain http never)")


def queue_checks():
    """v0.85: a card that waits for an exclusive site because another card runs there waited for nothing when a sweep would leave every source of it alone (read lately): 25 cards
    sat behind one forum download of thousands of files, each with a spinning ring, to learn in a millisecond that there was nothing to do."""
    from sourcerer import sync
    with db.connect() as con:
        con.execute("DELETE FROM artists WHERE id IN (71, 72, 73)")
        for aid in (71, 72, 73):
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (?, ?, '', 'together', 'keep_all', 1, 0)", (aid, "Queue %d" % aid))
        for sid, looked in ((71, "datetime('now', '-1 hours')"), (72, "datetime('now')"), (73, "datetime('now', '-30 hours')")):
            con.execute("INSERT INTO sources (id, artist_id, kind, url, looked_at) VALUES (?, ?, 'fake', ?, %s)" % looked, (sid, sid, "https://queue.test/%d" % sid))
    real = sync._exclusive
    sync._exclusive = lambda url: "queue.test"                         # (every source is on one exclusive site)
    try:
        with sync._lock:
            sync._running[71] = {"artist_id": 71}                      # a long download runs there
            sync._queue[:] = [72, 73]
            sync._auto.update({72, 73})                                # ... and a sweep queued two cards: 72 was read a moment ago, 73 was not
            first = sync._pick()
            second = sync._pick()
        check(first == 72, "a sweep's card whose source it would leave alone (read lately) does not wait for the site: it runs at once and ends", first)
        check(second is None, "...one that would read the site waits for the card that runs there", second)
        with sync._lock:
            sync._queue[:] = [72]
            sync._auto.discard(72)                                     # asked for by name: never held back, so it needs the site
            asked = sync._pick()
        check(asked is None, "a card somebody asked for by name waits for the site, whatever it was read", asked)
    finally:
        sync._exclusive = real
        with sync._lock:
            sync._running.pop(71, None)
            sync._queue.clear()
            sync._auto.difference_update({72, 73})
        with db.connect() as con:
            con.execute("DELETE FROM sources WHERE artist_id IN (71, 72, 73)")
            con.execute("DELETE FROM artists WHERE id IN (71, 72, 73)")


def fanbox_feed_checks():
    """v0.106: a sweep asks pixivFanbox's feed of the supported creators' newest posts once, and leaves a creator alone that has nothing in it since its last read."""
    from sourcerer import accounts
    from sourcerer.sources import pixivfanbox
    feed = {"body": []}
    real = net.get_json
    net.get_json = lambda url, params=None, headers=None: feed
    src = {"url": "https://artist-a.fanbox.cc", "looked_at": "2026-12-02 00:00:00", "complete": 1}

    def ask(items, fees={"artist-a": 500}, **more):
        pixivfanbox._plans.update(at=time.time(), stamp=accounts.saved(pixivfanbox.KIND), fees=fees)
        pixivfanbox._feed.update(at=0.0, stamp=None, posts=None)
        feed["body"] = items
        return pixivfanbox.unchanged(dict(src, **more))
    post = lambda who, when, **k: dict({"id": "1", "creatorId": who, "publishedDatetime": when}, **k)
    try:
        check(ask([post("other", "2026-12-03T10:00:00+09:00"), post("artist-a", "2026-11-20T10:00:00+09:00"), post("other", "2026-11-01T10:00:00+09:00")]),
              "nothing of the creator in the feed since its last read, and the feed reaches back past it: a sweep leaves it alone")
        check(not ask([post("artist-a", "2026-12-03T10:00:00+09:00"), post("other", "2026-11-01T10:00:00+09:00")]), "a post of it since: it is read")
        check(not ask([post("artist-a", "2026-11-20T10:00:00+09:00", updatedDatetime="2026-12-04T10:00:00+09:00"), post("other", "2026-11-01T10:00:00+09:00")]), "a post of it changed since: it is read")
        check(not ask([post("other", "2026-12-03T10:00:00+09:00")]), "a feed that does not reach back to the last read says nothing: it is read")
        check(not ask([post("other", "2026-11-01T10:00:00+09:00")], fees={"other": 500}), "a creator the account does not support is not in the feed: it is read")
        check(not ask([{"id": "1"}, post("other", "2026-11-01T10:00:00+09:00")]), "an entry with no creator or time: the feed is not trusted, it is read")
        check(not ask([post("other", "2026-11-01T10:00:00+09:00")], complete=0), "a source not read to its end is read")
    finally:
        net.get_json = real
        pixivfanbox._plans.update(at=0.0, stamp=None, fees=None)
        pixivfanbox._feed.update(at=0.0, stamp=None, posts=None)


def mastodon_via_checks():
    """v0.106: a Mastodon server that shows its accounts to its own users only (401) is read through the server of the user's Mastodon login: the artist on a
    server one has no account on. The files keep the keys the artist's own server gives them (its id is in the address)."""
    from sourcerer import accounts
    from sourcerer.sources import LoginRequired, mastodon
    import requests
    asked = []

    def get_json(url, params=None, headers=None):
        asked.append((url, dict(params or {}), dict(headers or {})))
        if url.startswith("https://art.social/"):
            r = requests.Response(); r.status_code = 401
            raise requests.HTTPError(response=r)
        if url.endswith("/accounts/lookup"):
            return {"id": "77"}
        if url.endswith("/accounts/77"):
            return {"id": "77", "username": "artist", "display_name": "Artist :blob:", "avatar_static": "https://my.social/a.png"}
        if url.endswith("/accounts/77/statuses"):
            if (params or {}).get("max_id"):
                return []
            return [{"id": "s2", "url": "https://art.social/@artist/2", "created_at": "2026-12-01T10:00:00Z", "media_attachments": [
                        {"id": "m1", "type": "image", "url": "https://my.social/cache/a.png", "remote_url": "https://files.art.social/media_attachments/files/111/222/333/444/555/666/original/a.png"},
                        {"id": "m2", "type": "image", "url": "https://my.social/cache/b.png", "remote_url": "https://art.social/media/xyz/b.png"}]}]
        raise AssertionError(url)
    real = (net.get_json, accounts.secrets, accounts.logged_in, accounts.accounts)
    net.get_json = get_json
    logins = {"mastodon:my.social": {"token": "t1"}}
    accounts.secrets = lambda key: logins.get(key)
    accounts.logged_in = lambda key: key in logins
    accounts.accounts = lambda: [{"key": k, "logged_in": True} for k in logins]
    mastodon._told.clear()
    try:
        got = list(mastodon.pages("https://art.social/@artist"))
        keys = [m.remote_key for page in got for m in page]
        check(keys == ["mastodon:art.social:111222333444555666", "mastodon:art.social:via:m2"], "an account its server shows to members only is read through the login's server, keyed as its own server keys it", keys)
        check(got[0][0].url.startswith("https://files.art.social/") and got[0].after == "via:s2", "...the artist's own original is fetched, and the walk's cursor says it went through the login's server", (got[0][0].url, got[0].after))
        check(all(h.get("Authorization") == "Bearer t1" for u, p, h in asked if "my.social" in u) and any(p.get("acct") == "artist@art.social" for u, p, h in asked),
              "...asking the login's server as the login, for the artist by their full address", asked[-3:])
        prof = mastodon.profile("https://art.social/@artist")
        check(prof["name"] == "Artist" and prof["handle"] == "@artist@art.social", "the profile comes the same way", prof)
        logins.pop("mastodon:my.social")
        try:
            list(mastodon.pages("https://art.social/@artist"))
            check(False, "without a login anywhere it asks for one")
        except LoginRequired:
            check(True, "without a login anywhere it asks for one")
    finally:
        net.get_json, accounts.secrets, accounts.logged_in, accounts.accounts = real


def deviantart_checks():
    """v0.106: DeviantArt, listed by gallery-dl as a visitor. Its links, the keys of its files, and that a literature deviation (a page of text) is no file.
    (Run once against the real site: a public gallery lists, its files download; `original` stays off -- gallery-dl's shared client answers
    "Free download limit reached" for the originals' endpoint.)"""
    from sourcerer import follows, sources
    from sourcerer.sources import _gdl, deviantart
    for link, want in (("https://www.deviantart.com/artist-a/gallery", "https://www.deviantart.com/artist-a"), ("https://artist-a.deviantart.com", "https://www.deviantart.com/artist-a"),
                       ("https://www.deviantart.com/artist-a/art/Title-123", "https://www.deviantart.com/artist-a")):
        check(sources.kind_of(link) == "deviantart" and sources.normalize(link) == want, "DeviantArt link %s is the profile" % link, sources.normalize(link))
    check(not deviantart.match("https://www.deviantart.com/search?q=x") and not deviantart.match("https://www.deviantart.com/daily-deviations"), "a page of the site's own is no account")
    check(follows.handle_text("https://www.deviantart.com/artist-a") == "artist-a", "its address names the account")
    batch = [{"url": "https://images.example/a.jpg", "id": 11, "num": None, "ext": "jpg", "name": "one_by_artist", "date": "2026-11-01T10:00:00Z", "post_url": "https://www.deviantart.com/artist-a/art/One-11",
              "w": 100, "h": 200, "thumb": "https://images.example/a-pre.jpg"},
             {"url": "https://images.example/b.png", "id": 12, "num": 2, "ext": "png", "name": "two", "date": "2026-11-02T10:00:00Z", "post_url": "p", "w": None, "h": None, "thumb": None},
             {"url": "https://images.example/story.html", "id": 13, "num": None, "ext": "html", "name": "story", "date": "", "post_url": "p", "w": None, "h": None, "thumb": None}]
    asked = []
    real = (_gdl.items, _gdl.available)
    _gdl.items = lambda url, section, options, fields, **k: (asked.append((url, section, options)), iter([batch]))[1]
    _gdl.available = lambda: True
    try:
        got = [m for page in deviantart.pages("https://www.deviantart.com/artist-a") for m in page]
        check([m.remote_key for m in got] == ["deviantart:11", "deviantart:12:2"], "a deviation's file is keyed by its number (a second image by its place), a literature deviation is left out", [m.remote_key for m in got])
        check(got[0].filename == "one_by_artist.jpg" and got[0].posted == "2026-11-01T10:00:00Z" and got[0].thumb.endswith("a-pre.jpg") and got[0].mime == "image/jpeg",
              "a file keeps its name, date and preview", (got[0].filename, got[0].posted, got[0].mime))
        check(asked and asked[0][0] == "https://www.deviantart.com/artist-a/gallery" and asked[0][1] == "deviantart" and asked[0][2].get("original") is False,
              "gallery-dl lists the gallery, without the originals' endpoint", asked)
    finally:
        _gdl.items, _gdl.available = real


def rule34us_checks():
    """rule34.us, the booru without an API: its links, its search pages, and the file only the post's page names."""
    from sourcerer import gallery, net, server, sources
    from sourcerer.sources import booru
    want = "https://rule34.us/index.php?r=posts/index&q=artist_a"
    view = '<li class="artist-tag" style="x"><a href="https://rule34.us/index.php?r=posts/index&amp;q=artist_a_%%28artist%%29" >artist a</a></li>%s'
    row = ('<a id="%d" href="https://rule34.us/index.php?r=posts/view&amp;id=%d"><img  src="https://img2.rule34.us/thumbnails/aa/bb/thumbnail_aabb%d.jpg" '
           'title="%s" alt="x"/></a>')
    files = {"9": '<img src="v1/siteL.png"/><img src="https://img2.rule34.us/images/aa/bb/aabb9.png" alt="x">',
             "8": '<img src="v1/siteL.png"/><source src="https://video.rule34.us/images/a.mp4" type="video/mp4"><source src="https://video.rule34.us/images/a.webm">'}
    asked, state, real = [], {"broken": False}, net.get_text

    def get_text(url, params=None, headers=None):
        asked.append(params)
        if state["broken"]:
            return "There was an error loading this page.", url
        if params["r"] == "posts/view":
            return view % files.get(params["id"], ""), url
        return {"artist_a": row % (9, 9, 9, "artist a, &gt;:(") + row % (8, 8, 8, "animated, video") + row % (7, 7, 7, "gif, webm")}.get(
            params["q"], "No results found for this search query!"), url
    net.get_text = get_text
    booru._us_file.cache_clear()
    try:
        for link in (want, "https://www.rule34.us/index.php?r=posts%2Findex&q=artist_a&page=3"):
            check(sources.kind_of(link) == "booru" and sources.normalize(link) == want, "rule34.us: a tag search is a source", (sources.kind_of(link), link))
        check(sources.normalize("https://rule34.us/index.php?r=posts/view&id=9") == want + "_(artist)", "... and a post becomes its artist's tag")
        check(sources.kind_of("https://rule34.us/index.php?r=comments/list") != "booru" and sources.account_key(want) is None and sources.login_need(want)[0] is None,
              "another page of the site is no source, and it needs no login")
        try:
            booru.profile("https://rule34.us/index.php?r=posts/index&q={artist_a+~+artist_b}")
            check(False, "an or-search is refused")
        except ValueError:
            check(True, "an or-search is refused: it cannot be paged by id")
        check(server.name_from_url(want) == "artist a" and sources.profile(want)["name"] == "artist a", "a card is named by the tag", server.name_from_url(want))
        asked.clear()
        got = [m for page in sources.site_for(want).pages(want) for m in page]
        check([m.remote_key for m in got] == ["booru:rule34.us:%d" % i for i in (9, 8, 7)] and [a["q"] for a in asked] == ["artist_a", "artist_a id:<7"],
              "the pages are walked by id, a listing asks for no post", (got, asked))
        check([m.video for m in got] == [False, True, False] and got[0].filename == "aabb9" and got[0].thumb.endswith("thumbnail_aabb9.jpg"),
              "the tags tell a clip, the small picture the file's name", got)
        asked.clear()
        check(gallery._file_of(booru, got[0], "") == ("https://img2.rule34.us/images/aa/bb/aabb9.png", None) and booru.resolve(got[0]) and len(asked) == 1,
              "the post's page names the file, asked once", asked)
        check(booru.resolve(got[1])[0].endswith("a.mp4"), "a clip is its first source")
        check(booru.resolve(sources.Media("booru:gelbooru.com:9", "https://x/a.jpg", "", "", "9")) is None, "every other booru keeps the address of its listing")
        for what, run in (("a post without a file", lambda: booru.resolve(got[2])), ("a search page that failed", lambda: (state.update(broken=True), list(booru.pages(want))))):
            try:
                run()
                check(False, "%s is an error" % what)
            except RuntimeError:
                check(True, "%s is an error, not an empty answer" % what)
    finally:
        net.get_text = real
        booru._us_file.cache_clear()


def more_sites_checks():
    """v0.119: ArtStation, Tumblr, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono, Inkbunny. Their links, the keys of their files
    (_listed.py's fields for the seven gallery-dl lists, Tumblr's own reader). (Run once against the real sites -- profile, a page, a download --
    except FurAffinity and Newgrounds, whose bot checks refused the machine they were written on, and Kemono's download.)"""
    import json as _json
    from sourcerer import follows, sources
    from sourcerer.sources import _gdl, artstation, inkbunny, kemono, tumblr
    for link, kind, want in (
            ("https://sparth-a.artstation.com/projects", "artstation", "https://www.artstation.com/sparth-a"),
            ("https://www.artstation.com/artist-a/albums/1", "artstation", "https://www.artstation.com/artist-a"),
            ("https://artist-a.tumblr.com/post/123/title", "tumblr", "https://www.tumblr.com/artist-a"),
            ("https://www.tumblr.com/blog/view/artist-a", "tumblr", "https://www.tumblr.com/artist-a"),
            ("https://artist-a.newgrounds.com/art", "newgrounds", "https://artist-a.newgrounds.com"),
            ("https://www.newgrounds.com/art/view/Artist-A/title", "newgrounds", "https://artist-a.newgrounds.com"),
            ("https://www.furaffinity.net/gallery/Artist-A/", "furaffinity", "https://www.furaffinity.net/user/artist-a/"),
            ("https://itaku.ee/profile/artist-a/gallery", "itaku", "https://itaku.ee/profile/artist-a"),
            ("https://subscribestar.adult/artist-a", "subscribestar", "https://subscribestar.adult/artist-a"),
            ("https://www.subscribestar.com/artist-a?tab=posts", "subscribestar", "https://www.subscribestar.com/artist-a"),
            ("https://kemono.su/fanbox/user/123/post/9", "kemono", "https://kemono.cr/fanbox/user/123"),
            ("https://www.pawchive.st/patreon/user/123?o=50", "pawchive", "https://pawchive.pw/patreon/user/123"),
            ("https://inkbunny.net/gallery/ArtistA", "inkbunny", "https://inkbunny.net/ArtistA")):
        check(sources.kind_of(link) == kind and sources.normalize(link) == want, "%s link %s is the profile" % (kind, link), (sources.kind_of(link), sources.normalize(link)))
    for link in ("https://www.artstation.com/artwork/abc", "https://cdna.artstation.com/p/x.jpg", "https://www.tumblr.com/dashboard", "https://64.media.tumblr.com/a/b.jpg",
                 "https://www.newgrounds.com/portal/view/1", "https://www.subscribestar.com/posts/1", "https://inkbunny.net/s/1", "https://kemono.cr/api/v1/x"):
        check(sources.kind_of(link) not in ("artstation", "tumblr", "newgrounds", "subscribestar", "inkbunny", "kemono"), "a page of the site's own is no account: %s" % link, sources.kind_of(link))
    check(follows.handle_text("https://www.artstation.com/artist-a") == "artist-a" and follows.handle_text("https://www.furaffinity.net/user/artist-a/") == "artist-a",
          "their addresses name the account")

    batch = [{"url": "https://cdnb.example/p/assets/images/images/1/8k/a.jpg?1", "key": 11, "ext": "jpg", "name": "a", "date": "2026-11-01T10:00:00Z",
              "post_url": "https://www.artstation.com/artwork/x", "w": 100, "h": 200, "thumb": "https://cdnb.example/p/assets/images/images/1/large/a.jpg?1"},
             {"url": "ytdl:https://youtube.example/v", "key": 12, "ext": "mp4", "name": "clip", "date": "None", "post_url": "p", "w": None, "h": None, "thumb": None}]
    asked, real = [], (_gdl.items, _gdl.available)
    _gdl.items = lambda url, section, options, fields, **k: (asked.append((url, section, options, fields)), iter([list(batch)]))[1]
    _gdl.available = lambda: True
    try:
        got = [m for page in artstation.pages("https://www.artstation.com/artist-a") for m in page]
        check([m.remote_key for m in got] == ["artstation:11"], "a file is keyed by the site's own number, a stream for yt-dlp is left out", [m.remote_key for m in got])
        check(got[0].thumb.endswith("/medium/a.jpg?1") and got[0].large.endswith("/large/a.jpg?1") and got[0].fetch and got[0].posted == "2026-11-01T10:00:00Z"
              and got[0].width == 100 and got[0].filename == "a.jpg", "ArtStation: the grid takes the medium copy, the file its largest size", (got[0].thumb, got[0].large))
        check(asked[0][0] == "https://www.artstation.com/artist-a" and asked[0][3]["key"] == "{asset[id]!j}" and asked[0][3]["url"] == "{_url!j}",
              "gallery-dl lists the account with the site's fields and the shared ones", asked[0][3])
        asked.clear()
        batch[:] = [{"url": "https://kemono.cr/data/aa/bb/aabb.zip", "key": "aabb", "ext": "zip", "name": "pack", "date": "None", "post_url": "p", "thumb": "https://img.kemono.cr/thumbnail/data/aa/bb/aabb.zip"},
                    {"url": "https://qc.example/files/full/1/1_a.png", "key": "7", "ext": "png", "name": "1_a", "date": "2026-11-01T10:00:00Z", "post_url": "p", "w": "2000", "h": "1400", "thumb": "https://qc.example/t.jpg"}]
        got = [m for page in kemono.pages("https://kemono.cr/fanbox/user/123") for m in page]
        check(got[0].remote_key == "kemono:aabb" and got[0].thumb == "" and got[0].posted == "" and asked[0][2].get("original") is True,
              "Kemono: a file is keyed by its hash, an attachment has no small picture, gallery-dl hands out the originals", (got[0].remote_key, got[0].thumb, asked[0][2]))
        got = [m for page in inkbunny.pages("https://inkbunny.net/ArtistA") for m in page]
        check(got[1].width == 2000 and got[1].headers == {"Referer": "https://inkbunny.net/"} and got[1].preview_headers == got[1].headers,
              "Inkbunny: its numbers come as text, its file host gets a Referer (the gallery's pictures too)", (got[1].width, got[1].headers))
    finally:
        _gdl.items, _gdl.available = real

    big = "https://64.media.tumblr.com/%s/1a2b-c3/s2048x3072/f.jpg" % ("a" * 32)
    posts = {"tumblelog": {"title": "Blog A", "name": "artist-a"}, "posts-total": 3, "posts": [
        {"id": "1", "url": "https://artist-a.tumblr.com/post/1", "unix-timestamp": 1790000000, "type": "regular",
         "regular-body": '<p><img src="https://64.media.tumblr.com/%s/1a2b-c3/s640x960/s.jpg" data-orig-width="4000" data-orig-height="3000" '
                         'srcset="https://64.media.tumblr.com/%s/1a2b-c3/s640x960/s.jpg 640w, %s 2048w"></p>'
                         '<video><source src="https://va.media.tumblr.com/tumblr_clip1.mp4" type="video/mp4"></video>' % ("a" * 32, "a" * 32, big)},
        {"id": "2", "url": "u", "unix-timestamp": 1790000000, "type": "photo", "reblogged-root-name": "other-artist",
         "photo-url-1280": "https://64.media.tumblr.com/%s/tumblr_x_1280.jpg" % ("b" * 32)},
        {"id": "3", "url": "u", "unix-timestamp": 1790000000, "type": "photo", "reblogged-root-name": "artist-a", "width": 800, "height": 600,
         "photo-url-1280": "https://64.media.tumblr.com/%s/tumblr_y_1280.jpg" % ("c" * 32)}]}
    real_get = net.get_text
    net.get_text = lambda url, params=None, headers=None: ("var tumblr_api_read = %s;" % _json.dumps(posts), url)
    try:
        got = [m for page in tumblr.pages("https://www.tumblr.com/artist-a") for m in page]
        check([m.remote_key for m in got] == ["tumblr:" + "a" * 32, "tumblr:tumblr_clip1", "tumblr:" + "c" * 32],
              "Tumblr: the pictures and clips of the blog's own posts and its reblogs of itself, not another blog's", [m.remote_key for m in got])
        check(got[0].url == big and got[0].fetch and got[0].thumb.endswith("/s640x960/s.jpg") and got[0].posted == "2026-09-21T14:13:20Z" and got[1].video
              and not got[2].fetch and got[2].width == 800, "Tumblr: the largest copy, its original asked for at the download where it is larger", (got[0].url, got[0].posted))
        check(tumblr.profile("https://artist-a.tumblr.com")["name"] == "Blog A", "Tumblr: the blog's title names it")
    finally:
        net.get_text = real_get


def pawchive_checks():
    """v1.132: Pawchive is listed like Kemono, under Sourcerer's own name (its file servers refuse a browser's) and within the limits the site states:
    one request a second, five downloads, over all its file servers. A signed link that ran out is asked for again, once per post."""
    from sourcerer.sources import _gdl, pawchive
    ha, hb, post = "a" * 64, "b" * 64, "https://pawchive.pw/patreon/user/1/post/9"
    old = "https://t4.pawchive.pw/f/1/a.jpg?e=1700000000&s=x"
    batch = [{"url": old, "key": ha, "ext": "jpg", "name": "a", "date": "2026-11-01T10:00:00Z", "post_url": post, "thumb": "https://img.pawchive.pw/thumbnail/data/aa/%s.jpg" % ha},
             {"url": "https://file.pawchive.pw/data/bb/bb/%s.zip" % hb, "key": hb, "ext": "zip", "name": "pack", "date": "None", "post_url": post, "thumb": "https://img.pawchive.pw/x.zip"},
             {"url": "https://t1.pawchive.pw/f/2/c.jpg?e=1700000000&s=x", "key": "", "ext": "jpg", "name": "c", "date": "None", "post_url": post, "thumb": "https://img.pawchive.pw/thumbnail/datahttps://t1"},
             {"url": "ytdl:https://t1.pawchive.pw/v.m3u8", "key": "", "ext": "mp4", "name": "v", "date": "None", "post_url": post, "thumb": ""}]
    asked, real = [], (_gdl.items, _gdl.available, net.get_json)
    _gdl.items, _gdl.available = lambda *a, **k: iter([list(batch)]), lambda: True
    answer = {"file": {"name": "a.jpg", "path": "/aa/%s.jpg" % ha, "preview_only": True, "temp_url": "https://t2.pawchive.pw/f/1/a.jpg?e=9999999999&s=y"},
              "attachments": [{"name": "pack.zip", "path": "/bb/%s.zip" % hb}, {"name": "c.jpg", "temp_url": "https://t3.pawchive.pw/f/2/c.jpg?e=9999999999&s=y"},
                              {"name": "d.jpg", "path": "/cc/%s.jpg" % ("c" * 64), "preview_only": True}]}
    net.get_json = lambda url, *a, **k: (asked.append((url, k.get("headers"))), answer)[1]
    pawchive._links.cache_clear()
    try:
        got = [m for page in pawchive.pages("https://pawchive.pw/patreon/user/1") for m in page]
        check([m.remote_key for m in got] == ["pawchive:" + ha, "pawchive:" + hb, "pawchive:9_c.jpg"], "Pawchive: a file is keyed by its hash, one without a hash by its post and name", got)
        check(got[0].thumb and not got[1].thumb and not got[2].thumb and all(m.headers == m.preview_headers == pawchive.HEADERS for m in got)
              and not pawchive.HEADERS["User-Agent"].startswith("Mozilla"), "... fetched under Sourcerer's own name, never a browser's", got[0].headers)
        new = [pawchive.resolve(m) for m in got]
        check(new == [("https://t2.pawchive.pw/f/1/a.jpg?e=9999999999&s=y", None), None, ("https://t3.pawchive.pw/f/2/c.jpg?e=9999999999&s=y", None)],
              "a link that ran out is replaced, a file with a lasting one is left alone", new)
        check([a[0] for a in asked] == ["https://pawchive.pw/api/v1/patreon/user/1/post/9"] and asked[0][1] == pawchive.HEADERS, "... with one request for the whole post", asked)
        check("c" * 64 not in pawchive._links(post, int(time.time() // 3600)), "a file the site holds only a preview of has no address")
        net.get_json = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("404"))
        pawchive._links.cache_clear()
        check(pawchive.resolve(got[0]) is None, "a post that is gone leaves the listed address")
    finally:
        _gdl.items, _gdl.available, net.get_json = real
        pawchive._links.cache_clear()
    lanes = [net._Polite(u, preview=p) for u, p in (("https://t1.pawchive.pw/a", False), ("https://file.pawchive.pw/b", True), ("https://img.pawchive.pw/c", True), ("https://pawchive.pw/api", False))]
    check([(l.host, l.preview) for l in lanes] == [(".pawchive.pw", False), (".pawchive.pw", False), ("img.pawchive.pw", True), ("pawchive.pw", False)]
          and net.HOSTS[".pawchive.pw"] == (5, 1.0), "its file servers share one lane, the gallery's large views too; the small pictures do not", [(l.host, l.preview) for l in lanes])


def booru_find_checks():
    """v1.132: Find an artist or a tag asks one booru for its tags, each engine in its own way, and hands back searches a card can take as they are."""
    from sourcerer import sources
    from sourcerer.sources import booru
    client, real, asked = server.app.test_client(), net.get_json, []
    dan = [{"name": "foo_series", "category": 3, "post_count": 900}, {"name": "foo_(artist)", "category": 1, "post_count": 12}, {"name": "foo_empty", "category": 1, "post_count": 0}]
    gel = [{"value": "foo", "label": "foo", "category": "artist", "post_count": "7"}, {"value": "foo_&_bar", "label": "x", "category": "metadata", "post_count": "9"}]
    answers = {"danbooru.donmai.us": dan, "e621.net": {"tags": []}, "gelbooru.com": gel, "rule34.us": [{"name": "foo", "category": "character", "post_count": "3"}],
               "yande.re": [{"name": "foo", "type": 1, "count": 5}], "safebooru.org": [{"value": "foo", "label": "foo (1778)"}, {"value": "foo_(x)", "label": "foo_(x) (4)"}],
               "api.rule34.xxx": [{"value": "d&#039;foo", "label": "d&#039;foo (2)"}]}
    net.get_json = lambda url, params=None, **k: (asked.append((url, params)), answers[url.split("/")[2]])[1]
    try:
        got = {h: booru.find(h, " Foo  Bar ") for h in ("danbooru.donmai.us", "e621.net", "e926.net", "gelbooru.com", "rule34.us", "yande.re", "safebooru.org", "rule34.xxx")}
        check([(t["name"], t["handle"], t["kind"], t["count"]) for t in got["danbooru.donmai.us"]] == [("foo", "foo_(artist)", "Artist", 12), ("foo series", "foo_series", "Series", 900)],
              "a booru's artists come first, a tag without posts not at all", got["danbooru.donmai.us"])
        check(got["e621.net"] == got["e926.net"] == [] and got["rule34.us"][0]["kind"] == "Character" and got["yande.re"][0]["kind"] == "Artist"
              and [(t["kind"], t["count"]) for t in got["safebooru.org"]] == [("", 1778), ("", 4)] and got["rule34.xxx"][0]["handle"] == "d'foo"
              and [t["kind"] for t in got["gelbooru.com"]] == ["Artist", "Tag"], "each engine's own list is read", got)
        check(all("foo_bar" in str(p) for _u, p in asked) and not booru.find("yande.re", "a"), "the words are one tag, a single letter is not asked", asked)
        check(all(sources.kind_of(t["url"]) == "booru" and sources.normalize(t["url"]) == t["url"] and booru._tags(t["url"]) == t["handle"] for found in got.values() for t in found),
              "a result is a search a card stores unchanged, whatever signs the tag holds", [t["url"] for found in got.values() for t in found])
        d = client.get("/api/search/tags").get_json()
        check({b["host"] for b in d["boorus"]} == set(booru.BOORUS), "the page is told which boorus there are")
        d = client.get("/api/search/tags?on=gelbooru.com&q=foo").get_json()
        check(d["found"][0]["handle"] == "foo" and "API key" in d["note"] and not client.get("/api/search/tags?on=yande.re&q=foo").get_json()["note"],
              "a booru that lists posts only with a key says so", d.get("note"))
        check(client.get("/api/search/tags?on=evil.example&q=foo").status_code == 400, "an address of no known booru is never asked")
        net.get_json = lambda *a, **k: json.loads("<html>")
        r = client.get("/api/search/tags?on=booru.allthefallen.moe&q=foo")
        check(r.status_code == 502 and "log in" in r.get_json()["error"], "a check page instead of tags is said plainly", r.get_json())
    finally:
        net.get_json = real


def name_login_checks():
    """v0.119: a login of ArtStation, FurAffinity, Newgrounds, Itaku or Inkbunny is the account's name alone (accounts.NAMED): kept once the site
    shows that account, and its public follow list (gallery-dl's -j, one Queue message per account) becomes listed cards. Kemono's favourites and
    SubscribeStar's posts for subscribers come with a window login; SubscribeStar's listing then gets the login's cookies."""
    from sourcerer import accounts, follows, sources, sync
    from sourcerer.sources import _gdl, furaffinity, inkbunny, itaku, kemono, newgrounds, subscribestar
    client, real = server.app.test_client(), (net.get_json, net.get_text, _gdl.info, _gdl.items, _gdl.available, follows.look_async)
    asked = []
    net.get_json = lambda url, **k: (asked.append(url), {"displayname": "Artist A", "avatar_md": "https://itaku.example/a.png"})[1]
    _gdl.available = lambda: True
    # A login made reads its follow list in a thread of its own (follows._after_login). Left running, that thread called the
    # _gdl.info stubbed below at any moment and put its address between the ones checked by position: a check now and then failed.
    follows.look_async = lambda *a, **k: None
    try:
        check(accounts.kind("itaku") == "name" and accounts.kind("kemono") == "window" and accounts.label("inkbunny") == "Inkbunny"
              and follows._site("artstation") is sources.artstation and sync._site_url("newgrounds") == "https://newgrounds.com",
              "the name logins are a kind of their own, each with its site")
        r = client.post("/api/accounts/login", json={"key": "itaku", "user": "artist a"})
        check(r.status_code == 400 and not accounts.logged_in("itaku"), "a name that is no address is refused, nothing is saved", r.status_code)
        r = client.post("/api/accounts/login", json={"key": "itaku", "user": " @Artist-A "})
        row = {a["key"]: a for a in client.get("/api/accounts").get_json()["accounts"]}.get("itaku") or {}
        check(r.status_code == 200 and asked[-1:] == ["https://itaku.ee/api/user_profiles/Artist-A/"] and row.get("logged_in") and row.get("user") == "Artist-A"
              and row.get("kind") == "name" and "itaku" in follows.keys(), "the name is kept once the site showed that account, and its list is read", (r.status_code, asked, row))
        net.get_json = lambda url, **k: (_ for _ in ()).throw(RuntimeError("404 Not Found"))
        r = client.post("/api/accounts/login", json={"key": "itaku", "user": "nobody-here"})
        check(r.status_code == 502 and accounts.secrets("itaku")["user"] == "Artist-A", "a name the site does not know is not kept", r.status_code)

        lists = []
        _gdl.info = lambda url, section, options, *a: (lists.append((url, options)), [
            [6, "https://itaku.ee/profile/artist-b", {"displayname": "Artist B", "avatar_md": "https://itaku.example/b.png"}],
            [6, "https://www.furaffinity.net/user/artist-c/", {}], [6, "https://artist-d.newgrounds.com", {}],
            [6, "https://kemono.cr/fanbox/user/77", {"name": "Artist E", "service": "fanbox", "id": "77"}], [2, {"x": 1}], [6, "http://plain.example/x", {}]])[1]
        got = [(n, p) for n, pages in itaku.following("itaku") for p in pages]
        check(lists[-1][0] == "https://itaku.ee/profile/Artist-A/following" and got[0][1][0] == {"url": "https://itaku.ee/profile/artist-b", "name": "Artist B",
              "avatar": "https://itaku.example/b.png"} and len(got[0][1]) == 4, "Itaku: the public list of the name, each account with its name and picture", got)
        for key in ("furaffinity", "newgrounds"):
            accounts._write(key, {"key": key, "saved": accounts._now(), "how": "name", "state": "ok", "checked": accounts._now(), "why": "", "user": "Artist-A"})
        fa = [f for _n, pages in furaffinity.following("furaffinity") for p in pages for f in p]
        ng = [f for _n, pages in newgrounds.following("newgrounds") for p in pages for f in p]
        check(lists[-2][0] == "https://www.furaffinity.net/watchlist/by/artist-a/" and fa[1]["avatar"] == "https://a.furaffinity.net/artist-c.gif"
              and lists[-1][0] == "https://artist-a.newgrounds.com/favorites/following" and ng[2]["name"] == "artist-d",
              "FurAffinity's watch list gets every account's picture, Newgrounds' the name its subdomain is", (fa[1], ng[2]))
        check(list(kemono.following("kemono")) == [], "Kemono without a login reads no favourites")
        accounts._write("kemono", {"key": "kemono", "saved": accounts._now(), "how": "window", "state": "ok", "checked": accounts._now(), "why": "",
                                   "cookies": [{"name": "session", "value": "s1", "domain": ".kemono.cr", "path": "/", "expires": ""}]})
        ke = [f for _n, pages in kemono.following("kemono") for p in pages for f in p]
        check(lists[-1][0] == "https://kemono.cr/account/favorites/artists" and lists[-1][1].get("cookies") == {"session": "s1"}
              and ke[3] == {"url": "https://kemono.cr/fanbox/user/77", "name": "Artist E", "avatar": "https://img.kemono.cr/icons/fanbox/77"},
              "Kemono: the login's favourites, read with its cookies", (lists[-1], ke[3:4]))
        text = '<a href="watchlist_process.php?mode=watching&amp;user_id=4321">Watching</a>'
        net.get_text = lambda url, **k: (text, url)
        accounts._write("inkbunny", {"key": "inkbunny", "saved": accounts._now(), "how": "name", "state": "ok", "checked": accounts._now(), "why": "", "user": "ArtistA"})
        list(p for _n, pages in inkbunny.following("inkbunny") for p in pages)
        check(lists[-1][0] == "https://inkbunny.net/watchlist_process.php?mode=watching&user_id=4321", "Inkbunny: the watch list by the number the profile page links", lists[-1][0])

        given = []
        _gdl.items = lambda url, section, options, fields, **k: (given.append(options), iter([]))[1]
        list(subscribestar.pages("https://www.subscribestar.com/artist-a"))
        accounts._write("subscribestar", {"key": "subscribestar", "saved": accounts._now(), "how": "window", "state": "ok", "checked": accounts._now(), "why": "",
                                          "cookies": [{"name": "_personalization_id", "value": "p1", "domain": ".subscribestar.com", "path": "/", "expires": ""}]})
        list(subscribestar.pages("https://www.subscribestar.com/artist-a"))
        check("cookies" not in given[0] and given[1].get("cookies") == {"_personalization_id": "p1"} and sources.account_key("https://subscribestar.adult/artist-a") == "subscribestar",
              "SubscribeStar: a visitor's listing carries no cookies, a login's carries them", given)
    finally:
        net.get_json, net.get_text, _gdl.info, _gdl.items, _gdl.available, follows.look_async = real
        for key in ("itaku", "furaffinity", "newgrounds", "kemono", "inkbunny", "subscribestar"):
            accounts.logout(key)


def walk_resume_checks():
    """v0.106: a long first sync that stopped (MAX_PAGES, Cancel, the window closed, a file that failed) went on by reading every page from the top again: a source that
    is not complete has no early stop. Now a site that pages by a cursor (sources.Page) leaves one behind the last page whose files all settled (sync._Frontier), and the
    next walk reads from the top only to the first known post, then jumps there -- never past a file that was listed but not saved."""
    from sourcerer import sources, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-walk-"))
    state = {"fail": {7}, "asked": []}

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            if n in state["fail"]:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64, 48))
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)
    PAGES, EACH = 12, 3

    def pages(url, after=None):
        start = int(after) if after else 0
        for p in range(start, PAGES):                                     # newest first: post 0 is the newest
            state["asked"].append(p)
            yield sources.Page([Media(remote_key="w%d" % n, url="%s/%d.jpg" % (base, n), post_url="p%d" % n, posted="", name="n%d" % n, filename="")
                                for n in range(p * EACH, p * EACH + EACH)], after=p + 1 if p + 1 < PAGES else None)
    fake = types.SimpleNamespace(KIND="walkfake", LABEL="Walksite", match=lambda url: url.startswith("https://walk.test/"), pages=pages, profile=lambda url: {})
    sources.SITES.insert(0, fake)
    max_pages, sync.MAX_PAGES = sync.MAX_PAGES, 4
    retries, net.RETRIES = net.RETRIES, 1

    def run():
        state["asked"] = []
        sync._sync_artist(41)
        sync._running.pop(41, None)
        with db.connect() as con:
            row = con.execute("SELECT complete, resume FROM sources WHERE id = 41").fetchone()
            saved = {r[0] for r in con.execute("SELECT remote_key FROM files WHERE artist_id = 41")}
        return list(state["asked"]), row["complete"], row["resume"], saved
    try:
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = 41")
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (41, 'Artist W', ?, 'together', 'keep_all', 1, 0)", (str(root),))
            con.execute("INSERT INTO sources (id, artist_id, kind, url) VALUES (41, 41, 'walkfake', 'https://walk.test/w')")
        asked, complete, resume, saved = run()                            # pages 0-3; post 7 (page 2) fails
        check(asked == [0, 1, 2, 3] and not complete, "a first walk stops at MAX_PAGES", asked)
        check(resume == "walkfake:2", "... and keeps the cursor behind the last page whose files all came: not past the one that failed", resume)
        state["fail"] = set()
        asked, complete, resume, saved = run()
        check(asked[:2] == [0, 2] and "w7" in saved, "the next walk reads its top, then jumps to the cursor: the failed file's page is read again and the file comes", asked)
        check(resume == "walkfake:5", "... and the cursor moves on with it", resume)
        asked, complete, resume, saved = run()
        check(asked[:2] == [0, 5], "a walk after that jumps to where the last one stopped, not to the start", asked)
        for _ in range(3):
            asked, complete, resume, saved = run()
            if complete:
                break
        check(complete and resume is None and len(saved) == PAGES * EACH, "the walk reaches the end: the source is complete, every file is there, no cursor is kept", (complete, resume, len(saved)))
        with db.connect() as con:                                         # an older cursor of another kind (a server learned to be a Misskey) is not used
            con.execute("UPDATE sources SET complete = 0, resume = 'otherkind:9' WHERE id = 41")
        asked, complete, resume, saved = run()
        check(asked[:4] == [0, 1, 2, 3], "a cursor kept for another kind of site is not used", asked)
    finally:
        sync.MAX_PAGES, net.RETRIES = max_pages, retries
        sources.SITES.remove(fake)


def stream_checks():
    """v0.86: a download asked for on the card starts with the first page it reads. "Checking sources" read the whole history (minutes for thousands of files) before the first
    file came; now the files of each page go to the download pool at once, the total grows while the listing goes on, and the times of the run are put on the files at its end."""
    import os
    from sourcerer import sources, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-stream-"))

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            body = jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64, 48))
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)
    plan = {}                                                          # url -> {"gate": the listing waits before its third page, "dated", "fail": it fails there}

    def pages(url):
        mine, tag = plan[url], url.rsplit("/", 1)[1]
        for first in range(0, 30, 10):                                 # three pages of ten (three images to a post), newest first
            if first == 20:
                if mine.get("gate"):
                    mine["reached"].set()
                    mine["go"].wait(30)
                if mine.get("fail"):
                    raise RuntimeError("the site went away")
            yield [Media(remote_key="%s%d" % (tag, n), url="%s/%d.jpg" % (base, n), post_url="%s/p%d" % (tag, n // 3), name="n%d" % n,
                         filename="art-%05d.jpg" % n if mine.get("named") else "",
                         posted="2026-03-%02dT10:00:00Z" % (28 - n // 3) if mine.get("dated") else "") for n in range(first, first + 10)]
    fake = types.SimpleNamespace(KIND="fake", LABEL="Streamsite", match=lambda url: url.startswith("https://stream.test/"), pages=pages, profile=lambda url: {})
    sources.SITES.insert(0, fake)
    ids = (61, 62, 63, 64, 65, 66, 67, 68)

    def card(aid, url, dated=False, gate=False, fail=False, complete=0, known=0, dedupe="keep_all", extra=(), named=False):
        folder = root / ("Stream %d" % aid)
        folder.mkdir()
        tag = url.rsplit("/", 1)[1]
        for u in (url,) + tuple(extra):
            plan[u] = {"dated": dated, "gate": gate and u == url, "fail": fail, "named": named, "reached": threading.Event(), "go": threading.Event()}
        with db.connect() as con:
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (?, ?, ?, 'together', ?, 1, 0)", (aid, "Stream %d" % aid, str(folder), dedupe))
            for u in (url,) + tuple(extra):
                con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (?, ?, 'fake', ?, ?)", (aid if u == url else aid + 100, aid, u, complete))
            for n in range(20, 20 + known):                            # (saved earlier: the older ones)
                path = folder / ("s%d.jpg" % n)
                path.write_bytes(jpeg((n, n, n), (8, 8)))
                con.execute("INSERT INTO files (artist_id, source_id, remote_key, sha256, path) VALUES (?, ?, ?, ?, ?)", (aid, aid, "%s%d" % (tag, n), "h%d" % n, str(path)))
        return folder

    def saved(aid):
        with db.connect() as con:
            return con.execute("SELECT COUNT(*) FROM files WHERE artist_id = ? AND path IS NOT NULL", (aid,)).fetchone()[0]

    def complete(aid):
        with db.connect() as con:
            return con.execute("SELECT complete FROM sources WHERE id = ?", (aid,)).fetchone()[0]

    def start(aid, **kw):
        t = threading.Thread(target=sync._sync_artist, args=(aid,), kwargs=kw, daemon=True)
        t.start()
        return t

    def until(cond, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return False

    def mtimes(aid, tag, n_from, n_to):
        with db.connect() as con:
            rows = dict(con.execute("SELECT remote_key, path FROM files WHERE artist_id = ? AND path IS NOT NULL", (aid,)).fetchall())
        return [os.path.getmtime(rows["%s%d" % (tag, n)]) for n in range(n_from, n_to)]
    try:
        with db.connect() as con:
            for table in ("files", "sources", "failures"):
                con.execute("DELETE FROM %s WHERE artist_id IN (%s)" % (table, ",".join(map(str, ids))))
            con.execute("DELETE FROM artists WHERE id IN (%s)" % ",".join(map(str, ids)))
        # 61: the listing stops before its third page; the files of the first two are saved by then, the window says so, and the total is still growing
        card(61, "https://stream.test/a", dated=True, gate=True)
        t = start(61)
        reached = plan["https://stream.test/a"]["reached"].wait(20)
        got = until(lambda: saved(61) >= 20)
        cur = dict(sync._running.get(61) or {})
        check(reached and got and cur.get("phase") == "download" and cur.get("scanning") == 1 and cur.get("total") == 20,
              "the first pages are downloaded while the listing is still being read: the window says Downloading, with a total that is still growing", (reached, got, cur.get("phase"), cur.get("scanning"), cur.get("total")))
        check(complete(61) == 0, "a source with files on their way is not complete yet")
        plan["https://stream.test/a"]["go"].set()
        t.join(30)
        cur = dict(sync._running.get(61) or {})
        with db.connect() as con:
            failures = con.execute("SELECT COUNT(*) FROM failures WHERE artist_id = 61").fetchone()[0]
            pending = con.execute("SELECT pending FROM artists WHERE id = 61").fetchone()[0]
        check(not t.is_alive() and saved(61) == 30 and complete(61) == 1 and failures == 0 and pending == 0,
              "the rest follows with the next page, and the source is complete when all of it is there", (t.is_alive(), saved(61), complete(61), failures, pending))
        post_time = sync._post_time("2026-03-28T10:00:00Z")
        first = mtimes(61, "a", 0, 3)
        check(first[0] > first[1] > first[2] and abs(first[0] - post_time) < 0.05 and abs(mtimes(61, "a", 3, 4)[0] - sync._post_time("2026-03-27T10:00:00Z")) < 0.05,
              "the images of one post are a few milliseconds apart in the listing's order, each post at its date (set at the end of the run)", first)
        # 62: undated posts (a forum's): the files follow the listing's order whatever order the downloads finished in -- already while the run goes on
        # (they carried the time each was saved until its end: the folder read "completely mixed" for the hours a forum's run takes)
        card(62, "https://stream.test/b", gate=True)
        t = start(62)
        plan["https://stream.test/b"]["reached"].wait(20)
        until(lambda: (sync._running.get(62) or {}).get("done", 0) >= 20)
        times = mtimes(62, "b", 0, 20)
        check(all(a > b for a, b in zip(times, times[1:])), "while a run goes on, its undated files are in the listing's order already", [round(x - times[-1], 2) for x in times][:6])
        plan["https://stream.test/b"]["go"].set()
        t.join(30)
        times = mtimes(62, "b", 0, 30)
        check(saved(62) == 30 and complete(62) == 1 and all(a > b for a, b in zip(times, times[1:])),
              "undated posts get their times from the listing at the end of the run: the newest listed has the newest time", [round(x - times[-1], 1) for x in times][:6])
        # 67, 68: a card made again over its old folder (the user's: every file was "completely mixed"): the files taken over get the listing's order --
        # while a download goes on, and for good in a sweep (_adopt set no time: they kept whatever they had)
        for aid, tag, auto in ((67, "h", False), (68, "i", True)):
            folder = card(aid, "https://stream.test/" + tag, gate=not auto, named=True)
            for n in range(30):
                (folder / ("art-%05d.jpg" % n)).write_bytes(jpeg((n, 9, 9), (8, 8)))
                os.utime(folder / ("art-%05d.jpg" % n), (1600000000 + (n * 7919) % 30 * 1000,) * 2)
            if auto:
                sync._sync_artist(aid, auto=True)
            else:
                t = start(aid)
                plan["https://stream.test/" + tag]["reached"].wait(20)
                until(lambda: (sync._running.get(aid) or {}).get("done", 0) >= 20)
                times = mtimes(aid, tag, 0, 20)
                check(all(a > b for a, b in zip(times, times[1:])), "files taken over from the folder are in the listing's order while the download goes on", [round(x - times[-1], 2) for x in times][:6])
                plan["https://stream.test/" + tag]["go"].set()
                t.join(30)
            times = mtimes(aid, tag, 0, 30)
            check(len(list(folder.iterdir())) == 30 and all(a > b for a, b in zip(times, times[1:])),
                  "files taken over from the folder end in the listing's order (%s)" % ("a sweep" if auto else "a download"), (len(list(folder.iterdir())), [round(x - times[-1], 2) for x in times][:6]))
        # 63: Cancel while the listing is reading: nothing breaks, what came stays, the source is not complete
        card(63, "https://stream.test/c", dated=True, gate=True)
        sync._cancels[63] = threading.Event()
        t = start(63)
        plan["https://stream.test/c"]["reached"].wait(20)
        until(lambda: saved(63) >= 20)
        sync._cancels[63].set()
        plan["https://stream.test/c"]["go"].set()
        t.join(30)
        check(not t.is_alive() and 0 < saved(63) < 30 and complete(63) == 0, "Cancel stops a streamed download; what was saved stays and the source stays incomplete", (t.is_alive(), saved(63), complete(63)))
        sync._cancels.pop(63, None)
        # 64: a sweep reads first, as before (it is capped and held by _hold_rest, which needs the whole list)
        card(64, "https://stream.test/d", dated=True, gate=True)
        t = start(64, auto=True)
        plan["https://stream.test/d"]["reached"].wait(20)
        time.sleep(0.5)
        cur = dict(sync._running.get(64) or {})
        check(cur.get("phase") == "scan" and saved(64) == 0 and not cur.get("scanning"), "a sweep still reads the whole listing before it downloads", (cur.get("phase"), saved(64)))
        plan["https://stream.test/d"]["go"].set()
        t.join(30)
        check(saved(64) == 30, "... and gets everything", saved(64))
        # 65: a source that was complete and fails in the middle of its listing: what came before it stays, and the source is not complete any more
        card(65, "https://stream.test/e", dated=True, fail=True, complete=1, known=5)
        sync._sync_artist(65)
        check(saved(65) == 25 and complete(65) == 0, "a listing that fails half way keeps what its pages brought, and the source is walked again", (saved(65), complete(65)))
        # 66: several sources under `master`: the master's copies must be there first, so its listing and downloads come before the others'
        card(66, "https://stream.test/f", dated=True, gate=True, dedupe="master", extra=("https://stream.test/g",))
        with db.connect() as con:
            con.execute("UPDATE artists SET master_source_id = 66 WHERE id = 66")
        t = start(66)
        plan["https://stream.test/f"]["reached"].wait(20)
        time.sleep(0.5)
        cur = dict(sync._running.get(66) or {})
        check(cur.get("phase") == "scan" and saved(66) == 0, "with a master source among several, the listing still comes first", (cur.get("phase"), saved(66)))
        plan["https://stream.test/f"]["go"].set()
        t.join(30)
        check(not t.is_alive() and saved(66) == 30, "... and finishes: the master's copies are kept, the other source's identical ones are not, and nothing is left running behind the test", (t.is_alive(), saved(66)))
    finally:
        sources.SITES.remove(fake)
        with db.connect() as con:
            for table in ("files", "sources", "failures"):
                con.execute("DELETE FROM %s WHERE artist_id IN (%s)" % (table, ",".join(map(str, ids))))
            con.execute("DELETE FROM artists WHERE id IN (%s)" % ",".join(map(str, ids)))
        for aid in ids:
            sync._running.pop(aid, None)
            sync._cancels.pop(aid, None)


def library_checks():
    import os
    from sourcerer import sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-library-"))
    folder = root / "Artist A"
    folder.mkdir()
    (folder / "kept.jpg").write_bytes(b"x")                         # saved and still there
    (root / "Artist B").mkdir()                                     # a second artist whose folder is still there ...
    with db.connect() as con:
        con.execute("DELETE FROM artists")
        con.execute("INSERT INTO artists (id, name) VALUES (1, 'Artist A')")
        for key, path in (("a", folder / "kept.jpg"), ("b", folder / "culled.jpg"),             # b: gone from a folder that is still there
                          ("c", root / "Gone Folder" / "c.jpg"), ("d", root / "Gone Folder" / "d.jpg"),   # the folder was deleted
                          ("e", None)):                                                          # a duplicate that was never kept
            con.execute("INSERT INTO files (artist_id, remote_key, path) VALUES (1, ?, ?)", (key, str(path) if path else None))
    artist = {"id": 1, "name": "Artist A", "folder": str(folder)}
    with db.connect() as con:
        asked = sync._saved_keys(con, artist, restore=True)
        swept = sync._saved_keys(con, artist, restore=False)
        offline = sync._saved_keys(con, dict(artist, folder=str(root / "unplugged" / "Artist A")), restore=True)
    check(asked == {"a", "b", "e"}, "asked for by name: a deleted folder's files are fetched again, a culled file and a duplicate stay known", sorted(asked))
    check(swept == {"a", "b", "c", "d", "e"}, "a sweep never fetches what its folder lost", sorted(swept))
    check(offline == {"a", "b", "c", "d", "e"}, "a library that is not there is no deleted artist", sorted(offline))
    # the row of a fetched-again file points at the new place; a copy that is not kept leaves no path, so it stays known
    with db.connect() as con:
        sync._record(con, {"id": 1}, {"id": None}, types.SimpleNamespace(remote_key="c", post_url="", posted=""), "sha", str(folder / "c.jpg"), None, 1, 1, 1)
        sync._record(con, {"id": 1}, {"id": None}, types.SimpleNamespace(remote_key="d", post_url="", posted=""), "sha", None, None, 1, 1, 1)
        rows = {r[0]: r[1] for r in con.execute("SELECT remote_key, path FROM files")}
    check(rows["c"] == str(folder / "c.jpg") and rows["d"] is None, "a file fetched again takes its row over; a copy not kept leaves no path", rows)
    # the date of a saved file
    target = root / "dated.jpg"
    target.write_bytes(b"x")
    sync._stamp(target, "2024-03-05T10:20:30Z")
    check(int(os.path.getmtime(target)) == 1709634030, "a saved file carries its post's date", os.path.getmtime(target))
    sync._stamp(target, "2999-01-01T00:00:00Z")
    sync._stamp(target, "")
    check(int(os.path.getmtime(target)) == 1709634030, "no date, or one in the future, leaves the time as it was")
    # the time of a file: the post's date, else the listing's order among the posts around it
    import calendar
    T0 = 1709634030.0
    check(sync._post_time("2024-03-05T10:20:30Z") == T0 and sync._post_time("2024-03-05T19:20:30+0900") == T0 and sync._post_time("2024-03-05T19:20:30+09") == T0
          and sync._post_time("2024-03-05T10:20:30.1234567Z") == T0 + 0.123456 and sync._post_time("2024-03-05 10:20:30") == T0
          and sync._post_time("2024-03-05") == T0 - 37230 and sync._post_time("") is None and sync._post_time("soon") is None
          and sync._post_time("2999-01-01T00:00:00Z") is None, "a post's date is read in every form the sites write it (also on Python 3.10)")
    SRC = {"id": 1}
    mk = lambda key, posted="": types.SimpleNamespace(remote_key=key, post_url="", posted=posted)

    def stamps(card, saved, listing, fresh, newkeys=()):
        """saved: key -> (stamp, path); listing: keys newest first; fresh: the keys to download. The times of the fresh ones, in the listing's order."""
        with db.connect() as con:
            con.execute("DELETE FROM files WHERE artist_id = ?", (card,))
            for key, (st, path) in saved.items():
                con.execute("INSERT INTO files (artist_id, remote_key, path, stamp) VALUES (?, ?, ?, ?)", (card, key, path, st))
        media = {k: mk(k, dict(newkeys).get(k, "")) for k in listing}
        todo = [(SRC, None, media[k]) for k in listing if k in fresh]
        got = sync._timeline(card, todo, {1: [media[k] for k in listing]})
        return [round(got[(1, k)] - time.time(), 2) for k in listing if k in fresh]      # (seconds from now)
    with db.connect() as con:
        con.execute("INSERT OR IGNORE INTO artists (id, name) VALUES (7, 'Artist C')")
    first = stamps(7, {}, list("abcde"), set("abcde"))
    check(all(x > y for x, y in zip(first, first[1:])) and abs(first[0]) < 5 and abs(first[0] - first[1] - sync.STEP) < 0.01,
          "the first download of undated posts: the newest on top, STEP apart, the first of them now", first)
    news = stamps(7, {"s1": (time.time() - 100, "x"), "s2": (time.time() - 102, "x")}, ["n1", "n2", "n3", "s1", "s2"], {"n1", "n2", "n3"})
    check(all(x > y for x, y in zip(news, news[1:])) and min(news) > -100 + 1, "new posts above the newest saved file, in the listing's order", news)
    close = stamps(7, {"s1": (time.time() - 6, "x")}, ["n%d" % i for i in range(10)] + ["s1"], {"n%d" % i for i in range(10)})
    check(all(x > y for x, y in zip(close, close[1:])) and min(close) > -6 and max(close) < 3, "... squeezed in when the newest saved file is only seconds old", close)
    tail = stamps(7, {"s1": (time.time() - 100, "x"), "s2": (time.time() - 102, "x")}, ["s1", "s2", "t1", "t2", "t3"], {"t1", "t2", "t3"})
    check(all(x > y for x, y in zip(tail, tail[1:])) and max(tail) < -102, "the older tail of a cancelled or cut-off run goes BELOW what the first run saved", tail)
    mid = stamps(7, {"s1": (time.time() - 100, "x"), "s3": (time.time() - 110, "x")}, ["s1", "f1", "s3"], {"f1"})
    check(-110 < mid[0] < -100, "a file that failed and comes later goes back between its neighbours", mid)
    back = stamps(7, {"r1": (time.time() - 500, "/gone/r1.jpg"), "s1": (time.time() - 100, "x")}, ["s1", "r1"], {"r1"})
    check(abs(back[0] + 500) < 0.1, "a file fetched again after its folder was deleted gets the time it had", back)
    tie = stamps(7, {}, ["p1", "p2", "p3", "q1"], {"p1", "p2", "p3", "q1"}, [(k, "2024-03-05T10:20:30Z") for k in ("p1", "p2", "p3")])
    check(tie[0] > tie[1] > tie[2] > tie[3] and (tie[0] - tie[2]) < 0.5 and abs(tie[0] - (T0 - time.time())) < 0.01, "the images of one post: listing order kept a few milliseconds apart", tie)
    mixed = stamps(7, {}, ["u1", "d1", "u2", "u3"], {"u1", "d1", "u2", "u3"}, [("d1", "2024-03-05T10:20:30Z")])
    check(abs(mixed[1] - (T0 - time.time())) < 0.01 and mixed[0] > mixed[1] and mixed[2] == round(mixed[1] - sync.STEP, 2) and mixed[3] == round(mixed[1] - 2 * sync.STEP, 2),
          "undated posts sit between their dated neighbours in the listing's order", mixed)
    # the time is kept on the row, and a saved file is stamped through the real path (_fetch)
    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            body = jpeg((10, 120, 200), (64, 48))
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)
    lib = root / "Fetched"
    card = {"id": 7, "name": "Artist C", "folder": str(lib), "layout": "together", "dedupe": "keep_all", "master_source_id": None}
    site = types.SimpleNamespace(LABEL="Test")
    cur = {"failed": 0, "new": 0, "duplicates": 0, "existing": 0, "file": "", "size": 0}
    with db.connect() as con:
        con.execute("DELETE FROM files WHERE artist_id = 7")
    ok = sync._fetch(card, {"id": None, "url": base + "/m"}, site, Media(remote_key="t:1", url=base + "/1.jpg", post_url="p", posted="", name="one"), cur, 1500000000.0)
    ok2 = sync._fetch(card, {"id": None, "url": base + "/m"}, site, Media(remote_key="t:2", url=base + "/2.jpg", post_url="p", posted="2020-05-01T12:00:00Z", name="two"), cur)
    with db.connect() as con:
        saved = {r["remote_key"]: (r["path"], r["stamp"]) for r in con.execute("SELECT remote_key, path, stamp FROM files WHERE artist_id = 7")}
    check(ok is True and ok2 is True and os.path.getmtime(saved["t:1"][0]) == 1500000000.0 and saved["t:1"][1] == 1500000000.0
          and int(os.path.getmtime(saved["t:2"][0])) == calendar.timegm((2020, 5, 1, 12, 0, 0)) and saved["t:2"][1] == os.path.getmtime(saved["t:2"][0]),
          "a downloaded file is stamped in _fetch (the time given, else its post's date) and the row keeps it", saved)
    # restamp: Sourcerer's own untouched files get their post's date; an adopted or edited one keeps its time
    mine, adopted = lib / "mine.jpg", lib / "adopted.jpg"
    mine.write_bytes(b"x")
    adopted.write_bytes(b"x")
    os.utime(adopted, (1400000000, 1400000000))
    with db.connect() as con:
        con.execute("DELETE FROM files WHERE artist_id = 7")
        con.execute("DELETE FROM settings WHERE key = 'file_times_v1'")
        for key, path in (("m", mine), ("a", adopted)):
            con.execute("INSERT INTO files (artist_id, remote_key, path, posted) VALUES (7, ?, ?, '2021-01-02T03:04:05Z')", (key, str(path)))
    sync.restamp()
    want = calendar.timegm((2021, 1, 2, 3, 4, 5))
    check(int(os.path.getmtime(mine)) == want and os.path.getmtime(adopted) == 1400000000 and db.get_setting("file_times_v1") == "1",
          "restamp dates the files Sourcerer saved and leaves an adopted or edited file alone", (os.path.getmtime(mine), os.path.getmtime(adopted)))
    # "Put in upload order": the set of times is handed out again in the listing's order; dated posts get their date
    files = []
    for i in range(4):
        f = lib / ("o%d.jpg" % i)
        f.write_bytes(b"x")
        os.utime(f, (1600000000 + [30, 10, 40, 20][i], 1600000000 + [30, 10, 40, 20][i]))        # saved in a random order
        files.append(f)
    with db.connect() as con:
        con.execute("DELETE FROM files WHERE artist_id = 7")
        for i, f in enumerate(files):
            con.execute("INSERT INTO files (artist_id, remote_key, path) VALUES (7, ?, ?)", ("o%d" % i, str(f)))
    listing = [mk("o2"), mk("o0"), mk("o3"), mk("o1")]                                              # newest first
    sync._ordered({"id": 7, "name": "Artist C"}, {1: {"looked": True, "order": listing}}, {"artist_id": 7}, set())
    got = [os.path.getmtime(files[i]) - 1600000000 for i in (2, 0, 3, 1)]
    check(got == [40, 30, 20, 10], "Put files in upload order: the same times, the latest on the newest listed post", got)
    mk_dated = [mk("o2", "2022-02-02T00:00:00Z"), mk("o0", "2022-02-02T00:00:00Z"), mk("o3", "2022-01-01T00:00:00Z"), mk("o1")]
    sync._ordered({"id": 7, "name": "Artist C"}, {1: {"looked": True, "order": mk_dated}}, {"artist_id": 7}, set())
    d2, d0, d3 = (os.path.getmtime(files[i]) for i in (2, 0, 3))
    check(d2 > d0 > d3 and d2 - d0 < 0.1 and int(d2) == calendar.timegm((2022, 2, 2, 0, 0, 0)), "... and a dated post's files get its date, the images of one post apart", (d2, d0, d3))
    check(sync._long("a/b") == os.path.abspath("a/b"), "a path that is not long is left as it is")
    shutil.rmtree(root, ignore_errors=True)
    # A forum's files are dated in a sync too (the user, 2026-12-08: a forum file carried the minute it was downloaded): the ends are asked, the posts
    # between are placed by their ids -- outside interactive(), where a sync runs.
    asked = []
    batch = [{"id": n, "date": ""} for n in (90, 60, 30)]
    xenforo._fill_dates("sync-dates.test/posts", batch, True, lambda f: asked.append(f["id"]) or {int(f["id"]): "2024-05-%02dT12:00:00+00:00" % (f["id"] // 10)})
    check(sorted(asked[:2]) == [30, 90] and [f["date"][:10] for f in batch] == ["2024-05-09", "2024-05-06", "2024-05-03"] and not net.waiting(),
          "a sync dates a forum's posts: the ends first, then a gap wider than two days", (asked, [f["date"] for f in batch]))


def refresh_checks():
    from sourcerer import follows, sync
    calls = []
    real = follows.look_async, sync.enqueue
    follows.look_async = lambda only=None, asked=False: calls.append(("follows", asked))
    sync.enqueue = lambda *a, **k: calls.append(("enqueue", k.get("mode"))) or 0
    follows_was = db.get_setting("import_follows")
    try:
        client = server.app.test_client()

        def asked(body):
            calls.clear()
            status = client.post("/api/sync", json=body).status_code
            return status, [c[0] for c in calls]
        everyone = asked({"order": [1, 2]})
        nothing = asked({})
        one = asked({"artist_id": 1})
        download = asked({"mode": "download"})
        arranged = asked({"artist_id": 1, "mode": "order"})
        db.set_setting("import_follows", "1")
        calls.clear()
        button = client.post("/api/follows/refresh")
        pressed = (button.status_code, list(calls))
        db.set_setting("import_follows", "0")
        calls.clear()
        refused = client.post("/api/follows/refresh")
        refused_calls = list(calls)
    finally:
        follows.look_async, sync.enqueue = real
        db.set_setting("import_follows", follows_was)
    check(everyone[0] == 400 and nothing[0] == 400 and everyone[1] == [] and nothing[1] == [], "there is no Refresh all: a call with no artist and no mode asks for nothing", (everyone, nothing))
    check(one == (200, ["enqueue"]) and arranged == (200, ["enqueue"]), "one card's Refresh reads that card and its sources only", (one, arranged))
    check(download == (200, ["enqueue"]), "a download of the cards that download reads no follow list", download)
    check(pressed == (200, [("follows", True)]), "Refresh follows asks every login for the accounts it follows (and says so when it leaves one alone)", pressed)
    check(refused.status_code == 400 and not refused_calls, "... and is refused while \"Add the accounts I follow\" is off", (refused.status_code, refused_calls))
    # the log says which list was left alone for its minimum between two looks, when somebody asked
    said, event = [], sync.event
    sync.event = lambda kind, text, *a, **k: said.append(text)
    real_keys, real_site, real_paused, real_one = follows.keys, follows._site, net.paused, follows._look_one
    real_after = follows.combine, follows.rename_listed
    try:
        follows.combine = follows.rename_listed = lambda *a, **k: 0
        follows.keys = lambda: ["x"]
        follows._site = lambda key: types.SimpleNamespace(FOLLOWS_HOURS=23, LABEL="X")
        net.paused = lambda url: False
        follows._look_one = lambda key: None
        db.set_setting("import_follows", "1")
        db.set_setting("follows_seen:x", "1")
        db.set_setting("follows_at:x", str(time.time() - 3 * 3600))
        follows.look(asked=True)
        told = list(said)
        said.clear()
        follows.look()
        quiet = list(said)
    finally:
        sync.event, follows.keys, follows._site, net.paused, follows._look_one = event, real_keys, real_site, real_paused, real_one
        follows.combine, follows.rename_listed = real_after
        db.set_setting("import_follows", follows_was)
    check(len(told) == 1 and "X" in told[0] and "3 hours ago" in told[0] and "every 23 hours" in told[0], "a list read lately says so when Refresh follows was pressed", told)
    check(not quiet, "... and the schedule's own look says nothing about it", quiet)


# ---- file names: the name, the artist or the date in front of it or behind it ------------------------------------------------------------------

def naming_checks():
    """2026-11-29: File names became a name -- the site's own, or a number -- with the artist or the date in front of it or behind it, joined with underscores; the artist in
    front is the default. A number is the artist's next, counted on from the last one given and past any that is taken, and only a file that is kept takes one."""
    import collections
    from sourcerer import config, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-names-"))
    keys = ("name_base", "name_prefix", "name_suffix")
    was = {k: db.get_setting(k) for k in keys}
    artist = {"id": 91, "name": "Artist N"}

    def media(filename="abcdefgh1234.jpg", posted="2025-03-14T10:00:00Z"):
        return Media(remote_key="n-" + filename, url="http://x/" + filename, post_url="", filename=filename, name="n", posted=posted)

    def named(base, prefix, suffix, m=None, count=0, who=artist, folder=root, ext=".jpg"):
        for k, v in zip(keys, (base, prefix, suffix)):
            db.set_setting(k, v)
        m = m or media()
        path, number = sync._final_path(folder, m, ext, None, m.posted, who, sync.naming(), count, "Pixiv")
        return path.name, number
    try:
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('name_base', 'name_prefix', 'name_suffix')")
        check(sync.naming() == {"base": "original", "prefix": "artist", "suffix": ""}, "by default a file is named <artist>_<its own name>", sync.naming())
        check((config.DEFAULTS["name_base"], config.DEFAULTS["name_prefix"], config.DEFAULTS["name_suffix"]) == ("original", "artist", "none"), "the defaults say the same")
        for want, args in (("Artist N_abcdefgh1234.jpg", ("original", "artist", "none")), ("abcdefgh1234.jpg", ("original", "none", "none")),
                           ("2025-03-14_abcdefgh1234.jpg", ("original", "date", "none")), ("abcdefgh1234_2025-03-14.jpg", ("original", "none", "date")),
                           ("Artist N_abcdefgh1234_2025-03-14.jpg", ("original", "artist", "date")), ("2025-03-14_abcdefgh1234_Artist N.jpg", ("original", "date", "artist")),
                           ("Artist N_0001.jpg", ("number", "artist", "none")), ("0001.jpg", ("number", "none", "none")),
                           ("2025-03-14_0001_Artist N.jpg", ("number", "date", "artist")),
                           ("Pixiv_abcdefgh1234.jpg", ("original", "source", "none")), ("Artist N_abcdefgh1234_Pixiv.jpg", ("original", "artist", "source")),
                           ("Pixiv_0001_2025-03-14.jpg", ("number", "source", "date"))):
            got = named(*args)
            check(got[0] == want and bool(got[1]) == (args[0] == "number"), "%s / %s in front / %s behind: %s" % (args + (want,)), got)
        check(named("number", "none", "none", count=41) == ("0042.jpg", 42), "a number goes on from the last one given")
        check(named("original", "date", "none", media(posted=""))[0] == "abcdefgh1234.jpg" and named("original", "none", "date", media(posted=""))[0] == "abcdefgh1234.jpg",
              "a post that has no date leaves the date out, with no stray underscore")
        check(named("original", "artist", "none", who={"id": 1, "name": "A/B:C"})[0] == "A_B_C_abcdefgh1234.jpg", "an artist's name that a file system refuses is made safe")
        long_name = named("original", "artist", "none", who={"id": 1, "name": "N" * 100})[0]
        check(long_name == "N" * sync.ARTIST_CHARS + "_abcdefgh1234.jpg", "a long artist name takes no more than %d characters: the file's own name is what tells two files apart" % sync.ARTIST_CHARS, long_name)
        check(named("original", "artist", "none", media("abcdefgh"), ext=".png")[0] == "Artist N_abcdefgh.png", "a name without an extension gets the one the content says")
        taken = root / "taken"
        taken.mkdir()
        (taken / "Artist N_0001.jpg").write_bytes(b"x")
        (taken / "Artist N_0002.jpg").write_bytes(b"x")
        (taken / "Artist N_abcdefgh1234.jpg").write_bytes(b"x")
        check(named("number", "artist", "none", folder=taken) == ("Artist N_0003.jpg", 3), "a number that is taken is passed over", named("number", "artist", "none", folder=taken))
        check(named("original", "artist", "none", folder=taken)[0] == "Artist N_abcdefgh1234_2.jpg", "a name that is taken gets _2 as before")

        # end to end: what a download does with the names and the counter
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = 91")
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (91, 'Artist N', ?, 'together', 'best', 1, 0)", (str(root / "lib"),))
            con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (91, 91, 'namesite', 'https://names.test/a', 0)")
        (root / "lib").mkdir()
        site = types.SimpleNamespace(KIND="namesite", LABEL="Namesite")
        src = {"id": 91, "artist_id": 91, "url": "https://names.test/a"}
        row = lambda: dict(db.connect().execute("SELECT * FROM artists WHERE id = 91").fetchone())
        pictures = {}

        def save(n, filename=None, same=None):
            data = pictures.setdefault(same if same is not None else n, jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64 + n, 48)))

            def fetch(folder, count):
                part = folder / (".%d.part" % n)
                folder.mkdir(parents=True, exist_ok=True)
                part.write_bytes(data)
                return part, hashlib.sha256(data).hexdigest(), ".jpg", None
            m = Media(remote_key="end-%d" % n, url="http://x/%d" % n, post_url="", filename=filename or "pic%d_abcdefgh.jpg" % n, name="n", posted="2025-03-14T10:00:00Z", fetch=fetch)
            ok = sync._fetch(row(), src, site, m, collections.defaultdict(int))
            return ok

        db.set_setting("name_base", "number"); db.set_setting("name_prefix", "artist"); db.set_setting("name_suffix", "none")
        save(1), save(2)
        names = sorted(f.name for f in (root / "lib").glob("*.jpg"))
        check(names == ["Artist N_0001.jpg", "Artist N_0002.jpg"] and row()["name_counter"] == 2, "numbered names: the first files are 0001 and 0002, the counter is 2", (names, row()["name_counter"]))
        save(3, same=1)                                                   # the same picture again: a duplicate is not kept
        check(len(list((root / "lib").glob("*.jpg"))) == 2 and row()["name_counter"] == 2, "a duplicate that is not kept takes no number", row()["name_counter"])
        (root / "lib" / "Artist N_0002.jpg").unlink()
        save(4)
        names = sorted(f.name for f in (root / "lib").glob("*.jpg"))
        check(names == ["Artist N_0001.jpg", "Artist N_0003.jpg"] and row()["name_counter"] == 3, "a file that was deleted leaves its number unused: the count goes on", (names, row()["name_counter"]))
        db.set_setting("name_base", "original")
        save(5, "zzzzzzzz5555.jpg")
        check((root / "lib" / "Artist N_zzzzzzzz5555.jpg").is_file() and row()["name_counter"] == 3, "back to the site's own names: <artist>_<name>, the counter stays", sorted(f.name for f in (root / "lib").glob("*.jpg")))

        # a file that is there already is taken over, under the plain name, with the date in front (what v0.84 made) and with today's prefix
        def adoptable(existing, filename, setting=("original", "artist", "none")):
            for k, v in zip(keys, setting):
                db.set_setting(k, v)
            (root / "lib" / existing).write_bytes(jpeg((9, 9, 9), (50, 40)))
            asked = []
            m = Media(remote_key="adopt-" + existing, url="http://x/a", post_url="", posted="", filename=filename, name="n", fetch=lambda folder, count: asked.append(1) or (_ for _ in ()).throw(RuntimeError("downloaded")))
            cur = collections.defaultdict(int)
            return sync._fetch(row(), src, site, m, cur) is True and not asked and cur["existing"] == 1
        check(adoptable("Artist N_yyyyyyyy1111.jpg", "yyyyyyyy1111.jpg"), "a file named <artist>_<name> is adopted, not downloaded again")
        check(adoptable("yyyyyyyy2222.jpg", "yyyyyyyy2222.jpg"), "... a file under the plain name too")
        check(adoptable("2024-05-05_yyyyyyyy3333.jpg", "yyyyyyyy3333.jpg"), "... and one with the date in front (v0.84's names)")
        check(adoptable("yyyyyyyy4444_Artist N.jpg", "yyyyyyyy4444.jpg", ("original", "none", "artist")), "... the artist behind it, when the names say so")
        check(adoptable("2023-02-02_yyyyyyyy5555_Artist N.jpg", "yyyyyyyy5555.jpg", ("original", "date", "artist")), "... the date in front and the artist behind")

        # the page's settings
        client = server.app.test_client()
        ok = [client.put("/api/settings", json={k: v}).status_code for k, v in (("name_base", "number"), ("name_prefix", "date"), ("name_suffix", "artist"))]
        got = client.get("/api/settings").get_json()["settings"]
        check(ok == [200, 200, 200] and (got["name_base"], got["name_prefix"], got["name_suffix"]) == ("number", "date", "artist") and "filenames" not in got, "Settings > Library saves the three choices", (ok, got))
        check(client.put("/api/settings", json={"name_prefix": "everything"}).status_code == 400 and client.put("/api/settings", json={"name_base": "date"}).status_code == 400
              and client.put("/api/settings", json={"filenames": "dated"}).status_code == 400, "a piece that is none of the three, and the old key, are refused")
    finally:
        for k, v in was.items():
            db.set_setting(k, v)
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = 91")
        shutil.rmtree(root, ignore_errors=True)


def cooling_checks():
    import datetime
    from sourcerer import config, gallery, sync
    def ago(hours):
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    was = db.get_setting("refresh_hours")
    try:
        db.set_setting("refresh_hours", "12")
        for url in ("https://www.pixiv.net/users/1", "https://bsky.app/profile/a.bsky.social"):          # a cookie login's site and an open one: the same rule
            check(sync._cooling({"looked_at": ago(11), "url": url, "latest": ago(24 * 400)}, True),
                  "a sweep leaves a source read 11 hours ago alone (%s)" % url.split("/")[2])
            check(not sync._cooling({"looked_at": ago(13), "url": url, "latest": ago(1)}, True), "... and reads it again after twelve hours (%s)" % url.split("/")[2])
        check(not sync._cooling({"looked_at": ago(1), "url": "https://x.com/a", "latest": None}, False), "a card asked for by name is never held back")
        check(not sync._cooling({"looked_at": None, "url": "https://x.com/a", "latest": None}, True), "a source never read has no gap")
        check(gallery.fresh_artist() == 12 * 3600, "an artist opened on its own is left alone as long as a sweep leaves it", gallery.fresh_artist())
        # Automatic refresh's hours are the one time for both
        db.set_setting("refresh_hours", "3")
        check(sync._cooling({"looked_at": ago(2), "url": "https://x.com/a"}, True) and not sync._cooling({"looked_at": ago(4), "url": "https://x.com/a"}, True) and gallery.fresh_artist() == 3 * 3600,
              "three hours: a source read 2 hours ago is left alone, one read 4 hours ago is read; the artist's snapshot stands in for three hours")
        db.set_setting("refresh_hours", "168")
        check(sync._cooling({"looked_at": ago(100), "url": "https://x.com/a"}, True) and gallery.fresh_artist() == 168 * 3600, "a week")
        db.set_setting("refresh_hours", "0")
        check(sync._cooling({"looked_at": ago(24 * 90), "url": "https://x.com/a"}, True) and not sync._cooling({"looked_at": None, "url": "https://x.com/a"}, True)
              and gallery.fresh_artist() == float("inf"), "off: a sweep leaves everything it has read alone for good, a source never read is still read, a snapshot never goes stale")
        db.set_setting("refresh_hours", "7")                                 # not one of the choices
        check(db.refresh_hours() == 8, "a value that is none of the choices is the default", db.refresh_hours())
    finally:
        db.set_setting("refresh_hours", was)
    check(config.DEFAULTS["scan_on_start"] == "1" and config.DEFAULTS["refresh_hours"] == "8" and config.DEFAULTS["autostart"] == "0", "the refresh at every start is on, the automatic refresh is eight hours, nothing starts with Windows")

# ---- the settings that moved: file names, Automatic refresh ---------------------------------------------------------------------------------------

def settings_move_checks():
    """2026-11-29: 'filenames' became three settings and Automatic sync (on/off and its hours) became one choice, refresh_hours. What somebody chose on purpose is kept;
    nothing chosen is the new default."""
    was = {k: db.get_setting(k) for k in ("name_prefix", "refresh_hours", "next_auto")}

    def names(old):
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('names_v1', 'filenames', 'name_prefix')")
            for k, v in old.items():
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
        db.init()
        with db.connect() as con:
            left = con.execute("SELECT value FROM settings WHERE key = 'filenames'").fetchone()
        return db.get_setting("name_prefix"), left
    for old, want in (({}, "artist"), ({"filenames": "dated"}, "date"), ({"filenames": "original"}, "none")):
        got, left = names(old)
        check(got == want and left is None, "file names %s: the prefix is %r, and the old key goes" % (old or "(nothing chosen)", want), (got, left))
    got, _ = names({})
    again = db.get_setting("name_prefix")
    db.set_setting("name_prefix", "date")
    db.init()
    check(again == "artist" and db.get_setting("name_prefix") == "date", "a second start keeps what was chosen")

    # v0.86: the "none" names_v1 left (an old 'original' that was only the default of its day) is the default again, once -- the artist in front; anything else chosen stays
    def second(stored):
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('names_v2', 'name_prefix', 'name_suffix')")
            for k, v in stored.items():
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
            con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('scan_told:w.example', '2026-11-28')")      # (the notice of the scans of v0.85)
        db.init()
        with db.connect() as con:
            left = con.execute("SELECT 1 FROM settings WHERE key LIKE 'scan_told:%'").fetchone()
        return db.get_setting("name_prefix"), db.get_setting("name_suffix"), left
    for stored, want in (({"name_prefix": "none"}, ("artist", "none")), ({}, ("artist", "none")), ({"name_prefix": "date"}, ("date", "none")),
                         ({"name_prefix": "none", "name_suffix": "date"}, ("none", "date")), ({"name_prefix": "artist", "name_suffix": "date"}, ("artist", "date"))):
        got = second(stored)
        check(got[:2] == want and got[2] is None, "names_v2 over %s: prefix and suffix %s, and the old notice rows go" % (stored or "(nothing)", want), got)
    db.set_setting("name_prefix", "none")
    db.init()
    check(db.get_setting("name_prefix") == "none", "... and once it ran, a prefix of Nothing that somebody chose stays")

    def hours(old):
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('refresh_v1', 'refresh_hours', 'auto_sync', 'auto_hours', 'next_auto', 'last_auto')")
            for k, v in old.items():
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
        db.init()
        with db.connect() as con:
            left = {r[0] for r in con.execute("SELECT key FROM settings WHERE key IN ('auto_sync', 'auto_hours', 'next_auto', 'last_auto')")}
        return db.refresh_hours(), left
    for old, want in (({}, 8), ({"auto_sync": "0", "auto_hours": "6"}, 0), ({"auto_sync": "1", "auto_hours": "6"}, 6), ({"auto_sync": "1", "auto_hours": "1"}, 3),
                      ({"auto_sync": "1", "auto_hours": "8"}, 8), ({"auto_sync": "1", "auto_hours": "30"}, 24), ({"auto_sync": "1", "auto_hours": "168"}, 168),
                      ({"auto_sync": "1"}, 6), ({"auto_sync": "1", "auto_hours": "x"}, 6), ({"auto_sync": "1", "auto_hours": "12", "next_auto": "123", "last_auto": "x"}, 12)):
        got, left = hours(old)
        check(got == want and not left, "Automatic sync %s becomes Automatic refresh %s, the old keys go" % (old or "(nothing chosen)", "off" if not want else "every %d hours" % want), (got, left))
    db.set_setting("refresh_hours", "24")
    db.init()
    check(db.refresh_hours() == 24, "a second start keeps what was chosen")

    # v0.91: the default went from twelve hours to eight; an install on twelve moves once, anything else that was chosen stays
    def eight(stored):
        with db.connect() as con:
            con.execute("DELETE FROM settings WHERE key IN ('refresh_8_v1', 'refresh_hours')")
            if stored is not None:
                con.execute("INSERT INTO settings (key, value) VALUES ('refresh_hours', ?)", (stored,))
        db.init()
        return db.refresh_hours()
    for stored, want in (("12", 8), (None, 8), ("6", 6), ("0", 0), ("24", 24), ("168", 168), ("3", 3)):
        got = eight(stored)
        check(got == want, "Automatic refresh stored as %s is %d after the move to eight hours" % (stored, want), got)
    db.set_setting("refresh_hours", "12")
    db.init()
    check(db.refresh_hours() == 12, "... and twelve hours chosen afterwards stays")
    db.set_setting("refresh_hours", "24")

    client = server.app.test_client()
    ok = {v: client.put("/api/settings", json={"refresh_hours": v}).status_code for v in ("0", "3", "6", "8", "12", "24", "168")}
    bad = [client.put("/api/settings", json=body).status_code for body in ({"refresh_hours": "5"}, {"refresh_hours": "1"}, {"auto_sync": "1"}, {"auto_hours": "6"})]
    check(all(c == 200 for c in ok.values()) and bad == [400, 400, 400, 400], "Settings saves the choices of Automatic refresh, and no other hours nor the old keys", (ok, bad))
    client.put("/api/settings", json={"refresh_hours": "168"})
    db.set_setting("next_auto", "123")
    client.put("/api/settings", json={"refresh_hours": "24"})
    cleared = db.get_setting("next_auto")
    db.set_setting("next_auto", "456")
    client.put("/api/settings", json={"refresh_hours": "24"})
    check(cleared == "" and db.get_setting("next_auto") == "456", "changing the hours draws the next time anew, saving the same hours again does not", (cleared, db.get_setting("next_auto")))
    for k, v in was.items():
        db.set_setting(k, v or "")


# ---- starting with Windows, in the background -------------------------------------------------------------------------------------------------------

def autostart_checks():
    """2026-11-29: "Run in the background when Windows starts": one per-user entry in the startup list that starts Sourcerer with --background (no window; the server and the
    schedulers run). The entry follows the switch, a start with the setting on writes it again, a Reset takes it out; a Sourcerer without a window hands over to a new one
    that opens its window when it is started again, and goes on in the background when its window is closed."""
    import os
    from sourcerer import autostart, config, desktop, security, updater
    store = {}

    class Key:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    reg = types.ModuleType("winreg")
    reg.HKEY_CURRENT_USER, reg.KEY_READ, reg.KEY_SET_VALUE, reg.REG_SZ = 1, 1, 2, 1

    def open_key(root, path, reserved, access):
        if path not in store:
            raise FileNotFoundError(path)
        return Key(path)
    reg.OpenKey = open_key

    def create(root, path, reserved, access):
        store.setdefault(path, {})
        return Key(path)
    reg.CreateKeyEx = create
    reg.SetValueEx = lambda key, name, reserved, kind, data: store[key.path].__setitem__(name, data)

    def query(key, name):
        if name not in store[key.path]:
            raise FileNotFoundError(name)
        return store[key.path][name], 1
    reg.QueryValueEx = query

    def delete(key, name):
        if name not in store[key.path]:
            raise FileNotFoundError(name)
        del store[key.path][name]
    reg.DeleteValue = delete
    real = {"winreg": sys.modules.get("winreg"), "supported": autostart.supported, "exe": sys.executable, "frozen": config.FROZEN, "platform": sys.platform}
    was = db.get_setting("autostart")
    sys.modules["winreg"] = reg
    try:
        check(autostart.supported() is (sys.platform in ("win32", "darwin") or sys.platform.startswith("linux")), "starting with the computer is set up for Windows, macOS and Linux")
        sys.platform = "win32"                    # (the registry's way: the fake winreg above)
        # not Windows: nothing is touched, and the switch is refused
        autostart.supported = lambda: False
        client = server.app.test_client()
        check(autostart.apply(True) and autostart.refresh(True) is None and not store and not autostart.enabled(), "elsewhere nothing is written", store)
        check(client.put("/api/settings", json={"autostart": "1"}).status_code == 400 and db.get_setting("autostart") == "0" and client.put("/api/settings", json={"autostart": "0"}).status_code == 200,
              "... the switch cannot be turned on, and off is harmless")
        check(client.get("/api/state").get_json()["autostart"] is False, "... and the page learns that it is not there")

        autostart.supported = lambda: True
        check(client.get("/api/state").get_json()["autostart"] is True, "on Windows the page shows the switch")
        # what the entry runs
        folder = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-autostart-"))
        (folder / "python.exe").write_bytes(b"")
        (folder / "pythonw.exe").write_bytes(b"")
        sys.executable = str(folder / "python.exe")
        config.FROZEN = False
        cmd = autostart.command()
        check(cmd == '"%s" "%s" --background' % (folder / "pythonw.exe", config.ROOT / "app.py"), "from source: the venv's pythonw.exe runs app.py with --background (no console at login)", cmd)
        (folder / "pythonw.exe").unlink()
        check(autostart.command().startswith('"%s" ' % (folder / "python.exe")), "... python.exe where there is no pythonw.exe")
        config.FROZEN = True
        sys.executable = str(folder / "Sourcerer.exe")
        check(autostart.command() == '"%s" --background' % (folder / "Sourcerer.exe"), "the standalone program runs itself with --background", autostart.command())
        # the switch makes and removes the entry
        check(client.put("/api/settings", json={"autostart": "1"}).status_code == 200 and store[autostart.RUN_KEY][autostart.VALUE] == autostart.command() and autostart.enabled()
              and db.get_setting("autostart") == "1", "turning the switch on makes the entry in the startup list", store)
        sys.executable = str(folder / "Sourcerer2.exe")                 # (the program moved)
        autostart.refresh(True)
        check(store[autostart.RUN_KEY][autostart.VALUE] == '"%s" --background' % (folder / "Sourcerer2.exe"), "a start with the setting on writes it again, so a moved program is found", store)
        check(client.put("/api/settings", json={"autostart": "0"}).status_code == 200 and not autostart.enabled() and db.get_setting("autostart") == "0", "turning it off takes the entry out")
        check(autostart.apply(False) is None, "... and taking out what is not there is no error")
        autostart.refresh(False)
        check(autostart.RUN_KEY not in store or autostart.VALUE not in store[autostart.RUN_KEY], "a start with the setting off leaves nothing behind")
        autostart.apply(True)
        db.set_setting("autostart", "0")
        autostart.refresh(db.get_setting("autostart") == "1")
        check(not autostart.enabled(), "a leftover entry (the settings were reset) is taken out at the start")
        # an entry that cannot be made: the switch stays where it was
        reg.CreateKeyEx = lambda *a: (_ for _ in ()).throw(PermissionError("denied"))
        answer = client.put("/api/settings", json={"autostart": "1"})
        check(answer.status_code == 400 and "startup list" in answer.get_json()["error"] and db.get_setting("autostart") == "0", "Windows refusing the entry: the switch stays off and the page is told", answer.get_json())
        reg.CreateKeyEx = create

        # Reset takes the entry out with the settings
        autostart.apply(True)
        autostart.refresh(False)
        check(not autostart.enabled(), "a Reset (security.wipe: autostart.refresh(False)) takes the entry out")
        check("autostart" in open(pathlib.Path(security.__file__), encoding="utf-8").read(), "... and security.wipe does call it")

        # the background start: what running.json says, when Sourcerer stays, and what a second start does
        info = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-running-")) / "running.json"
        running = desktop.RUNNING
        desktop.RUNNING = info
        try:
            desktop._announce(4321, True)
            a = json.loads(info.read_text(encoding="utf-8"))
            desktop._announce(4321)
            b = json.loads(info.read_text(encoding="utf-8"))
        finally:
            desktop.RUNNING = running
        check(a["background"] is True and a["port"] == 4321 and b["background"] is False, "running.json says whether Sourcerer runs in the background", (a, b))
        saved_env, saved_seen = os.environ.get("SOURCERER_DETACHED"), server.LAST_SEEN[0]
        try:
            os.environ["SOURCERER_DETACHED"] = "1"
            server.LAST_SEEN[0] = time.monotonic() - 3600
            db.set_setting("autostart", "0")
            check(desktop._idle_over() is True and desktop._staying() is False, "a Sourcerer without console and page stops after the idle time ...")
            db.set_setting("autostart", "1")
            check(desktop._staying() is True and desktop._idle_over() is False, "... not while it is to run in the background")
            autostart.supported = lambda: False
            check(desktop._staying() is False, "... and that never holds where the switch does not exist")
            autostart.supported = lambda: True
            db.set_setting("autostart", "0")
            del os.environ["SOURCERER_DETACHED"]
            check(desktop._idle_over() is False, "a Sourcerer with a console never stops for want of a page")
        finally:
            server.LAST_SEEN[0] = saved_seen
            if saved_env is None:
                os.environ.pop("SOURCERER_DETACHED", None)
            else:
                os.environ["SOURCERER_DETACHED"] = saved_env

        # a second start of a Sourcerer that has no window: it hands over (the Restart button's way) instead of opening a browser tab
        import webbrowser
        calls = []
        real_calls = updater.restart, server._shutdown, webbrowser.open, server.WINDOW, server.HEADLESS
        updater.restart = lambda: calls.append("restart")
        server._shutdown = lambda: calls.append("shutdown")
        webbrowser.open = lambda url: calls.append("browser")
        try:
            server.WINDOW = None
            server.HEADLESS = True
            answer = client.post("/api/focus").get_json()
            check(calls == ["restart", "shutdown"] and answer.get("restarting"), "a second start of a Sourcerer in the background: it restarts into a window", (calls, answer))
            calls.clear()
            updater.restart = lambda: (_ for _ in ()).throw(RuntimeError("no helper"))
            answer = client.post("/api/focus").get_json()
            check(calls == ["browser"] and answer.get("ok"), "... and where it cannot, the page opens in the browser instead", (calls, answer))
            calls.clear()
            updater.restart = lambda: calls.append("restart")
            server.HEADLESS = False
            client.post("/api/focus")
            check(calls == ["browser"], "a Sourcerer that is browser-only (no window, not in the background) still opens its page and does not restart", calls)
        finally:
            updater.restart, server._shutdown, webbrowser.open, server.WINDOW, server.HEADLESS = real_calls
        # the page: the switch is hidden unless the server says so; the power button is for a browser tab only (a window's X leaves Sourcerer running or ends it, as the switch says)
        html = (REPO / "Sourcerer_files" / "static" / "index.html").read_text(encoding="utf-8")
        js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
        check('id="row-autostart"' in html and 'class="row hidden" id="row-autostart"' in html and 'S.autostart' in js, "the page hides the switch until the server says it exists")
        check('btn-quit").classList.toggle("hidden", !!S.window)' in js, "the power button shows in a browser tab only, never in a window -- also while Sourcerer is to run in the background")
        shutil.rmtree(folder, ignore_errors=True)
    finally:
        sys.modules.pop("winreg", None)
        if real["winreg"] is not None:
            sys.modules["winreg"] = real["winreg"]
        autostart.supported, sys.executable, config.FROZEN, sys.platform = real["supported"], real["exe"], real["frozen"], real["platform"]
        db.set_setting("autostart", was)


def autostart_unix_checks():
    """v0.106: macOS and Linux start Sourcerer at the login too -- a launch agent, an entry in the desktop's autostart list -- and a Sourcerer without a window
    shows its icon in the menu bar or the tray, whose event loop is then the rest of the process's life (tray.run); where none can be shown, the idle loop."""
    import os
    import plistlib
    from unittest import mock
    from sourcerer import autostart, config, desktop, tray
    home = WORK / "unix-home"
    for system in ("linux", "darwin"):
        with mock.patch.object(sys, "platform", system), mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(home / "cfg")}), \
                mock.patch.object(config, "FROZEN", True), mock.patch.object(config, "APPIMAGE", "/opt/my apps/$weird \\ \"Sourcerer\".AppImage" if system == "linux" else None), \
                mock.patch.object(sys, "executable", "/Applications/Sourcerer.app/Contents/MacOS/Sourcerer"):
            check(autostart.supported() and autostart.apply(True) is None and autostart.enabled(), "%s: turning the switch on writes the start-at-login entry" % system, autostart.path())
            data = autostart.path().read_bytes()
            if system == "darwin":
                plist = plistlib.loads(data)
                check(autostart.path().parent == home / "Library" / "LaunchAgents" and plist["ProgramArguments"] == ["/Applications/Sourcerer.app/Contents/MacOS/Sourcerer", "--background"]
                      and plist["RunAtLoad"] is True and plist["Label"] == autostart.LABEL and "KeepAlive" not in plist, "macOS: a launch agent that runs the app with --background at the login", plist)
            else:
                text = data.decode("utf-8")
                line = next(l for l in text.splitlines() if l.startswith("Exec="))
                check(autostart.path() == home / "cfg" / "autostart" / "sourcerer.desktop" and "[Desktop Entry]" in text
                      and line == 'Exec="/opt/my apps/\\\\$weird \\\\\\\\ \\\\"Sourcerer\\\\".AppImage" "--background"',
                      "Linux: the desktop's autostart entry runs the AppImage itself, quoted and escaped as the spec says", line)
            check(autostart.when() == "you log in", "%s: the switch says 'when you log in'" % system)
            check(autostart.apply(False) is None and not autostart.enabled() and autostart.apply(False) is None, "%s: off takes it out, and again is no error" % system)
            autostart.apply(True)
            autostart.refresh(False)
            check(not autostart.enabled(), "%s: a start (or a Reset) with the setting off leaves nothing behind" % system)
    # Without a window: the icon's event loop is the rest of the process's life; no icon -- the idle loop.
    ran, idle = [], []
    real = tray.run, desktop._serve_until_idle, desktop._window_problem, server.HEADLESS
    try:
        desktop._serve_until_idle = lambda: idle.append(1) or 0
        desktop._window_problem = lambda: None
        server.HEADLESS = True
        with mock.patch.object(sys, "platform", "linux"):
            tray.run = lambda on_open, on_quit, tip, until, problem=None: ran.append((tip, until is desktop._over, problem)) or True
            check(desktop._wait() == 0 and ran and ran[0][1] and not idle, "Linux in the background: the tray icon's loop runs, asked with the idle check", ran)
            tray.run = lambda *a, **k: False
            check(desktop._wait() == 0 and idle == [1], "... and where no icon can be shown the idle loop takes over", idle)
            desktop._window_problem = lambda: ("no display", False)
            tray.run = real[0]
            check(tray.run(None, None, "t", lambda: True, "no display") is False, "no display: no icon, and Qt (which would abort the process) is never started")
        server.HEADLESS = False
        idle.clear()
        with mock.patch.object(sys, "platform", "darwin"):
            tray.run = lambda *a, **k: ran.append("mac") or True
            check(desktop._wait() == 0 and idle == [1] and "mac" not in ran, "a browser-only Sourcerer (not in the background) shows no icon", ran)
    finally:
        tray.run, desktop._serve_until_idle, desktop._window_problem, server.HEADLESS = real
    check(not tray.supported() or sys.platform == "win32", "the thread-run icon stays Windows' (tray.supported); macOS and Linux run theirs on the main thread")


def adopted_checks():
    """The audit of 2026-12-06: a file that was in the card's folder before Sourcerer (taken over by _adopt) was deleted when a better copy of the
    same picture came from another source under dedupe 'best' -- the default -- or 'master'. It stays now (the better copy is kept beside it);
    Sourcerer's own worse copy still goes."""
    from sourcerer import sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-adopted-"))
    folder = root / "Artist A"
    folder.mkdir()
    (folder / "sunset_drawing_final.jpg").write_bytes(jpeg("red", (64, 64)))
    mine = folder / "mine.jpg"
    mine.write_bytes(b"m")
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name) VALUES (91, 'Artist A')")
        for sid in (911, 912, 913):
            con.execute("INSERT INTO sources (id, artist_id, kind, url) VALUES (?, 91, 'bluesky', ?)", (sid, "https://bsky.app/profile/a%d.bsky.social" % sid))
    artist = {"id": 91, "name": "Artist A", "dedupe": "best", "master_source_id": None}
    media = Media("own-1", "https://cdn.example/1.jpg", "https://example/1", "", "1", local=["sunset_drawing_final.*"])
    got = sync._adopt(artist, {"id": 911}, media, folder, {"existing": 0})
    with db.connect() as con:
        row = con.execute("SELECT path, adopted FROM files WHERE artist_id = 91 AND remote_key = 'own-1'").fetchone()
        con.execute("UPDATE files SET phash = 'ffff0000ffff0000', width = 100, height = 100, size = 10 WHERE remote_key = 'own-1'")
        con.execute("INSERT INTO files (artist_id, source_id, remote_key, path, phash, width, height, size) "
                    "VALUES (91, 912, 'mine-1', ?, 'ffff0000ffff0000', 100, 100, 10)", (str(mine),))
    check(got and row and row["adopted"] == 1, "a file taken over from the folder is marked as the user's", dict(row) if row else None)
    paths = lambda rows: [r["path"] for r in rows]
    keep, gone = sync._decide(artist, {"id": 913}, "sha-new", "ffff0000ffff0001", 2000, 2000, 999)
    check(keep and paths(gone) == [str(mine)], "a better copy replaces Sourcerer's own copy, never the file that was there before", paths(gone))
    keep, gone = sync._decide(dict(artist, dedupe="master", master_source_id=913), {"id": 913}, "sha-new", "ffff0000ffff0001", 10, 10, 1)
    check(keep and paths(gone) == [str(mine)], "... nor for the master source's copy", paths(gone))
    with db.connect() as con:
        con.execute("UPDATE files SET adopted = 0 WHERE remote_key = 'own-1'")
    keep, gone = sync._decide(artist, {"id": 913}, "sha-new", "ffff0000ffff0001", 2000, 2000, 999)
    check(sorted(paths(gone)) == sorted([row["path"], str(mine)]), "(a file Sourcerer saved itself is still replaced)", paths(gone))
    with db.connect() as con:
        con.execute("DELETE FROM files WHERE artist_id = 91")
        con.execute("DELETE FROM sources WHERE artist_id = 91")
        con.execute("DELETE FROM artists WHERE id = 91")
    shutil.rmtree(root, ignore_errors=True)


def security_gate_checks():
    """The audit of 2026-12-06: the server's guards had no check. A page of another site may neither change anything (Origin), nor reach
    Sourcerer under another name (Host, DNS rebinding), nor read or start anything with a plain <script> / <img> (Sec-Fetch-Site); the master
    password locks the API and slows down guesses; an update archive that is not what it says is refused before anything moves."""
    import zipfile
    from unittest import mock
    from sourcerer import security, updater
    client = server.app.test_client()
    check(client.post("/api/lock", headers={"Origin": "http://evil.test"}).status_code == 403, "a POST from another site's page is refused")
    check(client.post("/api/lock", headers={"Origin": "http://localhost:1"}).status_code == 403, "... and from another port of this machine")
    check(client.get("/api/ping", headers={"Host": "evil.test"}).status_code == 403, "a request under another host name (DNS rebinding) is refused")
    for path in ("/api/ui.js", "/api/recommended?fresh=1", "/api/state"):
        for site in ("cross-site", "same-site"):
            check(client.get(path, headers={"Sec-Fetch-Site": site}).status_code == 403, "a %s read of %s is refused" % (site, path))
    check(client.get("/api/ping", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200, "the page's own reads go through")
    check(client.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200, "a link to the page from elsewhere opens it")
    # the master password
    security.set_password("secret1")
    try:
        locked = client.get("/api/state")
        check(locked.status_code == 401 and locked.get_json().get("locked"), "with a master password the API is locked", locked.status_code)
        check(client.get("/api/ping").status_code == 200, "... but the launcher's ping answers")
        for _ in range(security.FREE_TRIES):
            check(client.post("/api/unlock", json={"password": "wrong"}).status_code != 200, "a wrong password does not unlock")
        check(client.post("/api/unlock", json={"password": "wrong"}).status_code in (401, 403), "(the last free try is still answered)")
        check(client.post("/api/unlock", json={"password": "secret1"}).status_code == 429, "after the free tries even the right password must wait")
        security._fails[0], security._until[0] = 0, 0.0
        ok = client.post("/api/unlock", json={"password": "secret1"})
        check(ok.status_code == 200 and security.COOKIE in (ok.headers.get("Set-Cookie") or ""), "the right password unlocks and sets the cookie", ok.status_code)
        check(client.get("/api/state").status_code == 200, "... and the API answers with it")
        check(server.app.test_client().get("/api/state").status_code == 401, "another client without the cookie is still locked")
    finally:
        security.set_password("", "secret1")
        security._fails[0], security._until[0] = 0, 0.0
        security._tokens.clear()
    check(client.get("/api/state").status_code == 200, "(no password, no lock)")
    # the update archive
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-archive-"))

    def archive(name, files):
        path = root / name
        with zipfile.ZipFile(path, "w") as z:
            for n, text in files.items():
                z.writestr(n, text)
        return path
    whole = {r: "x" for r in updater.REQUIRED}
    whole[updater.REQUIRED[0]] = "9.9"

    def refused(path, expected, words):
        try:
            updater.extract(path, root / "out", expected)
        except RuntimeError as e:
            return words in str(e) and not (root / "out").exists()
        return False
    check(refused(archive("slip.zip", dict(whole, **{"../x": "x"})), "9.9", "unsafe path"), "an archive with a path out of the folder is refused, nothing unpacked")
    check(refused(archive("drive.zip", dict(whole, **{"C:/x": "x"})), "9.9", "unsafe path"), "... and one with a drive letter")
    check(refused(archive("back.zip", dict(whole, **{"a\\..\\..\\x": "x"})), "9.9", "unsafe path"), "... and one that climbs out with backslashes (Windows)")
    check(refused(archive("old.zip", whole), "9.8", "holds v9.9"), "an archive of another version than announced is refused")
    check(refused(archive("part.zip", {updater.REQUIRED[0]: "9.9"}), "9.9", "incomplete"), "an incomplete archive is refused")
    check(refused(archive("other.zip", {"README.md": "x"}), "9.9", "not Sourcerer"), "an archive of something else is refused")
    updater.extract(archive("good.zip", whole), root / "out", "9.9")
    check((root / "out" / updater.REQUIRED[0]).read_text() == "9.9", "(a right archive is unpacked)")
    # the checksum GitHub states for Sourcerer.zip
    good = archive("Sourcerer.zip", whole)
    digest = hashlib.sha256(good.read_bytes()).hexdigest()

    def fake_download(_url, folder, *a, **k):
        part = folder / "dl.part"
        shutil.copy(good, part)
        return part, digest, ".zip", "Sourcerer.zip"
    with mock.patch.object(updater.net, "download", fake_download), mock.patch.object(updater.config, "UPDATE_DIR", root / "update"), \
            mock.patch.object(updater, "STAGE_REL", root / "staged"):
        try:
            updater._stage("https://github.invalid/Sourcerer.zip", "9.9", "0" * 64)
            check(False, "a Sourcerer.zip whose checksum is not the release's is refused")
        except RuntimeError as e:
            check("checksum" in str(e), "a Sourcerer.zip whose checksum is not the release's is refused", str(e))
        try:
            updater._stage("https://github.invalid/Sourcerer.zip", "9.9", digest)
            updater._stage("https://github.invalid/Sourcerer.zip", "9.9")
            check(True, "the right checksum, or none stated (Beta, a repair), goes through")
        except RuntimeError as e:
            check(False, "the right checksum, or none stated (Beta, a repair), goes through", str(e))
    shutil.rmtree(root, ignore_errors=True)


def recommend_checks():
    """v0.106, the Recommended view: what the logins' sites suggest, asked when the view opens (kept half an hour) or by Refresh -- each login side by side, a site that
    fails says so, X and Patreon say they give none -- dismissed ones kept out for good, bios as plain text and pictures by number. Since v1.133 one list whatever the site,
    a row's pictures from any account that can be read, and further accounts of the artists on a card offered for that card (in Merge sources, v1.134)."""
    import io
    from unittest import mock
    import requests
    from PIL import Image
    from sourcerer import recommend
    from sourcerer.sources import bluesky, mastodon, misskey, patreon, pixiv, pixivfanbox, x as xsite
    from sourcerer import snapshots, sources
    # the sites' own answers, read by each module
    with mock.patch.object(bluesky, "_me", lambda: "did:plc:me"), mock.patch.object(bluesky, "_get", lambda m, p: {"actors": [
            {"handle": "artist-a.bsky.social", "displayName": "Artist A", "description": "draws"}, {"handle": "known.bsky.social", "viewer": {"following": "at://x"}}]}):
        got = bluesky.suggestions()
    check([g["url"] for g in got] == ["https://bsky.app/profile/artist-a.bsky.social"] and got[0]["note"] == "draws", "Bluesky: its suggestions, less the accounts the login follows", got)
    with mock.patch.object(mastodon, "_call", lambda *a, **k: [{"source": "global", "account": {"url": "https://art.example/@artist", "acct": "artist", "display_name": "Artist :blob:", "note": "<p>Hi</p>"}}, {"x": 1}]):
        got = mastodon.suggestions("masto.example")
    check(len(got) == 1 and got[0]["handle"] == "@artist@masto.example" and got[0]["name"] == "Artist", "Mastodon: /api/v2/suggestions read, entries without an account left out", got)
    with mock.patch.object(misskey, "_call", lambda *a, **k: [{"username": "artist", "host": None, "name": "Artist"}, {"username": "had", "isFollowing": True}]):
        got = misskey.suggestions("mk.example")
    check([g["url"] for g in got] == ["https://mk.example/@artist"], "Misskey: users/recommendation read, followed ones left out", got)
    with mock.patch.object(pixiv, "_ajax", lambda path, params=(): {"users": [{"userId": "11", "name": "Artist", "image": "https://i.pximg.net/a.jpg"}, {"userId": "12", "isFollowed": True}]}):
        got = pixiv.suggestions()
    check([g["url"] for g in got] == ["https://www.pixiv.net/users/11"] and got[0]["avatar_headers"] == pixiv.REFERER, "pixiv: discovery users read, with the Referer its pictures want", got)
    with mock.patch.object(pixiv, "_ajax", lambda path, params=(): {"recommendUsers": []}):
        try:
            pixiv.suggestions()
            check(False, "pixiv: an answer of another shape says so")
        except RuntimeError as e:
            check("could not be read" in str(e), "pixiv: an answer of another shape says so, it is never an empty list", e)
    with mock.patch.object(pixivfanbox.net, "get_json", lambda url, params=None, headers=None: {"body": [{"creatorId": "artist", "user": {"name": "Artist", "iconUrl": "https://pixiv.pximg.net/i.jpg"}}]}):
        got = pixivfanbox.suggestions()
    check([g["url"] for g in got] == ["https://artist.fanbox.cc"], "pixivFanbox: creator.listRecommended read (a list of creators with a user)", got)

    # the view's data
    logins = [{"key": "bluesky", "label": "Bluesky", "group": "", "logged_in": True}, {"key": "mastodon:masto.example", "label": "masto.example", "group": "Mastodon", "logged_in": True},
              {"key": "pixiv", "label": "Pixiv", "group": "", "logged_in": True}, {"key": "x", "label": "X", "group": "", "logged_in": True},
              {"key": "fantia", "label": "Fantia", "group": "", "logged_in": True}]
    asked = []

    def ask(key):
        asked.append(key)
        if key == "pixiv":
            raise RuntimeError("pixiv's suggestions could not be read")
        if key == "bluesky":
            return [{"url": "https://bsky.app/profile/rec-a.bsky.social", "name": "Rec A", "links": ["https://www.pixiv.net/users/77"], "mentions": ["https://x.com/rec_a", "https://x.com/friend"]},
                    {"url": "https://bsky.app/profile/rec-b.bsky.social", "name": "Rec B", "avatar": "http://127.0.0.1/x.jpg"},
                    {"url": "https://bsky.app/profile/rec-d.bsky.social", "name": "Rec D", "avatar": "https://cdn.example/a.jpg",
                     "links": ["https://www.pixiv.net/users/88", "https://www.patreon.com/rec_d"], "mentions": ["https://x.com/rec_d", "https://x.com/friend"]},
                    {"url": "https://bsky.app/profile/rec-e.bsky.social", "name": "Rec E"}]
        return [{"url": "https://art.example/@rec_c", "name": "Rec C", "note": "<p>Paints <b>cats</b><br>and dogs &amp; more</p>"}]
    png = io.BytesIO()
    Image.new("RGB", (300, 300), (200, 30, 30)).save(png, "PNG")
    with db.connect() as con:
        aid = con.execute("INSERT INTO artists (name) VALUES ('rec card')").lastrowid
        con.execute("INSERT INTO sources (artist_id, kind, url) VALUES (?, 'bluesky', 'https://bsky.app/profile/rec-a.bsky.social')", (aid,))
        xid = con.execute("INSERT INTO artists (name) VALUES ('inkfox')").lastrowid
        sid = con.execute("INSERT INTO sources (artist_id, kind, url, links, mentions) VALUES (?, 'x', 'https://x.com/inkfox', ?, ?)", (xid, json.dumps(
            ["https://www.pixiv.net/users/501", "https://x.com/inkfox_alt", "https://www.patreon.com/inkfox", "https://fantia.jp/fanclubs/501", "https://bsky.app/profile/rec-a.bsky.social"]),
            json.dumps(["https://bsky.app/profile/inkfox.bsky.social", "https://mastodon.social/@friend"]))).lastrowid
        con.executemany("INSERT INTO followed (url, login) VALUES (?, 'patreon')", [("https://www.patreon.com/inkfox",), ("https://www.patreon.com/rec_d",)])
    was = db.get_setting(recommend.SETTING)
    recommend.dismiss("https://fantia.jp/fanclubs/501")
    recommend._kept.clear()
    try:
        with mock.patch.object(recommend.accounts, "accounts", lambda: logins), mock.patch.object(recommend, "_ask", ask), \
                mock.patch.object(recommend.net, "public_https", lambda u: u.startswith("https://")), \
                mock.patch.object(recommend.net, "fetch_picture", lambda url, **k: ("image/png", png.getvalue())), mock.patch.object(server, "_background", lambda *a: None):
            d = recommend.get()
            check(sorted(asked) == ["bluesky", "mastodon:masto.example", "pixiv"] and d["logins"] == ["Bluesky", "Mastodon (masto.example)", "Pixiv"],
                  "each login with suggestions is asked, a site without any is not listed", (asked, d["logins"]))
            check([n["bad"] for n in d["notes"]] == [True, False] and "could not be read" in d["notes"][0]["text"] and d["notes"][1]["text"].startswith("X gives no list"),
                  "a site that fails says so; X says it gives none", d["notes"])
            check([i["name"] for i in d["items"]] == ["Rec B", "Rec C", "Rec D", "Rec E"], "one list, the logins' suggestions in turns", [i["name"] for i in d["items"]])
            b, c, dd = d["items"][:3]
            check(dd["picture"] == 0 and b["picture"] is None and dd["sites"][0]["follow"], "Follow where a login can; only a public https picture gets a number", dd)
            check(c["note"] == "Paints cats and dogs & more", "a bio is plain text", c)
            check([(s["url"], s["follow"]) for s in dd["sites"]] == [("https://bsky.app/profile/rec-d.bsky.social", True), ("https://www.pixiv.net/users/88", True), ("https://www.patreon.com/rec_d", False),
                                                                     ("https://x.com/rec_d", True)],
                  "a suggestion comes with the accounts its profile declares and the one of its name its bio names, not with a friend's; cookie logins can follow too, Patreon cannot", dd["sites"])
            # further accounts of the artists on a card
            client = server.app.test_client()
            more = lambda: client.get("/api/recommended/more").get_json()
            o = {m["card"]: m for m in more()["more"]}
            check("more" not in d and all(s["following"] is (s["url"] == "https://www.patreon.com/rec_d") for i in d["items"] for s in i["sites"]),
                  "Recommended has new artists only, and knows which of their accounts a login follows already", d["items"])
            check(set(o) == {aid, xid} and [(s["url"], s["why"]) for s in o[aid]["sites"]] == [("https://www.pixiv.net/users/77", "recommended by Bluesky"), ("https://x.com/rec_a", "recommended by Bluesky")],
                  "a suggested artist who has a card is no new one: its other accounts are offered for the card", o)
            check([(s["url"], s["why"]) for s in o[xid]["sites"]] == [("https://www.pixiv.net/users/501", "named in their profile"), ("https://bsky.app/profile/inkfox.bsky.social", "named in their bio")],
                  "what a card's profile names and no card has is offered -- not a friend, a second account of a site, one followed already or dismissed", o[xid]["sites"])
            recommend.get()
            check(len(asked) == 3, "opened again within the half hour: no site is asked", asked)
            recommend.get(fresh=True)
            check(len(asked) == 6, "Refresh asks every site again", asked)
            data = recommend.picture(recommend._pictures[0], 0)
            check(data[:2] == b"\xff\xd8" and Image.open(io.BytesIO(data)).size[0] <= 128, "a suggestion's picture is made small in memory", len(data))
            try:
                recommend.picture(recommend._pictures[0] - 1, 0)
                check(False, "an older listing's number fetches nothing")
            except KeyError:
                check(True, "an older listing's number fetches nothing")
            check(client.post("/api/recommended/dismiss", json={"urls": ["https://Art.example/@rec_c"]}).get_json()["dismissed"] == 2
                  and client.post("/api/recommended/dismiss", json={"urls": ["https://www.pixiv.net/users/77"], "apart": True}).get_json()["dismissed"] == 1,
                  "a suggestion is dismissed, and an account found for a card is not the same artist's: two lists")
            d = client.get("/api/recommended").get_json()
            check("Rec C" not in [i["name"] for i in d["items"]] and [s["kind"] for m in more()["more"] if m["card"] == aid for s in m["sites"]] == ["x"]
                  and (d["dismissed"], more()["dismissed"]) == (2, 1), "... and kept out", d["dismissed"])
            check(client.post("/api/recommended/dismiss", json={"urls": ["javascript:x"]}).status_code == 400, "only an https address can be dismissed")
            client.post("/api/recommended/dismiss", json={"on": False})
            d = client.get("/api/recommended").get_json()
            check(d["dismissed"] == 0 and "Rec C" in [i["name"] for i in d["items"]], "Bring back: every dismissed one is offered again")
            check(more()["dismissed"] == 1 and client.post("/api/recommended/dismiss", json={"on": False, "apart": True}).get_json()["dismissed"] == 0
                  and [s["kind"] for m in more()["more"] if m["card"] == aid for s in m["sites"]] == ["pixiv", "x"], "... and Offer them again in Merge sources brings back its own", more())
            with mock.patch.object(server.social, "relation", lambda url: {"following": True, "as": "me"}):
                with db.connect() as con:
                    con.execute("INSERT INTO sources (artist_id, kind, url) VALUES (?, 'pixiv', 'https://www.pixiv.net/users/600')", (aid,))
                rows = client.post("/api/artists/%d/follows" % aid, json={}).get_json()
                check([r["site"] for r in rows] == ["Bluesky"], "the gallery's head asks about Mastodon, Misskey and Bluesky accounts only", rows)
                with db.connect() as con:
                    con.execute("DELETE FROM sources WHERE url = 'https://www.pixiv.net/users/600'")
            check(client.get("/api/recommended/picture/0/99").status_code == 404, "the picture route answers only for the listing's own numbers")

            # two sites suggest one artist: one row, under the first
            got = recommend._joined([
                ("bluesky", {"url": "https://bsky.app/profile/paintfox.bsky.social", "name": "Fox", "mentions": ["https://x.com/paintfox", "https://x.com/friend"]}),
                ("bluesky", {"url": "https://bsky.app/profile/mochi.bsky.social", "name": "Mochi"}),
                ("mastodon:masto.example", {"url": "https://mastodon.social/@paintfox", "name": "P. Fox"}),
                ("pixiv", {"url": "https://www.pixiv.net/users/5", "name": "Mochi"})])
            check([g["urls"] for g in got] == [["https://bsky.app/profile/paintfox.bsky.social", "https://x.com/paintfox", "https://mastodon.social/@paintfox"],
                                               ["https://bsky.app/profile/mochi.bsky.social"], ["https://www.pixiv.net/users/5"]],
                  "suggestions of two sites with one account name are one artist, with the account of that name its bio names; a display name in common joins nobody", got)

            # a row's pictures and the gallery of an artist without a card
            fox, looks = "https://art.example/@rec_c", []

            def listing(url):
                looks.append(url)
                yield [Media(remote_key="rec:%d" % n, url="https://cdn.example/%d.jpg" % n, thumb="https://cdn.example/%d.jpg" % n, post_url="", posted="2026-12-%02dT10:00:00Z" % n, name=str(n))
                       for n in range(20, 0, -1)]
            with mock.patch.object(mastodon, "pages", listing), db.connect() as con:
                before = [con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("artists", "sources", "snapshots", "files")]
                row = client.get("/api/recommended/works", query_string={"u": fox}).get_json()
                check(len(row) == recommend.WORKS and looks == [fox], "a row shows the newest pictures, from one look at the account", (len(row), looks))
                r = client.get(row[0]["thumb"])
                check(r.status_code == 200 and r.data, "... each picture through Sourcerer, named by its post", r.status_code)
                check(client.get("/api/recommended/works", query_string={"u": "https://art.example/@other"}).status_code == 404 and
                      client.get("/api/recommended/work", query_string={"u": fox, "k": "rec:99"}).status_code == 404 and
                      client.post("/api/gallery/open", json={"recommended": "https://art.example/@other"}).status_code == 404,
                      "only an account the listing gave is looked at, only its own posts are fetched")
                opened = client.post("/api/gallery/open", json={"recommended": fox}).get_json()
                page = client.post("/api/gallery/more", json={"gallery": opened["gallery"], "n": 24}).get_json()
                check(opened["name"] == "Rec C" and [i["key"] for i in page["items"]] == ["rec:%d" % n for n in range(20, 0, -1)], "a suggestion opens in the gallery without a card", page["items"][:2])
                check(client.post("/api/gallery/download", json={"gallery": opened["gallery"], "item": 1}).status_code == 502, "... and downloads nothing: there is no card to save into")
                client.post("/api/gallery/close", json={"gallery": opened["gallery"]})
                check([con.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("artists", "sources", "snapshots", "files")] == before, "... and nothing of it is written")

            # a row's pictures come from whatever account can be read, a card's from its snapshots
            def posts(prefix, count):
                def pages(url, *a, **k):
                    looks.append(prefix)
                    yield [Media(remote_key="%s:%d" % (prefix, n), url="https://cdn.example/%s%d.jpg" % (prefix, n), thumb="https://cdn.example/%s%d.jpg" % (prefix, n), post_url="",
                                 posted="2026-11-%02dT10:00:00Z" % n, name=str(n)) for n in range(count, 0, -1)]
                return pages

            def refuses(url, *a, **k):
                looks.append("refused")
                raise RuntimeError("showed a bot check")
                yield
            rec_d = "https://bsky.app/profile/rec-d.bsky.social"
            del looks[:]
            with mock.patch.object(bluesky, "pages", refuses), mock.patch.object(pixiv, "pages", posts("pix", 9)), mock.patch.object(xsite, "pages", posts("x", 9)):
                row = client.get("/api/recommended/works", query_string={"u": rec_d}).get_json()
                check(looks == ["refused", "pix"] and len(row) == 8 and "k=pix%3A9" in row[0]["thumb"] and client.get(row[0]["thumb"]).status_code == 200,
                      "an account that cannot be read is passed over: the next one of the artist gives the row its pictures, and no further one is asked", (looks, row[:1]))
            recommend._artists[rec_d]["looks"] = []
            del looks[:]
            with mock.patch.object(bluesky, "pages", posts("sky", 1)), mock.patch.object(pixiv, "pages", posts("pix", 9)), mock.patch.object(xsite, "pages", posts("x", 9)):
                row = client.get("/api/recommended/works", query_string={"u": rec_d}).get_json()
                check(looks == ["sky", "pix"] and len(row) == 8 and not any("k=sky" in r["thumb"] for r in row), "an account with a picture or two is not enough: the next one fills the row, newest first", (looks, row))
            recommend._artists[rec_d]["looks"] = []
            with mock.patch.multiple(bluesky, pages=refuses), mock.patch.multiple(pixiv, pages=refuses), mock.patch.multiple(xsite, pages=refuses), mock.patch.multiple(patreon, pages=refuses):
                r = client.get("/api/recommended/works", query_string={"u": rec_d})
                check(r.status_code == 502 and r.get_json()["error"].startswith("Bluesky: showed a bot check; Pixiv:"), "only when none can be read does the row say why, site by site", r.get_json())
            snapshots.save(sid, list(next(posts("kept", 5)("")))); del looks[:]
            with mock.patch.multiple(pixiv, pages=refuses), mock.patch.multiple(bluesky, pages=refuses):
                row = client.get("/api/recommended/works", query_string={"u": "https://www.pixiv.net/users/501"}).get_json()
                check(len(row) == 5 and not looks, "a card's row shows what its own snapshots hold: no site is asked", (row, looks))

            # an offered account's profile picture, to compare it with the card's (the user, 2027-01-02)
            face = lambda card, url: client.get("/api/recommended/face", query_string={"u": url, "card": card})
            p501, psky, looked = "https://www.pixiv.net/users/501", "https://bsky.app/profile/inkfox.bsky.social", []

            def profile(url, **k):
                looked.append((url, k))
                if "bsky" in url:
                    raise requests.HTTPError(response=mock.Mock(status_code=404))
                return {"avatar": "" if "x.com" in url else "https://cdn.example/face.png"}
            with mock.patch.object(pixiv, "profile", profile), mock.patch.object(bluesky, "profile", profile), mock.patch.object(xsite, "profile", profile):
                sources._profiles.clear()
                got = [face(xid, p501).get_json() for _ in range(2)]
                check(got[0] == got[1] and got[0]["picture"].startswith("data:image/jpeg;base64,") and not got[0]["gone"] and looked == [(p501, {})], "an offered account shows its profile picture, and its site is asked for it once", (looked, got[0]))
                check(face(xid, "https://x.com/friend").status_code == 404 and face(aid, p501).status_code == 404 and len(looked) == 1, "... only one that was offered for the card")
                check(face(xid, psky).get_json() == {"picture": "", "gone": True} and psky not in json.dumps(more()) and p501 in json.dumps(more()), "an account its site does not know is said to be gone, and offered no more", more())
                recommend._keep("inkfox", ["https://x.com/inkfox_two"], xid)
                check(face(xid, "https://x.com/inkfox_two").get_json() == {"picture": "", "gone": False} and looked[-1] == ("https://x.com/inkfox_two", {"guest": True}), "X is asked without the login", looked)
            with mock.patch.object(xsite._gdl, "info", lambda at, section, options, **k: looked.append(options) or []), mock.patch.object(xsite.accounts, "logged_in", lambda k: True), \
                    mock.patch.object(xsite.net, "spend", lambda *a: looked.append("spent")), mock.patch.object(xsite, "_remembered", lambda *a: None):
                del looked[:]
                xsite.profile("https://x.com/inkfox_two", guest=True)
                check(len(looked) == 1 and "cookies" not in looked[0], "... no cookie goes along and the day's budget is not touched", looked)
            check(not any(sources.site_for(u) for u in ("https://skeb.jp/@artist", "https://www.postype.com/@artist")) and sources.kind_of("https://art.example/@artist") == "mastodon",
                  "a site whose /@name only looks like Mastodon's is offered as none")

            # an account found joins the card
            add = lambda card, url: client.post("/api/artists/%d/accounts" % card, json={"url": url})
            check(add(xid, "https://www.pixiv.net/users/88").status_code == 404 and add(aid, "https://www.pixiv.net/users/501").status_code == 404 and add(xid, "https://x.com/friend").status_code == 404,
                  "only an account that was offered for the card is added to it")
            check(add(xid, "https://www.pixiv.net/users/501").status_code == 200 and add(xid, "https://www.pixiv.net/users/501").status_code == 200, "an account that was offered is added (once)")
            with db.connect() as con:
                check([r[0] for r in con.execute("SELECT url FROM sources WHERE artist_id = ? ORDER BY id", (xid,))] == ["https://x.com/inkfox", "https://www.pixiv.net/users/501"], "... and is on the card")
            check("https://www.pixiv.net/users/501" not in json.dumps(client.get("/api/recommended/more").get_json()) and len(asked) == 6, "... and offered no more; the offers alone ask no site", asked)
    finally:
        db.set_setting(recommend.SETTING, was or "[]")
        recommend._kept.clear()
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (?, ?)", (aid, xid))
            con.execute("DELETE FROM followed WHERE url IN ('https://www.patreon.com/inkfox', 'https://www.patreon.com/rec_d')")
            con.execute("DELETE FROM offered")
    js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
    check("recommended: pre.url" in js, "a row opens the artist in the gallery")
    check("if ((mark && !MANY_KINDS[kind]) || !host" in js and "return recFace(url)" in js, "a site the page has no mark of wears its own icon, a suggestion without a picture has its site asked for it")
    check('"/api/recommended"' in js and 'data-rec="follow"' in js and 'data-rec="card"' in js and 'data-rec="dismiss"' in js, "the view offers Follow, Make a card and Dismiss")
    head = js[js.index("function brFollows("):js.index("function brFollowsDraw(")]
    check("SOCIAL[s.kind]" in head and "MORE" not in head and "MORE" not in js[js.index("function previewDraw("):js.index("function recAct(")], "further accounts are offered in Merge sources alone, not above the gallery or in Recommended")


def changelog_checks():
    """2026-11-30, the user: 88 sections for seven weeks were "so small-stepped". The changelog is one section per DAY with the versions it covers; the workflow's script (.github/release.py) puts a new
    version's lines into today's section (its heading takes the new version: the newest of the day, never a range -- the user, 2026-11-30) or begins a section, and a release's notes are the section that covers its tag."""
    rel = release_module()
    work = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-changelog-"))
    real = rel.CHANGELOG
    rel.CHANGELOG = work / "CHANGELOG.md"
    try:
        check(rel.version_key("0.9") < rel.version_key("0.10") and rel.version_key("v0.88") == (0, 88), "versions compare as numbers")
        check(rel.prepend("0.1", "- First version", today="2026-10-09") and "## v0.1 — 2026-10-09\n\n- First version" in rel.CHANGELOG.read_text(encoding="utf-8"),
              "the first version begins the file with a section of its own")
        rel.prepend("0.2", "- Second", today="2026-10-10")
        rel.prepend("0.3", "- Third\n- Second", today="2026-10-10")                  # (the same line twice in a day is written once)
        text = rel.CHANGELOG.read_text(encoding="utf-8")
        check(text.count("## ") == 2 and "## v0.3 — 2026-10-10\n\n- Second\n- Third\n\n## v0.1 — 2026-10-09" in text,
              "a version of the same day joins the day's section: its heading names the newest version only, a line is not written twice", text)
        rel.prepend("0.4", "- Fourth", today="2026-10-11")
        text = rel.CHANGELOG.read_text(encoding="utf-8")
        check(text.index("## v0.4 — 2026-10-11") < text.index("## v0.3 — 2026-10-10") < text.index("## v0.1 — 2026-10-09"), "a new day begins a section on top, newest first")
        before = rel.CHANGELOG.read_text(encoding="utf-8")
        check(rel.prepend("0.3", "- again", today="2026-10-11") is False and rel.prepend("0.4", "- again", today="2026-10-11") is False
              and rel.CHANGELOG.read_text(encoding="utf-8") == before, "a version already written, inside a day's range or alone, is not written again")
        rel.prepend("0.10", "- Tenth", today="2026-10-11")
        check("## v0.10 — 2026-10-11" in rel.CHANGELOG.read_text(encoding="utf-8") and "## v0.4 " not in rel.CHANGELOG.read_text(encoding="utf-8"), "0.10 comes after 0.9, not after 0.1: the day's heading takes it")

        text = rel.CHANGELOG.read_text(encoding="utf-8")
        check(rel.section(text, "v0.3") == ["- Second", "- Third"] and rel.section(text, "v0.2") == ["- Second", "- Third"] and rel.section(text, "v0.1") == ["- First version"]
              and rel.section(text, "v0.10") == ["- Fourth", "- Tenth"] and rel.section(text, "v0.11") == [] and rel.section(text, "v7.0") == [],
              "a release's notes are the section that covers its tag; a tag no section covers has none", [rel.section(text, t) for t in ("v0.3", "v0.10", "v0.11")])
        out = rel.notes("v0.3", text)
        check(out.startswith("### What's new\n\n- Second\n- Third") and "### Download" in out, "... above the download table")

        # the real file: every heading is one version and a date, the days run newest first (versions falling, dates not rising), each has a line, and every version from v0.1 on resolves to a section
        real_text = real.read_text(encoding="utf-8")
        head_lines = [line for line in real_text.splitlines() if line.startswith("## ")]
        heads = [rel.HEADING.match(line) for line in head_lines]
        check(all(heads), "every heading of the real CHANGELOG.md is a day's section named by one version: ## v0.4 — date (no range)", [line for line in head_lines if not rel.HEADING.match(line)])
        spans = [(rel.version_key(m.group(1)), m.group(2)) for m in heads if m]
        check(all(a[0] > b[0] and a[1] >= b[1] for a, b in zip(spans, spans[1:])) and spans[-1][0] == (0, 1), "the sections run newest first, the versions falling and the days not rising, down to v0.1")
        check(spans[0][0] <= rel.version_key((REPO / "Sourcerer_files" / "VERSION").read_text(encoding="utf-8").strip()), "the newest section names no version that does not exist yet")
        check(all(rel.section(real_text, "v0.%d" % n) for n in range(1, 89)), "every version up to v0.88 resolves to a section with lines to make its notes from")
    finally:
        rel.CHANGELOG = real
        shutil.rmtree(work, ignore_errors=True)


def release_module():
    """.github/release.py loaded from its file (the workflows run it as a script)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("release", REPO / ".github" / "release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_checks():
    """2026-11-30, the user: no portable copies, fewer files. The three release scripts are one (.github/release.py: bump, changelog, notes) and the workflows' command lines are its
    subcommands. The version is raised in the places it is written and nowhere else, a version's lines are the commits since the last tag (a merge button, the workflow's own commit and a
    line said twice are not), a release's table names the five files a release holds and no portable copy, and an old release keeps the names it had."""
    import contextlib
    import os
    import subprocess
    rel = release_module()
    work = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-release-"))
    silent = contextlib.redirect_stdout(io.StringIO())
    was = os.environ.get("GITHUB_OUTPUT")
    git_vars = {k: os.environ.pop(k) for k in [k for k in os.environ if k.startswith("GIT_")]}    # a hook that runs this exports GIT_DIR & co: git would ignore the scratch repository's folder
    saved = rel.ROOT, rel.VERSION_FILE, rel.PLACES, rel.CHANGELOG
    try:
        check(rel.raised("0.9") == "0.10" and rel.raised("0.99") == "0.100" and rel.raised("1.2.3") == "1.2.4", "the version's last part counts up as a number")
        root = work / "root"
        (root / "Sourcerer_files").mkdir(parents=True)
        version, readme, output = root / "Sourcerer_files" / "VERSION", root / "README.md", work / "output.txt"
        version.write_text("0.5\n", encoding="utf-8")
        readme.write_text("# Sourcerer v0.5\n\nbefore: # Sourcerer v0.2\n# Sourcerer v0.1\n", encoding="utf-8", newline="")
        rel.ROOT, rel.VERSION_FILE = root, version
        rel.PLACES = [(version, saved[2][0][1]), (readme, saved[2][1][1])]
        os.environ["GITHUB_OUTPUT"] = str(output)
        with silent:
            rel.bump()
        text = readme.read_text(encoding="utf-8")
        check(version.read_text(encoding="utf-8") == "0.6\n" and text.startswith("# Sourcerer v0.6\n") and "before: # Sourcerer v0.2\n# Sourcerer v0.1\n" in text,
              "bump raises VERSION and the README's title -- the first match only, a later mention keeps the version it describes", text)
        check(output.read_text(encoding="utf-8") == "version=0.6\nprevious=0.5\n", "... and tells the workflow the new and the previous version")
        rel.ROOT, rel.VERSION_FILE, rel.PLACES = saved[:3]

        # the lines of a version: the commits since the last tag, in a repository of its own
        repo = work / "repo"
        repo.mkdir()

        def git(*args, who="Dev"):
            subprocess.run(["git", "-c", "user.name=" + who, "-c", "user.email=dev@example.invalid", "-c", "commit.gpgsign=false"] + list(args),
                           cwd=repo, check=True, capture_output=True)
        git("init", "-q")
        for who, subject in (("Dev", "Start"),):
            git("commit", "-q", "--allow-empty", "-m", subject, who=who)
        git("tag", "v0.1")
        for who, subject in (("Dev", "Mastodon: one thing."), ("Dev", "Merge pull request #4 from a/b"), ("Dev", "Windows: another thing"),
                             ("github-actions[bot]", "Mastodon: one thing (v0.2)"), ("Dev", "windows: another thing.")):
            git("commit", "-q", "--allow-empty", "-m", subject, who=who)
        rel.ROOT, rel.CHANGELOG = repo, repo / "CHANGELOG.md"
        check(rel.previous_tag() == "v0.1" and rel.entry_body(rel.commits_since("v0.1")) == "- Mastodon: one thing\n- Windows: another thing",
              "a version's lines are the commits since the last tag: a merge button and the workflow's own commit are left out, a line is written once whatever its case and full stop", rel.commits_since("v0.1"))
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            rel.changelog("--last-subject")
        check(said.getvalue().strip() == "windows: another thing.", "changelog --last-subject names the bump commit after the last real commit of the version (not the first, not a merge button)", said.getvalue())
        with silent:
            rel.changelog("v0.2")
        check(rel.CHANGELOG.read_text(encoding="utf-8").count("- Windows: another thing") == 1 and rel.HEADING.match(rel.CHANGELOG.read_text(encoding="utf-8").splitlines()[2]),
              "changelog <version> writes the entry, newest section on top", rel.CHANGELOG.read_text(encoding="utf-8"))
        rel.ROOT, rel.CHANGELOG = saved[0], saved[3]

        # the table of a release
        names = ["Sourcerer-Windows.exe", "Sourcerer-macOS-arm64.dmg", "Sourcerer-macOS-x86_64.dmg", "Sourcerer-Linux.AppImage", "Sourcerer-Android.apk", "Sourcerer.zip"]
        table = "\n".join(rel.table("v0.90", None))
        check(all("/v0.90/%s)" % name in table for name in names) and table.count("](") == 6 + 1 and "Windows.zip" not in table and "tar.gz" not in table and "portable" not in table.lower(),
              "a release's download table names its six files and no portable copy", table)
        old = "\n".join(rel.table("v0.50", ["Sourcerer-Setup.exe", "Sourcerer-x86_64.AppImage", "Sourcerer.zip"]))
        check("Sourcerer-Setup.exe" in old and "Sourcerer-x86_64.AppImage" in old and "dmg" not in old and "Sourcerer-Windows.exe" not in old,
              "an old release links the names it has and leaves out what it never had", old)
        check(rel.table("v0.1", []) == [], "a release with no file has no table")
        check(rel.section("## v0.1 — 2026-10-09\n\n- First\n", "beta") == [] and rel.notes("beta", "## v0.1 — 2026-10-09\n\n- First\n").startswith("### Download"),
              "a tag that is no version (a draft's, a leftover beta) has no section: its notes are the table alone, and the loop over every release goes on")

        # the command lines the workflows use
        changelog = work / "CHANGELOG.md"
        changelog.write_text("# Sourcerer — what changed\n\n## v0.3 — 2026-10-10\n\n- Second\n- Third\n\n## v0.1 — 2026-10-09\n\n- First version\n", encoding="utf-8")
        script = str(REPO / ".github" / "release.py")
        done = subprocess.run([sys.executable, "-I", script, "notes", "0.3", str(changelog)], capture_output=True, text=True,
                              env=dict(os.environ, ASSETS="Sourcerer-Windows.exe\nSourcerer.zip"))
        check(done.returncode == 0 and done.stdout.startswith("### What's new\n\n- Second\n- Third") and "Sourcerer-Windows.exe" in done.stdout and "dmg" not in done.stdout,
              "release.py notes <tag> <file> prints the section and the table of the files the release holds (ASSETS)", done.stdout + done.stderr)
        bad = [args for args in ([], ["bump", "now"], ["changelog"], ["notes"], ["nope"])
               if subprocess.run([sys.executable, "-I", script] + args, capture_output=True, text=True).returncode == 0]
        check(not bad, "anything else than bump, changelog <version | --last-subject> and notes <tag> [file] is the usage and an error", bad)
    finally:
        rel.ROOT, rel.VERSION_FILE, rel.PLACES, rel.CHANGELOG = saved
        os.environ.update(git_vars)
        if was is None:
            os.environ.pop("GITHUB_OUTPUT", None)
        else:
            os.environ["GITHUB_OUTPUT"] = was
        shutil.rmtree(work, ignore_errors=True)


def redefined_checks():
    """A name a module defines twice at its top level: the second silently replaces the first (a new function once took the name of Patreon's `_campaigns` cache dict and every Patreon
    source failed with "'function' object has no attribute 'get'"; py_compile and a start never show it). Was .github/redefined.py."""
    import ast
    found, scanned = [], 0
    for path in sorted((REPO / "Sourcerer_files").rglob("*.py")):
        if "venv" in path.relative_to(REPO).parts or "Userdata" in path.relative_to(REPO).parts:     # (relative: a checkout under a folder called venv must not skip every file)
            continue
        scanned += 1
        seen = {}
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [target.id for target in node.targets if isinstance(target, ast.Name)]
            else:
                continue
            for name in names:
                if name in seen:
                    found.append("%s:%d %s (first at line %d)" % (path.relative_to(REPO), node.lineno, name, seen[name]))
                seen[name] = node.lineno
    check(not found and scanned > 20, "no module of the program defines a name twice at its top level (%d looked at)" % scanned, "; ".join(found))


def snapshot_fetch_checks():
    """Every function a source gives its Media as `fetch` comes back out of a snapshot: ArtStation's and Tumblr's were missing from snapshots.ALLOWED until v1.137, so a
    snapshot with one was refused ("... is not kept in a snapshot") and its pictures were missing in Browse until the site had answered."""
    import functools
    import importlib
    import pickle
    from sourcerer import snapshots
    lost, found = [], []
    for path in sorted((REPO / "Sourcerer_files" / "sourcerer" / "sources").glob("*.py")):
        for name in re.findall(r"\bfetch\s*=\s*functools\.partial\((\w+)", path.read_text(encoding="utf-8")):
            found.append("%s.%s" % (path.stem, name))
            made = functools.partial(getattr(importlib.import_module("sourcerer.sources." + path.stem), name), "x")
            try:
                back = snapshots._Reader(io.BytesIO(pickle.dumps(made, protocol=4))).load()
                ok = back.func is made.func and back.args == made.args
            except pickle.UnpicklingError:
                ok = False
            if not ok:
                lost.append(found[-1])
    check(not lost and len(found) >= 4, "a snapshot gives back every site's fetch function (%s)" % ", ".join(found), ", ".join(lost))


def undefined_checks():
    """A private name (`_x`) used but bound nowhere in its module: v0.106 to v1.123 called `_account_key_body()`, which never existed, so Manage Accounts' Check and
    Log out failed with a NameError -- py_compile and a start never show it, only pressing the button. Any binding anywhere in the module counts (a cheap guard, not a linter)."""
    import ast
    import builtins
    found = []
    for path in sorted((REPO / "Sourcerer_files").rglob("*.py")):
        if {"venv", "Userdata"} & set(path.relative_to(REPO).parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bound, used = set(dir(builtins)) | {"__file__"}, {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(node.name)
            elif isinstance(node, ast.Name):
                (bound.add(node.id) if isinstance(node.ctx, (ast.Store, ast.Del)) else used.setdefault(node.id, node.lineno))
            elif isinstance(node, ast.alias):
                bound.add((node.asname or node.name).split(".")[0])
            elif isinstance(node, ast.arg):
                bound.add(node.arg)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                bound.update(node.names)
        found += ["%s:%d %s" % (path.relative_to(REPO), line, name) for name, line in used.items() if name.startswith("_") and name not in bound]
    check(not found, "every private name the program uses is bound in its module", "; ".join(found))



def pool_checks():
    """v1.125: a streamed run's files went to the looking threads of an artist on two sites (`with ... as pool` took the name hand_over submits to), and a pool per
    artist started cold threads -- a new session and TLS handshake per worker and host. One pool per size, kept; nothing else in _sync is called `pool`."""
    from sourcerer import sync
    check(sync._pool(3) is sync._pool(3), "the download pool is kept between artists")
    done = []

    def job(n):
        time.sleep(0.05 * n)
        done.append(n)
        if n == 0:
            raise ValueError("boom")
    try:
        sync._finish([sync._pool(3).submit(job, n) for n in range(3)])
        raised = False
    except ValueError:
        raised = True
    check(raised and sorted(done) == [0, 1, 2], "a download that raised is raised after every other one has finished", repr(done))
    check(" as pool:" not in (REPO / "Sourcerer_files" / "sourcerer" / "sync.py").read_text(encoding="utf-8"), "no other pool in sync.py takes the download pool's name")



def browse_download_checks():
    """2026-12-26, the user: artists with auto-download showed new pictures in Browse that were never downloaded. Opening an artist is a read (looked_at), so
    the sweeps left it alone for hours and every opening began them again. Now its first page queues the card when it shows a post the library lacks."""
    from sourcerer import sync
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name, auto_download, listed) VALUES (990, 'Artist B', 1, 0)")
        con.execute("INSERT INTO artists (id, name, auto_download, listed) VALUES (991, 'Artist C', 0, 0)")
        con.execute("INSERT INTO sources (id, artist_id, url, kind, complete) VALUES (990, 990, 'https://browse.test/b', 'fake', 1)")
        con.execute("INSERT INTO files (artist_id, source_id, remote_key) VALUES (990, 990, 'old')")
        con.execute("INSERT INTO failures (artist_id, remote_key, count) VALUES (990, 'lost', ?)", (sync.GIVE_UP,))
    asked, real = [], sync.enqueue
    sync.enqueue = lambda ids=None, **kw: asked.append((list(ids), kw)) or 1
    page = lambda *keys: [Media(remote_key=k, url="https://browse.test/%s.jpg" % k, post_url="p", posted="", name=k, filename="") for k in keys]
    try:
        b, c = ({"id": i, "name": n, "auto_download": a, "listed": 0} for i, n, a in ((990, "Artist B", 1), (991, "Artist C", 0)))
        gallery._download_new(b, page("old", "lost"))
        check(not asked, "a first page of saved posts and posts given up on queues nothing", repr(asked))
        gallery._download_new(c, page("new"))
        check(not asked, "a card without auto-download is not queued by Browse", repr(asked))
        gallery._download_new(b, page("new", "old"))
        check(asked == [([990], {})], "a card with auto-download whose first page in Browse shows a new post is queued for its download", repr(asked))
    finally:
        sync.enqueue = real


def site_icon_checks():
    """2026-11-30, the user: "one of the two XenForos still has no logo". The icon was looked for at the host's root only -- /favicon.ico, the front page there -- and the first
    <link rel="icon"> alone was tried. A forum in a folder (example.com/forum/) keeps its icon links on its own front page, where the root is another site or a bot check; and a page
    that names an SVG first, or several sizes, gave none. Now: each place a source sits at, its favicon.ico, then every icon its front page names, best first; the root last."""
    import threading
    from sourcerer import recommend
    out = io.BytesIO()
    Image.new("RGBA", (32, 32), (200, 30, 30, 255)).save(out, "PNG")
    png = out.getvalue()
    page = """<html><head><link rel="manifest" href="/webmanifest.php">
      <link rel="apple-touch-icon" href="/data/assets/logo/touch-192.png">
      <link rel="icon" type="image/svg+xml" href="/x.svg">
      <link rel="icon" type="image/png" href="https://forum.example/forum/small16.png" sizes="16x16" />
      <link rel='shortcut icon' href='fav.png'>
      <link rel="icon" href="//cdn.example/f32.png" sizes="32x32">
      <link data-rel="icon" href="/not-an-icon.png"><link rel="mask-icon" href="/m.svg"><link rel="icon" href="data:image/png;base64,AAAA"></head></html>"""
    got = server._icon_links(page, "https://forum.example/forum")
    check(got == ["https://forum.example/forum/fav.png", "https://cdn.example/f32.png", "https://forum.example/forum/small16.png", "https://forum.example/data/assets/logo/touch-192.png"],
          "a page's icons come best first: the tab's icons (the larger declared size first), then the touch icon; no SVG, no data address, no mask icon", got)

    asked, pages = [], {}
    files = {}
    real = net.fetch_picture, net.fetch_bytes, net.public_https, dict(server._icon_hosts[1]), server._icon_hosts[0], server._site_icon_from

    def fetch_picture(url, limit=0, allow_video=True, **kw):
        asked.append(url)
        if url in files:
            return "image/png", files[url]
        raise net.NoPicture("%s sent no picture" % url)

    def fetch_bytes(url, limit=0, headers=None):
        asked.append(url)
        if url in pages:
            return pages[url].encode("utf-8")
        raise net.NoPicture("not found")
    try:                               # (the stubs and the rows are inside: a failure here must not leave them in place for the groups that follow)
        net.fetch_picture, net.fetch_bytes, net.public_https = fetch_picture, fetch_bytes, lambda url: url.startswith("https://")
        client = server.app.test_client()
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (960, 961)")
            con.execute("INSERT INTO artists (id, name) VALUES (960, 'Icon A')")
            con.execute("INSERT INTO artists (id, name) VALUES (961, 'Icon B')")
            con.execute("INSERT INTO sources (artist_id, url, kind, complete) VALUES (960, 'https://forum.example/forum/media/users/name.12', 'xenforo', 0)")
            con.execute("INSERT INTO sources (artist_id, url, kind, complete) VALUES (961, 'https://social.example/@name', 'mastodon', 0)")
        server._icon_hosts[0] = 0.0
        server._icons.clear()
        server._icon_failed.clear()
        pages["https://forum.example/forum/"] = page
        files["https://forum.example/forum/fav.png"] = png
        check(client.get("/api/site-icon/forum.example").status_code == 200, "a forum in a folder gets the icon its own front page names")
        check(asked[:2] == ["https://forum.example/forum/favicon.ico", "https://forum.example/forum/"] and not [u for u in asked if u.startswith("https://forum.example/favicon")],
              "... asked at the forum's base first (the root of the host is another site, or a bot check)", asked)
        check("/forum/fav.png" in asked[-1], "... and the first of the page's icons that is a picture is the one taken", asked)

        asked.clear()
        check(client.get("/api/site-icon/forum.example").status_code == 200 and not asked, "the icon is kept: the second tile asks nobody")

        server._icons.clear()
        asked.clear()
        files.clear()
        files["https://cdn.example/f32.png"] = png          # the first icon the page names does not load, the next one does
        check(client.get("/api/site-icon/forum.example").status_code == 200 and asked[-1] == "https://cdn.example/f32.png", "an icon that does not load is followed by the next one the page names", asked)

        server._icons.clear()
        asked.clear()
        files.clear()
        files["https://forum.example/favicon.ico"] = png    # nothing at the forum's own places: the host's root comes last
        pages.clear()
        check(client.get("/api/site-icon/forum.example").status_code == 200 and asked[-1] == "https://forum.example/favicon.ico", "the host's own root is asked last", asked)

        files.clear()
        server._icons.clear()
        asked.clear()
        check(client.get("/api/site-icon/social.example").status_code == 404 and asked[0] == "https://social.example/favicon.ico", "a server with no icon is a 404 (its mark stands in), asked at its root")
        asked.clear()
        check(client.get("/api/site-icon/social.example").status_code == 404 and not asked, "... and not asked again for an hour")
        check(client.get("/api/site-icon/nobody.example").status_code == 404 and not asked, "a host no source has is never fetched")
        recommend._keep("Offered", ["https://offered.example/@name"], 960)
        files["https://offered.example/favicon.ico"] = png
        check(client.get("/api/site-icon/offered.example").status_code == 200, "a site an account was offered on shows its icon at once, before a card has it")
        recommend._artists.pop("https://offered.example/@name")
        files.clear()

        server._icons.clear()
        server._icon_failed.clear()
        asked.clear()
        files["https://forum.example/forum/favicon.ico"] = png
        calls, statuses = [], []
        real_from = server._site_icon_from

        def slow_from(host, bases=()):
            calls.append(host)
            time.sleep(0.2)
            return real_from(host, bases)
        server._site_icon_from = slow_from

        def ask():
            statuses.append(client.get("/api/site-icon/forum.example").status_code)
        threads = [threading.Thread(target=ask) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        server._site_icon_from = real_from
        check(statuses == [200] * 12 and len(calls) == 1, "twelve tiles of one forum ask at once: the forum is asked once", (statuses, len(calls)))

        def resting(url, limit=0, allow_video=True, **kw):
            raise net.SlowDown("the forum rests")
        net.fetch_picture = resting
        server._icons.clear()
        check(client.get("/api/site-icon/forum.example").status_code == 503 and "forum.example" not in server._icon_failed, "a forum that rests is a 503, not a failure kept for an hour")
        net.fetch_picture = fetch_picture

        # one broken address in a page (urljoin raises ValueError) is skipped and the good icon after it is taken; a page of nothing but broken ones is a 404 kept for an hour -- never a 500
        broken = '<link rel="icon" href="//[bad"><link rel="icon" href="http://[bad/x.png"><link rel="icon" href="/good.png" sizes="16x16">'
        named = server._icon_links(broken, "https://forum.example/forum")
        check(named == ["https://forum.example/good.png"], "one broken address in a page is skipped, the good icon after it is still named", named)
        server._icons.clear()
        server._icon_failed.clear()
        files.clear()
        pages.clear()
        asked.clear()
        pages["https://forum.example/forum/"] = broken
        files["https://forum.example/good.png"] = png
        check(client.get("/api/site-icon/forum.example").status_code == 200 and asked[-1] == "https://forum.example/good.png", "a forum whose page has a broken icon address still gets its good one (no 500)", asked)
        server._icons.clear()
        files.clear()
        asked.clear()
        pages["https://forum.example/forum/"] = '<link rel="icon" href="//[bad">'
        check(client.get("/api/site-icon/forum.example").status_code == 404 and "forum.example" in server._icon_failed, "a page of nothing but broken addresses is a 404 kept for an hour, not a 500", asked)
        known = len(asked)
        check(client.get("/api/site-icon/forum.example").status_code == 404 and len(asked) == known, "... and the forum is not asked again for it")

        # the host's root stands in for a forum whose own places gave nothing (it was down for a moment): kept for ICON_STANDIN, then looked for again, and the forum's own icon replaces it
        server._icons.clear()
        server._icon_failed.clear()
        server._icon_standin.clear()
        files.clear()
        pages.clear()
        asked.clear()
        files["https://forum.example/favicon.ico"] = png
        check(client.get("/api/site-icon/forum.example").status_code == 200 and "forum.example" in server._icon_standin, "the host's root stands in for a forum's own icon and is marked as a stand-in")
        asked.clear()
        check(client.get("/api/site-icon/forum.example").status_code == 200 and not asked, "... kept for now: the next tile asks nobody")
        server._icon_standin["forum.example"] -= server.ICON_STANDIN + 1                  # ten minutes later, the forum is back
        files["https://forum.example/forum/favicon.ico"] = png
        check(client.get("/api/site-icon/forum.example").status_code == 200 and asked[:1] == ["https://forum.example/forum/favicon.ico"] and "forum.example" not in server._icon_standin,
              "... and looked for again later: the forum's own icon replaces it", asked)
        server._icons.clear()
        server._icon_failed.clear()
        files.clear()
        files["https://social.example/favicon.ico"] = png
        check(client.get("/api/site-icon/social.example").status_code == 200 and "social.example" not in server._icon_standin, "a server's own root is its icon, no stand-in")

        # a site that answered "no icon" is not asked again for an hour; one that failed (502: down or busy) for minutes only, so its icon comes when it is back
        server._icons.clear()
        server._icon_failed.clear()
        files.clear()
        asked.clear()
        check(client.get("/api/site-icon/social.example").status_code == 404 and server._icon_failed["social.example"] - time.monotonic() > server.ICON_FLAKY,
              "a server that answered with no icon is remembered for an hour")

        def down(url, limit=0, allow_video=True, **kw):
            asked.append(url)
            import requests
            raise requests.HTTPError("502", response=types.SimpleNamespace(status_code=502, url=url, headers={}))
        net.fetch_picture, net.fetch_bytes = down, lambda url, limit=0, headers=None: down(url)
        server._icon_failed.clear()
        check(client.get("/api/site-icon/social.example").status_code == 404 and 0 < server._icon_failed["social.example"] - time.monotonic() <= server.ICON_FLAKY,
              "a server that answers 502 is forgotten after minutes: its icon comes when it is back, not an hour later")
        net.fetch_picture, net.fetch_bytes = fetch_picture, fetch_bytes
        server._icon_failed["social.example"] = time.monotonic() - 1                          # (the minutes are over)
        files["https://social.example/favicon.ico"] = png
        check(client.get("/api/site-icon/social.example").status_code == 200, "... and the next look finds it")
    finally:
        net.fetch_picture, net.fetch_bytes, net.public_https = real[:3]
        server._icon_hosts[1], server._icon_hosts[0], server._site_icon_from = real[3], real[4], real[5]
        server._icons.clear()
        server._icon_failed.clear()
        server._icon_standin.clear()
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (960, 961)")


def background_blip_checks():
    """2026-11-29, the user's screenshot: a Sourcerer in the background ended with Windows' own "Failed to execute script 'app' due to unhandled exception: unable to open
    database file" -- the idle loop of desktop.main asked the database whether the setting 'run in the background' was on, and one answer that did not come ended the process.
    A database that cannot be opened for a moment (a scanner, a sync client, a drive that wakes up) must cost nothing: the loop goes on, the setting keeps its last answer, and
    connect() asks again where the folder is there."""
    import sqlite3
    from sourcerer import autostart, config, desktop
    saved = autostart.supported, db.get_setting, dict(desktop._STAYING), desktop._idle_over, desktop.time, db.sqlite3, db.time, config.DB_PATH
    real_get = db.get_setting
    try:
        autostart.supported = lambda: True
        db.get_setting = lambda key, default=None: "1" if key == "autostart" else real_get(key, default)
        check(desktop._staying() is True, "the setting 'run in the background' is read")

        def blip(key, default=None):
            raise sqlite3.OperationalError("unable to open database file")
        db.get_setting = blip
        check(desktop._staying() is True and desktop._staying() is True, "a database that cannot be read for a moment does not change the answer, and does not raise")
        db.get_setting = lambda key, default=None: "0" if key == "autostart" else real_get(key, default)
        check(desktop._staying() is False, "the next answer that can be read is the setting's")

        seq = iter([RuntimeError("the check tripped"), False, True])
        asked = []

        def idle():
            value = next(seq)
            asked.append(value)
            if isinstance(value, Exception):
                raise value
            return value
        desktop._idle_over = idle
        desktop.time = types.SimpleNamespace(sleep=lambda seconds: None, monotonic=time.monotonic, time=time.time)
        check(desktop._serve_until_idle() == 0 and len(asked) == 3, "the idle loop asks again after a check that raised, and still ends when Sourcerer is idle", asked)
        desktop._idle_over, desktop.time = saved[3], saved[4]

        calls = []
        real_connect = sqlite3.connect

        def flaky(path, timeout=30, fail=2):
            calls.append(1)
            if len(calls) <= fail:
                raise sqlite3.OperationalError("unable to open database file")
            return real_connect(path, timeout=timeout)
        db.sqlite3 = types.SimpleNamespace(connect=flaky, Row=sqlite3.Row, OperationalError=sqlite3.OperationalError)
        db.time = types.SimpleNamespace(sleep=lambda seconds: None)
        con = db.connect()
        con.close()
        check(len(calls) == 3, "connect() asks again when the folder is there and the file cannot be opened for a moment", len(calls))
        calls.clear()
        db.sqlite3 = types.SimpleNamespace(connect=lambda path, timeout=30: flaky(path, timeout, fail=99), Row=sqlite3.Row, OperationalError=sqlite3.OperationalError)
        try:
            db.connect()
            ok = False
        except sqlite3.OperationalError:
            ok = True
        check(ok and len(calls) == db.CONNECT_TRIES, "... and gives up after CONNECT_TRIES, with the database's own words", len(calls))
        calls.clear()
        config.DB_PATH = pathlib.Path(tempfile.gettempdir()) / "sourcerer-no-such-folder-0f1e" / "sourcerer.db"
        try:
            db.connect()
            ok = False
        except sqlite3.OperationalError:
            ok = True
        check(ok and len(calls) == 1, "a folder that is not there is an answer, not a blip", len(calls))
    finally:
        autostart.supported, db.get_setting, desktop._STAYING, desktop._idle_over, desktop.time, db.sqlite3, db.time, config.DB_PATH = saved
        desktop._STAYING.update(saved[2])


def tray_checks():
    """2026-11-29: Sourcerer in the background has an icon in Windows' notification area (tray.py): a click opens it, the menu opens or quits it, it comes back when Explorer
    restarts and goes with the process. The Win32 libraries are made-up here (they record what they were asked); the window messages are fed to the window procedure by hand."""
    import ctypes
    import threading
    from sourcerer import autostart, tray
    check(tray.supported() is (sys.platform == "win32"), "the icon is Windows' only")
    if sys.platform != "win32":
        check(tray.start(lambda: None, lambda: None) is False and tray.stop() is None, "elsewhere there is no icon, and taking it away is harmless")

    # when the icon is there: while Sourcerer runs without a window, or while the switch says it stays; the switch brings it and takes it
    calls = []
    real = (tray.supported, tray.start, tray.stop, autostart.supported, autostart.apply, server.HEADLESS, db.get_setting("autostart"))
    tray.supported = lambda: True
    tray.start = lambda on_open, on_quit, tip="": calls.append(("start", on_open, on_quit, tip)) or True
    tray.stop = lambda: calls.append(("stop",))
    autostart.supported, autostart.apply = (lambda: True), (lambda on: None)
    client = server.app.test_client()
    try:
        server.HEADLESS = True
        db.set_setting("autostart", "0")
        server.tray_follow()
        check([c[0] for c in calls] == ["start"] and calls[0][1] is server.come_forward and calls[0][2] is server._shutdown and "Sourcerer v" in calls[0][3],
              "a Sourcerer without a window has the icon: a click shows it, Quit ends it", calls)
        calls.clear()
        server.HEADLESS = False
        server.tray_follow()
        check(calls == [("stop",)], "a Sourcerer with a window and the switch off has none", calls)
        calls.clear()
        check(client.put("/api/settings", json={"autostart": "1"}).status_code == 200 and [c[0] for c in calls] == ["start"],
              "turning the switch on puts the icon there at once, also while a window is open", calls)
        calls.clear()
        check(client.put("/api/settings", json={"autostart": "0"}).status_code == 200 and calls == [("stop",)], "... turning it off takes it away", calls)
        calls.clear()
        client.put("/api/settings", json={"theme": "dark"})
        client.put("/api/settings", json={"theme": "system"})
        check(not calls, "any other setting leaves the icon alone", calls)
        tray.supported = lambda: False
        server.HEADLESS = True
        server.tray_follow()
        check(not calls, "where there is no icon nothing is asked for it", calls)
    finally:
        tray.supported, tray.start, tray.stop, autostart.supported, autostart.apply, server.HEADLESS, was = real
        db.set_setting("autostart", was)
    import inspect
    check("tray.stop()" in inspect.getsource(server._shutdown) and "tray.stop()" in inspect.getsource(__import__("sourcerer.desktop", fromlist=["main"]).main),
          "the icon is taken away before the process ends (Windows would keep a ghost of it), on a quit and on the main program's way out")

    # the window procedure and the thread, against libraries that only record
    seen, answers = [], {}

    class Lib:
        def __init__(self):
            self.fns = {}

        def __getattr__(self, name):
            if name not in self.fns:
                def fn(*args, _name=name):
                    seen.append((_name, args))
                    got = answers.get(_name, 1)
                    return got.pop(0) if isinstance(got, list) else got
                self.fns[name] = fn
            return self.fns[name]
    real_ctypes = (getattr(ctypes, "WinDLL", None), getattr(ctypes, "WINFUNCTYPE", None), getattr(ctypes, "get_last_error", None))
    ctypes.WinDLL, ctypes.WINFUNCTYPE = (lambda name, **kw: Lib()), getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    ctypes.get_last_error = getattr(ctypes, "get_last_error", lambda: 0)
    tray._apis.clear()
    real_gap, tray.ACTION_GAP = tray.ACTION_GAP, 0                               # (the double-click guard has its own check below)
    try:
        api = tray._api()
        check(callable(api.NotifyIcon) and api.NotifyIcon.argtypes and api.CreateWindow.restype is not None and api.DefWindowProc.restype is ctypes.c_ssize_t,
              "the calls are declared with their prototypes (a handle is not an int on 64 bits)")
        shown, quit_asked = threading.Event(), threading.Event()
        icon = tray._Tray(shown.set, quit_asked.set, "Sourcerer v0")
        icon.hwnd, icon.icon, icon.created = 77, 5, 0xC001
        check(icon._wndproc(77, tray.WM_APP + 1, 0, tray.WM_LBUTTONUP) == 0 and shown.wait(2), "a click on the icon shows Sourcerer")
        shown.clear()
        answers["TrackPopupMenu"] = tray.QUIT
        icon._wndproc(77, tray.WM_APP + 1, 0, tray.WM_RBUTTONUP)
        names = [n for n, _ in seen]
        check(quit_asked.wait(2) and not shown.is_set() and "AppendMenuW" in names and names.count("DestroyMenu") == 1 and "SetForegroundWindow" in names,
              "a right click opens a menu; Quit asks Sourcerer to end, and the menu is let go of", names)
        answers["TrackPopupMenu"] = tray.OPEN
        icon._wndproc(77, tray.WM_APP + 1, 0, tray.WM_RBUTTONUP)
        check(shown.wait(2), "the menu's Open shows Sourcerer")
        answers["TrackPopupMenu"] = 0                                          # (a click elsewhere closes the menu: no command)
        shown.clear()
        quit_asked.clear()
        icon._wndproc(77, tray.WM_APP + 1, 0, tray.WM_RBUTTONUP)
        time.sleep(0.2)
        check(not shown.is_set() and not quit_asked.is_set(), "a menu closed with no choice does nothing")
        seen.clear()
        icon._wndproc(77, 0xC001, 0, 0)
        adds = [a for n, a in seen if n == "Shell_NotifyIconW"]
        check(len(adds) == 1 and adds[0][0] == tray.NIM_ADD and icon.added, "when Explorer comes back (TaskbarCreated) the icon is put there again", seen)
        seen.clear()
        check(icon._wndproc(77, tray.WM_DESTROY, 0, 0) == 0, "the window's end ...")
        check([a[0] for n, a in seen if n == "Shell_NotifyIconW"] == [tray.NIM_DELETE] and ("PostQuitMessage", (0,)) in seen, "... deletes the icon and leaves the message loop", seen)
        answers["DefWindowProcW"] = 42
        check(icon._wndproc(77, 0x0001, 3, 4) == 42, "every other message is the system's own")
        # a double-click is two clicks: Open must run once (a second hand-over would start a second Sourcerer), and a click later is a click again
        tray.ACTION_GAP = 5
        clicks = []
        twice = tray._Tray(lambda: clicks.append(1), lambda: None, "x")
        twice.hwnd = 77
        twice._wndproc(77, tray.WM_APP + 1, 0, tray.WM_LBUTTONUP)
        twice._wndproc(77, tray.WM_APP + 1, 0, tray.WM_LBUTTONUP)
        time.sleep(0.3)
        check(clicks == [1], "a double-click opens Sourcerer once", clicks)
        twice._last -= 10
        twice._wndproc(77, tray.WM_APP + 1, 0, tray.WM_LBUTTONUP)
        time.sleep(0.3)
        check(clicks == [1, 1], "... and a click a while later opens it again", clicks)
        tray.ACTION_GAP = 0
        # the thread: class, window, icon, loop, and everything let go of at the end
        seen.clear()
        answers.update({"GetMessageW": [1, 0], "CreateWindowExW": 99, "LoadImageW": 5, "Shell_NotifyIconW": 1})
        thread_icon = tray._Tray(lambda: None, lambda: None, "x")
        check(thread_icon.start() is True, "the thread makes the class, the hidden window and the icon, and says it is there")
        thread_icon.thread.join(3)
        names = [n for n, _ in seen]
        check(not thread_icon.alive() and names[:3] == ["GetModuleHandleW", "RegisterWindowMessageW", "RegisterClassW"] and "LoadImageW" in names
              and "DispatchMessageW" in names and names[-2:] == ["DestroyIcon", "UnregisterClassW"], "... runs the message loop, and lets the icon and the class go when it ends", names)
        answers["Shell_NotifyIconW"] = 0
        refused = tray._Tray(lambda: None, lambda: None, "x")
        answers["GetMessageW"] = [0]
        check(refused.start() is False, "Windows refusing the icon (no taskbar yet) is a False and a log line, not an error")
        refused.thread.join(3)
    finally:
        tray._apis.clear()
        tray.ACTION_GAP = real_gap
        if real_ctypes[0] is None:
            del ctypes.WinDLL
        else:
            ctypes.WinDLL = real_ctypes[0]
        if real_ctypes[1] is None:
            del ctypes.WINFUNCTYPE
        else:
            ctypes.WINFUNCTYPE = real_ctypes[1]
        if real_ctypes[2] is None:
            del ctypes.get_last_error
        else:
            ctypes.get_last_error = real_ctypes[2]


# ---- numbered names count from the oldest file up -----------------------------------------------------------------------------------------------

def numbering_checks():
    """2026-11-29 (the user: "count from the back to the front -- the newest pictures get the newest numbers, the first, oldest picture starts with 1"): with numbered names a run reads
    the whole list of what is new (a source lists newest first), numbers it from the oldest up -- the posts in the order they were made, the images of a post in its own order --
    before the first file is fetched, and carries on from the last number; a sweep's cap leaves the newest for the next sweep."""
    import os
    from sourcerer import sources, sync
    root = pathlib.Path(tempfile.mkdtemp(prefix="sourcerer-numbers-"))

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            body = jpeg(((n * 37) % 256, (n * 91) % 256, (n * 53) % 256), (64, 48))
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    base = serve(Cdn)
    # posts newest first: (post id, its images in the order the post shows them, the day). Image n is the n-th file in the order the posts were made: its number must be n.
    older = [(6, [9, 10], 26), (5, [8], 25), (4, [5, 6, 7], 24), (3, [4], 23), (2, [3], 22), (1, [1, 2], 21)]
    plan = {"posts": older, "gate": False, "reached": threading.Event(), "go": threading.Event()}

    def pages(url):
        items = [Media(remote_key="num%d" % n, url="%s/%d.jpg" % (base, n), post_url="https://num.test/p/%d" % pid, name="n%d" % n, filename="",
                       posted="2026-03-%02dT10:00:00Z" % day) for pid, images, day in plan["posts"] for n in images]
        for i in range(0, len(items), 4):                                  # pages of four
            if plan["gate"] and i == 8:
                plan["reached"].set()
                plan["go"].wait(30)
            yield items[i:i + 4]
    fake = types.SimpleNamespace(KIND="numsite", LABEL="Numsite", match=lambda url: url.startswith("https://num.test/"), pages=pages, profile=lambda url: {})
    sources.SITES.insert(0, fake)
    keys = ("name_base", "name_prefix", "name_suffix")
    was = {k: db.get_setting(k) for k in keys}
    swept = sync.SWEEP_FILES

    def card(aid, name):
        folder = root / name
        folder.mkdir()
        with db.connect() as con:
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (?, ?, ?, 'together', 'keep_all', 1, 0)", (aid, name, str(folder)))
            con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (?, ?, 'numsite', 'https://num.test/a', 0)", (aid, aid))
        return folder

    def numbers_of(aid):
        """{image n: the number its file carries} -- the file's name is the number."""
        with db.connect() as con:
            rows = con.execute("SELECT remote_key, path FROM files WHERE artist_id = ? AND path IS NOT NULL", (aid,)).fetchall()
        return {int(k[3:]): int(os.path.splitext(os.path.basename(pth))[0]) for k, pth in rows}

    def counter(aid):
        with db.connect() as con:
            return con.execute("SELECT name_counter FROM artists WHERE id = ?", (aid,)).fetchone()[0]
    try:
        for k, v in zip(keys, ("number", "none", "none")):
            db.set_setting(k, v)
        # the order, on its own: posts oldest first, a post's images in its own order, undated posts between their neighbours, a master's source first
        def job(sid, key, post, when_at):
            return ({"id": sid}, None, Media(remote_key=key, url="", post_url=post, posted="", name="n")), when_at
        rows = [job(1, "a2x", "p/a2", 100.0), job(1, "a2y", "p/a2", 99.99), job(1, "a1x", "p/a1", 50.0), job(2, "b1x", "p/b1", 75.0), job(2, "b1y", "", 74.0)]
        todo = [r[0] for r in rows]
        when = {(r[0][0]["id"], r[0][2].remote_key): r[1] for r in rows}
        order = [m.remote_key for _s, _site, m in sync._by_age(todo, when)]
        check(order == ["a1x", "b1y", "b1x", "a2x", "a2y"], "files oldest first: the posts by their time, the images of a post in the order its source lists them", order)
        order = [m.remote_key for _s, _site, m in sync._by_age(todo, when, across=False)]
        check(order == ["a1x", "a2x", "a2y", "b1y", "b1x"], "... one source after the other, each in its own order, when a master source comes first", order)
        check(sync._numbers(0, todo) == {(1, "a2x"): 1, (1, "a2y"): 2, (1, "a1x"): 3, (2, "b1x"): 4, (2, "b1y"): 5}, "numbers are given in the order of the list, from the artist's last one on")

        # a download of a new card: nothing is fetched before the whole list is read, then the oldest file is 1 and the newest 10
        folder = card(71, "Num 71")
        plan["gate"] = True
        plan["reached"].clear(), plan["go"].clear()
        t = threading.Thread(target=sync._sync_artist, args=(71,), kwargs={"mode": "download"}, daemon=True)
        t.start()
        check(plan["reached"].wait(20), "the listing is read page by page ...")
        time.sleep(0.5)
        with db.connect() as con:
            early = con.execute("SELECT COUNT(*) FROM files WHERE artist_id = 71 AND path IS NOT NULL").fetchone()[0]
        check(early == 0 and not list(folder.glob("*.jpg")), "... and with numbered names nothing is fetched while it is (the numbers need the whole list)", early)
        plan["go"].set()
        t.join(60)
        got = numbers_of(71)
        check(got == {n: n for n in range(1, 11)} and counter(71) == 10,
              "the oldest picture is 0001, the newest 0010, the images of a post in the post's order", (sorted(got.items()), counter(71)))
        check(sorted(f.name for f in folder.glob("*.jpg")) == ["%04d.jpg" % n for n in range(1, 11)], "... and that is what the files are called", sorted(f.name for f in folder.glob("*.jpg")))
        # newer posts go on from there, themselves oldest first
        plan["gate"] = False
        plan["posts"] = [(8, [12], 28), (7, [11], 27)] + older
        sync._sync_artist(71, mode="download")
        got = numbers_of(71)
        check(got.get(11) == 11 and got.get(12) == 12 and all(got.get(n) == n for n in range(1, 11)) and counter(71) == 12,
              "posts that come later go on from the last number, the older of them first", (sorted(got.items()), counter(71)))

        # a sweep with a cap downloads the OLDEST files and holds the newest, so the numbers stay in the order the posts were made
        plan["posts"] = older
        folder = card(72, "Num 72")
        sync.SWEEP_FILES = 4
        steps = []
        for _ in range(3):
            sync._sync_artist(72, auto=True)
            steps.append(sorted(numbers_of(72).items()))
        check([[n for n, _x in s] for s in steps] == [[1, 2, 3, 4], list(range(1, 9)), list(range(1, 11))] and all(x == n for s in steps for n, x in s),
              "a capped sweep takes the oldest files, the next sweep the next ones: every file carries its place in the order the posts were made", steps)
        check(counter(72) == 10, "... and the count is 10 at the end", counter(72))
        # not numbered: the old order (a capped sweep takes the newest) and no numbers
        db.set_setting("name_base", "original")
        folder = card(73, "Num 73")
        sync._sync_artist(73, auto=True)
        with db.connect() as con:
            have = {r[0] for r in con.execute("SELECT remote_key FROM files WHERE artist_id = 73 AND path IS NOT NULL")}
        check(have == {"num%d" % n for n in (9, 10, 8, 5)} and counter(73) == 0, "with the site's own names a capped sweep still takes the newest first and counts nothing", sorted(have))
    finally:
        sync.SWEEP_FILES = swept
        sources.SITES.remove(fake)
        for k, v in was.items():
            db.set_setting(k, v)
        for aid in (71, 72, 73):
            sync._running.pop(aid, None)                                   # (the worker takes a card out of this when it is done; the checks ran it by hand)
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id IN (71, 72, 73)")
        shutil.rmtree(root, ignore_errors=True)


def installed_checks():
    """v0.90: the uninstaller sits in %LOCALAPPDATA%\\Sourcerer\\Uninstall, no longer beside the program, so an installed copy is told by the installer's own uninstall
    entry (the folder it installed to); an install of v0.89 or older is still told by the uninstaller beside the program."""
    import os
    from unittest import mock
    from sourcerer import config, updater
    where = {}
    reg = types.ModuleType("winreg")
    reg.HKEY_CURRENT_USER = 1

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def open_key(root, path):
        if path != updater.INNO_KEY or "App Path" not in where:
            raise FileNotFoundError(path)
        return Key()
    reg.OpenKey = open_key
    reg.QueryValueEx = lambda key, name: (where[name.split(": ")[-1]], 1)
    folder = WORK / "installed"
    folder.mkdir(parents=True, exist_ok=True)
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(config, "INSTALL", folder), mock.patch.object(sys, "platform", "win32"), \
            mock.patch.dict(sys.modules, {"winreg": reg}):
        check(updater.installed() is False, "no uninstall entry and no uninstaller: not an installed copy")
        where["App Path"] = str(folder) + os.sep
        check(updater.installed() is True, "the installer's uninstall entry names this folder: an installed copy")
        where["App Path"] = str(folder.parent / "elsewhere")
        check(updater.installed() is False, "an entry for another folder is no proof (an unpacked copy beside a real install)")
        where.clear()
        (folder / "unins000.exe").write_bytes(b"x")
        check(updater.installed() is True, "an install of v0.89 or older is still told by the uninstaller beside the program")
        (folder / "unins000.exe").unlink()
    with mock.patch.object(config, "FROZEN", False):
        check(updater.installed() is False, "a copy run from source is never an installed copy")


def system_env_checks():
    """What the AppImage starts of the system's -- the browser, the file manager, its own AppRun -- must not get Sourcerer's own libraries."""
    import subprocess
    from unittest import mock
    from sourcerer import config, desktop
    ours = {"LD_LIBRARY_PATH": "/tmp/.mount_S/usr/bin/Sourcerer_files"}
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(sys, "platform", "linux"):
        with mock.patch.dict("os.environ", ours):
            check("LD_LIBRARY_PATH" not in config.system_env(), "a system program does not get the AppImage's own libraries")
            seen = []
            with mock.patch.object(subprocess, "Popen", lambda args, **k: seen.append((args, k["env"]))):
                opened = desktop._SystemBrowser().open("http://127.0.0.1:1/")
            check(opened and seen[0][0] == ["xdg-open", "http://127.0.0.1:1/"] and "LD_LIBRARY_PATH" not in seen[0][1],
                  "... nor does the browser it opens", seen and seen[0][0])
            with mock.patch.object(subprocess, "Popen", side_effect=FileNotFoundError):
                check(desktop._SystemBrowser().open("http://127.0.0.1:1/") is False, "without xdg-open the next browser is tried")
        with mock.patch.dict("os.environ", dict(ours, LD_LIBRARY_PATH_ORIG="/opt/mine")):
            check(config.system_env()["LD_LIBRARY_PATH"] == "/opt/mine", "a library path the user had set is given back")
    with mock.patch.object(config, "FROZEN", False), mock.patch.dict("os.environ", {"LD_LIBRARY_PATH": "/opt/mine"}):
        check(config.system_env()["LD_LIBRARY_PATH"] == "/opt/mine", "a start from source leaves the environment alone")


def android_checks():
    """The Android app (.github/android): its stand-in for pywebview against a made-up app at the other end of the pipe, a cookie's domain told from
    what Android names, the key only the app's own page has, and what the program does differently there."""
    import os
    import subprocess
    from unittest import mock
    from sourcerer import server
    here = pathlib.Path(__file__).resolve().parent / "android/python"
    talk = """
import sys, threading, webbrowser
import webview
main = webview.create_window("Sourcerer", "http://127.0.0.1:1/", width=1)
login = webview.create_window("Log in", "https://www.example.com/login")
print("a stray print")
closed = threading.Event()
login.events.closed += closed.set
jars = {name: (m.value, m["domain"]) for jar in login.get_cookies() for name, m in jar.items()}
webbrowser.open("https://example.org/")
print(login.evaluate_js("1 + 1"), jars, closed.wait(5), main.create_file_dialog("folder"), file=sys.stderr)
"""
    jars = {"https://www.example.com/login": "sid=a=b; own=1; both=2", "https://sourcerer-look.example.com/": "sid=a=b", "https://sourcerer-look.www.example.com/": "sid=a=b; both=2"}
    app = subprocess.Popen([sys.executable, "-c", talk], env=dict(os.environ, PYTHONPATH=str(here), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"), text=True,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    heard = []
    for line in app.stdout:
        said = json.loads(line)
        heard.append(said["do"])
        value = {"url": "https://www.example.com/login", "js": 2, "folder": "/storage/emulated/0/Pictures", "cookies": jars.get(said.get("url"))}.get(said["do"])
        if "id" in said:
            app.stdin.write(json.dumps({"id": said["id"], "value": value}) + "\n")
        if said["do"] == "js":
            app.stdin.write('{"event": "closed", "win": 1}\n')
        app.stdin.flush()
    err = app.stderr.read()
    app.wait(20)
    check(heard[:2] == ["open", "open"] and "browse" in heard and "a stray print" in err, "Android: windows and links go to the app, a stray print() does not", heard)
    check("2 {'sid': ('a=b', '.example.com'), 'own': ('1', 'www.example.com'), 'both': ('2', '.www.example.com')} True ['/storage/emulated/0/Pictures']" in err,
          "Android: a page's answer, its cookies with the domain they belong to, a closed window and a picked folder come back", err[-400:])
    with mock.patch.object(server, "_APP_KEY", "k3y"):
        page = server.app.test_client()
        codes = [page.get(p, base_url="http://127.0.0.1").status_code for p in ("/", "/api/ping", "/static/app.js")]
        page.set_cookie("sourcerer_app", "k3y", domain="127.0.0.1")
        check(codes == [403, 403, 403] and page.get("/api/ping", base_url="http://127.0.0.1").status_code == 200, "Android: only the app's own page reaches Sourcerer, no other app", codes)
    check(server.app.test_client().get("/api/ping", base_url="http://127.0.0.1").status_code == 200, "... and a computer's Sourcerer asks for no key")
    script = "import sys; sys.platform = 'android'; sys.frozen = True; from sourcerer import config, updater, autostart; " \
             "print(config.USERDATA, config.DEFAULT_LIBRARY, updater.ASSET, updater.HAS_BETA, updater.updates_itself(), autostart.supported())"
    out = subprocess.run([sys.executable, "-c", script], cwd=str(WORK / "Sourcerer_files"), capture_output=True, text=True, env=dict(os.environ, HOME="/data/app", SOURCERER_DOWNLOADS="/shared/Download"))
    check(out.stdout.split() == ["/data/app/Userdata", "/shared/Download/Sourcerer", "Sourcerer-Android.apk", "False", "False", "False"],
          "Android: data in the app's own folder, pictures in Download, updates by hand", out.stdout + out.stderr[-300:])


def bundle_update_checks():
    """An AppImage and a macOS app update themselves: the release's file of this system, checked against GitHub's SHA-256, put in place of the old one
    (the AppImage renamed over itself, the app swapped by a shell script once Sourcerer has closed, which starts the old app again when the swap fails),
    and a copy that cannot write where it lives is updated by hand."""
    import os
    import subprocess
    from unittest import mock
    from sourcerer import config, updater
    home = WORK / "appimage"
    home.mkdir(parents=True, exist_ok=True)
    image = home / "Sourcerer-Linux.AppImage"
    image.write_bytes(b"\x7fELF old")
    image.chmod(0o755)
    body = b"\x7fELF new version"
    started, logs = [], WORK / "appimage-logs"

    def download(url, folder, *a, **k):
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / "dl.part"
        part.write_bytes(fake["body"])
        return part, hashlib.sha256(fake["body"]).hexdigest(), ".AppImage", "x"
    fake = {"body": body}
    info = {"url": "https://github.example/Sourcerer-Linux.AppImage", "available": True, "version": "9.9", "sha256": hashlib.sha256(body).hexdigest()}
    beta = {"tag_name": "beta", "body": "Sourcerer v9.9 -- the newest version.\n\nWhat changed: https://github.example/blob/v9.9/CHANGELOG.md",
            "assets": [{"name": "Sourcerer-Windows.exe", "browser_download_url": "https://github.example/beta.exe", "digest": "sha256:ab"}]}
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(updater, "ASSET", "Sourcerer-Windows.exe"), mock.patch.object(updater, "HAS_BETA", True), \
            mock.patch.object(updater.net, "get_json", lambda url, *a, **k: beta if url.endswith("/releases/tags/beta") else {}):
        got = updater.check("beta")
    check(got["channel"] == "beta" and got["version"] == "9.9" and got["available"] and got["url"].endswith("beta.exe") and got["sha256"] == "ab",
          "the Windows app's Beta reads the one rolling beta release: the version from its notes, its file and checksum", got)
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(updater, "HAS_BETA", False), \
            mock.patch.object(updater.net, "get_json", lambda url, *a, **k: {"tag_name": "v1.0"} if url.endswith("/releases/latest") else beta):
        got = updater.check("beta")
    check(got["channel"] == "stable" and got["version"] == "1.0", "the macOS and Linux apps have no Beta: a Beta setting reads the Stable release", got)
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(config, "APPIMAGE", str(image)), mock.patch.object(sys, "platform", "linux"), \
            mock.patch.object(config, "LOG_DIR", logs), mock.patch.object(config, "UPDATE_DIR", WORK / "appimage-update"), \
            mock.patch.object(updater, "ASSET", "Sourcerer-Linux.AppImage"), mock.patch.object(updater, "_check_release", lambda: dict(info)), \
            mock.patch.object(updater.net, "download", download), mock.patch.object(updater, "restart", lambda: started.append(1)):
        check(updater.bundle() == image and updater.bundle_problem() is None and updater.updates_itself(), "an AppImage that can write where it lives updates itself")
        info["sha256"] = "0" * 64
        try:
            updater.install("stable")
            check(False, "a download that does not match the checksum is refused")
        except RuntimeError:
            check(image.read_bytes() == b"\x7fELF old" and not started, "a download that does not match the checksum is refused, the old AppImage stays")
        info["sha256"], fake["body"] = "", b"<html>error page</html>"
        try:
            updater.install("stable")
            check(False, "an answer that is no program is refused")
        except RuntimeError:
            check(image.read_bytes() == b"\x7fELF old", "an answer that is no program never replaces the AppImage")
        info["sha256"], fake["body"] = hashlib.sha256(body).hexdigest(), body
        updater.install("stable")
        log_text = (logs / "update.log").read_text(encoding="utf-8")
        check(image.read_bytes() == body and os.access(image, os.X_OK) and started == [1] and not list(home.glob(".*.new")),
              "the new AppImage is put in place of the old one, runnable, and Sourcerer starts again from it", sorted(p.name for p in home.iterdir()))
        check("  update of the app" in log_text and "new version in place" in log_text, "... and update.log says so for the next start", log_text)
        home.chmod(0o555)
        try:
            check(os.geteuid() == 0 or ("cannot be written" in (updater.bundle_problem() or "") and not updater.updates_itself()),
                  "an AppImage in a folder it cannot write to is updated by hand", updater.bundle_problem())
        finally:
            home.chmod(0o755)
    with mock.patch.object(config, "FROZEN", True), mock.patch.object(config, "APPIMAGE", None), mock.patch.object(sys, "platform", "darwin"):
        check("Applications" in (updater.bundle_problem(pathlib.Path("/private/var/folders/x/AppTranslocation/1/d/Sourcerer.app")) or ""),
              "a macOS app run from where macOS moved it is told to go into Applications first")
    # The app's swap: a shell script that waits for Sourcerer to close, renames, and starts an app either way.
    for ok in (True, False):
        apps = WORK / ("apps-%s" % ok)
        app, new = apps / "Sourcerer.app", apps / ".Sourcerer-new.app"
        for folder, what in ((app, "old"), (new, "new")):
            exe = folder / "Contents" / "MacOS" / "Sourcerer"
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_text('#!/bin/sh\necho "%s $1" > "%s"\n' % (what, apps / "started"))
            exe.chmod(0o755)
        if not ok:
            subprocess.run(["rm", "-rf", str(new)])
        alive = subprocess.Popen(["sleep", "1"])
        threading.Thread(target=alive.wait, daemon=True).start()      # (reaped at once: a zombie still answers kill -0, as Sourcerer's own parent reaps it)
        env = dict(os.environ, SOURCERER_PID=str(alive.pid), SOURCERER_APP=str(app), SOURCERER_NEW=str(new), SOURCERER_OLD=str(apps / ".Sourcerer-old.app"),
                   SOURCERER_BIN="Sourcerer", SOURCERER_UPDATE_LOG=str(apps / "update.log"))
        began = time.time()
        done = subprocess.run(["/bin/sh", "-c", updater.APP_SWAP], env=env, timeout=30)
        alive.wait()
        said = (apps / "update.log").read_text(encoding="utf-8")
        if ok:
            check(done.returncode == 0 and time.time() - began >= 0.8 and (apps / "started").read_text().strip() == "new --restart"
                  and not (apps / ".Sourcerer-old.app").exists() and not new.exists() and "new version in place" in said,
                  "the app is swapped once Sourcerer has closed, and the new one starts", said)
        else:
            check((apps / "started").read_text().strip() == "old --restart" and "could not be put in place" in said and (app / "Contents").is_dir(),
                  "a swap that fails puts the old app back and starts it", said)


def login_ua_checks():
    """A Cloudflare pass (cf_clearance) is bound to the User-Agent it was given to, so a forum's and Patreon's go back with the login window's; Patreon's refusal log
    names the cookies that went out (names, never values) and whose User-Agent it was -- the way to see what Cloudflare was sent."""
    import logging
    from unittest import mock
    import requests
    from sourcerer import accounts, config, net

    def jar(*names):
        return [{"name": n, "value": "SECRETVALUE", "domain": ".patreon.com", "path": "/", "expires": 0} for n in names]
    url = "https://www.patreon.com/api/campaigns"
    try:
        with mock.patch.object(accounts, "CHANGED", []):        # (a saved login starts the follow look and more in threads of their own: they would read the database while a later check counts its connections)
            accounts.save("patreon", jar("session_id", "cf_clearance"), "test", ua="Mozilla/5.0 (Window)")
            check(accounts.headers_for(url).get("User-Agent") == "Mozilla/5.0 (Window)", "Patreon with a Cloudflare pass sends the login window's User-Agent")
            accounts.save("patreon", jar("session_id"), "test", ua="Mozilla/5.0 (Window)")
            check("User-Agent" not in accounts.headers_for(url), "... and without one Sourcerer's own")
    finally:
        accounts._path("patreon").unlink(missing_ok=True)
    seen = []

    class Grab(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage())
    handler, logger = Grab(), logging.getLogger(net.__name__)
    logger.addHandler(handler)
    try:
        for agent, want in ((config.USER_AGENT, "Sourcerer's own"), ("Mozilla/5.0 (Window)", "the login window's")):
            resp = requests.Response()
            resp.status_code = 403
            resp.headers["Content-Type"] = "application/json"
            resp._content = b'{"errors": [{"code_name": "Forbidden"}]}'
            resp.request = requests.Request("GET", url, headers={"Cookie": "session_id=SECRETVALUE; cf_clearance=SECRETVALUE", "User-Agent": agent}).prepare()
            net._refusals_said.clear()
            net._say_refusal(url, resp)
            line = seen[-1] if seen else ""
            check("cookies sent: cf_clearance, session_id" in line and "User-Agent: " + want in line and "SECRETVALUE" not in line,
                  "a refusal says which cookies went out and whose User-Agent (%s), never a value" % want, line)
    finally:
        logger.removeHandler(handler)


def gallery_order_checks():
    """The gallery is newest first, always (the user, 2026-12-03: "two users saw it mixed"): v0.97 left galOrder's call at the end of a comment line, and nothing sorted.
    The page sorts the tiles by date (galOrder, called by galDays); the server reads every ISO form a site writes, and a seeded source loses no post of its first live page."""
    from unittest import mock
    from sourcerer import gallery, snapshots
    js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function galDays()"):]
    body = body[:body.index("\n}\n")]
    check(re.search(r"^\s*galOrder\(grid\);", body, re.M) is not None, "galDays puts the tiles in date order (a call of its own, not inside a comment)")
    check("time = Infinity" not in js[js.index("function galOrder"):js.index("function galNeighbour")], "galOrder: an undated tile at the start is not kept above every later post")
    base = gallery._when("2026-11-03T12:00:00+00:00")
    for text in ("2026-11-03T12:00:00Z", "2026-11-03T12:00:00.12Z", "2026-11-03T12:00:00.1234567Z", "2026-11-03T12:00:00+0000", "2026-11-03T21:00:00+09:00"):
        check(gallery._when(text) is not None and abs(gallery._when(text) - base) < 1, "the server reads the date %s" % text, gallery._when(text))
    check(gallery._when("") is None and gallery._when("soon") is None, "... and no date is no date")

    def media(n):
        return Media(remote_key="t:%d" % n, url="https://x.test/%d" % n, post_url="", posted="2026-11-%02dT12:00:00Z" % n, name=str(n))
    s = gallery._Source.__new__(gallery._Source)
    s.__dict__.update(row={"id": -1, "url": "https://order.test/@a"}, offline=False, fresh=False, seeded=True, known={"t:20", "t:18", "t:15"}, met=False, live={}, pages=0,
                      new=0, listing=iter([[media(n) for n in (21, 20, 19, 18, 17, 15, 14)]]), skip=0, buffer=gallery.collections.deque(), done=False, error="", last=None,
                      closed=False, spaced=False, kind="", since=None, checked=False, preview=False, late=[])
    real = snapshots.save
    snapshots.save = lambda *a, **k: None
    try:
        s.fill()
    finally:
        snapshots.save = real
    got = [m.remote_key for _, m in s.buffer]
    check(s.new == 1 and got == ["t:19", "t:17", "t:14"], "a seeded source counts the post before the first it has as new and shows the ones between those it has", (s.new, got))
    check([m.remote_key for m in s.late] == ["t:21"], "... and puts the new one aside for the page to place above", s.late)
    g = gallery._Gallery.__new__(gallery._Gallery)
    s.artist = {"id": -1, "name": "A"}
    g.__dict__.update(items={1: (s, media(20))}, keys={(-1, "t:20")}, sources=[s], id="0" * 32, saved={}, asked=set(), told={}, lock=threading.Lock(), seen=0)
    s.label, s.site, s.host, s.asked_at = "order.test", None, "order.test", 0.0
    with mock.patch.dict(gallery._galleries, {g.id: g}):
        check(gallery.status(g.id)["new_posts"] == 1, "the page is told of a new post")
        first, again = gallery.take_new(g.id), gallery.take_new(g.id)
    check([(i["id"], i["key"]) for i in first["items"]] == [(2, "t:21")] and first["new_posts"] == 0 and not again["items"], "the new post is handed out once, with a number of its own", first)
    take = js[js.index("function galTakeNew"):js.index('$("gal-body").addEventListener("scroll"')]
    check("galTakeNew(G)" in js and "browseOpen" not in take and "body.scrollTop +=" in take, "new posts join the open gallery without opening it again, and who scrolled on keeps their place")

    # Two sources, one slow: its second page comes after the grace, and the fast source's older posts wait for it (they once filled the grid's end alone).
    def slow():
        yield [media(n) for n in (28, 26, 24)]
        time.sleep(0.6)
        yield [media(n) for n in (22, 20, 18)]

    def source(n, listing):
        o = gallery._Source.__new__(gallery._Source)
        o.__dict__.update(row={"id": -n, "url": "https://order%d.test/@a" % n}, artist={"id": n}, offline=False, fresh=False, seeded=False, known=set(), met=False,
                          live={}, pages=0, new=0, late=[], preview=False, listing=listing, skip=0, buffer=gallery.collections.deque(), done=False, error="", last=None, closed=False,
                          spaced=False, alone=False, serial=False, kind="", since=None, checked=False, turn=0, asked_at=0.0, future=None, lock=threading.Lock())
        return o
    g = gallery._Gallery.__new__(gallery._Gallery)
    g.__dict__.update(items={}, spoken=0, keys=set(), sources=[source(1, iter([[media(n) for n in (29, 27, 25, 23, 21, 19, 17, 15)]])), source(2, slow())])
    g._library, g.item = lambda pairs: None, lambda n: g.items[n][1].posted[8:10]
    real, gallery.SLOW, gallery.SLOW_LATER = (snapshots.save, gallery.SLOW, gallery.SLOW_LATER), 0.1, 0.1
    snapshots.save = lambda *a, **k: None
    try:
        days = []
        for _ in range(5):                       # the page asks on while its end is in sight
            days += g.more(50)
    finally:
        snapshots.save, gallery.SLOW, gallery.SLOW_LATER = real
    check(days == sorted(days, reverse=True) and len(days) == 14, "two sources come out newest first: an older post waits for the slow source's next page", days)

    # ... but not for ever: a source that does not answer holds the others HOLD at most, then they go on (a broken HOLD would freeze the gallery).
    def stuck():
        yield [media(28)]
        time.sleep(1.5)
        yield []
    g.__dict__.update(items={}, spoken=0, keys=set(), sources=[source(3, iter([[media(n) for n in (29, 27, 25)]])), source(4, stuck())])
    real, gallery.HOLD, gallery.SLOW, gallery.SLOW_LATER = (snapshots.save, gallery.HOLD, gallery.SLOW, gallery.SLOW_LATER), 0.2, 0.1, 0.1
    snapshots.save = lambda *a, **k: None
    try:
        days, start = [], time.monotonic()
        while len(days) < 4 and time.monotonic() - start < 5:
            days += g.more(50)
        took = time.monotonic() - start
    finally:
        snapshots.save, gallery.HOLD, gallery.SLOW, gallery.SLOW_LATER = real
    check(days == ["29", "28", "27", "25"] and took < 1.0, "a source that does not answer holds the others HOLD at most", (days, took))


def saved_refresh_checks():
    """The green button of a downloaded picture came, went and came again (the user, 2026-12-09): refresh_saved emptied what the gallery knew of the
    library before reading it again, and an item asked for meanwhile (a page of `more`, a download that just ended) was told "not downloaded"."""
    from sourcerer import gallery
    key = (5, "k5")
    row = {"id": 1, "artist_id": 5, "remote_key": "k5", "sha256": "h", "path": __file__, "width": 1, "height": 1}
    g = gallery._Gallery.__new__(gallery._Gallery)
    g.__dict__.update(items={0: (types.SimpleNamespace(artist={"id": 5}), types.SimpleNamespace(remote_key="k5"))}, told={0: True}, saved={key: row}, asked={key})
    during = []

    def read(pairs, into=None):                 # the library read: what an item asked for right now would see
        during.append(g.saved.get(key))
        into[key] = row
    g._library, g.item = read, lambda n: {"saved": bool(g.saved.get(key))}
    changed = g.refresh_saved()
    check(during == [row] and changed == {} and g.saved[key] == row, "while the gallery reads the library again, a picture already known stays downloaded", (during, changed))


def login_gallery_checks():
    """A login made again closes the galleries that read a source of its site: their chips and kept pages are the old login's (the user, 2026-11-30: Patreon logged in
    again, the artist opened, and its chip still said \"refused access (403)\")."""
    from sourcerer import gallery, sources
    closed = []

    def fake(gid, *urls):
        return types.SimpleNamespace(id=gid, sources=[types.SimpleNamespace(row={"url": u}) for u in urls], close=lambda: closed.append(gid))
    mine, other = fake("lg-patreon", "https://www.patreon.com/artist_a", "https://bsky.app/profile/artist-a.test"), fake("lg-bsky", "https://bsky.app/profile/artist-b.test")
    with gallery._lock:
        gallery._galleries[mine.id] = mine
        gallery._galleries[other.id] = other
    try:
        key = sources.account_key("https://www.patreon.com/artist_a")
        n = gallery.close_for_login(key)
        check(key == "patreon" and n == 1 and closed == ["lg-patreon"] and "lg-patreon" not in gallery._galleries and "lg-bsky" in gallery._galleries,
              "a login made again closes the galleries that read its site and leaves the others", (key, n, closed))
    finally:
        with gallery._lock:
            gallery._galleries.pop("lg-patreon", None)
            gallery._galleries.pop("lg-bsky", None)


def fanbox_stop_checks():
    """v0.91 (the user's log of 2026-11-30: toxyz 131 posts "could not be read", 165 post.info requests all refused, then "gallery-dl stopped (exit 4)" and no word of Sourcerer's own
    lister): a creator whose posts gallery-dl cannot read yields NOTHING, so the walk never met a page between two posts to count the skipped ones at; it asked every post and the
    exit code of the finished gallery-dl was raised before `_unread` could ask for one post itself. A warn function can end the listing now (`_gdl.STOP`) and the walk goes on to `_unread`."""
    import threading
    from sourcerer import accounts, net, sync
    from sourcerer.sources import _gdl, pixivfanbox
    # 1. the listing: three refused posts end the process, whose exit code is then no failure; without a STOP it is one
    class Proc:
        def __init__(self, lines):
            self.stdout, self.stderr, self.ended, self.returncode = iter([]), iter(lines), threading.Event(), None

        def terminate(self):
            self.ended.set()

        kill = terminate

        def poll(self):
            return 0 if self.ended.is_set() else None

        def wait(self, timeout=None):
            return 4
    skips = [("[fanbox][warning] Skipping post %d (HttpError: '403 Forbidden' for 'https://api.fanbox.cc/post.info?postId=%d')" % (i, i)).encode() for i in range(5)]
    real_start = _gdl._start
    try:
        for stop, label in ((True, "a warn function that says STOP ends the listing: gallery-dl's exit code (the terminated process) is no failure"), (False, "without STOP the exit code is a failure, as ever")):
            proc, seen = Proc(skips), []
            _gdl._start = lambda command, trace=False, conf=None, proc=proc: proc
            def warn(line, seen=seen, stop=stop):
                seen.append(line)
                return _gdl.STOP if stop and len(seen) >= 3 else False
            try:
                list(_gdl._items("https://artist-a.fanbox.cc", "fanbox", {}, "{}", warn=warn))
                err = None
            except _gdl.Failed as e:
                err = e
            check((err is None) is stop and (proc.ended.is_set() or not stop), label, (err, len(seen)))
    finally:
        _gdl._start = real_start
    # 2. the walk: three skipped posts, the listing ends at the third, Sourcerer asks for one post itself and, answered, lists the creator itself
    asked = []

    def gen(*args, **kw):
        if False:
            yield []
        for i in range(40):
            asked.append(i)
            if kw["warn"]("[fanbox][warning] Skipping post %d (HttpError: '403 Forbidden' for 'https://api.fanbox.cc/post.info?postId=%d')" % (100 + i, 100 + i)) is _gdl.STOP:
                return
        raise _gdl.Failed("gallery-dl stopped (exit 4)")
    real = (_gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json)
    _gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json = gen, (lambda: True), (lambda key: True), (lambda *a, **k: None), (lambda url, params=None, headers=None: {"body": {}})
    net._state["paused"] = {}
    pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
    pixivfanbox._told.clear()
    try:
        walk, value, err = pixivfanbox._walk("https://artist-a.fanbox.cc", "artist-a", None, False), None, None
        try:
            while True:
                next(walk)
        except StopIteration as stop:
            value = stop.value
        except Exception as e:                                           # noqa: BLE001
            err = e
    finally:
        _gdl.items, _gdl.available, accounts.logged_in, sync.event, net.get_json = real
        pixivfanbox._verdict.update(stamp=None, at=0.0, text="", gdl=False)
    check(len(asked) == pixivfanbox.SKIP_LIMIT, "the listing stops at the third refused post (not after all of a creator's)", len(asked))
    check(value is None and isinstance(err, RuntimeError) and "lists the creator itself" in str(err) and not pixivfanbox._gdl_now(),
          "... and the refusal is looked into: Sourcerer's own request is answered, so the next look is its own listing again", (value, err))


def guard_checks():
    """v0.91, the user: "remove every hidden safety guard and put them only in Settings, so I decide how far I can push Sourcerer". Every guard (net.GUARDS) is a switch, off by default, and
    one that is off does nothing -- no rest stored, no limit read, no wait -- while a request the site refuses still fails by itself."""
    import json as _json
    from sourcerer import config, sync, follows
    from sourcerer.sources import _gdl
    client = server.app.test_client()
    keys = [g["key"] for g in net.GUARDS]
    check(config.DEFAULTS["day_limits"] == "0" and "guards" not in config.DEFAULTS and not net.clean_guards([]), "every guard is off by default, the daily limits included", config.DEFAULTS["day_limits"])
    try:
        state = client.put("/api/speed", json={"guards_all": False}).get_json()["speed"]
        check([g["key"] for g in state["guards"]] == keys and not any(g["on"] for g in state["guards"]) and _day_on(state) is False,
              "Settings: all guards are listed, with their text, and all off after 'All off'", [g["key"] for g in state["guards"] if g["on"]])
        check(all(g["label"] and g["hint"] for g in state["guards"]) and len(set(keys)) == len(keys), "every guard has a label and a hint")
        one = client.put("/api/speed", json={"guards": {"rests": True, "day_limits": True}}).get_json()["speed"]
        on = {g["key"] for g in one["guards"] if g["on"]}
        check(on == {"rests", "day_limits"} and _day_on(one) is True and db.get_setting("day_limits") == "1" and net.guard("rests") and not net.guard("down"),
              "a guard is switched on by itself (the daily limits through their own setting), the others stay off", on)
        check(client.put("/api/speed", json={"guards": {"nonsense": True}}).status_code == 400 and client.put("/api/speed", json={"guards": [1]}).status_code == 400,
              "an unknown guard and a wrong shape are refused")
        check(client.put("/api/speed", json={"guards_all": True}).get_json()["speed"]["guards"][3]["on"] and net.guard("hosts"), "'All on' switches every one")
        client.put("/api/speed", json={"guards_all": False})
        url = "https://forum.example/index.php"
        # rests: the one that is off stores nothing, and the request that met it still ends
        for why, guard_key in (("it asked Sourcerer to slow down", "rests"), ("it refused the login three times in a row", "refusals"), ("it answers 502 (Bad Gateway): it is %s" % net.DOWN_WORDS, "down"),
                               ("its rate-limit window is nearly used up", "windows"), ("today's 100 %s" % net.BUDGET_REST, "day_limits")):
            net._state["paused"] = {}
            got = net.pause(url, 3600, why)
            check(got is False and net.paused(url) is None and net._pause_guard(why) == guard_key, "a rest of '%s' is not made with its guard off" % guard_key, (got, net.paused(url)))
            client.put("/api/speed", json={"guards": {guard_key: True}})
            got = net.pause(url, 3600, why)
            check(got is True and net.paused(url) is not None, "... and is made with it on", (got, net.paused(url)))
            client.put("/api/speed", json={"guards": {guard_key: False}})
            check(net.paused(url) is None and not net._stored("paused"), "... and one that was running ends when the guard is switched off", net._stored("paused"))
        try:
            net.stop(url, 3600, "it asked Sourcerer to slow down", "forum.example asked Sourcerer to slow down; it rests for a while")
            text = ""
        except net.SlowDown as e:
            text = str(e)
        check("not resting" in text and net.paused(url) is None, "the request that met it ends, and says the site is not resting", text)
        # a site that is down: no breaker
        raised = False
        try:
            for _ in range(5):
                net.gateway(url, 502)
        except net.SlowDown:
            raised = True
        check(not raised and net.paused(url) is None, "502 answers in a row rest nobody with the guard off")
        client.put("/api/speed", json={"guards": {"down": True}})
        net._down.clear()
        try:
            for _ in range(3):
                net.gateway(url, 502)
        except net.SlowDown:
            raised = True
        check(raised, "... and the second one does with it on")
        client.put("/api/speed", json={"guards": {"down": False}})
        net._state["paused"].clear()
        # windows
        net._windows[("x", "UserMedia")] = (1, 50, time.time() + 600, time.time())
        check(net.window_wait("https://x.com/a") is None, "a nearly used window is not waited for with the guard off")
        client.put("/api/speed", json={"guards": {"windows": True}})
        check(net.window_wait("https://x.com/a") is not None, "... and is with it on")
        client.put("/api/speed", json={"guards": {"windows": False}})
        net._windows.clear()
        net.announce("https://x.com/i/api/graphql/abc/UserMedia", {"x-rate-limit-limit": "50", "x-rate-limit-remaining": "2", "x-rate-limit-reset": str(int(time.time()) + 600)}, "UserMedia")
        check(net.paused("https://x.com/i/api/graphql/abc/UserMedia") is None, "X is not rested before its window is empty with the guard off")
        net._windows.clear()
        # the careful lane
        net._state["unfriendly"] = {}
        net._unfriendly(url)
        check(not net._stored("unfriendly") and net._calm(url), "a word from a site puts it on the careful lane only with the guard on")
        client.put("/api/speed", json={"guards": {"careful": True}})
        net._unfriendly(url)
        check(net._stored("unfriendly") and not net._calm(url), "... and it does with it on")
        client.put("/api/speed", json={"guards": {"careful": False}})
        check(net._calm(url), "... and the lane is the chosen speed again when it is switched off")
        net._state["unfriendly"] = {}
        # touchy sites
        check(net._own("www.pixiv.net") == (99, 0), "pixiv keeps no limit of its own with the guard off")
        client.put("/api/speed", json={"guards": {"hosts": True}})
        check(net._own("www.pixiv.net") == (1, 1.5), "... and keeps it with the guard on")
        client.put("/api/speed", json={"guards": {"hosts": False}})
        # a login's lane
        def lane(host, login=True, bulk=False, token=False):
            polite = net._Polite("https://%s/x" % host, login="token" if token else login, bulk=bulk)
            with polite:
                pass
            return [v for k, v in net._hosts.items() if k[0] == host][-1]
        net._hosts.clear()
        loose = lane("lane-a.example")
        check(loose["limit"] == net.profile()["per_host"] and loose["limit"] > 1, "a login's pages go as many at once as any other site's with the guard off", loose["limit"])
        client.put("/api/speed", json={"guards": {"lane": True}})
        net._hosts.clear()
        check(lane("lane-b.example")["limit"] == 1, "... and one at a time with it on")
        client.put("/api/speed", json={"guards": {"lane": False}})
        # gallery-dl: no pause between pages, no abort at the window
        conf = _json.loads(_gdl._config("x", {"sleep-request": "2.0-4.0", "ratelimit": "abort", "locked": "abort"}).read_text())
        check(conf["extractor"]["x"]["sleep-request"] == 0 and conf["extractor"]["x"]["ratelimit"] == "wait" and conf["extractor"]["x"]["locked"] == "abort", "gallery-dl waits for nothing and asks on with the guards off", conf)
        client.put("/api/speed", json={"guards": {"gdl_sleep": True, "windows": True}})
        conf = _json.loads(_gdl._config(None, {"sleep-request": "2.0-4.0", "ratelimit": "abort"}).read_text())
        check(conf["extractor"]["sleep-request"] == "2.0-4.0" and conf["extractor"]["ratelimit"] == "abort", "... and as before with them on", conf)
        client.put("/api/speed", json={"guards": {"gdl_sleep": False, "windows": False}})
        # an artist opened on its own is read live; the saved posts stand in only with the guard on
        db.set_setting("refresh_hours", "8")
        check(gallery.fresh_for(False, False) == 0 and gallery.fresh_for(True, True) == 0, "an artist you open, and All artists, are always read live with the guard off (no hours to wait)", gallery.fresh_for(False, False))
        client.put("/api/speed", json={"guards": {"reuse": True}})
        check(gallery.fresh_for(False, False) == 8 * 3600 and gallery.fresh_for(True, True) == gallery.FRESH_LOGIN, "... and shown from its saved posts for Automatic refresh's hours with it on", gallery.fresh_for(False, False))
        db.set_setting("refresh_hours", "0")
        check(gallery.fresh_artist() == float("inf"), "... for as long as there is a snapshot when Automatic refresh is off", gallery.fresh_artist())
        db.set_setting("refresh_hours", "8")
        client.put("/api/speed", json={"guards": {"reuse": False}})
        # the follow lists follow the same hours
        spans = [follows._between() / 3600 for _ in range(200)]
        check(all(0.85 * 8 - 1e-9 <= h <= 1.2 * 8 + 1e-9 for h in spans) and len({round(h, 3) for h in spans}) > 50, "the follow lists are looked at in Automatic refresh's hours, never on a clock", (min(spans), max(spans)))
        db.set_setting("refresh_hours", "0")
        spans = [follows._between() / 3600 for _ in range(50)]
        check(all(10 <= h <= 14 for h in spans), "... and every ten to fourteen hours when it is off", (min(spans), max(spans)))
        db.set_setting("refresh_hours", "8")
        # a sweep and a first sync
        todo = [("s", "site", "m%d" % i) for i in range(sync.SWEEP_FILES + 50)]
        got = sync._hold_rest({"id": 1, "name": "A"}, todo, {})
        check(len(got[0]) == len(todo) and not got[1], "a sweep downloads everything with the guard off", (len(got[0]), len(got[1])))
        site = types.SimpleNamespace(MAX_NEW=500)
        check(sync._cap(site) == 0, "a first sync takes the whole history with the guard off")
        client.put("/api/speed", json={"guards": {"chunks": True}})
        check(sync._cap(site) == 500, "... and a part of it with the guard on")
        client.put("/api/speed", json={"guards": {"chunks": False}})
        # the follow lists' minimum between two looks
        started = []
        real = (follows._look_one, follows.keys, follows._say_skipped, follows._site, db.get_setting)
        follows._look_one = lambda key, *a, **k: started.append(key)
        follows.keys = lambda: ["x"]
        follows._say_skipped = lambda only: None
        follows._site = lambda key: types.SimpleNamespace(FOLLOWS_HOURS=23, LABEL="X")
        stamps = {"import_follows": "1", "follows_seen:x": "5", "follows_at:x": str(time.time())}
        db.get_setting = lambda key, default=None: stamps.get(key, real[4](key, default))
        try:
            follows.look()
            held = list(started)
            started.clear()
            client.put("/api/speed", json={"guards": {"follow_gap": True}})
            net.apply_settings()
            follows.look()
            held_on = list(started)
        finally:
            follows._look_one, follows.keys, follows._say_skipped, follows._site, db.get_setting = real
        check(held == ["x"] and held_on == [], "a follow list is asked again at once with the guard off, and left alone for its hours with it on", (held, held_on))
        client.put("/api/speed", json={"guards": {"follow_gap": False}})
    finally:
        client.put("/api/speed", json={"guards_all": True})
        net._state["paused"].clear()
        net._hosts.clear()
        net._windows.clear()


def social_checks():
    """Follow, react and search as the user's login (social.py) against made-up Mastodon, Misskey and Bluesky answers: which server is
    asked, what is sent, and that a read-only login is asked to log in again."""
    from sourcerer import accounts, social
    from sourcerer.sources import LoginRequired, bluesky, misskey
    import requests
    sent = []
    logins = {"mastodon:my.social": {"token": "t1", "user": "@me@my.social"}, "misskey:misskey.io": {"token": "t2", "user": "@me@misskey.io"},
              "bluesky": {"did": "did:plc:me", "user": "@me.bsky.social", "pds": "https://pds.test", "access": "a", "refresh": "r", "access_until": 9e12}}
    st = {"mastodon_fav": False, "follows": set(), "reaction": "", "bsky_like": ""}

    def get_json(url, params=None, headers=None):
        sent.append(("GET", url, dict(params or {})))
        if "accounts/lookup" in url:
            return {"id": "77"}
        if "accounts/relationships" in url:
            return [{"id": "77", "following": "77" in st["follows"]}]
        if "/api/v1/statuses/" in url:
            return {"id": url.rsplit("/", 1)[1], "favourited": st["mastodon_fav"], "favourites_count": 3}
        if "/api/v2/search" in url:
            if (params or {}).get("type") == "statuses":
                return {"statuses": [{"id": "900", "favourited": st["mastodon_fav"], "favourites_count": 3}]}
            return {"accounts": [{"id": "77", "url": "https://art.social/@artist", "display_name": "Artist", "acct": "artist@art.social"}]}
        if "getProfile" in url:
            return {"did": "did:plc:artist", "viewer": {"following": "at://did:plc:me/app.bsky.graph.follow/f1"} if "bsky" in st["follows"] else {}}
        if "getPosts" in url:
            return {"posts": [{"uri": "at://did:plc:artist/app.bsky.feed.post/p1", "cid": "c1", "likeCount": 5,
                               "viewer": {"like": st["bsky_like"]} if st["bsky_like"] else {}}]}
        if "searchActors" in url:
            return {"actors": [{"handle": "artist.bsky.social", "displayName": "Artist"}]}
        raise AssertionError(url)

    def post_json(url, data=None, json=None, headers=None):
        sent.append(("POST", url, dict(data or json or {})))
        if url.endswith("/accounts/77/follow"):
            st["follows"].add("77")
            return {"following": True}
        if url.endswith("/accounts/77/unfollow"):
            st["follows"].discard("77")
            return {"following": False}
        if url.endswith("/favourite"):
            if headers and headers.get("Authorization") == "Bearer readonly":
                r = requests.Response(); r.status_code = 403
                raise requests.HTTPError(response=r)
            st["mastodon_fav"] = True
            return {"id": "900", "favourited": True, "favourites_count": 4}
        if "misskey.io/api/users/show" in url:
            return {"id": "m77"}
        if "misskey.io/api/users/relation" in url:
            return [{"isFollowing": "m77" in st["follows"]}]
        if "misskey.io/api/following/create" in url:
            st["follows"].add("m77")
            return {}
        if "misskey.io/api/notes/show" in url:
            return {"id": "n1", "reactions": {"❤": 2}, "myReaction": st["reaction"] or None}
        if "misskey.io/api/ap/show" in url:
            return {"type": "Note", "object": {"id": "n1", "reactions": {}, "myReaction": st["reaction"] or None}}
        if "misskey.io/api/notes/reactions/create" in url:
            st["reaction"] = json["reaction"]
            return {}
        if "misskey.io/api/notes/reactions/delete" in url:
            st["reaction"] = ""
            return {}
        if "createRecord" in url:
            if json["collection"] == "app.bsky.feed.like":
                st["bsky_like"] = "at://did:plc:me/app.bsky.feed.like/l1"
            else:
                st["follows"].add("bsky")
            return {"uri": "x"}
        if "deleteRecord" in url:
            return {}
        raise AssertionError(url)

    real = (net.get_json, net.post_json, accounts.secrets, accounts.load, accounts.accounts, accounts.logged_in)
    net.get_json, net.post_json = get_json, post_json
    accounts.secrets = accounts.load = lambda key: logins.get(key)
    accounts.logged_in = lambda key: key in logins
    accounts.accounts = lambda: [{"key": k, "logged_in": True} for k in logins]
    try:
        rel = social.follow("https://art.social/@artist", True)
        check(rel["following"] and any(u == "https://my.social/api/v1/accounts/77/follow" for _m, u, _p in sent)
              and any(p.get("acct") == "artist@art.social" for _m, _u, p in sent),
              "Mastodon: an artist on another server is followed through the login's own server, by its id there", sent[-3:])
        check(social.relation("https://art.social/@artist")["following"], "... and the relation says so")
        sent.clear()
        got = social.react("https://art.social/@artist/123", "like", True)
        check(got[0]["on"] and got[0]["count"] == 4 and any("/api/v2/search" in u for _m, u, _p in sent) and any(u.endswith("/statuses/900/favourite") for _m, u, _p in sent),
              "Mastodon: a post of another server is found on the login's server and favourited there", sent)
        logins["mastodon:my.social"]["token"] = "readonly"
        try:
            social.react("https://art.social/@artist/123", "like", True)
            check(False, "a read-only Mastodon login is asked to log in again")
        except LoginRequired as e:
            check("again" in str(e), "a read-only Mastodon login is asked to log in again", e)
        logins["mastodon:my.social"]["token"] = "t1"
        check(misskey.follow("https://misskey.io/@artist", True)["following"], "Misskey: follow through the login")
        got = social.react("https://misskey.io/notes/n1", "👍", True, "misskey")
        check(st["reaction"] == "👍" and any(r["id"] == "👍" and r["on"] for r in got), "Misskey: an emoji reaction is given", got)
        got = social.react("https://misskey.io/notes/n1", "❤", True, "misskey")
        check(st["reaction"] == "❤", "... and another one replaces it (one reaction per note)")
        social.react("https://misskey.io/notes/n1", "❤", False, "misskey")
        check(st["reaction"] == "", "... and is taken back")
        bluesky._remembered = lambda kind, key, ask, ttl=3600: ask()
        rel = social.follow("https://bsky.app/profile/artist.bsky.social", True)
        check(rel["following"] and "bsky" in st["follows"], "Bluesky: a follow is a record in the login's repository")
        got = social.react("https://bsky.app/profile/did:plc:artist/post/p1", "like", True)
        check(got[0]["on"] and got[0]["count"] == 6, "Bluesky: a like is a record, and the count says it at once", got)
        sent.clear()
        social.react("https://bsky.app/profile/did:plc:artist/post/p1", "like", False)
        check(any("deleteRecord" in u and p.get("rkey") == "l1" for _m, u, p in sent), "... and unliking deletes that record", sent)
        found = social.search("artist")
        check({f["site"] for f in found} >= {"Mastodon", "Bluesky"}, "the search asks every site with a login", found)
        check(all(isinstance(f.get("following"), bool) for f in found) and any(f["following"] for f in found if f["site"] == "Mastodon"),
              "... and says whom the login follows already (the page offered Follow for everyone)", found)
        for what, call in (("a cookie site without its login", lambda: social.follow("https://www.pixiv.net/users/1", True)), ("Patreon", lambda: social.follow("https://www.patreon.com/artist", True)),
                           ("a reaction on pixiv", lambda: social.react("https://www.pixiv.net/artworks/1", "like", True, "pixiv"))):
            try:
                call()
                check(False, "%s: nothing is sent" % what)
            except social.Unsupported as e:
                check(not any("pixiv" in u or "patreon" in u for _m, u, _p in sent), "%s: nothing is sent, and it says so" % what, (str(e), sent[-1]))
    finally:
        net.get_json, net.post_json, accounts.secrets, accounts.load, accounts.accounts, accounts.logged_in = real


def cookie_follow_checks():
    """v1.133, the user: every artist can be followed from here. pixiv, pixivFanbox and X through the browser's login: one click, one write, the request the site's own page sends, with
    the token that page carries; what the site says against it is passed on."""
    from types import SimpleNamespace
    from unittest import mock
    import requests
    from sourcerer import accounts, gdl_run, social
    from sourcerer.sources import _gdl, pixiv, pixivfanbox, x
    sent, answer = [], {"pixiv": [], "fanbox": None}

    def post(url, data=None, json=None, headers=None):
        sent.append((url, data or json, {k.lower(): v for k, v in headers.items()}))
        if answer["fanbox"] and "fanbox" in url:
            resp = requests.Response()
            resp.status_code, resp._content, resp.url = 400, answer["fanbox"], url
            raise requests.HTTPError(response=resp)
        return {"user_id": "12"} if "rpc_group" in url else answer["pixiv"]

    def text(url, params=None, headers=None):
        return (r'<script>{\"api\":{\"token\":\"%s\"}}</script>' % ("ab" * 16) if "pixiv.net" in url else "<meta content='{&quot;csrfToken&quot;:&quot;%s&quot;}'>" % ("cd" * 16)), url
    with mock.patch.object(accounts, "logged_in", lambda key: key in ("pixiv", "pixivfanbox", "x")), \
            mock.patch.object(accounts, "accounts", lambda: [{"key": k, "logged_in": True} for k in ("pixiv", "pixivfanbox", "x", "patreon")]), mock.patch.object(net, "post_json", post), mock.patch.object(net, "get_text", text), \
            mock.patch.object(net, "get_json", lambda url, params=None, headers=None: {"body": {"user": {"userId": "34"}}}):
        url = "https://www.pixiv.net/users/12"
        with db.connect() as con:
            con.execute("INSERT INTO followed (url, login) VALUES (?, 'pixiv')", (url,))
        check(not social.supported(url) and social.supported("https://bsky.app/profile/a.bsky.social") and social.followable() == {"pixiv", "pixivfanbox", "x"}, "a cookie login can follow, but is never asked whether it does", social.followable())
        check(not social.follow(url, False)["following"] and sent[-1][0].endswith("/rpc_group_setting.php") and sent[-1][1] == {"mode": "del", "type": "bookuser", "id": "12"}, "pixiv: unfollowed", sent[-1])
        with db.connect() as con:
            check(not con.execute("SELECT 1 FROM followed WHERE url = ?", (url,)).fetchone(), "... and it is off the follow list's rows")
        check(social.follow(url, True)["following"] and sent[-1][1]["user_id"] == "12" and sent[-1][1]["mode"] == "add" and sent[-1][2]["x-csrf-token"] == "ab" * 16,
              "pixiv: followed, with the token its page carries", sent[-1])
        answer["pixiv"] = {"error": True}
        try:
            social.follow("https://www.pixiv.net/users/14", True)
            check(False, "pixiv: an answer that is no yes is an error")
        except RuntimeError:
            check(True, "pixiv: an answer that is no yes is an error")
        check(social.follow("https://artist.fanbox.cc", True)["following"] and sent[-1][0].endswith("/follow.create") and sent[-1][1] == {"creatorUserId": "34"} and sent[-1][2]["x-csrf-token"] == "cd" * 16,
              "pixivFanbox: followed by the creator's user id, with the token its page carries", sent[-1])
        answer["fanbox"] = b'{"error": "follow_failure", "body": {"type": "already_followed"}}'
        check(social.follow("https://artist.fanbox.cc", True)["following"], "... followed already is no error")
        try:
            social.follow("https://artist.fanbox.cc", False)
            check(False, "... any other refusal is")
        except requests.HTTPError:
            check(True, "... any other refusal is")
        runs = []

        def info(url, section, options, **kw):
            runs.append((url, options.get("retries"), kw))
            return [[2, {"id": 99}]]
        with mock.patch.object(_gdl, "available", lambda: True), mock.patch.object(_gdl, "info", info), mock.patch.object(accounts, "jar", lambda *a, **k: {}):
            check(social.follow("https://x.com/some_artist", True)["following"] and runs[-1] == ("https://x.com/some_artist/info", 0, {"verbose": "follow", "site": "https://x.com"}),
                  "X: gallery-dl's client follows after it read the profile, once", runs)
        net.pause("https://x.com", 600, "test")
        try:
            social.follow("https://x.com/some_artist", False)
            check(False, "a site that rests is not written to")
        except net.SlowDown:
            check(len(runs) == 1, "a site that rests is not written to")
        finally:
            net._state["paused"].clear()
    # the request itself, on gallery-dl's own classes: a gallery-dl that moved them fails here, not at a user's click
    from gallery_dl.extractor import twitter
    plain, asks = twitter.TwitterInfoExtractor.items, []

    class Stop(Exception):
        pass
    me = SimpleNamespace(api=SimpleNamespace(headers={"x-csrf-token": "t", "content-type": "application/json"}, _transaction_id=lambda url, method: asks.append(method)), exc=SimpleNamespace(AbortExtraction=Stop),
                         request=lambda url, **kw: asks.append((url, kw)) or SimpleNamespace(status_code=me.code, reason="Forbidden", json=lambda: me.said), code=200, said={"id": 99})
    try:
        twitter.TwitterInfoExtractor.items = lambda self: iter(((2, "", {"id": 99}),))
        gdl_run.follow(True)
        check([m[-1]["id"] for m in twitter.TwitterInfoExtractor.items(me)] == [99] and asks[0] == "POST" and asks[1][0].endswith("/1.1/friendships/create.json") and asks[1][1]["data"]["user_id"] == "99"
              and asks[1][1]["headers"]["content-type"] == "application/x-www-form-urlencoded" and asks[1][1]["headers"]["x-csrf-token"] == "t", "X: the follow goes out with the client's own headers", asks)
        me.code, me.said = 403, {"errors": [{"code": 161, "message": "You are unable to follow more people at this time."}]}
        try:
            twitter.TwitterInfoExtractor.items(me)
            check(False, "X: a refusal ends the run with X's words")
        except Stop as e:
            check("unable to follow more people" in str(e), "X: a refusal ends the run with X's words", e)
        me.said = {"errors": [{"code": 160, "message": "You've already requested to follow."}]}
        check(list(twitter.TwitterInfoExtractor.items(me)), "X: asked to follow already is no error")
        check(callable(twitter.TwitterAPI._transaction_id), "gallery-dl's X client still has what the follow uses")
    finally:
        twitter.TwitterInfoExtractor.items = plain
        with db.connect() as con:
            con.execute("DELETE FROM followed WHERE url LIKE 'https://www.pixiv.net/users/1%'")


def instagram_checks():
    """Instagram through a made-up gallery-dl listing: an account's address is told from a post's, the login is required, a pinned post that is
    older than the rest goes to the end of the walk (a complete source's early stop must not end on it), a stream-only clip is left out."""
    from sourcerer import accounts
    from sourcerer.sources import LoginRequired, _gdl, instagram, site_for
    check(site_for("https://www.instagram.com/artist.name/") is instagram and site_for("https://www.instagram.com/p/ABC123/") is None
          and site_for("https://www.instagram.com/reel/ABC/") is None, "Instagram: an account's address is one, a post's or a clip's is not")
    check(instagram.normalize("https://instagram.com/Artist_1/reels/?igsh=x") == "https://www.instagram.com/Artist_1/", "... and is normalised to the account")
    real = (_gdl.items, _gdl.available, accounts.logged_in, accounts.jar)
    asked = []

    def items(url, section, options, fields, **kw):
        asked.append((url, section, options.get("sleep-request"), kw.get("site")))
        f = lambda media, date, pinned=(), url=None: {"url": url or "https://scontent.cdninstagram.com/%s.jpg" % media, "media": media, "post": "P" + media,
                                                       "num": 1, "ext": "jpg", "name": media, "date": date, "post_url": "", "w": 1080, "h": 1350, "pinned": list(pinned), "video": None}
        yield [f("1", "2025-01-01T00:00:00Z", [5]), f("2", "2026-11-30T00:00:00Z", [5]), f("3", "2026-11-29T00:00:00Z"), f("4", "2026-11-28T00:00:00Z", url="ytdl:x")]
        yield [f("5", "2026-11-01T00:00:00Z")]
    _gdl.items, _gdl.available, accounts.jar = items, lambda: True, lambda key, fresh=False: {}
    try:
        accounts.logged_in = lambda key: False
        try:
            next(instagram.pages("https://www.instagram.com/artist/"))
            check(False, "Instagram without a login asks for one")
        except LoginRequired:
            check(True, "Instagram without a login asks for one, and asks Instagram nothing")
        check(not asked, "... (nothing was listed)", asked)
        accounts.logged_in = lambda key: key == "instagram"
        order = [m.remote_key for page in instagram.pages("https://www.instagram.com/artist/") for m in page]
        check(order == ["instagram:2", "instagram:3", "instagram:5", "instagram:1"],
              "a pinned post newer than the rest stays first, an older one goes to the end, a stream-only clip is left out", order)
        check(asked[-1][0] == "https://www.instagram.com/artist/posts/" and asked[-1][1] == "instagram" and asked[-1][3] == instagram.HOME
              and asked[-1][2] == instagram.OPTIONS["sleep-request"], "the account's posts are listed at gallery-dl's own slow pace, counted against the day", asked[-1])
        # The grid stayed empty while the viewer showed the post (the user, v0.100): no grid picture, and the CDN refuses another site's page.
        clip = "https://scontent.cdninstagram.com/c.mp4"
        pic, vid = instagram._media({"url": "https://scontent.cdninstagram.com/p.jpg", "media": "7", "ext": "jpg", "still": "https://scontent.cdninstagram.com/p.jpg"}), \
            instagram._media({"url": clip, "video": clip, "media": "8", "ext": "mp4", "still": "https://scontent.cdninstagram.com/c.jpg"})
        check(pic.preview_headers == {} and vid.preview_headers == {}, "every Instagram picture goes through Sourcerer, not straight from the CDN")
        check(not gallery._no_still(pic) and pic.thumb == "", "... a picture's grid picture is made from the original, in memory")
        check(vid.video and vid.thumb == "https://scontent.cdninstagram.com/c.jpg" and not gallery._no_still(vid), "... and a clip shows its still", vid)
        check("display_url" in instagram.FIELDS["still"], "gallery-dl hands out the clip's still as display_url")
        check(instagram.OPTIONS["videos"] == "merged", "a clip is asked for as its own mp4, not as a DASH stream (\"ytdl:\") that is left out")
        with db.connect() as con:
            check(con.execute("SELECT 1 FROM settings WHERE key = 'instagram_thumbs_v1'").fetchone(), "Instagram's old snapshots (no grid picture) were dropped once")
        # Instagram sends a session it does not take to its front page: gallery-dl says "HTTP redirect to home page" -- a login matter, not a plain error
        def home():
            raise _gdl.Failed("AbortExtraction: HTTP redirect to home page (https://www.instagram.com/)")
        try:
            instagram._run(home)
            raised = None
        except Exception as e:
            raised = e
        check(isinstance(raised, LoginRequired) and not net.paused(instagram.HOME), "a redirect to Instagram's front page asks for a login, and the site does not rest", repr(raised))
        # The follow list (the user, 2026-12-03: "logged in, but no card and no follower read" -- there was no `following` at all)
        from sourcerer import follows
        check(follows._site("instagram") is instagram and callable(getattr(instagram, "following", None)), "Instagram has a list of followed accounts")
        check(follows.handle_text("https://www.instagram.com/artist.name/") == "artist.name", "an Instagram name with a dot is the whole name, not the part before it")
        info_real, spend_real, read = _gdl.info, net.spend, []
        user = lambda name, full="": [6, "https://www.instagram.com/" + name, {"username": name, "full_name": full, "profile_pic_url": "https://scontent.cdninstagram.com/%s.jpg" % name}]
        _gdl.info = lambda url, section, options, *a: read.append((url, section, options.get("cookies"), a)) or [
            user("artist.one", "Artist One"), user("artist_two"), user("artist.one"), user("p"), [6, "x", "nothing"]]
        net.spend = lambda *a, **k: None
        accounts.jar = lambda key, fresh=False: {"sessionid": "s", "ds_user_id": "4711"}
        try:
            got = list(instagram.following("instagram"))
        finally:
            _gdl.info, net.spend = info_real, spend_real
        check(read and read[0][0] == "https://www.instagram.com/id:4711/following/" and read[0][1] == "instagram" and read[0][2] == {"sessionid": "s", "ds_user_id": "4711"},
              "the list is the login's own (its ds_user_id), read by gallery-dl with the login", read)
        check(read[0][3][-1] == instagram.HOME, "... and gallery-dl's requests are counted from its log against Instagram's day, a read that fails half way too", read[0][3])
        accs = got[0][1][0] if got and got[0][1] else []
        check([a["url"] for a in accs] == ["https://www.instagram.com/artist.one/", "https://www.instagram.com/artist_two/"] and accs[0]["name"] == "Artist One"
              and accs[1]["name"] == "artist_two" and accs[0]["avatar"].endswith("artist.one.jpg"),
              "every followed account once, with its name (the account name where none is shown) and picture; a reserved address is none", accs)
        accounts.jar = lambda key, fresh=False: {"sessionid": "s"}
        get_real = net.get_text
        net.get_text = lambda url, **k: ('{"viewerId":"815"}', url)
        _gdl.info = lambda url, section, options, *a: read.append((url,)) or []
        try:
            list(instagram.following("instagram"))
        finally:
            _gdl.info, net.get_text = info_real, get_real
        check(read[-1][0] == "https://www.instagram.com/id:815/following/", "... without a ds_user_id cookie the front page names the viewer", read[-1])
    finally:
        _gdl.items, _gdl.available, accounts.logged_in, accounts.jar = real


def twin_checks():
    """Cards of one artist join by themselves only on what is sure (v0.103; the user: "Artistqz" on pixiv and "Artistyqz" @artistqz412 on X stayed apart,
    and a same-named stranger's account was joined now and then): a profile's own link, X's website field, an account name of six letters or more;
    a name in common, a name that is the other's account name or names a letter apart join only when the cards wear the same picture or a bio
    names the other -- never against a pair marked "not the same", never by a picture three cards of different names wear (a site's default).
    The name without its digits (@name, @name_77) is sure, whatever the display names say."""
    from sourcerer import avatars, follows, imaging, sync
    from sourcerer.sources import x
    check(follows.near("artistqz", "artistyqz") and follows.near("artistyqz", "artistqz") and follows.near("artsy", "artys"), "names a letter apart are near (one more, a swap)")
    check(not follows.near("mochi", "mochi") and not follows.near("abcd", "abce") and not follows.near("artistqz", "artistyqzi") and not follows.near("12345", "12346")
          and not follows.near("ねこまんま", "ねこまんが"), "... not the same name, a short one, two letters apart, a number or a CJK name")
    got = x._followed([(6, "u", {"core": {"screen_name": "artistqz412", "name": "Artistyqz"},
                                 "legacy": {"url": "https://t.co/x", "entities": {"url": {"urls": [{"expanded_url": "https://www.pixiv.net/en/users/555"}]}}}})])
    check(got and got[0].get("links") == ["https://www.pixiv.net/users/555"] and not got[0].get("mentions"),
          "X: the website field of a followed account is a link the profile declares, not a bio's mention", got)
    check(x._website({"url": "https://bsky.app/profile/artistyqz.bsky.social"}) == ["https://bsky.app/profile/artistyqz.bsky.social"], "X: gallery-dl's `url` of a profile counts too")
    check(imaging.picture_hash(jpeg((40, 40, 40), (64, 64))) is None, "a plain picture has no hash: it would look like every other")
    H1, H1b, H2, H5, H6 = "a5a5a5a5a5a5a5a5", "a5a5a5a5a5a5a5a6", "5a5a5a5a5a5a5a5a", "c3c3c3c3c3c3c3c3", "3c3c3c3c3c3c3c3c"
    made = []

    def card(name, url, alias=None, pic=None, mentions=None, listed=1):
        with db.connect() as con:
            aid = con.execute("INSERT INTO artists (name, listed, avatar_hash) VALUES (?, ?, ?)", (name, listed, pic)).lastrowid
            con.execute("INSERT INTO sources (artist_id, url, kind, alias, mentions) VALUES (?, ?, ?, ?, ?)",
                        (aid, url, follows.sources.kind_of(url), alias, json.dumps(mentions) if mentions else None))
        made.append(aid)
        return aid

    def card_of(url):
        with db.connect() as con:
            r = con.execute("SELECT artist_id FROM sources WHERE url = ?", (url,)).fetchone()
        return r and r[0]
    with db.connect() as con:          # combine walks every listed card: the other checks' must not join (or be joined by) these
        others = [r[0] for r in con.execute("SELECT id FROM artists WHERE listed = 1")]
        con.execute("UPDATE artists SET listed = 0 WHERE listed = 1")
    try:
        fox = card("Artistqz", "https://www.pixiv.net/users/990001", "Artistqz", H1)
        card("artistqz412", "https://x.com/artistqz412", "Artistyqz", H1b)
        moc = card("Twinmochi", "https://www.pixiv.net/users/990002", "Twinmochi", "0ff00ff00ff00ff0")
        card("twinmochi_x", "https://x.com/twinmochi_x", "Twinmochi", H2)
        lon = card("longhandle", "https://bsky.app/profile/longhandle.bsky.social", "Somebody")
        card("longhandle", "https://x.com/longhandle", "Somebody Else")
        sor = card("Sorasketcher", "https://www.pixiv.net/users/990003", "Sorasketcher", mentions=["https://x.com/sorasketchy"])
        card("sorasketchy", "https://x.com/sorasketchy", "Sorasketcher")
        kum = card("Kumokumoz", "https://www.pixiv.net/users/990004", "Kumokumoz", "6969696969696969")
        kx = card("kumokumoz_x", "https://x.com/kumokumoz_x", "Kumokumoz", "6969696969696969")
        with db.connect() as con:
            con.execute("INSERT INTO apart (a, b) VALUES (?, ?)", (min(kum, kx), max(kum, kx)))
        gli = card("Glimmerax", "https://www.pixiv.net/users/990005", "Glimmerax", H5)
        card("glimmerax_x", "https://x.com/glimmerax_x", "Glimmerax", H5)
        card("anotherone", "https://bsky.app/profile/anotherone.bsky.social", "Another", H5)
        quill = card("Starquillz", "https://www.pixiv.net/users/990006", "Starquillz", H6)
        card("sqart_z", "https://x.com/sqart_z", "Starquillz", H6)
        card("quillartz", "https://bsky.app/profile/quillartz.bsky.social", "Starquillzy", H6)
        ink = card("inkwhiskq", "https://x.com/inkwhiskq", "Inkwhiskq")
        card("inkwhiskq_77", "https://mastodon.social/@inkwhiskq_77", "Inkwhiskq")
        follows.combine(fetch=True)
        check(card_of("https://x.com/artistqz412") != fox, "combine(fetch=True) only looks at the pictures, it merges nothing")
        follows.combine()
        check(card_of("https://x.com/artistqz412") == fox, "Artistqz (pixiv) and Artistyqz (@artistqz412, X) are one card: names a letter apart, one picture")
        check(card_of("https://x.com/sqart_z") == quill and card_of("https://bsky.app/profile/quillartz.bsky.social") == quill,
              "one artist on three sites wearing one picture is one card: a picture three cards wear is a default only when their names differ")
        check(card_of("https://mastodon.social/@inkwhiskq_77") == ink, "@inkwhiskq and @inkwhiskq_77 are one card by the name without its digits, also when the display names agree")
        check(card_of("https://x.com/twinmochi_x") != moc, "the same display name with another picture is not joined by itself")
        check(card_of("https://x.com/longhandle") == lon, "the same account name of six letters or more joins without a picture")
        check(card_of("https://x.com/sorasketchy") == sor, "a bio that names the other account confirms the same name")
        check(card_of("https://x.com/kumokumoz_x") != kum, "a pair marked 'not the same' is never joined, whatever the picture says")
        check(card_of("https://x.com/glimmerax_x") != gli, "a picture three cards wear is nobody's: the same name alone stays apart")
        tw = follows._Twins()
        check(tw.find("Twinmochi", {"bluesky"}, "https://bsky.app/profile/someoneelse.bsky.social") is None,
              "a new follow whose display name only matches gets a card of its own (combine decides with the pictures)")
        check(tw.find("Whoever", {"bluesky"}, "https://bsky.app/profile/sorasketchy.bsky.social") == sor,
              "... and one whose account name is sure joins at once")
        check(tw.find("Inkwhiskq", {"bluesky"}, "https://bsky.app/profile/inkwhiskq7.bsky.social") == ink,
              "... and so does @name7 by the name without its digits, though its display name only says 'maybe'")
        tw = follows._Twins(1)
        tw._picture(sor)
        check(tw.asks == 1, "a card with no picture to fetch costs combine none of its requests")
        aid = made[0]
        url = "https://example.invalid/pic.jpg"
        avatars.store(aid, url, _pattern_jpeg())
        with db.connect() as con:
            h = con.execute("SELECT avatar_hash FROM artists WHERE id = ?", (aid,)).fetchone()[0]
            check(h and len(h) == 16, "a kept profile picture gets its hash with the file", h)
            con.execute("UPDATE artists SET avatar_url = ?, avatar_hash = NULL WHERE id = ?", (url, aid))
        check(avatars.fingerprint(aid) == (h, False), "a kept file without its hash yet is hashed from the file, no request")
        sync._set_avatar(aid, url)
        check(avatars.fingerprint(aid, ask=False) == (h, False), "the same address keeps the hash")
        sync._set_avatar(aid, "https://example.invalid/new.jpg")
        net._public[("example.invalid", 443)] = (False, float("inf"))  # (refused before any request)
        check(avatars.fingerprint(aid) == (None, True) and avatars.fingerprint(aid) == (None, False),
              "a new address drops the old hash, and one that gave no picture is not asked again")
        avatars.forget(aid)
        with db.connect() as con:
            check(con.execute("SELECT avatar_hash FROM artists WHERE id = ?", (aid,)).fetchone()[0] is None, "... and loses it with the file")
    finally:
        for aid in made:
            avatars.drop(aid)                                   # (before the row: the card's name finds its file)
            with db.connect() as con:
                con.execute("DELETE FROM artists WHERE id = ?", (aid,))
        with db.connect() as con:
            con.executemany("UPDATE artists SET listed = 1 WHERE id = ?", [(i,) for i in others])


def _pattern_jpeg():
    img = Image.new("RGB", (128, 128))
    img.putdata([((x * 7) % 256, (y * 13) % 256, ((x ^ y) * 5) % 256) for y in range(128) for x in range(128)])
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def login_choices_checks():
    """Add account offers a list for Mastodon, Misskey and XenForo as for a booru: the servers and forums the cards read first (a forum with its
    folder, a known server by its name), then well-known servers -- never one that has a row already."""
    with db.connect() as con:
        aid = con.execute("INSERT INTO artists (name) VALUES ('Login choices')").lastrowid
        for url in ("https://baraag.net/@choice", "https://forum.choice.example/community/media/users/choice.12/", "https://misskey.io/@choice"):
            con.execute("INSERT INTO sources (artist_id, url, kind) VALUES (?, ?, 'x')", (aid, url))
    try:
        got = server._login_choices(set())
        masto = {x["value"]: x for x in got["mastodon"]}
        check(masto.get("baraag.net", {}).get("mine") and masto["baraag.net"]["name"] == "Baraag (baraag.net)" and got["mastodon"][0]["value"] == "baraag.net",
              "a card's Mastodon server comes first, by its known name", got["mastodon"][:2])
        check("pawoo.net" in masto and not masto["pawoo.net"]["mine"], "well-known servers are offered too", sorted(masto))
        check(any(x["value"] == "https://forum.choice.example/community" and x["mine"] for x in got["xenforo"]),
              "a card's forum is offered with its folder", got["xenforo"])
        check(any(x["value"] == "misskey.io" and x["mine"] for x in got["misskey"]), "a card's Misskey server is offered", got["misskey"][:2])
        got = server._login_choices({"mastodon:baraag.net", "xenforo:forum.choice.example"})
        check(all(x["value"] != "baraag.net" for x in got["mastodon"]) and not any("choice" in x["value"] for x in got["xenforo"]),
              "a server or forum with a login already is not offered again", (got["mastodon"][:2], got["xenforo"]))
    finally:
        with db.connect() as con:
            con.execute("DELETE FROM artists WHERE id = ?", (aid,))


def forum_pass_checks():
    """A forum behind Cloudflare that shows its pages to visitors: *Pass the check only* keeps the window's pass alone (no login), requests to the forum carry it with
    the window's User-Agent, the forum's check met again marks it run out, a forum with no check needs no pass, and a login made in that window is a login."""
    import types
    from sourcerer import accounts
    key, host = "xenforo:pass-forum.example", "pass-forum.example"
    hooks, sleep = accounts.CHANGED[:], accounts.time.sleep
    accounts.CHANGED[:] = []                      # (no look at follows, no rest lifted in the real store)
    accounts.time.sleep = lambda _s: None

    class Window:
        def __init__(self, cookies, forum=True, ua="Mozilla/5.0 (window)"):
            self.cookies, self.forum, self.ua = cookies, forum, ua
        def get_current_url(self):
            return "https://%s/" % host
        def evaluate_js(self, js):
            if "navigator.userAgent" in js:
                return self.ua
            if "documentElement.id" in js:
                return self.forum
            return False
        def get_cookies(self):
            from http.cookies import SimpleCookie
            jar = SimpleCookie()
            for n, (v, exp) in self.cookies.items():
                jar[n] = v
                jar[n]["domain"] = "." + host
                jar[n]["expires"] = exp
            return [jar]
        def destroy(self):
            pass

    def run(window, visitor=True):
        closed = types.SimpleNamespace(is_set=lambda: False)
        accounts._pending[key] = "waiting"
        _title, _url, _domains, ok = accounts.describe(key, "https://" + host)
        extra = {"base": "https://" + host}
        if visitor:
            extra["visitor"] = True
        accounts._watch(key, window, ok, closed, extra, None)
        return accounts.load(key) or {}

    later = time.time() + 86400
    try:
        data = run(Window({"cf_clearance": ("pass-1", later), "xf_session": ("guest", later)}))
        check(data.get("visitor") is True and data.get("how") == "visitor pass" and data.get("ua") == "Mozilla/5.0 (window)" and not accounts.logged_in(key),
              "the window's pass is kept as a visitor pass, not a login", data)
        h = accounts.headers_for("https://%s/media/users/artist.1/" % host)
        check("cf_clearance=pass-1" in h.get("Cookie", "") and h.get("User-Agent") == "Mozilla/5.0 (window)",
              "requests to the forum carry the pass and the window's User-Agent it is bound to", h)
        row = next(a for a in accounts.accounts() if a["key"] == key)
        check(row["visitor"] and row["state"] == "ok" and not row["logged_in"], "Manage Accounts lists the pass as a pass", row)
        check(any(a["key"] == key for a in server.app.test_client().get("/api/accounts").get_json()["accounts"]), "... and the page gets its row")
        accounts.pass_ran_out("https://%s/index.php?media/" % host)
        row = next(a for a in accounts.accounts() if a["key"] == key)
        check(row["state"] == "expired" and "check again" in row["why"], "the forum's check met again marks the pass run out", row)
        data = run(Window({"cf_clearance": ("pass-old", time.time() - 60)}))
        row = next(a for a in accounts.accounts() if a["key"] == key)
        check(row["state"] == "expired", "a pass whose cookie's date is past reads as run out without asking anything", row)
        accounts.logout(key)
        run(Window({"xf_session": ("guest", later)}))
        check(not accounts._path(key).exists() and "without a Cloudflare check" in accounts._pending.get(key, ""),
              "a forum that shows its pages with no check: no pass is kept, the row says none is needed", accounts._pending.get(key))
        data = run(Window({"cf_clearance": ("pass-2", later), "xf_user": ("7,abc", later)}))
        check(accounts.logged_in(key) and "visitor" not in data and data.get("how") == "login window", "logged in in that window anyway: it is a login", data)
        accounts.pass_ran_out("https://%s/" % host)
        check((accounts.load(key) or {}).get("state") == "ok", "... and a check met by a real login is no pass that ran out", accounts.load(key))
        js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
        check('data-acc="pass-add"' in js and "Renew pass" in js and "visitor: true" in js, "the page offers Pass the check only and Renew pass")
    finally:
        accounts.CHANGED[:], accounts.time.sleep = hooks, sleep
        accounts.logout(key) if accounts._path(key).exists() else None
        accounts._pending.pop(key, None)


def login_ends_checks():
    """A cookie login runs out by its cookies' own date, in every form the login window writes it, without asking the site; one ending soon
    is said; a login a real read found dead is not made green again by a page that greets it; a source whose login ran out is not green."""
    from sourcerer import accounts, sync
    from sourcerer.sources import instagram
    when = 1799668800                                                        # 2027-01-11 12:00 UTC
    for text in ("Thu, 11 Jan 2027 12:00:00 GMT", "Thu, 11-Jan-2027 12:00:00 GMT", "2027-01-11 12:00:00 +0000", str(when)):
        check(accounts._expires({"expires": text}) == when, "a cookie's date is read in the login window's form", text)
    for text in ("", "0", "Wed, 31 Dec 1969 23:59:59 GMT", "Mon, 01 Jan 0001 00:00:00 GMT", "soon"):
        check(accounts._expires({"expires": text}) == 0 and accounts._fresh({"name": "s", "expires": text}), "a session cookie or an unknown form goes out", text)
    key, host = "xenforo:ends-forum.example", "ends-forum.example"
    hooks, real_check, real_ig, said = accounts.CHANGED[:], xenforo.still_logged_in, instagram.still_logged_in, []
    accounts.CHANGED[:] = []
    stamp = lambda t: time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(t))
    login = lambda end, **extra: accounts.save(key, [{"name": "xf_user", "value": "7,abc", "domain": "." + host, "path": "/", "expires": stamp(end)},
                                                     {"name": "xf_session", "value": "s", "domain": "." + host, "path": "/", "expires": ""}], "login window", base="https://" + host)
    row = lambda: next(a for a in accounts.accounts() if a["key"] == key)
    try:
        xenforo.still_logged_in = lambda k, cookies=None, base=None: said.append(k) or True
        login(time.time() - 3600)
        r = row()
        check(r["logged_in"] and r["state"] == "expired" and "ran out" in r["why"] and 0 < r["ends"] < time.time() and accounts.expired(key),
              "a forum login past its cookie's date reads as run out, asked of nobody", r)
        check("xf_user" not in accounts.headers_for("https://%s/media/" % host).get("Cookie", ""), "... and its spent cookie no longer goes out")
        check(server._login_note("https://%s/members/artist.1/" % host, "ok")["expired"], "... and the card dialog says so under a link of that forum")
        check(sync.check_accounts([key]) == {host: False} and not said and (accounts.load(key) or {}).get("state") == "expired",
              "the check marks it without a request", said)
        login(time.time() + 86400)
        r = row()
        check(r["state"] == "ok" and abs(r["ends"] - time.time() - 86400) < 5, "a login with a day left works and names its end", r)
        sync._warned.clear()
        sync.check_accounts([key])
        check(any("runs out on" in l.get("text", "") for l in sync.status()["log"][-3:]) and said == [key], "a login ending within three days is said, and still asked", said)
        login(time.time() + 40 * 86400)
        check(row()["state"] == "ok" and not accounts.expired(key), "a login with weeks left is not said to run out")
        accounts.mark(key, False, sync.USED)
        said.clear()
        check(sync.check_accounts().get(host) is False and not said and accounts.expired(key),
              "a login a download found dead is not made green by the next check's greeting page", said)
        check(sync.check_accounts([key]).get(host) is True and not accounts.expired(key), "... Check in Manage Accounts asks the site and does")
        instagram.still_logged_in = lambda k: True
        accounts.save("instagram", [{"name": "sessionid", "value": "1%3Aabc", "domain": ".instagram.com", "path": "/", "expires": stamp(time.time() - 60)}], "login window")
        check(accounts.ends("instagram") and accounts.expired("instagram") and "instagram" in {p["key"] for p in accounts.problems()},
              "Instagram's session cookie past its date is a login that ran out")
        js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
        check("runs out at" in js and "endsSoon(a)" in js, "Manage Accounts shows when a login runs out")
        src = (REPO / "Sourcerer_files" / "sourcerer" / "server.py").read_text(encoding="utf-8")
        check('s["status"] = "login"' in src, "a source whose login ran out is not drawn green")
    finally:
        accounts.CHANGED[:], xenforo.still_logged_in, instagram.still_logged_in = hooks, real_check, real_ig
        for k in (key, "instagram"):
            accounts.logout(k) if accounts._path(k).exists() else None


def cookie_keep_checks():
    """What a site's answers set for a cookie login is kept as a browser keeps it: from Sourcerer's own requests and from gallery-dl's runs
    (also one ended early), only the login's domains, nothing a bot check sets, nothing that would leave the login unproven."""
    import os
    import requests
    from sourcerer import accounts, gdl_run
    from sourcerer.sources import _gdl
    key, host = "xenforo:keep-forum.example", "keep-forum.example"
    hooks = accounts.CHANGED[:]
    accounts.CHANGED[:] = []
    cookie = lambda name, value, end, domain="." + host: {"name": name, "value": value, "domain": domain, "path": "/", "expires": str(int(end)) if end else ""}
    jar = lambda k: {c["name"]: c for c in (accounts.load(k) or {}).get("cookies") or []}
    try:
        accounts.save(key, [cookie("xf_user", "7,abc", time.time() + 2 * 86400), cookie("xf_session", "s1", 0)], "login window", base="https://" + host)
        stamp = accounts.saved(key)
        accounts.absorb("https://%s/media/" % host, [cookie("xf_user", "7,abc", time.time() + 30 * 86400), cookie("xf_session", "s2", 0),
                                                       cookie("xf_csrf", "c1", 0), cookie("__cf_bm", "bot", time.time() + 1800), cookie("xf_empty", "", 0),
                                                       cookie("xf_user", "evil", 0, "evil-%s" % host)])
        got = jar(key)
        check(abs(accounts.ends(key) - time.time() - 30 * 86400) < 5 and got["xf_session"]["value"] == "s2" and got["xf_csrf"]["value"] == "c1",
              "a forum's renewed login and rotated session are kept: its end moves on", {n: c["value"] for n, c in got.items()})
        check("__cf_bm" not in got and "xf_empty" not in got and got["xf_user"]["value"] == "7,abc" and accounts.saved(key) == stamp,
              "... not a bot check's cookie, an empty one or another domain's, and the login stays the one that was saved", sorted(got))
        before = (accounts.load(key) or {})["cookies"]
        accounts.absorb("https://%s/" % host, [cookie("xf_user", "7,abc", time.time() + 30 * 86400 + 600)])
        check((accounts.load(key) or {})["cookies"] == before, "an end that moved by minutes is not written again")
        accounts.save("pixiv", [cookie("PHPSESSID", "123_member", time.time() + 86400, ".pixiv.net")], "login window")
        accounts.absorb("https://www.pixiv.net/ajax/user/1", [cookie("PHPSESSID", "guest", time.time() + 86400, ".pixiv.net")])
        check(jar("pixiv")["PHPSESSID"]["value"] == "123_member" and accounts.logged_in("pixiv"),
              "a guest session one answer hands out does not replace the login that proves it")
        fake = types.SimpleNamespace(url="https://%s/media/" % host, history=[],
                                     cookies=[requests.cookies.create_cookie("xf_session", "s3", domain=host, expires=None)])
        net._keep_cookies(fake)
        check(jar(key)["xf_session"]["value"] == "s3", "Sourcerer's own requests keep what the answer set")
        src = (REPO / "Sourcerer_files" / "sourcerer" / "net.py").read_text(encoding="utf-8")
        check("if keep:\n                _keep_cookies(resp)" in src, "... for every request that carried the saved login")
        conf = _gdl._config("keepforum", {"cookies": {"xf_user": "7,abc"}})
        path = _gdl._jar(conf)
        check(path.exists() and (os.name == "nt" or path.stat().st_mode & 0o077 == 0) and "gdl_run.py" in " ".join(_gdl._command(conf, [], "https://%s/" % host)),
              "a gallery-dl run with a login gets a file of its own for the cookies, readable by the user only, and runs through gdl_run.py")
        from gallery_dl.extractor import common
        plain = common.Extractor.request
        answer = types.SimpleNamespace(url="https://%s/media/users/a.1/" % host, history=[],
                                       cookies=[requests.cookies.create_cookie("xf_session", "s4", domain=host, expires=None)])
        common.Extractor.request = lambda self, url, *a, **k: answer
        try:
            gdl_run.cookies(str(path))
            common.Extractor.request(None, answer.url)
        finally:
            common.Extractor.request = plain
        with open(path, "a", encoding="utf-8") as f:
            f.write('{"url": "https://%s/", "cook' % host)          # a run terminated in the middle of a line
        conf.unlink(missing_ok=True)
        _gdl._take_cookies(conf)
        check(jar(key)["xf_session"]["value"] == "s4" and not path.exists(),
              "gallery-dl's answers' cookies are kept after the run (a line cut off by a terminated run is skipped), and the file is gone")
        plain_conf = _gdl._config("plain", {})
        check(not _gdl._jar(plain_conf).exists(), "a run without a login gets no cookie file")
        plain_conf.unlink(missing_ok=True)
    finally:
        accounts.CHANGED[:] = hooks
        for k in (key, "pixiv"):
            accounts.logout(k) if accounts._path(k).exists() else None


def login_ways_checks():
    """The review before leaving beta: every login can be made without Sourcerer's window (Mastodon's code pasted, Misskey asked until it answers), a cookies.txt of
    Fantia or a forum is judged by the page the site shows with it, a logout ends a login that waits, X and PoiPiku can tell an expired login, a booru rests under its
    API's host, and a follow list's note says only that list was cut off."""
    import webbrowser
    from sourcerer import accounts, follows, sync
    from sourcerer.sources import LoginRequired, fantia, mastodon, poipiku, x
    opened, finished = [], []
    real = webbrowser.open, mastodon.start_login, server.WINDOW
    webbrowser.open = lambda url, *a, **k: opened.append(url) or True
    mastodon.start_login = lambda srv: ("https://%s/oauth/authorize?client=1" % srv, lambda code: finished.append(code))
    server.WINDOW = None
    client, key = server.app.test_client(), "mastodon:masto-login.example"
    try:
        r = client.post("/api/accounts/login", json={"key": key})
        d = r.get_json() or {}
        check(r.status_code == 200 and d.get("opened", "").startswith("https://masto-login.example/oauth/authorize") and opened[-1:] == [d.get("opened")]
              and accounts._pending.get(key) == "code", "without a window Mastodon's page opens in the browser and the login waits for its code", (r.status_code, d, opened))
        r = client.post("/api/accounts/login", json={"key": key, "code": "short"})
        check(r.status_code == 400 and not finished, "a code that is none is refused and never sent", (r.status_code, finished))
        r = client.post("/api/accounts/login", json={"key": key, "code": "  abcdEFGH1234-_ "})
        check(r.status_code == 200 and finished == ["abcdEFGH1234-_"] and accounts._pending.get(key) == "done", "the code pasted finishes the login", (r.status_code, finished))
        r = client.post("/api/accounts/login", json={"key": key, "code": "abcdEFGH1234"})
        check(r.status_code == 400 and len(finished) == 1, "... once: a second code finds no login waiting", (r.status_code, finished))
        r = client.post("/api/accounts/login", json={"key": "fantia"})
        check(r.status_code == 501, "a cookie login without a window says to import a cookies.txt, it opens no window that never comes", r.status_code)
        # Misskey's MiAuth: asked until it answers; a logout ends the asking and the row.
        mk, answers = "misskey:mk-login.example", iter([None, "token-1"])
        accounts.login_in_browser(mk, "https://mk-login.example/miauth/s", finished.append, ask=lambda _w: next(answers, None))
        until = time.monotonic() + 8
        while accounts._pending.get(mk) != "done" and time.monotonic() < until:
            time.sleep(0.2)
        check(accounts._pending.get(mk) == "done" and finished[-1] == "token-1", "Misskey in the browser: Sourcerer asks the server until the login is there", (accounts._pending.get(mk), finished))
        asked = []
        accounts.login_in_browser(mk, "https://mk-login.example/miauth/t", finished.append, ask=lambda _w: asked.append(1))
        accounts.logout(mk)
        time.sleep(3.5)
        check(mk not in accounts._pending and len(asked) <= 1, "a logout ends a login that waits: its row goes and the server is not asked any more", (accounts._pending.get(mk), len(asked)))
    finally:
        webbrowser.open, mastodon.start_login, server.WINDOW = real
        accounts._pending.pop(key, None)
    # A cookies.txt of Fantia: the cookie proves nothing, the page asked WITH THE FILE'S cookies decides.
    path = accounts._path("fantia")
    before = path.read_bytes() if path.exists() else None
    txt = ".fantia.jp\tTRUE\t/\tTRUE\t%d\t_session_id\tabc123\nexample.com\tTRUE\t/\tTRUE\t%d\tother\tx\n" % (time.time() + 86400, time.time() + 86400)
    said, real_check, hooks = [], fantia.still_logged_in, accounts.CHANGED[:]
    accounts.CHANGED[:] = []                      # (a login saved here must not start a look of the real site's follows in the background)
    try:
        fantia.still_logged_in = lambda key, cookies=None, base=None: said.append(cookies) or False
        try:
            accounts.import_cookies_txt("fantia", txt)
            check(False, "a Fantia file the page does not greet is refused")
        except ValueError:
            check(said == [{"_session_id": "abc123"}], "a Fantia file the page does not greet is refused; it was asked with the file's cookies only", said)
        fantia.still_logged_in = lambda key, cookies=None, base=None: said.append(cookies) or True
        n = accounts.import_cookies_txt("fantia", txt)
        check(n == 1 and (accounts.load("fantia") or {}).get("cookies"), "... and one it greets is kept (v0.98 refused every Fantia file)", n)
    finally:
        fantia.still_logged_in, accounts.CHANGED[:] = real_check, hooks
        if before is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(before)
    # X: with no X card, its login is checked on the login's own account; PoiPiku: its Following feed shows a visitor the login page.
    real_x = x._gdl.items, x._gdl.available, accounts.jar
    x._gdl.available = lambda: True
    accounts.jar = lambda k, fresh=False: {"twid": "u%3D4242"} if k == "x" else {}
    urls = []
    def listing(url, *a, **k):
        urls.append(url)
        yield []
    x._gdl.items = listing
    try:
        with db.connect() as con:
            any_x = any(x.match(r[0]) for r in con.execute("SELECT url FROM sources"))
        got = x.still_logged_in("x")
        check(got is True and (any_x or urls == ["https://x.com/id:4242/media"]), "X: a login with no card is checked on its own account, not left unasked", (got, urls))
        def refused(url, *a, **k):
            raise LoginRequired("log in again")
            yield
        x._gdl.items = refused
        check(x.still_logged_in("x") is False, "... and a login X refuses is marked")
    finally:
        x._gdl.items, x._gdl.available, accounts.jar = real_x
    real_get = net.get_text
    try:
        net.get_text = lambda url, **k: ('<title>ログイン | ポイピク</title><div class="LoginItem">', url)
        check(poipiku.still_logged_in("poipiku") is False, "PoiPiku: the Following feed that shows the login page is a login that ran out")
        net.get_text = lambda url, **k: ('<div class="IllustItemUser"><a class="IllustItemUserThumb" href="/12345/"></a><h2 class="IllustItemUserName"><a href="/12345/">A</a></h2></div>', url)
        check(poipiku.still_logged_in("poipiku") is True, "... and the feed itself is a login that works")
        net.get_text = lambda url, **k: ("<html>something else</html>", url)
        check(poipiku.still_logged_in("poipiku") is None, "... a page that says neither gives no verdict")
    finally:
        net.get_text = real_get
    check(sync._site_url("booru:rule34.xxx") == "https://api.rule34.xxx", "a booru login rests under its API's host, as Manage Accounts reads it", sync._site_url("booru:rule34.xxx"))
    # A follow list's note is that list's: Patreon's feed read whole is "read to its end" although its memberships failed.
    fkey = "patreon"
    site = types.SimpleNamespace(KIND="patreon", following=lambda k: iter([("memberships", [], "the memberships could not be read"), ("feed", [])]))
    real_site, real_saved = follows._site, accounts.saved
    follows._site, accounts.saved = lambda k: site, lambda k: "stamp-1"
    try:
        follows._look(fkey)
    finally:
        follows._site, accounts.saved = real_site, real_saved
    check(db.get_setting("follows_read:patreon:memberships", "") == "" and db.get_setting("follows_read:patreon:feed", "") == "stamp-1",
          "a note cuts off its own list only: the other list read to its end may stop early next time",
          (db.get_setting("follows_read:patreon:memberships", ""), db.get_setting("follows_read:patreon:feed", "")))


def forum_refusal_checks():
    """A forum's 403 told by its page: its login form with a login saved is a login that did not take, a XenForo page of a logged-in member is the forum
    refusing that account (in its words), a guard's bare 403 stays a refusal; and two cards of one name are told apart by the forum, not a member number."""
    import requests
    from sourcerer import accounts, follows
    from sourcerer.sources import LoginRequired, xenforo

    def says(body, saved):
        r = requests.Response()
        r.status_code, r._content, r.url = 403, body.encode(), "https://forum.example/members/12/attachment-browser/"
        real = accounts.logged_in
        accounts.logged_in = lambda key: saved
        try:
            xenforo._members_only(requests.HTTPError(response=r), "https://forum.example/media/users/12")
            return "nothing"
        except LoginRequired as e:
            return "login: " + str(e)
        except RuntimeError as e:
            return "refused: " + str(e)
        finally:
            accounts.logged_in = real
    login_page = '<html id="XF" data-template="login" data-logged-in="false"><title>Log in | Forum</title>'
    no_right = ('<html id="XF" data-template="error" data-logged-in="true"><div class="blockMessage blockMessage--important u-noJsOnly">JavaScript is disabled.</div>'
                '<div class="blockMessage">You do not have permission to view this page or perform this action.</div>')
    check(says(login_page, False).startswith("login: this forum shows"), "a forum's login page with no login saved asks for one", says(login_page, False))
    check(says(login_page, True).startswith("login: forum.example did not take"), "... with a login saved, the login did not take", says(login_page, True))
    check(says(no_right, True) == "refused: forum.example does not let your account see this: You do not have permission to view this page or perform this action.",
          "a logged-in member's 403 page says the forum's own words, not 'refused access'", says(no_right, True))
    check(says("<html><center>403 Forbidden</center>", True) == "nothing", "a guard's bare 403 stays the request's own refusal")
    check(follows._who("https://forum.example/media/users/12") == "forum.example" and follows._who("https://forum.example/media/users/artist.12") == "artist on forum.example",
          "two cards of one name are told apart by the forum (and the member's name), never a member number", follows._who("https://forum.example/media/users/12"))


def logout_follows_checks():
    """v0.96: a login removed takes the cards its follow list made with it (v0.97: touched or not -- only a card with downloaded files keeps them); a card that joined
    another list's account keeps that one; the list's stamps and accounts are forgotten, so logging in again makes the cards afresh. A row from before the login was
    kept is told by its address. v0.97: the cards of a login removed before v0.96 go once at the start (drop_orphans)."""
    from sourcerer import accounts, follows
    srv = server
    key, other = "xenforo:forum-out.example", "mastodon:masto-out.example"
    f1, f2, f3, f4, f5, f6 = ("https://forum-out.example/media/users/%d" % n for n in (101, 102, 103, 104, 105, 106))
    m1 = "https://masto-out.example/@artist_b"
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name, listed) VALUES (7101, 'Out A', 1), (7102, 'Out B', 1), (7103, 'Out C', 0), (7104, 'Out D', 1), (7107, 'Out G', 0)")
        con.executemany("INSERT INTO sources (artist_id, url, kind) VALUES (?, ?, ?)",
                        [(7101, f1, "xenforo"), (7102, f2, "xenforo"), (7102, m1, "mastodon"), (7103, f3, "xenforo"), (7104, f4, "xenforo"), (7107, f5, "xenforo")])
        con.executemany("INSERT INTO followed (url, login) VALUES (?, ?)", [(f1.lower(), key), (f2.lower(), key), (m1.lower(), other), (f3.lower(), key), (f4.lower(), "")])
    # A card the user made by hand, with nothing downloaded yet, for an artist the login follows too: the list meets it there (own) and a logout leaves it.
    follows._add([{"url": f5, "name": "Out G"}], "xenforo", {"forum-out.example": True}, login=key)
    # And an account the user types onto a list's card later is the user's too (server._save).
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name, listed) VALUES (7108, 'Out H', 1)")
        con.execute("INSERT INTO followed (url, login) VALUES (?, ?)", (f6.lower(), key))
        srv._save(con, 7108, {"urls": [f6], "shown": ("", ""), "name": "Out H", "layout": "together", "dedupe": "best", "master": "", "folder": "", "auto_download": 0})
    with db.connect() as con:
        own = {r[0] for r in con.execute("SELECT url FROM followed WHERE own = 1 AND url LIKE '%forum-out.example%'")}
    check(own == {f5.lower(), f6.lower()}, "an account on a card the user made is marked as the user's, whether the list met it there or it was typed in later", own)
    with db.connect() as con:
        con.execute("INSERT INTO files (artist_id, remote_key, path) VALUES (7103, 'xenforo:forum-out.example:a1', '/nowhere/kept.jpg')")
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, '1'), (?, '1'), (?, '1')",
                    ("follows_at:" + key, "follows_seen:" + key, "follows_read:%s:following" % key))
    real = accounts.accounts
    accounts.accounts = lambda: [{"key": other, "logged_in": True}]
    try:
        got = follows.drop_login(key)
    finally:
        accounts.accounts = real
    with db.connect() as con:
        cards = {r[0] for r in con.execute("SELECT id FROM artists WHERE id BETWEEN 7101 AND 7104")}
        hand = {r[0] for r in con.execute("SELECT artist_id FROM sources WHERE url IN (?, ?)", (f5, f6))}
        b = [r[0] for r in con.execute("SELECT url FROM sources WHERE artist_id = 7102")]
        followed = {r[0] for r in con.execute("SELECT url FROM followed WHERE url LIKE '%out.example%'")}
        stamps = con.execute("SELECT count(*) FROM settings WHERE key LIKE ?", ("follows_%" + key + "%",)).fetchone()[0]
    check(cards == {7102, 7103} and got == (2, 1), "a removed login's cards go (also one from before the login was kept), one with downloaded files stays", (cards, got))
    check(b == [m1], "a card that joined another list's account keeps that account and loses the removed login's", b)
    check(hand == {7107, 7108}, "a card the user made keeps an account the removed login followed too, however it got there", hand)
    check(followed == {m1.lower()} and not stamps, "the list's accounts and stamps are forgotten: logging in again makes the cards afresh", (followed, stamps))
    # A login removed before v0.96 left its cards: the start takes them once -- a login that is still saved keeps its own.
    gone, kept_key = "xenforo:old-out.example", "xenforo:kept-out.example"
    g1, k1 = "https://old-out.example/media/users/201", "https://kept-out.example/media/users/301"
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name, listed) VALUES (7105, 'Out E', 0), (7106, 'Out F', 1)")
        con.executemany("INSERT INTO sources (artist_id, url, kind) VALUES (?, ?, ?)", [(7105, g1, "xenforo"), (7106, k1, "xenforo")])
        con.executemany("INSERT INTO followed (url, login) VALUES (?, ?)", [(g1.lower(), ""), (k1.lower(), kept_key)])
        con.execute("DELETE FROM settings WHERE key = 'follows_orphans_v1'")
    real_accounts, real_load = accounts.accounts, accounts.load
    accounts.accounts = lambda: [{"key": kept_key}, {"key": gone}]
    accounts.load = lambda k: {"key": k} if k == kept_key else None
    try:
        follows.drop_orphans()
    finally:
        accounts.accounts, accounts.load = real_accounts, real_load
    with db.connect() as con:
        left = {r[0] for r in con.execute("SELECT id FROM artists WHERE id IN (7105, 7106)")}
        once = db.get_setting("follows_orphans_v1")
    check(left == {7106} and once == "1", "the start takes the cards of a login removed earlier, once, and leaves a saved login's", (left, once))
    # Rows from before followed.own: a card that existed well before the list met its account is taken for the user's, once (followed_own_v1).
    o1, o2 = "https://forum-out.example/media/users/107", "https://forum-out.example/media/users/108"
    with db.connect() as con:
        con.execute("INSERT INTO artists (id, name, listed, created) VALUES (7109, 'Out I', 0, '2026-01-01 10:00:00'), (7110, 'Out J', 0, '2026-02-01 10:00:00')")
        con.executemany("INSERT INTO sources (artist_id, url, kind) VALUES (?, ?, ?)", [(7109, o1, "xenforo"), (7110, o2, "xenforo")])
        con.executemany("INSERT INTO followed (url, login, added) VALUES (?, ?, ?)", [(o1.lower(), key, "2026-02-01 10:00:00"), (o2.lower(), key, "2026-02-01 10:00:00")])
        con.execute("DELETE FROM settings WHERE key = 'followed_own_v1'")
    db.init()
    with db.connect() as con:
        own = {r[0] for r in con.execute("SELECT url FROM followed WHERE own = 1 AND url IN (?, ?)", (o1.lower(), o2.lower()))}
    check(own == {o1.lower()}, "an older row is the user's when its card is older than the list's look, and the list's own when they came together", own)
    with db.connect() as con:
        con.execute("DELETE FROM artists WHERE id BETWEEN 7101 AND 7110")
        con.execute("DELETE FROM followed WHERE url LIKE '%out.example%'")


def empty_folder_checks():
    """The amber cloud: an auto-download card whose folder is gone or holds no file."""
    base = WORK / "empty-folder"
    check(not server._has_files(base), "a folder that is gone has no files")
    (base / "Per source" / "X").mkdir(parents=True)
    check(not server._has_files(base), "a folder of empty folders has no files")
    for junk in (".DS_Store", "Thumbs.db", "desktop.ini", ".0123456789ab.part"):
        (base / "Per source" / "X" / junk).write_bytes(b"x")
    check(not server._has_files(base), "what the system or a cut-off download leaves is no file: the cloud stays amber")
    (base / "Per source" / "X" / "1.jpg").write_bytes(b"x")
    check(server._has_files(base), "a file in a folder below counts")


def log_view_checks():
    """Activity > Log files reads a file as entries (app.js logEntries), run here in node against lines of each file's kind."""
    import subprocess
    js = (REPO / "Sourcerer_files" / "static" / "app.js").read_text(encoding="utf-8")
    code = js[js.index("var LOG_LINE"):js.index("function logDay")]
    warn = "WARNING net | forum.example.com answered 403"
    cases = [
        [["2026-12-14 08:00:00,100 " + warn, "2026-12-17 04:40:06,500 " + warn], False],          # Problems only: a start apart
        [["2026-12-17 04:40:06,500 " + warn, "2026-12-17 04:40:09,500 " + warn], False],
        [["2026-12-17 04:40:00,568 INFO    sourcerer | === Sourcerer v0.1 started: Linux ===", "2026-12-17 04:41:00,000 ERROR   sync | Artist A: the sync failed",
          "Traceback (most recent call last):", '  File "sync.py", line 1, in run', "    x()", "ValueError: boom"], False],
        [["=== Sourcerer v0.1 started: Windows ===", "(This file is the program's raw output.)", "  forum.example.com: ConnectionError, trying again",
          "Traceback (most recent call last):", '  File "app.py", line 3, in <module>', "    main()", "RuntimeError: window died"], False],
        [['  File "a.py", line 3, in f', "    g()", "ValueError: boom", "2026-12-17 04:40:06,500 INFO    net | ok"], True],
        [["2026-12-17 04:40:00  update by Setup", "setup failed (code 1); Sourcerer starts again"], False],
    ]
    run = subprocess.run(["node", "-e", code + "console.log(JSON.stringify(%s.map(function (c) { return logEntries(c[0], c[1]); })))" % json.dumps(cases)],
                         capture_output=True, text=True, timeout=60)
    days, again, program, console, cut, update = json.loads(run.stdout)
    check(len(days) == 2 and [e["date"] for e in days] == ["2026-12-14", "2026-12-17"], "the same warning on two days stays two rows, each under its day", days)
    check(len(again) == 1 and again[0]["n"] == 2 and again[0]["until"] == "04:40:09", "the same line again on the same day is one row with x2", again)
    check(program[0].get("start") == "Sourcerer v0.1 started: Linux" and program[1]["level"] == "ERROR" and program[1]["module"] == "sync"
          and len(program[1]["more"]) == 4 and program[1]["more"][-1] == "ValueError: boom", "a start is a heading; a traceback folds under its line", program)
    check(console[0].get("note", "").startswith("(This file") and console[1]["level"] == "" and console[2]["level"] == "ERROR"
          and console[2]["text"] == "RuntimeError: window died" and console[2]["more"][0].startswith("Traceback"),
          "console.log: a line naming an error class is no error; a traceback is one entry with the exception as its text", console)
    check(len(cut) == 2 and cut[0].get("cut") and len(cut[0]["more"]) == 3 and cut[1]["text"] == "ok", "a traceback the view cut in two is one entry, not a row a line", cut)
    check(len(update) == 1 and update[0]["more"] == ["setup failed (code 1); Sourcerer starts again"], "update.log: a line without a time joins the line above it", update)


def carry_on_checks():
    """A download that is cut off asks for the rest of the file, never for a rest that may belong to another one."""
    data = bytes(range(256)) * 4000                               # 1 MB, no two halves alike enough to pass by luck
    other = data[::-1]
    state, asked = {}, []

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            span, asks = self.headers.get("Range"), len(asked)
            asked.append((span, self.headers.get("If-Range")))
            body, start = data, 0
            if span and state.get("changed"):
                body = other                                      # another file by now: If-Range has the whole of it sent
            elif span and not state.get("no_ranges"):
                start = int(span[6:-1])
            self.send_response(206 if start else 200)
            if start:
                said = start + state.get("shift", 0)
                self.send_header("Content-Range", "bytes %d-%d/%d" % (said, len(data) - 1, len(data)))
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(body) - start))
            for k, v in state.get("mark", {"ETag": '"one"'}).items():
                self.send_header(k, v)
            self.end_headers()
            drops = asks < state.get("drops", 1)
            self.wfile.write(body[start:start + 262144] if drops else body[start:])
    base, folder = serve(Cdn), WORK / "carry"
    clock = net.time

    def get(**how):
        state.clear()
        state.update(how)
        del asked[:]
        try:
            part, sha, _ext, _name = net.download(base + "/clip.mp4", folder, progress=lambda n: None)
            ok = part.read_bytes() == data and sha == hashlib.sha256(data).hexdigest()
            part.unlink()
            return "whole" if ok else "WRONG"
        except Exception as e:
            return type(e).__name__ if not list(folder.glob(".*.part")) else "left a part behind"
    net.time = types.SimpleNamespace(**dict(vars(time), sleep=lambda s: None))
    try:
        check(get() == "whole" and asked == [(None, None), ("bytes=262144-", '"one"')], "a file cut off in the middle goes on from there, with its ETag", asked)
        check(get(drops=3) == "whole" and [a[0] for a in asked] == [None, "bytes=262144-", "bytes=524288-", "bytes=786432-"], "... as often as the connection drops", asked)
        check(get(mark={"Last-Modified": "Sun, 06 Nov 1994 08:49:37 GMT", "ETag": 'W/"weak"'}) == "whole" and asked[-1][1].startswith("Sun"), "a weak ETag is no proof: the file's date is", asked)
        check(get(mark={}) == "ChunkedEncodingError" and len(asked) == 1, "nothing to tell the file by: it is not put together from two answers", asked)
        check(get(changed=True) == "ChunkedEncodingError", "a file that changed in between is not finished with the new one's end")
        check(get(no_ranges=True) == "ChunkedEncodingError" and len(asked) == 2, "a site that sends the whole file again is asked once, the next sync tries anew", asked)
        check(get(shift=-1000) == "ChunkedEncodingError", "an answer that starts at another byte is not taken")
        check(get(drops=99) == "whole" or len(asked) <= net.RESUMES + 1, "it does not go on for ever", len(asked))
    finally:
        net.time = clock


def gdl_fetch_checks():
    """gallery-dl brought up to date inside an app, from a made-up PyPI."""
    import zipfile
    from importlib.metadata import version as installed
    from sourcerer import config
    from sourcerer.sources import _gdl
    app = WORK / "app"                                            # what the exe is: Sourcerer.exe --gallery-dl ... is app.py's first lines
    app.write_text("#!%s\nimport sys\nsys.path.insert(0, %r)\nassert sys.argv.pop(1) == '--gallery-dl'\nfrom sourcerer.gdl_run import main\nsys.exit(main())\n"
                   % (sys.executable, str(WORK / "Sourcerer_files")))
    app.chmod(0o755)
    wheels, asked = {}, []

    def release(number, body=""):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("gallery_dl/__init__.py", "__version__ = %r\n" % number)
            z.writestr("gallery_dl/extractor.py", body)
            z.writestr("gallery_dl/__main__.py", "raise SystemExit('never imported')")
            z.writestr("../outside.py", "x")
        wheels["/%s.whl" % number] = data = out.getvalue()
        return {"info": {"version": number}, "urls": [{"filename": "gallery_dl-%s-py3-none-any.whl" % number, "yanked": False, "url": "%s/%s.whl" % (base, number),
                                                       "digests": {"sha256": hashlib.sha256(data).hexdigest()}}]}

    class Pypi(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(wheels[self.path])))
            self.end_headers()
            self.wfile.write(wheels[self.path])
    base = serve(Pypi)
    real = config.FROZEN, sys.executable, net.get_json

    def fetch(info):
        net.get_json = lambda url, *a, **k: info
        try:
            return _gdl.upgrade()
        except RuntimeError as e:
            return str(e)
    config.FROZEN, sys.executable = True, str(app)
    try:
        own = installed("gallery-dl")
        check(_gdl.version() == own and _gdl._newer() is None, "an app runs the gallery-dl it was built with", _gdl.version())
        check(fetch(release("0.1.0")) == own and not asked, "an older one is not fetched", asked)
        got = fetch(release("99.1.0"))
        out, _err, code = _gdl._finish(_gdl._start([sys.executable, "--gallery-dl", "--probe"]), 60)
        check(got == "99.1.0" == _gdl.version() and code == 0 and out.strip() == b"99.1.0", "a newer one is fetched, and every run uses it", (got, out, _err))
        check(sorted(p.name for p in (_gdl.PROGRAM / "99.1.0").iterdir()) == ["gallery_dl", "works"], "nothing but the package comes out of the file")
        got = fetch(release("99.2.0", "import a_package_the_app_does_not_hold"))
        check("does not run in this app" in got and _gdl.version() == "99.1.0" and not (_gdl.PROGRAM / "99.2.0").exists(), "one that does not run here is not used", got)
        bad = release("99.3.0")
        bad["urls"][0]["digests"]["sha256"] = "0" * 64
        check("checksum" in fetch(bad) and _gdl.version() == "99.1.0", "one that is not what PyPI names is not used")
        fetch(release("99.4.0"))
        fetch(release("99.5.0"))
        check(sorted(p.name for p in _gdl.PROGRAM.iterdir()) == ["99.4.0", "99.5.0"], "the one before stays for a listing that still reads from it, older ones go", list(_gdl.PROGRAM.iterdir()))
        config.FROZEN = False
        check(_gdl.version() == own and _gdl._newer() is None, "Sourcerer.zip keeps to pip's")
    finally:
        config.FROZEN, sys.executable, net.get_json = real


def disk_checks():
    """No room on the disk: the files wait for a later sync, they are never given up on for it."""
    import errno
    import shutil as sh
    from sourcerer import sources, sync
    folder = WORK / "disk"
    N, asked = 6, []
    bodies = {n: jpeg((n * 40, 90, 200 - n * 30), (64, 48)) for n in range(N)}

    class Cdn(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            n = int(self.path.strip("/").split(".")[0])
            asked.append(n)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(5 << 30 if n == 2 and state["big"] else len(bodies[n])))
            self.end_headers()
            self.wfile.write(bodies[n])
    base = serve(Cdn)
    state = {"big": False, "free": 1 << 30, "total": 1 << 40}
    items = [Media(remote_key="d%d" % n, url="%s/%d.jpg" % (base, n), post_url="p%d" % n, posted="", name="n%d" % n, filename="") for n in range(N)]
    fake = types.SimpleNamespace(KIND="fake", LABEL="Fakesite", match=lambda url: url.startswith("https://fake.test/"), pages=lambda url: iter([items]), profile=lambda url: {})
    said, real = [], (sh.disk_usage, sync.event, net.RETRIES)

    def run():
        del asked[:], said[:]
        sync._sync_artist(22, mode="download")
        with db.connect() as con:
            return (con.execute("SELECT COUNT(*) FROM files WHERE artist_id = 22 AND path IS NOT NULL").fetchone()[0],
                    con.execute("SELECT COALESCE(SUM(count), 0) FROM failures WHERE artist_id = 22").fetchone()[0])
    sources.SITES.insert(0, fake)
    sh.disk_usage = lambda path: types.SimpleNamespace(total=state["total"], used=0, free=state["free"])
    sync.event = lambda level, text, artist=None, **k: said.append((level, text))
    net.RETRIES = 1
    try:
        with db.connect() as con:
            con.execute("INSERT INTO artists (id, name, folder, layout, dedupe, auto_download, listed) VALUES (22, 'Artist D', ?, 'together', 'keep_all', 1, 0)", (str(folder),))
            con.execute("INSERT INTO sources (id, artist_id, kind, url, complete) VALUES (22, 22, 'fake', 'https://fake.test/d', 0)")
        state["free"] = 10 << 20
        got = [run() for _ in range(sync.GIVE_UP + 1)][-1]
        full = [t for level, t in said if "disk is full" in t]
        check(got == (0, 0) and asked == [], "a full disk: no file is asked of the site and none is counted towards giving up, however often it is tried", (got, asked))
        check(len(full) == 1, "... and it is said once a sync", said)
        state.update(free=1 << 30, big=True)
        got = run()
        check(got == (N - 1, 0) and any("does not fit" in t for _l, t in said), "a file too big for what is left waits, the others are saved", (got, said))
        state["big"] = False
        check(run() == (N, 0), "room again: the next sync saves what waited")
        state.update(free=0, total=0)
        net._room(folder, 1 << 40)
        check(True, "a drive that does not say how much room it has stops nothing")
        check(net.no_room(OSError(errno.ENOSPC, "No space left on device")) and not net.no_room(OSError(errno.EACCES, "no")) and not net.no_room(net.requests.ConnectionError("x")),
              "the system's own 'no space left' is a full disk, any other error is not")
    finally:
        sh.disk_usage, sync.event, net.RETRIES = real
        sources.SITES.remove(fake)
        sync._running.pop(22, None)                                        # (the worker does this; left in, no card with this number can be merged in the checks after)


def main():
    for group in (redefined_checks, undefined_checks, snapshot_fetch_checks, pool_checks, browse_download_checks, forum_checks, forum_paging_checks, tile_checks, speed_checks, refusal_checks, gateway_checks, reserve_checks, budget_checks, meter_checks, no_limit_checks, guard_checks, tune_checks, settings_checks, gallery_checks, media_checks, poipiku_checks, resume_checks, carry_on_checks, disk_checks, gdl_fetch_checks, walk_resume_checks, fanbox_feed_checks, sweep_checks, queue_checks, stream_checks, review_checks, fanbox_checks, avatar_checks, library_checks, cooling_checks, refresh_checks, naming_checks, numbering_checks, settings_move_checks, autostart_checks, autostart_unix_checks, installed_checks, login_ua_checks, login_gallery_checks, saved_refresh_checks, fanbox_stop_checks, background_blip_checks, site_icon_checks, social_checks, cookie_follow_checks, mastodon_via_checks, instagram_checks, deviantart_checks, rule34us_checks, more_sites_checks, pawchive_checks, booru_find_checks, name_login_checks, adopted_checks, security_gate_checks, twin_checks, login_choices_checks, login_ways_checks, login_ends_checks, cookie_keep_checks, forum_pass_checks, system_env_checks, android_checks, bundle_update_checks, recommend_checks, forum_refusal_checks, logout_follows_checks, gallery_order_checks, changelog_checks, release_checks, tray_checks, empty_folder_checks, log_view_checks):
        print("--", group.__name__, flush=True)
        try:
            group()
        except Exception as e:                    # a check that cannot run is a failed check
            import traceback
            traceback.print_exc()
            check(False, "%s ran to its end" % group.__name__, e)
    shutil.rmtree(WORK, ignore_errors=True)
    print("")
    print("%d check(s) failed: %s" % (len(FAILS), "; ".join(FAILS)) if FAILS else "all checks passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
