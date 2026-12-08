# Forums (XenForo)

Read before working on `sources/xenforo.py`: routes, the visitor pass, the attachment browser, dates, attachments, clips. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **A XenForo forum may route only through `index.php?`** (a custom anti-DDOS guard answers the friendly
  `/forum/media/users/...` and `/login/` with a bare nginx 403, and `/forum/` with a 301): a link keeps
  the route it was pasted with (`xenforo._PATH` captures `index.php?`, `normalize` preserves it), and the
  login window **opens at `base + "/index.php?login/"`** (`accounts.XF_LOGIN`; every XenForo answers that route) and one that shows a bare
  403 anyway is sent once to `base + "/login/"` (`accounts._watch`, `_window_says_403`, polled every 0.4 s until then; once, so a
  forum that is really down is not asked in a loop) -- it used to open `/login/`, show the guard's 403 for seconds and only then swap. **The forum is made
  known to gallery-dl by its base**: `"xenforo:<url>"` takes only scheme and host as the forum, so a forum
  in a folder lost the folder and was listed at the wrong place (a 403 read as "members only"). The URL
  goes plain and `xenforo._options` registers `extractor.xenforo.sourcerer-<host> = {"root": base}`
  (gallery-dl's own instance config; the key must differ from every name it knows). **gallery-dl reads
  options along `extractor.<category>.<subcategory>`, and the category is that instance key -- or
  `atfforum` for a forum it knows -- so the login, user agent and pacing go at the `extractor` level**
  (`_gdl.items(..., None, options)`; a section named `xenforo` or the host leaves every one ignored: a guest
  read, checked against gallery-dl 1.32). The "one read per site" lock is per forum host (`lock=`), not per
  section. `remote_key` (`xenforo:<host>:<id>`) does not depend on the link's form.
  **The member of a link is in the query on a forum that routes through `index.php?`** (`index.php?media/users/name.12`): the last part of the
  path says "index.php", which was the name of every such card, its alias and (in `handlesOf`) a handle all of them shared -- use
  `xenforo.account_name` (name_from_url does) and mind `follows._NOT_NAMES` / `NOT_NAMES` in app.js. **A member's name and picture come from the
  member's own page** (`members/<slug>.<id>/`: schema.org `mainEntity.name` / `image`, og:image as the fallback), not from the media page,
  whose header shows the viewer's. **A picture's title** (the listing's alt text, `FIELDS["title"]` + `"ext"`, no request: gallery-dl cuts the alt text at its last dot
  into filename and extension, `xenforo._title` puts "IMG_1234.jpg" back together) is `Media.name` -- the file name's
  last resort and what a tile says; `Media.filename` stays empty (it drives `_local_names` adoption and `_from_memory`, and a title is not a
  file name). **A tile of a picture that has no `filename` says `Media.name`, not the last part of its address** (`gallery._fname`; `NOT_FILES`:
  "index.php", the route of every picture on a forum that routes through `index.php?`, was what every tile said). **The date comes from the
  list page, not from one request per picture** (v0.51): gallery-dl's `metadata` asks every picture's page (a minute for a page of twenty,
  at the forum's login lane) and throws the tile's time away otherwise; `gdl_run.py`'s mode `xenforo` (`_gdl.items(trace="xenforo")`)
  reads the `<time datetime>` of each tile on the pages gallery-dl fetches (`tile_dates`, our own regex; no gallery-dl code is copied) and hands
  it to its record of the picture as `date`, so `Media.posted` is set and the gallery sorts the forum's pictures among the other sources'
  (before, a forum had no dates at all and its posts alternated with whatever else was waiting). **The hook is installed in `config.load`**:
  gallery-dl builds the pattern of the forums it answers for from `extractor.xenforo` when its extractor module is *imported*, so a module imported
  before the config is read knows none of ours ("Unsupported URL" for every forum -- found with a fake forum, `forum.test` in /etc/hosts and a
  local server). **v0.51's first version read the time of the page's footer for every page's last tile**
  (the tile ran on into the footer: `tile_of` now cuts a tile at the `</div>` that closes it, `tile_dates` takes a time only from inside) -- "pictures of
  the 12th were mixed with the 23rd" was a footer's "today". **A tile with no time at all is dated from the picture's own page, but only for the ends**
  (v0.52, `xenforo._fill_dates`; **in a sync too since v0.108** -- the user, 2026-12-08: a forum file carried the minute it was downloaded, and "newest" in Windows Explorer has to be the forum's order: every file the time it was posted at. A sync that asked nothing left `Media.posted` empty, so `_stamp` had no date to give): a forum numbers its media as it
  goes, so the id is a clock that only runs forward; the lowest and highest id of a batch of twenty are read from their pages, then the middle of the
  widest gap until it is under two days or `ASKS` (7) pages were read, and the pictures between are placed by id -- wrong by no more than the gap they sit
  in. `_dated` remembers every date by (host, id), so the next listing asks nothing it knows. **A date the page knows later replaces nothing that was
  exact** (`gallery.info` sets `Media.posted` from the picture's page always: exact wins over an estimate). **Dates must survive the places they pass:**
  `snapshots.save` keeps a date the old snapshot had for a post when the new look has none (a forum that says no time); a seeded source re-keys the posts waiting in
  its buffer when the live page brings dates (`_Source._redate`: the sort key was fixed at the seed, from a snapshot without them); and a forum snapshot
  with an undated post is never `fresh` (`seed`), or the live page that brings the dates would not be asked for an hour. A forum whose pages say nothing keeps
  `posted=""` as before. **The small picture comes from the list page too** (`gdl_run.tile_thumb`, the field `thumb`, `xenforo._tile_thumb`): without it the grid
  downloaded and shrank the original of every tile -- megabytes, where the forum's own thumbnail is ~30 KB, the largest part of a forum gallery's wait. It must be the
  picture's own (`<media id>-<hash>` in its name: an avatar first in the tile is not), on the forum's host or a public one, `data-src` before `src` for a lazy-loading
  theme. Made-up markup only; a tile whose markup does not fit gives none and the grid is made from the original as before. **Checked against made-up pages, not a real forum** -- the tile markup (`itemList-item js-inlineModContainer`, a `<time datetime>` inside)
  is gallery-dl's marker plus a guess; the viewer's `info()` still gives the date of a picture that has none. **Speed of a forum's gallery** (v0.55): while somebody waits (`net.waiting()`) gallery-dl's gap between the pages is `OPEN_SLEEP` 1.5-3.0 s instead of 2.0-5.0 (not X's 1-2 s: a forum has no daily budget and answers a bot check with a rest of hours); **when the forum is the gallery's only source (`net.sole()`, `interactive(alone=True)`, set in `_Gallery` for a card with one readable source -- every card a follow list makes) no date is asked for at all** -- the first page used to wait for up to seven page requests, and the forum's own order is the order (`_Source.last`); the viewer asks the exact time when a picture opens. With other sources the asks stay, but **every exact time read is an anchor for the whole forum** (`_clock`, setting `xenforo_clock:<host>`, thinned at `MAX_CLOCK`, never an estimate): the media ids run on for the whole forum, so another member's batch is placed between anchors already known and asks only where no two anchors within `CLOSE` bracket an end. **A picture is placed only between two known times, never beyond the newest or the oldest** (a failed ask must not give every picture posted since the date of the last anchor); thinning keeps the lowest and the newest anchor, and the shared dict is only touched under `_clock_lock` (copies go out, the setting is written outside it). **`_Source.seed` treats a forum snapshot with undated posts as fresh when the forum is the gallery's only source** (`alone`), or every opening of such a card asked the forum again. Not measured against a real forum (made-up clock: asks fall as anchors accumulate; a linear fake clock needs hundreds before the two-day rule is met). **Everything else the forum knows of a picture** (description, who, when, size, views) is asked when the viewer opens it
  (`xenforo.info`, `/api/gallery/info`, one request through the forum's lane, kept per gallery; a site gets this by having an `info(media)`;
  the date it finds is put on the item): gallery-dl's `metadata` would ask for every picture of a listing page.
- **A forum behind Cloudflare that shows its pages to visitors needs no login: a visitor pass** (v0.106, `accounts.login_in_window(visitor=True)`, `_forum_page`, `pass_ran_out`; README's plan): Manage Accounts > XenForo > *Pass the check only* (the add row and every forum row that is not logged in; *Renew pass* on a pass) opens the forum's front page in the login window; once the page is one of the forum's own (`<html id="XF">`) **and** Cloudflare's `cf_clearance` is there, the cookies and the window's User-Agent are saved as `xenforo:<host>` with `visitor: true`, `how` "visitor pass". `logged_in()` stays False (no follow list, no account check, no careful gap between artists, no usage bar), but `account_for` / `headers_for` / gallery-dl's `_options` read the file, so every request to the forum carries the pass with the User-Agent it is bound to -- the browser earned it, nothing is disguised. A login made in that window anyway is saved as a login. A forum page with no `cf_clearance` for four looks ends with "needs no pass". The forum's check met again (a 403 bot page or `cf-mitigated: challenge`, `net._get`) marks the pass expired (`pass_ran_out`, once); a `cf_clearance` past its own date reads as expired in `accounts()` without asking. Saving the pass lifts the bot-check rest (`_login_changed` -> `net.lift`). `checks.py` (`forum_pass_checks`: a made-up window); **not seen against a real Cloudflare forum**.
- **`match()` must accept what `normalize()` writes** (v0.59): `normalize` turns `members/12` into `media/users/12`, and `match` knew only slug.id and
  `members/<digits>`, so a forum that leaves the name out of its addresses stored a source that was "unsupported" on the next read (`kind_of` looks at the
  address every time). `xenforo.NUMBERED` (members, media/users, media/albums) takes a bare number; `threads/<digits>` stays refused (nothing XenForo-only
  in it). **A login's `base` can be wrong** -- the window stores the base of the page it was opened from, and one from an add-on's page (`example.com/watched`)
  is no folder of the forum, so every route below it 404s: `_member_of_login` tries the host's root once after a 404 and `following` writes the base that
  answered back (`accounts.update`); `_attachment_pages` does the same for a link with such a folder in front (both routes again from the root, after the
  link's own two). **The follow list is the members the login follows, not its followers** (a follower is nobody the user chose; the first draft of this
  change imported both lists and made 102 cards of strangers).
- **A forum's avatars and gallery thumbnails DO carry its login** (v0.79 tried the opposite, `accounts.PUBLIC_FORUM_PATHS`, to spare the forum's daily count -- 130 avatars of 3000 requests, the pages were the 2600 -- and v0.81 took it back): a forum for members only answers a visitor's request for `/data/avatars/` with a 403, so every card's picture was "sent no picture" (the user's log of 2026-11-28, 40 cards at once after the update). Only PoiPiku's picture hosts (`accounts.PUBLIC_HOSTS`) are asked for without the login: they serve public renditions and signed links.
- **A forum that stayed quiet is read faster** (v0.59, `net._friendly` / `_unfriendly`, `FORUM_PACE` 1.0 s, reading breaks 40-80 requests / 6-20 s): after
  `FRIENDLY_AFTER` (12) requests with a forum's login that went through without a word the forum's lane drops from `LOGIN_PACE` (2.0 s) to 1.0 s (the gap is
  still drawn at random, 1.0-1.6 s) -- the careful lane made a list of followed members take twice as long as clicking through it (41.7 s -> 22.1 s for 119 rows).
  **Any word from the forum ends it for `FRIENDLY_REST` (6 h; 24 h until v0.85)** (setting `unfriendly`, survives a restart): a counted refusal (401, a 403 that is no guess), and every
  `pause()` (a bot check, a 429, a 409, three refusals) -- **but not the day's budget** (it is Sourcerer's own limit: a site that spent its 3000 was read carefully the next day) **and not a
  forum's own "you may not view this"** (`net._forum_page`: a 403 whose HTML carries XenForo's `id="XF"` -- the application speaking, about THAT page, counted like a refused file: once per page, eight
  different ones rest the site, never the careful lane). **Why it mattered** (the user's log of 2026-11-28, "the download speed dropped again insanely low"): a member's profile page, read for a picture,
  answered "Oops! We ran into some problems" and put the whole forum on the careful lane for a day, where files go one at a time, 8 s apart (`_rhythm`: a site that said a word is read at the careful lane
  for FILES too) -- 6439 files would have taken 14 hours; and v0.81's wrong rest and a spent day's budget had stamped it the same way. `db.init` lifts every stored stamp once (`unfriendly_v2`).
  A new login (`lift`) starts the count afresh. Only `xenforo:` logins can earn it -- pixiv, X, Patreon,
  pixivFanbox and Fantia keep the careful lane for lists and pages (their *files* follow the speed chosen, *One speed choice* below). Gallery-dl's own reads of a forum (`sleep-request`) are not part of it. Measured on one real forum only.
- **A forum without the Media Gallery addon is listed from its attachment browser** (`xenforo._attachment_pages`; its member pages 404, so gallery-dl has
  nothing to list). `pages()` first asks **the forum's front page `index.php?media/`**, once per forum (`_uses_media_gallery`): XenForo answers an unknown route
  with a 404, so a 404 means "no gallery" and anything else -- an answer, a refusal, an error page -- means the gallery route exists and the card goes to gallery-dl as
  before. **Never ask the member's own gallery address instead**: a member the gallery does not know 404s there on a forum that has one, and one such member would
  switch the whole forum away. A rest or a network error raises (nothing is kept, nothing goes to gallery-dl behind a pause). The browser is
  `members/<id>/attachment-browser/` (`page-N`; `index.php?members/<id>/attachment-browser/&page=N` -- the route the link was pasted with, the other tried once on
  page 1 after a 403 or 404), whole posts newest first, one tile per file: `<a href=".../posts/<post id>/"><img src=".../attachments/<bucket>/<attachment id>-<hash>.jpg"
  alt="<the uploader's file name>">`, read attribute by attribute (`_tiles`). **Nothing a page says is an address Sourcerer goes to**: the post (`posts/<id>/`) and the
  file (`attachments/<id>/`) are built from their ids on the forum's own host, and only the small copy is taken from the page, kept only on the forum or on a public host
  (`_thumb`, `net.public_https`, cached per host) -- a forum must not point Sourcerer, and its login, into this machine or network. The file answers with the raw original and
  **no Content-Disposition**, so the tile's alt text is the name (`_name`: a text with no real extension -- "v2.5" -- names no file, the content type gives the
  extension; no text at all, the id names it); `remote_key` is `xenforo:<host>:a<id>` (the `a` keeps it apart from a gallery's); `preview_headers={}` makes the gallery fetch
  even the small copies with the login; a video is known by the extension. **Every request of this path is a guess lane** (`_get`: `net.guess()`) -- a 403 on an address worked
  out here says nothing about the login. **An attachment id is not a clock** (a later post can carry files uploaded earlier), but **a post id is**, so files are dated by
  their posts through the media gallery's own placer (`_fill_dates(_post_clock(host), posts, ordered, _post_times)`: a clock of its own, kept as the setting
  `xenforo_clock:<host>/posts`; only the batch's own posts go into `_dated`, the neighbours a page carries are anchors): the tile shows no time, a post's page shows it above its files (`_read_times`: XenForo prints each post twice, the first anchor is the one,
  the page's opening datetime dates the thread), and one read of a post's address -- it answers with the thread page -- dates every post on that page, each an anchor.
  In a sync too (v0.108; `_post_times` keeps what the page names for `_attachment_address`, `_keep_page`, so the download of the same post reads nothing again), not when the forum is an open gallery's only source and the posts run newest first. **A member the Media Gallery does not know** (the forum's front page answered, so it has the addon, but `media/users/<member>/` is a 404 -- a member with no gallery, or a deleted one) has nothing to list: `pages()` ends quietly (an info line) instead of "could not be reached" at every sweep (a failed look is never stamped read, so it came back at every start). **Never the attachment browser as a stand-in** (v0.81 did): its page for such a member is the forum's error page with no forum markup, `_wall` read it as a bot check and the whole forum rested six hours (the user's log, 2026-11-28; `forum_pause_v1` lifts that rest once). **v0.94: only where the member's own profile page -- a forum page (`_FORUM`), not an error page -- links to their attachment browser** (`_has_attachment_browser`; a forum whose gallery holds nobody's pictures, the members post them in threads): then the walk is the attachment browser's. A profile that cannot be read, or that is no forum page, is a no and never a rest. **The walk never ends on
  a short page** (a tile that is no picture has other markup, so pages hold fewer readable tiles without being the last): it ends on a 404 or a page that brings nothing
  new (a page past the end answers with the last one); a page with no tiles goes through `_wall` **on every page, not only the first** -- a bot check in the middle is a
  `SlowDown` and the forum rests, never "the end" (sync would mark the source complete and the rest would never come). No page cap of its own: sync's `MAX_PAGES` counts the
  batches. **How a forum pages its browser is not known beforehand** (v0.86; the user, 2026-11-29: "it fetched about 20 files, the attachment browser of one forum has over 200"): page 2 was asked for as `page-2`
  (`&page=2` behind `index.php?`), a forum that pages the other way answered with the first page again, "a page that brings nothing new" read as the end, the source became *complete* with one page and its early stop never
  looked further. `_att_url(style=)` writes both forms (`"path"` = `page-N`, `"query"` = `?page=N` / `&page=N`); **the form the forum's own links use is taken** (`_pager`: the links on a page to this member's browser, numbers and form
  only, never followed -- the walk builds its own addresses), **what an earlier walk of the forum found to work is asked first** (`_page_style`, per host, in memory), and **when page 2 brings nothing new (or a 404) before any form was
  proved, the other form is asked once** (one request more for a member with a single page on a forum nobody has proved yet). **A walk that never got past page 1 although the forum's links name more pages is an error**
  ("names N pages ... ended after 1"), never the end and never complete; once it got past page 2 a pager that counts more than the browser serves is only a warning in the log (the forum's own count). **The end is in
  the log** ("attachment browser of <member>: N files on K pages (nothing new on page K+1)"; with one page of 10+ files also the *shapes* of the browser's links, `_shapes`: host and numbers taken out, so a forum that pages a third way shows
  how); a reader that stops early (a look, a complete source's early stop) logs nothing. `db.init` walks the sources with files from a browser (`xenforo:<host>:a<id>`) to the end once more (`forum_pages_v1`: `complete = 0`).
  **The made-up forum of `forum_checks` had one page**, so no check could see this: `forum_paging_checks` has three pages, both forms, a 404, a pager, `index.php?` and a forum that pages no way (the old walk gets 4 of 12 there).
  **Not seen on the user's forum** -- if it still lists one page, the log line with the link shapes says what the forum does. The viewer's `info()` gives such a file (told by its key, `xenforo:<host>:a<id>`: `_is_attachment`) its post's own time and -- v0.94, only when the post's own part of the page (`_own_files`: anchor to the next post's anchor; the whole page names the neighbours' files too) shows this one file AND the page's schema block is that post's (its `datePublished` is the post's time: the block describes the thread's opening post) -- the block's title, author, views, likes and replies; the time comes from one read of the post's page, which teaches the clock
  one read that teaches the clock (the thread's title, author and counts are not the file's) -- and a media item is never given a guessed time (`_fill_dates` keeps what it reads there as an anchor). A follow list's picture may hang on a class (`avatar-u<id>-s`) instead of a `data-user-id` (`_rows`).
  Written from a handoff of a live test on one real forum and checked here only against a made-up one: markup of another addon version or theme may not match `_tiles`.
  **A 403 there is told by its page** (v0.95, `xenforo._members_only`; the user's card said only "refused access (403)"): the forum's login page (`data-logged-in="false"`, `data-template="login"`) with a login saved is a
  login that did not take (`LoginRequired`, a warning in the log), a XenForo page of a logged-in member is the forum refusing that account, said in its own words (its `blockMessage`), a guard's bare 403 stays a refusal.
  A forum card whose name another card has gets the forum in brackets, not the member number (`follows._who`: "Artist (forum.example)").
  **The number in a tile's small copy is the DATA's id, not the attachment's** (`data/attachments/<bucket>/<data id>-<md5 of the file>.jpg`; the route
  `attachments/<id>/` wants the attachment id, and XenForo numbers the two apart -- an upload nobody attached, a file two posts share): on a forum where they differ
  `attachments/<data id>/` is **another member's file**. That was "the viewer shows the right picture and, once the original has loaded, a completely wrong one"
  (the user, 2026-11-03; "open original post" was right: it comes from the tile's link), and a sync saved such files under the artist, keyed `xenforo:<host>:a<data id>`
  -- the keys stay (remote_key is forever), so **files saved before are not repaired and a key already saved is never fetched again**. `xenforo.resolve(media)` is the site hook
  that fixes the address (asked by `gallery.picture` -- large, mid, and the grid when there is no small copy --, `gallery.download`, `snapshot_picture` and `sync._fetch` for an
  item whose site has one; `None` for a gallery's files): it reads the page of the file's post (`_attachment_address`: the thread page, every attachment on it remembered by
  (host, data id); the link around each small copy, and the pictures a post shows inline at full size by the name in `alt`, in the post's own part of the page only) and gives
  that address. With none it tries the data id **only against the md5 in the small copy's name** (`_md5_check`: a file of another hash is never shown, never kept in the
  gallery's cache -- checked before `_once` stores it --, never left as a part file; a refusal and a page that said nothing are remembered for `RETRY_AFTER`, so a viewer opened
  again fetches neither the page nor the wrong original again) and otherwise raises: the viewer keeps the small copy and a sync fails the file. Checked by `.github/checks.py`
  against a made-up forum whose numbers differ; **not seen on a real forum** (the data-id naming is from XenForo's source, not from the user's forum).
  A thread's attachments still go through gallery-dl.
  **A sync's page reads for resolving attachments take turns** (v0.71, `_attachment_address`, `_page_locks`, `_read_posts`): twenty files of a post or of a thread's page each read that
  page for themselves (24 workers, and the forum's lane lets one page through every 1.0-3.2 s), so a post with six pictures was six page reads and a forum's whole speed was a page
  every two to three seconds -- 83 KB/s on a made-up forum with five pictures a post and a thread each (`measure_speed.py forum normal 8 5`), 40 page reads for 40 files, **the same 85 KB/s with Normal's new numbers**: the
  page lane, not the file lane, was the limit there; a forum with ONE picture per thread stays page-bound (143 KB/s: a page read is 0.4 s and the lane's 1.0-1.6 s after it). Now one read at a
  time per forum, each looking again at what the reads before it taught (`_known`) before it asks: 8 page reads, 811 KB/s. **A post's page is kept whole for `RETRY_AFTER`** (`_read_posts`: what it
  named by data id AND by file name): the first version kept only "read lately" and answered "does not say" for the second picture a post shows inline (found by its name, never by a tile) -- the
  guessed data id then fetched another member's file, which the md5 refused and the sync counted as a failure (the review of v0.71 found it; `forum_checks` has a post with two inline pictures).
  Somebody waiting (`net.waiting()`: the viewer's large picture -- `gallery.picture` reads inside `net.interactive()` when `viewing` -- and a
  download in the gallery) does not take the turn: the lane lets him go first. Checked by `.github/checks.py` (`forum_checks`, threads at a barrier).
- **Clips, sounds, animated WebPs, plain attachments and cropped thumbnails** (v0.69; `sources/kinds.py`, `xenforo._media`, `Media.crop`, `net.fetch_picture` /
  `net.sniff` / `net.NoPicture`, `gallery.picture` "whole", `gallery._no_still`, `server.gallery_picture`, `galWhole` / `galShape` / `galMarkVideo` in app.js):
  "some WebP/video from the forums work, some do not; thumbnails are zoomed in" was several causes, and the review of "all formats shown right" found the same
  gaps on other sites. (1) **A file's type is told by its name** (`kinds.type_of`, one table for pictures, clips, sounds and plain files -- `kinds.FILE` -- used by
  XenForo, pixivFanbox, Fantia, Mastodon; `kinds.typed(name)` is the `{"mime", "video"}` a `Media` gets). A media-gallery item's address ends in `/full`, and
  **its `ext` is cut from the uploader's TITLE, not from the file** (a clip titled "Sunset" says nothing): that guess is only a head start, the bytes decide
  (3, 5). pixivFanbox and Fantia gave no type at all, so their mp4 files were pictures (tile with a photo icon, the whole clip fetched as its "thumbnail").
  A sound or a clip is `item.video` (the viewer's player plays both); **a clip, a sound or a plain file with no small picture has no tile picture** (`_no_still`:
  `thumb` is "", the tile shows the play icon or a name) and `gallery.picture` answers `NoPicture` for every size but the viewer's -- also the Artists view
  (`overview`, `snapshot_picture`), which downloaded whole clips to find no still. (2) **A server's type table may not know WebP or WebM and answers
  `application/octet-stream`**: `fetch_picture` reads the first 32 bytes of such an answer and judges them with `net.sniff` (a HEIC is an image no engine shows,
  not a clip), and **only then** reads on -- a zip is never downloaded to find out it is no picture. **`allow_video=False` refuses a clip or a sound from its
  headers** (every caller that wants a still: grid and mid pictures, "whole", snapshots, profile pictures, site icons -- before it, any octet-stream or video
  answer made `limit` meaningless and cost up to 300 MB). (3) A clip is held to `video_limit` (300 MB), not a picture's 40 MB, and kept in memory apart
  (`VIDEO_MEMORY`, `_cached_video`) so one clip does not push every thumbnail out; a clip the viewer cached is never handed to the grid as a picture.
  (4) **No HTTP Range**: a `<video>` asks for ranges and some engines do not start without them -- the proxy answers 206 from the bytes (`make_conditional`); the
  library's file route already did. (5) **The viewer's last resort for a picture that will not load is a `<video>`** (also where the grid's picture is there: a
  forum's clip always has its small copy), tried *before* the grid's picture stands in; it marks the item and its tile as a clip when it plays (`galMarkVideo`) and
  says so when nothing shows (`galUnplayable`). (6) **The forum's thumbnail is a fixed-size CROP** (square): Full mode learned a square from it and stretched the
  crop into the real shape -- "zoomed in". A crop says nothing of the shape: the tile ignores its load (`own.crop`), and in Full the **whole** picture is laid
  over it (`item.whole`, size `whole`: a copy of `WHOLE` (960) px made in memory -- or the file itself when it moves -- from the original, which is **not** kept; the
  viewer's cached one is used when there is one) and that tells the tile's shape (`galShape`; the viewer's load corrects it too). It is an ordinary grid request
  (`first=False`, the `browse` lane, no priority). **This is the one case where the grid downloads an original** (the forum's only other size is the crop);
  Squares keeps the crop, an item in the library has the library's thumbnail and no `crop` (`item()` drops it), a clip or an attachment never has one. A WebP / APNG
  with no small copy is shown as the file when it moves (`imaging.animated`), else a small picture is made as before. Checked by `.github/checks.py`
  (`media_checks`) and in Chromium against the real server with made-up files (an untyped clip with a crop poster, a zip, a clip that cannot play, an animated WebP,
  a wide crop in Full mode: its tile is 3:1 and wears the whole picture); **not seen on a real forum**.
