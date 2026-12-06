# PoiPiku

Read before working on `sources/poipiku.py`: 640 px copies, signed links, the Following feed, passwords. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **PoiPiku is a gallery-dl listing, a visitor sees 640 px copies** (v0.72, `sources/poipiku.py`; **Pawoo needs nothing of its own**: it is a Mastodon server, checked live,
  and `mastodon.py` reads any server): a visitor's post page shows `<name>.<ext>_640.jpg` (the original `<name>.<ext>` answers 403 from the CDN), so a card read
  without a login downloads those -- named `<name>_640.jpg`, key `poipiku:<post>:<n>` as the original's (remote_key is forever: **log in BEFORE the first
  download**, a copy saved as a visitor is never replaced) -- and the login (`POIPIKU_LK`: a visitor gets the cookie with an EMPTY value, so the test is its value;
  the window opens `LoginFormEmailPcV.jsp`, which offers e-mail, Twitter and Facebook) makes gallery-dl ask `ShowIllustDetailF.jsp` for the originals.
  **A member's originals are signed CloudFront links** (`<name>.png?Expires=...&Signature=...&Key-Pair-Id=...`, v0.73, from gallery-dl's own test results): `_FILE` allowed no `?`, so a
  logged-in card listed NO picture at all while name and avatar (read from the page) were fine -- the user's report; a visitor's 640 px copies have no query and always worked.
  `_media` names the file and makes the small rendition from the address without the query (that rendition is public and unsigned). **The login is not tried against a real account** (no way to here): nothing says how an expired one looks, so `still_logged_in` (v0.99) only tells the Following feed from the login page a visitor gets there.
  **A member's signed link runs out while its file waits** (v0.79, `poipiku.resolve` / `renew` / `_link`, `net.RENEWERS`): a sync lists the whole artist (5-7 s a post) BEFORE it downloads the first file, and the gallery
  opens from snapshots that are hours old (`gallery.fresh_artist`), so the `Expires` of a link had passed and `cdn.poipiku.com` answered with 403 ("refused access") -- a sync that failed every file, a viewer that stayed on the blurry
  grid picture, a manual download that "did not go through". Two hooks ask the site for the post's links again (`ShowIllustDetailF.jsp`, as gallery-dl's listing, `net.post_read(data=)` inside `net.guess()`): **`resolve`** (the hook
  `sync._fetch` and the gallery already ask) before the request, for a link with under `RENEW` (30 s) left, and **`renew`**, which `net._get` asks when a FILE request of a signed link was refused (403) -- the file is
  asked for once more with the new link (a clock that is off, or a lifetime nobody saw, make the first hook wrong). **The listed link is always the fallback**: when the site cannot give a new one (login ran out, post changed) the
  request goes out with what the listing gave and the refusal says what it says -- v0.79's first version raised there, and the viewer and the download failed whenever the renewal did. One read per post at a time (a lock per post:
  one global lock held across the lane's wait queued a click behind a whole sync), the answer kept per post (`_fresh`), a post that gave nothing is not asked again for 5 minutes (`_failed`). A file is found by its name
  (the link without its signature), and `_IDS` takes user and post from the link itself. **PoiPiku's picture hosts carry no login** (`accounts.PUBLIC_HOSTS`: `cdn.` / `img.poipiku.com`; `account_for` answers None for them and for `PUBLIC_FORUM_PATHS`): they serve public renditions and signed links,
  and with the cookie every thumbnail and file went through the careful login lane and was counted in the daily budget (1000), which a gallery plus a sync spent in minutes -- then the whole site rested. `net._refusal` counts a signed
  link without its signature (`net._unsigned`: only Expires / Signature / Key-Pair-Id are cut -- **never the whole query**: a forum that routes through `index.php?attachments/12/` names its file there, and every refused file of it was one
  entry, so "8 different files in a row rest the site" could never fire). The small rendition is `cdn.poipiku.com/<nine digits>/<name>_360.jpg` (`_thumb`), wherever the original is served from -- a file listed on `img.poipiku.com`
  keeps that host. **A login that ran out fails every post alike**: after `SITE_AFTER` (3) posts without a new link within `FAILED_FOR` the whole site is left alone for `SITE_FAILED_FOR` (10 min; `_site_off`), not asked once per post
  (300 posts were 300 futile requests, 25 minutes and a third of the day's budget). `cdn.` / `img.poipiku.com` are **not in `net.HOSTS`** any more: a public CDN at 2 at once and 0.6 s apart made a page of 60 thumbnails take 18 s.
  **Checked against made-up answers and a made-up CDN (`checks.py`, `poipiku_checks`); a visitor's listing and download were run against the real site** (640 px copies, 200) -- the signed originals' real lifetime and
  answer were not seen (no login here), so if a member still gets 403s, the log's "PoiPiku: no new link for post ..." or the file's own status decides.
  **A member's originals may come from `img-org.poipiku.com`** (v0.85: poipiku-dl, a 2020 downloader, takes every link of ShowIllustDetailF.jsp's answer that names it; `_FILE`, `_thumb`, `accounts.PUBLIC_HOSTS` and `net.RENEWERS`
  know it now -- until then a logged-in listing could find no file at all). **Not seen with a real login**: the path under it is taken to be `<nine digits>/<name>` as on `cdn.`; if a member's card is still empty, the post's answer
  (`_FILE` does not match it) is what to look at. poipiku-dl itself (Apache-2.0, archived) has nothing else of use: no pauses, no retries, the signature ends up in the file name, no follows, no dates.
  **PoiPiku has no list of the accounts one follows -- the follows are the authors of the Following feed** (v0.74, `poipiku.following`; research 2026-11-28: no page or API lists them;
  `MyHomePcV.jsp` is the *feed* of the followed accounts' posts, newest first, tabs "quiet follow" / "following tags" = `MyHomeTagPcV.jsp` / "favo" = `MyBookmarkListPcV.jsp`; the follow button is
  `/f/UpdateFollowUserF.jsp`): the public pages show posts as a GRID of cards (`<a class="IllustUser" href="/<id>/">`, `IllustThumb`) but **the Following feed is a LIST** (v0.76: the user's log said `253755 bytes; IllustThumb x0, IllustUser x0, PageBar x23` -- a post header
  `<div class="IllustItemUser"><a class="IllustItemUserThumb" href="/<id>/" style="background-image:url('<avatar>')">` + `<h2 class="IllustItemUserName"><a href="/<id>/">name</a>` per post with the emoji keyboard below it, the markup of a post page;
  the page bar is the public one: 23 = 11 items x 2 + 1), so `_authors` reads both layouts; it is paged by `PG` (0-based; the
  `PageBar` links the next one -- the walk ends where it does not, never on a guess, cap `MAX_FEED_PAGES`). So an account that follows but has not posted within the feed's reach is missing until it posts;
  a feed showing the login page raises "log in again", a feed with no post is an empty list (and a warning that counts the markup's classes, so a different markup shows in the log).
  **The feed is ordered by when the authors posted, not by when one followed them** (v0.75, the user's test: a new follow's last post was on page 2 and no card came): `follows._look`'s "stop at the first page of known accounts"
  is for lists with the newest follows first, so a module with `WHOLE_FEED = True` is walked whole (cap `MAX_FEED_PAGES`), and PoiPiku has **no `FOLLOWS_HOURS`** -- v0.74's 11 h made Refresh follows right after the
  first look skip it. A look costs up to 40 pages 5 s apart in the background; `checks.py` (`poipiku_checks`) fails with the old early stop. **The first version (v0.74) was written against the grid and found nothing in the real feed: the warning that counts the markup's classes is what showed it.** The list layout is parsed in `checks.py` and by hand against a real post page
  (`/<user>/<post>.html`: 10 authors); the user's own feed page itself has not been seen -- if it differs again, `_ITEM` / `_BAR` are what to adjust. The grid's small
  picture is the site's `_360.jpg` rendition of the file (seen on its list pages, no Referer needed), never the original. `robots.txt` asks `Crawl-delay: 5`: a
  sync spaces gallery-dl's pages 5-7 s (`OPTIONS`), a gallery somebody waits for 2.5-4 s (`OPEN_SLEEP`; one post is one page, 5-7 s made a first screen two
  minutes), `HOSTS` keeps Sourcerer's own page requests at 5 s. A post has no date on its page: `posted` stays empty. Only files under `<host>/<nine digits>/` are
  taken (`_FILE`): the lock, warning and password icons of a post are on `/img/` and `/assets/`.
  **A post can be closed with a password its artist hands out** (a key on the site; v0.77): gallery-dl lists nothing of it and says `13705027: 'Password is incorrect.'` for each such post --
  also when none was given, which read like a wrong login (the user's log). The password is kept **per PoiPiku account** (setting `poipiku_passwords` {id: password}, outside `config.DEFAULTS`;
  `poipiku.set_password`), sent with the card (`passwords` {link: password} in the body of POST / PUT `/api/artists`, `server._keep_passwords`) and handed to gallery-dl as its option `passwords`
  (one string for the run, through the run's config file, never the command line) by every `pages()`, a sync's and a gallery's alike; `checks.py` fails when gallery-dl stops reading that
  option's name. A changed password sets the account's sources `complete = 0` (a complete source stops at the first known page, and the posts a password opens were never listed) and
  deletes their snapshots (a fresh one would keep those posts out of the gallery for twelve hours). `_gdl.items(warn=)` lets a source take over gallery-dl's warning lines: `_Skips` counts
  the closed posts of a listing, keeps the number (`poipiku_locked`: exact after a listing that went to its end, only ever more after an early stop, cleared by a new password) for the card
  dialog -- under the PoiPiku link "3 posts protected by a password are skipped. The artist's password: [ ]" (`passNote` in app.js; the password lives in `F.pass`, keyed by link) -- and says it
  once in the activity log (`sync.event`, under the card's name) for as long as it does not change.
