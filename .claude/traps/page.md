# The page

Read before working on `static/app.js` / `app.css` in general: preferences, views, the list, keys, logs, the activity bar, CSS traps. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **The page's own preferences live in Userdata, not in the web view** (v0.54; `server._ui_prefs`, `/api/ui.js`, `/api/ui`, the first lines of `app.js`):
  the window listens on a free port picked at every start, so its origin -- and `localStorage` with it -- was new every time, and pywebview keeps
  no storage at all in its default private mode: the view, the sort orders, the picture size, the hidden sites and the open artist were back to the
  defaults at every start and so after every update. Every `sourcerer.*` key of `localStorage` is mirrored into the setting `ui_prefs` (not in
  `config.DEFAULTS`, so `/api/settings` never shows it; at most 80 keys of 8000 characters): the server's copy is put back by `/api/ui.js` *before*
  app.js runs (a script tag, so the reads at load see it), keys only the browser has are sent once, and `Storage.prototype.setItem` / `removeItem` send
  every later change (400 ms debounce, flushed on `pagehide`). A new page preference needs nothing but a `sourcerer.`-prefixed key; one that must not
  reach Userdata gets another prefix. Reset deletes it with the other settings. Checked with two ports and a fresh browser profile.
- **The activity bar writes what changes at every poll in place** (`data-dyn` text, bar width, speed, file) and rebuilds only when its structure
  changes: comparing the whole markup still rebuilt it at every poll of a running download and swallowed the click on Cancel.
- **CSS class names are global.** `.empty` is the empty-state block (10vh
  margins): a status dot with that class grew 188 px tall; `.error:empty`
  (hide an empty form message) hid every `.dot.error`, which is always
  empty. Name modifiers for what they mean where they are (`.dot.blank`) and
  give page-wide rules an element (`p.error`).
- **A class named `logo` is the 34 px brand mark** (`.logo`): a chip given it (`.chip.logo`) was 24 px wide, its mark spilled over
  the next chip and the grey backgrounds overlapped -- `.chip.logo` sets `width: auto`. Look at the head with several sites after
  touching those rules (a test page and Playwright's `chromium-1194` are enough).
- **Logs** (`config.LOG_FILES`, `desktop._logging`, `/api/logs`): `sourcerer.log` is the program's story (a line: time, level, module, text;
  every start opens with a `=== Sourcerer vX started ===` line), `console.log` is only what the process prints itself -- warnings and
  crashes; INFO is no longer copied into it, it made the two files read alike -- `update.log` the update helper's steps, `setup.log` the
  Windows installer's. `Logs/README.txt` says which is which, and Activity > Log files opens a viewer (the end of each file, a filter,
  *Problems only* = WARNING and ERROR with their traceback lines, Copy). A new log file goes into `LOG_FILES`. **The viewer reads
  entries, not text** (`logEntries`, `drawLog`): a `=== ... started ===` line is a heading, a new day a heading, a line a table row
  (time | level badge | module | text; empty columns shrink away), a traceback folds under its line (`<details>`), the same line said
  again in a row is one row with ×n -- **never across days**: *Problems only* drops the INFO and start lines, so a warning of every start
  stood as one row under its first day. A line without a time joins the stamped entry above and is shown (update.log's `setup failed`
  line has no time); only a traceback folds. console.log has no times and no level, so there a `Traceback` opens an entry its indented
  lines and the exception line join, and only a traceback is an error (a warning that names `ConnectionError` is none). When the view is
  cut (the last 600 lines), the lines without a time before the first with one fold into one entry. `checks.py` (`log_view_checks`)
  runs `logEntries` in node. **Copy hands on the raw lines** (`LG.raw`), not the table.
- **Three views, one window** (`S.view`: `artists | gallery | recommended`, localStorage `sourcerer.view`; `setView` / `showView`, the
  switch sits beside the logo): **Gallery is the Browse that was**, so every Browse key and poll is guarded by `S.view === "gallery"`
  (`load()` opens the artist only there, or the page asked a gallery to open under a hidden view). **Artists** (`renderArtists`) is a
  list of big cards with the newest **eight** pictures of each artist (`gallery.OVERVIEW`, `AV_PICS`; the artist's picture, name and site marks are large: 96 px / 20 px / 28 px), **made only from what is already known**: `/api/overview?ids=` (up to 60
  cards, asked 24 at a time as they come near the screen) -> `gallery.overview`: the newest posts of the card's source snapshots, a post
  already in the library showing its own file (`/api/thumb/<file>`), else `/api/snap/<source>/thumb?k=<remote_key>` (`gallery.snapshot_picture`:
  takes a post by its key out of the snapshot, never a URL, fetched from the CDN through `net.fetch_picture`, shrunk to 480 px **in memory**:
  no picture on disk). **No site's API is asked and no login lane is used**; the snapshot's age limits are Browse's (`SEED_AGE`,
  `OFFLINE_AGE`), a card with none shows its newest downloaded files, else nothing. Unpickling a snapshot is the cost, so `gallery._snap` keeps
  the last 40 MB of them. A click opens the artist in Gallery (`avOpen`), the right-click is Browse's menu. A new place that lists many
  cards with pictures must go through `overview`, never one `open_gallery` per card. **The entries have a slider of their own, and it changes their HEIGHT only** (v0.90 made it scale the whole card and put smaller ones side by side; the user, 2026-11-30: "it should only affect the height, not the width" -- a card is always the list's width now):
  `#av-size` (setting `sourcerer.artists.size`, 30-100) sets `--av-s` and the pictures' `aspect-ratio: calc(1 / var(--av-s))` (100 = the square it always was, 50 = twice as wide as high, cropped, at any window width) and `--av-t`
  (`avFit`: 0.55 at 30 up to 1 at 100), a `zoom` of the left part (avatar, name, marks), so a shorter entry is shorter all through and more artists are in sight. **Avatar 124 px, name 26 px, marks 34 px at 100** (v0.91, the user: "a bit bigger"; the gallery's head
  has a 56 px avatar and a 22 px name for the same reason). Ctrl +/-/0 and Ctrl + wheel act on it in this view, on the gallery's pictures in the gallery.
- **Browse's list** (`renderBrowseList`): the order (*Alphabetic | Latest activity | Favorites | Source*; the logo
  is part of Source's group heads) and the number beside a name (*Logo | Images | Downloads | Downloads (%)*; **the default is Source + Logo**, v0.97, the user -- *Sources*, a count of accounts, is gone; the
  second choice) are kept in localStorage; the numbers are never an order (the user's wish: two clean lists). **A group head folds its artists** (Source's sites, **Alphabetic's letters**, **Latest activity's times**, Favorites / Others; chevron,
  `data-grp`, kept in localStorage `sourcerer.browse.folded` under `s:` / `n:` / `t:` / `f:` keys; a search shows everything it finds, folded or not).
  **Alphabetic groups by the first letter or digit** (v0.90, the user: "an a-z sorting that folds, like Source"; `nameLead`: a leading `_` or emoji does not count -- `_name` stands under N --,
  accents and width are taken off, groups `0-9`, `A`-`Z`, `Other` for another script or nothing but symbols; **the order follows the group**: rank, then the name without its leading symbols, then the whole name --
  the same tie-break in every order). **Latest activity groups by the time of `activityKey` with the gallery's own labels** (`dayLabel`: Today, Yesterday, 2 days ago, 3+ days ago, 1-3 weeks, months, years; "No activity yet" last);
  `keyTime` turns the key into a number (the stores write "YYYY-MM-DD HH:MM:SS" in UTC, a site's post date is ISO, a bare date is that day here) and the order compares numbers -- strings of mixed forms
  would put two groups of one label apart, and a head is written wherever the key changes. **The Artists view has the same four orders, groups and folds** (v0.90, the user: "the same filters in the Artists view, with the same
  settings"): `brArrange(found)` is the one place that orders and groups (Browse's list and `renderArtists` both call it), `brGroupHead` writes a head, `brFold` folds (`S.brFolded` is shared, so a letter folded in
  one is folded in the other), and `brSortTo` is the one choice -- the two selects (`#br-sort`, `#av-sort`) always say the same (`sourcerer.artists.sort` is gone; the Artists view's own order, once *Latest activity*, is not read any more).
  Source order puts an artist in every site's group, so the Artists view can hold several cards of one artist: update them with `querySelectorAll`, never `querySelector`. **Favorites with no favorite set shows nothing**
  but "No favorites set yet" (`arr.none`; the user: an empty list, not everybody); with some set it is still Favorites first, then Others.
  **Latest activity** is `activityKey`: the newest post a look saw (`sources.latest`, set by
  `snapshots.save` from the posts' dates), else the last download or look; a card with nothing known goes
  last -- its `created` is the day it was imported, and as a sort key it put every imported follow first.
  *Source* groups under the site's mark, name, a line and a count; **an artist stands in every group whose site it has an account on**
  (v0.55, `siteSources`: Artist A on X, pixiv and Mastodon is in three groups, one entry per site name -- two accounts on one server stand once; a
  card with no readable source stands once, where its main account is; no source last). A group's count is its entries; **"All artists" is still
  the number of artists**, and the open artist is marked in one group only (`S.brAt`, the
  group clicked last, `data-site` on the items; Up/Down step through the entries as shown). **Images is the number *posted*, not what
  is downloaded** (`totalOf`, per source `srcTotal`): the most of what the library has of the source (`files_all`: every file it listed, a
  duplicate that was not kept too), what the last look found waiting (`pending`), what the newest posts ever showed (`sources.seen`, set by
  `snapshots.save`: any card that was opened or scanned has a number) and what **the site itself says** (`sources.posted`: pixiv's list of
  works and X's `media_count`, both in an answer a look makes anyway -- `sources.note_total`; **no request is made for a number**; Bluesky's and
  Mastodon's counts include text posts and replies, so they are not used). A "+" stays while a source was never walked to its end
  (`complete`) and no site count covers it (`srcExact`). Downloads is `file_count`, the percentage their share (the same picture on two sites is
  posted twice, so the share can stay below 100 %). "All artists" carries the same number for the whole list (Sources: the number of
  artists). The choice **Logo** (*Source (Logo)* until v0.97) shows the marks of the sites the card's accounts are on instead of a number (`siteMarks`, `.br-n.marks`). The
  **green auto-download cloud marks a card that downloads by itself, and only that** (no grey one
  for the others, and never a choice of the number); the switch *Auto-download* beside the head's
  Download button (`#br-auto`) and the artist's right-click menu (edit, auto-download, refresh,
  download, open folder, **Copy link** (v0.91: one entry per account of the artist, "Copy link: X" when there are several -- `menuLinks`, `copyText`), put files in upload order, merge, delete -- the keys `Enter A U D O M Del`, the order has none) turn it on and off.
  **There is no "Download all", and since v0.85 no "Refresh all" either** (the user's rule, 2026-11-29: the toolbar button is gone; its half that asked the follow lists is *Refresh follows* in Manage Accounts, its other half --
  reading the cards with auto-download -- is the automatic refresh and the one at every start). An artist is refreshed by its own Refresh (the head's button, the menu, `U`, and **F5 / Ctrl+R** for the open artist; in the Artists
  view and All artists those two keys only keep the page from reloading), by opening it when its last look is older than Automatic refresh's hours, and -- with auto-download -- by the sweeps. A sweep (`sync.enqueue(None)`) is the
  cards with auto-download, looked at *and* downloaded, each held for those hours after its last read (`_cooling`) -- no other card, a listed one never read included (v0.86: the scan of those is gone, see *A listed card is in no automatic
  sweep*). Comparing a card's
  posts with its library is what costs the time (a card never downloaded reads `REFRESH_PAGES` pages every time, its first page
  never being in the library): so **the automatic refresh and the refresh at every start look at the cards with auto-download only**
  (`sync.enqueue(None)`: `WHERE listed = 0 AND auto_download = 1`) -- nothing downloads every artist on one click. **Favorites** (`artists.favorite`, `/api/artists/<id>/favorite`, menu entry and key `F`, a gold star in the list):
  only a mark, it changes nothing about syncing; the order *Favorites* puts them first under a group head, and a merge keeps
  the star. A card that syncs shows a spinning ring in place of its number, a card that WAITS in the queue a still, dashed one (v0.85: every queued card spun, so "why does it spin when one artist downloads?" -- 25
  cards waited behind one forum download). The list is
  replaced only when its markup changed (it is redrawn on every poll while a sync runs, and
  replacing it swallowed a click that began before). The *Add artist* button at the bottom
  opens the new-card dialog.
- **Settings > Auto-download** (v0.85; the pane was *Sync*, with the sync icon -- it has the cloud of the card's auto-download mark now, and *Updates* got the download arrow so the rail shows no icon twice): *Automatic refresh*
  (a select: Off, 3 hours, 6 hours, **8 hours** -- the default since v0.91, the user's wish; twelve before, an install on twelve moved once: `refresh_8_v1` --, 12 hours, Day, Week; `refresh_hours`), *Refresh at every start* (`scan_on_start`) and, on Windows only, *Run in the background when Windows starts* (`autostart`). The activity
  bar has no pill for it (the user, 2026-11-30: "I don't want / need it"). The follow switch is not here any more (Manage Accounts). The "Sync" of the user's words is "Auto-download" and "Automatic sync" is "Automatic refresh" everywhere the page
  says it: a new text must not bring the old names back.
- **A failed file in the activity log is a link**: `sync._fetch` and the give-up line pass `post` and `key` (the remote key)
  with the event; the page (`#log` click) opens the artist's gallery, asks for more pages until an item with that `key`
  is among them (`item.key`, the newest come first; at most 120 tries) and scrolls to it, where it flashes (`galReveal`); the arrow
  at the row's end opens the post on the site (`/api/open-url`); a picture the site no longer lists opens its post instead.
- **Keys act on the open artist** (`S.brArtist`, `artistAct`): there is no card selection any
  more -- the cards' keys once did nothing in Browse, which was the "shortcuts don't work".
  Up/Down/Home/End pick the previous or next artist (the gallery opens 250 ms after the last key),
  Ctrl+wheel and Ctrl +/-/0 size the *pictures*. A picture open has its own keys, in a capture
  listener ahead of the page's: arrows, `D` download, `O` open post, `Esc`. A key that a
  browser reserves (Ctrl+N opens a window in a plain browser) has a plain twin (`N`).
- **`.spin` is the ring that circles; only `.logo-hero.spin` bobs.** A global `.spin` rule meant
  for the update overlay's logo made every site spinner hop. On a chip the state sits on the
  logo (a dot in its corner, a ring round it), so it never changes size.
- **The page reloads `/api/state` at most every `LOAD_GAP` while a sync runs** (`loadSoon`): a sync
  changes the poll's key at nearly every card, and each reload was the whole state (a thousand cards,
  1.5 MB) parsed and redrawn -- the window stopped answering during "Refresh" of everything. The answer
  itself is one query for all sources, not one per card. A new per-card query in `server._artists` is a
  freeze waiting for a long list.
