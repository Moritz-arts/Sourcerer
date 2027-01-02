# The gallery (Browse)

Read before working on `gallery.py` and the gallery in `app.js`: All artists, snapshots, the grid, the viewer, downloads from it. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **All artists never asks a login site** (v0.43; `gallery._Source.seed`, `offline`): the accounts of a cookie login (X, pixiv, Patreon, pixivFanbox,
  Fantia, forums: `accounts.careful`) are shown from the snapshots the looks saved (a sync, an artist opened on its own or its Refresh) and never
  asked there -- v0.38-v0.41 read every one live on each opening, 291 X follows spent X's whole day (the v0.42 gate that kept it to half was
  only a patch: what a site can bear is unknown and the account is what gets locked). A snapshot of such a source is shown up to 30 days old
  (`OFFLINE_AGE`; Patreon's thumbnail links expire: 7 days), a source without one shows nothing and its chip says "N accounts not looked at yet";
  the chip is hollow with the tooltip "from the last look ... Open the artist (or its Refresh) to read it". **What asks the sites is an artist opened on its own, its Refresh and the
  syncs of auto-download cards** (nothing scans every card since v0.70, and there is no Refresh all since v0.85), and a finished sync opens the gallery again from the fresh snapshots. An artist opened on its own is read live -- unless its snapshot is fresh
  (see *Browse opens from snapshots*: Automatic refresh's hours). The better design would be one feed per login site (dropped from the plan by the user, 2026-12-06; not built): X's Following timeline (`HomeLatestTimeline`, mapped to the cards by author), pixiv's `follow_latest`, Patreon's stream, the Mastodon / Misskey home timeline, a forum's news feed -- filling a metadata-only timeline; **first measure with a real login whether a feed shows every post of every followed account**.
- **A `None` must never go into `gallery._cache`** (v0.46; found in the user's log of 2026-10-20..22): `picture()` asks a site's `animation(m)` for the
  large view of every item, and pixiv's answers `None` for a work that is no ugoira -- `_once` handed that to `_kept`, which stored it and then
  tripped on `len(data[1])`. Every pixiv still logged "animation of ...: 'NoneType' object is not subscriptable", and the entry stayed in the
  cache: the next time the cache was full `popitem` met it ("gallery picture: 'NoneType'...", pictures missing), `_forget` met it on closing
  (500 on `/api/gallery/close`, "gallery reaper" in the log: the reaped gallery stayed). `_kept` ignores an empty answer, `_forget` and the eviction
  skip one, an animation that failed or does not exist is asked for once per open gallery (`_no_animation`), and a ugoira whose `ugoira_meta`
  has no frame list says so ("pixiv: no frame list for this animation").
- **"All artists" reaches back a time window first** (Settings > Appearance, `browse_window`: 1 week by default, 2 weeks, month, 3 months,
  everything; `gallery.WINDOWS`, only All artists -- one artist is read as far as the page scrolls). Sources give their posts newest first,
  so once the last post a source has waiting is older than the window (`_Source.enough`) it is not paged any deeper, and one whose next post
  is older (`beyond`) hands out nothing; `more()` then says `older`, and the page ends the grid with *Load older posts* (`galEnd`,
  `/api/gallery/older`: the window moves back by its own length). The first page of every source that is not on a login site is still asked once, so the number of
  accounts is the cost that remains; the window spares the deep paging (a login site is never asked there: see *All artists never asks a login site*). An undated post never ends a window.
- **A site is told by its own name and icon** (`sources.site_name`, `sources.MANY`): Mastodon, Misskey, XenForo and the boorus are software many
  sites run, so "Mastodon" said nothing -- the gallery's chips and tiles, Browse's Source groups and the viewer name the server, the forum's
  host or the booru (`describe()` gives `site` and `host` beside `label`, which stays the software for logins and the card dialog; the
  gallery's `label` and `source` are the site name, `kind` and `host` say which). `/api/site-icon/<host>` fetches the site's own icon
  (favicon.ico, else the one the front page links) -- also of a site the sprite has no mark of (2027-01-02, the user: "profile picture as well as source icon should be fetched": Itaku, Inkbunny, Kemono, Pawchive and
  SubscribeStar stood there as words) --, only for a host a source or an offered account (`recommend.addresses`) has, through `net.fetch_picture`, as a 64 px PNG **in memory** (the
  no-pictures rule), a miss not asked again for an hour -- **five minutes when the site failed instead of answering** (`_flaky`: 5xx, 429, no answer; `ICON_FLAKY`): the user's forum that answered 502 for a day showed no logo in the log of v0.86-v0.88 ("no icon for ... answered HTTP 502"), and an hour's memory of a moment's outage kept it away; the page (`siteLogo(label, kind, host)`) falls back to the software's mark when it does
  not load (`ICON_FAILED`: the time of the failure, asked again after `ICON_RETRY`, ten minutes -- a forum that rested when its tiles were first drawn gets its icon later; the server keeps a miss for an hour, so a retry costs nothing). `G.hidden` is keyed by the site name now, so each server hides on its own.
  **A forum's icon is looked for where the forum sits, not at the host's root** (v0.89, `server._icon_places`, `_site_icon_from`, `_icon_links`; the user, 2026-11-30: "one of the two XenForos still has no logo"): the route took the host alone, so it
  asked `https://host/favicon.ico` and `https://host/` -- and a forum in a folder (`host/forum/`) keeps its icon links on its own front page, where the root is another site or, for a guest, a bot check ("Verification" page for every path). Each source's
  *base* is known (`xenforo._base`: scheme, host, folder), so the places are tried in order: the base's `favicon.ico`, **every icon its front page names, best first** (`rel` icon / shortcut icon, the largest declared size first, then the touch icons; an SVG, a `data:` address and a
  mask icon are no picture Pillow reads -- the first link only was tried before, so a page that names an SVG first gave none), then the host's own root (a **stand-in**: the root may be another site, so an icon taken from it for a forum that has a folder of its own is looked for again after `ICON_STANDIN`, ten minutes -- `_icon_standin` -- or one transient failure of the forum's places would pin it until the next start). **One fetch per host** (`_icon_locks`: fifty tiles of one forum ask at once, and every ask went through the forum's login lane), and a forum that rests
  is a 503, not a failure kept for an hour. **One broken address in a page** (`//[bad`, an unfilled `//[site_url]/favicon.png`: `urljoin` raises ValueError) is skipped in `_icon_links` and the lookup goes on -- it once ended in a 500 that was never cached and asked the forum again at every tile. Seen against one real forum as a guest (root forum: a 64 px icon from its `<link rel="icon">`); the one behind the guard cannot be seen without its login -- **not seen with the login**. `checks.py` (`site_icon_checks`).
- **Downloading from the gallery has three ways, all through `galFetch`** (`/api/gallery/download`, one item): the
  arrow on a tile (hover) for one picture, the *Select* mode (Ctrl-click or the tick on a tile work anywhere,
  Shift-click a range, **Select all / Ctrl+A: every loaded picture the site filter shows, saved ones too** -- v0.85: it left those out, and with the new ones already ticked the button seemed to do nothing; Download skips a saved one --, Esc leaves; `G.sel`, the bar at the foot, `galDownloadMany`: three at a time,
  one toast at the end) for several, and *Download whole artist* (the card's sync, only the sources that are switched on).
  A picture already in the library is never fetched again, whichever way. **A GIF plays** (`gallery._gif`, item `gif`): its
  grid picture and viewer picture are the file itself, not the site's still, and no `mid` / small JPEG is made of it;
  Mastodon's "gifv" is a looping video and plays in the viewer.
- **The site's mark is the only label on a tile** -- in "All artists" the artist's name sits beside it
  (`.gal-name`, cut with an ellipsis): `siteLogo(label)`, no pill, nothing else; a site without a mark
  shows its name. The artist's picture stands beside the title in Browse's head (`#gal-avatar`,
  `renderBrowseHead`, replaced only when its markup changed). **A picture in the library wears the download button itself, green**
  (`.gal-dl.saved`, `--fill-ok`: the same circle in the same corner, always there, white arrow -- not a tick; the grey button that
  turns blue under the pointer is what an unsaved one shows), and the viewer's Download turns into a green *Downloaded* with the
  same arrow. **Saved means the file is still there** (`_Gallery._there`: its path exists, or -- a byte-identical duplicate that
  was not kept -- the file it duplicates does), so a file the user deletes loses its green button; the library changes behind
  the page's back (a sync saves pictures, the file manager deletes them), so `galSavedRefresh` asks `/api/gallery/saved`
  (`_Gallery.refresh_saved`: asks the library again, answers only the items whose state changed, asks no site; **it reads into a new dict and swaps it in, never empties
  the old one first** -- an item asked for in between, a page of `more`, was told "not downloaded" and turned green only at the next refresh) when the window
  gets the focus, when a sync ended, **whenever a running sync of an artist the gallery shows got further** (v0.117, the user: the green button came
  in batches of 20 s during a download; `poll`, `galSyncSeen`), every 20 s while the page is shown and when a gallery comes back from aside --
  which is why a finished sync no longer throws the galleries aside away. `sync._record` keeps a files row's place but points
  it at the new file when the old one is gone (deleted and downloaded again, maybe under another name). A chip
  has no hover circle (`.chip.logo:hover` keeps its background transparent).
  Manage Accounts rows wear the same mark with the status dot on its corner (`accMark`).
- **Browse is the gallery, and the window** (`#browse`; there is no Cards view): the
  artists left, one artist's posts -- or "All artists", one timeline over every card
  (`gallery.open_gallery(None)`) -- right. The filter is **by site** (`G.hidden`, a label
  like "Pixiv"; kept across artists in localStorage) and **only hides** (kept across artists, so an artist whose only site is switched off is empty: the page says "X is switched off -- click its mark above to show it" -- the user, 2026-11-30, took the bare "Every site is switched off" for "the site is not reachable"): the server asks every
  source whatever the filter says (it once skipped switched-off ones, and showing one again
  meant opening the gallery again -- a request storm on every click). *Download selected
  source(s)* is `/api/sync` with `sources` (only when some are off) and `mode: "download"`:
  `sync.enqueue(only=...)` asks just those sources of that card. Every item says its artist
  (`artist_id`): a download goes to *its* card's folder with *its* dedupe rules, in "All
  artists" too.
- **A gallery that is left stays aside** (`GS`, `galStash`, `galResume`; the server's `IDLE`
  and `MAX_GALLERIES` are sized for it): switching artist does not close the gallery -- it keeps
  loading on the server and its posts stay in the page, so picking the artist again shows them
  where they were (scroll too), with one `/api/gallery/state` and no request to any site. Up to
  `GS_KEEP` (6) for `GS_AGE` (15 min); after that, or after a sync ended (`stale`), or after
  the card was edited or deleted, it is dropped and opens again from its snapshots. **A `more`
  or download that answers after its gallery was left must still be stored in it** (the server
  never hands the items out twice) -- only the drawing is skipped (`g !== G`). The picture
  cache was per gallery id until v1.121, which is why reopening a gallery refetched every proxied thumbnail -- see *Pictures are kept by address*. **A login made, renewed or removed closes the galleries that read a source of its site** (v0.91, `gallery.close_for_login`,
  called by `server._login_changed`; the user: Patreon logged in again, the artist opened, and the chip still said "refused access (403)" -- a gallery kept aside holds the old login's error for its fifteen minutes): the page opens it again from
  the snapshots at the next look (the 410 of `galPoll`), and the *open* gallery -- nobody polls it -- is opened afresh when Manage Accounts closes while one of its chips shows an error. `checks.py` (`login_gallery_checks`).
- **A gallery-dl listing of a source past the window is parked** (`_Source.fill`: `SERIAL` kinds in All artists once `enough()`):
  a suspended process stays alive (about 40 MB, still asking the site), a few hundred follows left that many. *Load older posts* reopens
  it and passes over `skip` pages. The pool's queue is a priority queue: an artist's own gallery goes before All artists' sources.
- **The gallery asks its sources at the same time** (`gallery._Source`, on
  `POOL` daemon threads shared by all galleries, each source in its own polite
  lane; a site gallery-dl reads -- `SERIAL`: X, forums -- and every login's
  site is asked one source at a time, the one asked longest ago first, or the
  first cards would starve the rest and sit in pool threads; "All artists" used to
  space a login site's next *card* (`CARD_GAP`, much shorter than sync's
  `sync.next_card()`: somebody is looking) -- since v0.43 its login sources are `offline`
  (snapshots only) and never reach that code, which only an artist opened on its own could use (it has no `spaced`); a fill that
  was queued when its gallery closed or its site went off does not run): the first page leaves once
  something can be shown and `SLOW` seconds have gone for the rest, later pages
  wait `SLOW_LATER` -- a slow source (X through gallery-dl, a forum) comes with
  a later page instead of holding the fast ones up -- **but never with posts older than the last one it gave** (v0.106, `HOLD` in `_Gallery.more`; the user,
  2026-12-08: "the gallery cannot put the posts of different sources in time order"): pages come newest first, so a source whose next page is on its way may
  still have posts down to its `last`; an older post of another source waits for it (the page gets what is in order, asks on, and that call waits up to
  `HOLD`, then the post goes and the page sorts). Before, the fast source filled the grid's end alone and the slow one's posts of the same days were slipped
  in above what one was looking at. `gallery_order_checks`. A source whose waiting
  items run below `AHEAD` gets its next page in the background, one page ahead
  and no further, only while the gallery is open. A download asked for in the
  gallery runs inside `net.interactive()`: ahead of what waits in the site's
  lane and without the login lane's reading break (the gaps between requests
  stay). Small pictures from a host with no login use the speed row's `preview`
  lane and those from a site that wants the login its `browse` lane (*One speed
  choice*); originals and anything else with a login keep `HOSTS` and the login lane.
  A login lane's first request of such a download or page goes at the row's `look`
  pace instead of the 2-3 s of a sync; an artist's gallery (not "All artists") runs its listings in
  `net.interactive()` too -- somebody is waiting for them.
- **Browse opens from snapshots and checks the site meanwhile**
  (`gallery._Source.seed`, `_Gallery.start_checks`). A source with a snapshot
  puts its posts in the buffer at once (`FAST` grace instead of `SLOW`: the first
  screen is there in milliseconds), and `open_gallery` already starts its live
  first page -- and `more()` and `status()` start those that could not begin
  (their site's lane was busy: X, forums, login sites are asked one source at a time; seeded
  or not), or the spinner would run for ever. `loading` means "the first page is still to
  come" -- a later page in flight is not loading. The page shows **a spinner per site chip while `loading`**, a green
  dot once `checked`, orange on an error, and polls `/api/gallery/state` (no site is
  asked) while any source loads. What the live page has that the snapshot did not
  is counted (`new`: the posts before the first one the snapshot has -- by that post, not by
  position, so a deleted post or 70 new ones count right; a snapshot more than a page behind
  counts `SEED_PAGES` pages and then gives up) and put aside (`_Source.late`); **the page takes them at once into the open gallery** (v1.132, the user: "I clicked
  the artist for the newest, why must I press a button?" -- until then a pill offered to open the gallery again): `new_posts` of the state says how many wait,
  `galTakeNew` asks `/api/gallery/new` (`take_new`: numbers them like any item, asks no site), appends them to `G.items` -- **an index is a tile's and the viewer's
  name, never insert into the middle** -- and puts the tiles in front; `galOrder` places them by date. At the top they are simply there; further down the first
  picture in sight keeps its place (`scrollTop` is corrected) and the pill "↑ N new posts" only scrolls up. The live page is saved as the
  source's snapshot as soon as it arrives. **A fresh snapshot stands in for the live check** (v0.50, `gallery.FRESH` 5 minutes in All artists, `FRESH_LOGIN` an
  hour on a cookie login's site there; **an artist opened on its own: `gallery.fresh_artist()`, Automatic refresh's hours (eight by default) on every site -- but only while the guard `reuse` is on; off (the default since v0.91, the user: "when I click an artist it scans live anyway: show the newest state, no time limit") it is 0 and every opening reads the site, All artists' FRESH / FRESH_LOGIN included, even with Automatic refresh off** since v0.70 -- the click reads it, then it is left
  alone, the twin of `sync._cooling`; `_Source.seed` sets `fresh` and `checked`, a look of any kind -- a sync, Refresh, an earlier opening -- stamps
  `snapshots.Snap.fetched`): opening the same artist again, or a card a sweep just read, asks no site. The live listing starts only when the posts
  of the snapshot are all shown (`_kick`; the prefetch of `more()` skips a fresh source while it has posts left, `not (s.fresh and s.buffer)`), from
  its first page as ever -- what the artist posted meanwhile is counted as new then, a few minutes later than before, and *Refresh* on the artist reads
  the site at once. The chip's tooltip says so (`fresh` in `state()`). Without this every opening cost one request per source, a logged-in one on
  X, pixiv and Patreon.
- **Pictures are kept by address, for every gallery, and the grid's are fetched before the page asks** (the user, 2026-12-18: "some sources are quick, the
  XenForo ones take for ever -- when I click a source the data must be there at once"; the user chose memory only, no thumbnails on disk -- README's promise
  stands). Measured with a made-up forum and the real lanes (60 grid pictures, the page's four at a time; the made-up server needs a listen backlog over
  16 -- Python's default 5 drops connections and a retried SYN costs a second): 7.2 s at 0.4 s per answer and the same again at every opening; now
  2.2 s the first time (the first 24 in 0.9 s) and **0.0 s, no request, every time after** (0.15 s per answer: 6.1 s -> 1.0 s, the first 24 in 0.4 s). Three causes: (1) `gallery._cache`
  was keyed by gallery id and item number and dropped when the gallery closed, so every opening asked the forum for every picture again -- it is keyed
  by address now (`(address, "")`, `"whole"`, `"small"`; a post's `info` and animation by source and remote key), shared by all galleries within
  `MEMORY` / `VIDEO_MEMORY`, and `_forget` drops only `_no_animation`. **A picture found by address is checked for the item that asks** (`picture`'s
  `fetch`, `download`): a forum's guessed attachment address may hold another item's file, fetched and checked for that one. (2) The page fetches
  pictures that go through Sourcerer four at a time (`GAL_AT_ONCE`: the browser's six connections to Sourcerer are shared with everything else), so a
  forum's grid waited one answer per four pictures while a CDN's loaded at once (the page loads those itself) -- `gallery.more` puts every item whose
  `thumb` is the proxy's on `_ahead`, `PREFETCH` (16) daemon threads fetch them at once (the lanes' own limits hold them: twelve on Normal), the page's request
  finds the picture kept or waits for the fetch on its way (`_once`); an item of a gallery the page left (`_shown`: the last one asked for items) is
  not fetched on. Only `thumb`: Full mode's `whole` is an original. (3) The browse lane kept the level's `pause` (0.1 s on Normal) between two pictures,
  and both picture lanes took six at once -- twelve now, see *net.md*. `checks.py` (`media_checks`, `forum_checks`, the lanes). Not done: thumbnails on disk (the user said no), warming artists nobody opened.
- **The gallery lists every post from the site, never from the library** (v0.97, the user, 2026-12-03: "remove that feature completely"): v0.78-v0.96 listed the posts past a complete
  download's newest page from `files` (`_Local`, `reads_library`, setting `browse_library`, Settings > Appearance > *Older posts from your library*) -- gone with its setting and its check.
  A downloaded post still shows the library's own picture (`item()`: `mine`), and All artists still never asks a login site (its snapshots only).
- Browse's state poll (`galPoll`) runs only while a source of the open gallery is loading
  (and once when a gallery comes back from aside), slows down, and reopens a gallery the server
  closed; every path that ends a gallery's loading (no cards, a failed open) must clear `G.loading`.
- **Squares or Full** (`S.brFit`, localStorage `sourcerer.browse.fit`): *Squares*
  is the CSS grid of square tiles; *Full* is TrackImage's "ratio" layout done in
  `galLayout` / `galRows`: rows of whole pictures, each row scaled to fill the width, the last
  row not stretched beyond `GAL_LAST` x the target height, shapes clamped to
  0.3-4 (`galRatio`), a picture whose shape is unknown counts as square until it
  loads (the grid listens for `load`, then re-lays out 150 ms later); a resize
  re-lays out after 60 ms. Leaving Full clears the inline sizes. **JS only decides which pictures share a row; the browser sizes them** (v0.90, the user's
  "big gaps, uneven spacing, rows that do not fill the width"): each tile gets `flex: <shape> 1 calc((100% - gaps) * share)` and `aspect-ratio: <shape>` (`.gal-grid.justified`
  is a wrapping flex box, `align-items: flex-start`), the shares of a row sum to all of the grid minus 0.5 px, so a row fills the width and its pictures are equally high
  for the width the grid has NOW. v0.89 wrote a width in pixels per tile for the width of the moment: when the grid was a pixel narrower (a fractional width on a scaled
  screen, a layout older than a resize), the last tile of every row wrapped into the next line, the lines mixed two rows' heights and ended short. Never size tiles in pixels
  from `clientWidth` again. **The last rows are laid out again together** (`galRows`: the last `GAL_TAIL` rows plus the short one, cheapest division by how far each row's
  height is from the target), so the last row is as full as it goes instead of whatever the greedy rows left; a short row keeps `GAL_LAST` x the target height and is as wide as
  that makes it (`share`). A shape is never written
  back as a default (it would stop the `load` handler learning the real one), and
  `.gal-body` always shows its scrollbar (`overflow-y: scroll`): one that comes and goes
  changes the width the rows are laid out for, and the layout flickered for ever. **Only a tile's own picture tells its shape**
  (`img.parentNode === tile` in the grid's `load` listener): the tile of a Mastodon, Misskey, forum or booru item holds the site's icon too
  (`siteLogo`, a 64 px square `<img>`), and it loads long before a proxied thumbnail -- it was heard first, `data-ar` became 1 for every tile and
  **Full looked exactly like Squares** on those sites (the user, 2026-11-03: "I change the view and nothing happens"). A test of the layout needs
  thumbnails that arrive later than the icon (proxied: `/api/gallery/<g>/<n>/thumb`, delayed) -- with data URLs the thumbnail wins the race and the bug hides.
- **Show days** (v0.79; **since v0.97 no setting -- *By date* always draws the days**: v0.94 made `show_days` default on, but an install that had stored "0" kept it, and *By date* sorted without a single head -- the user took it for "not sorted by date"; the old key is ignored, `db.settings` reads only `config.DEFAULTS`' keys; the tiles are put in date order either way: testers read the server's order as "the gallery is random"; **v0.94's *By date | By source* switch is gone too** (v0.97, the user: "remove completely"; the tiles are always by date); every day's head
  **folds** (`S.galFolded`, `sourcerer.gallery.folded`, keys `d:<label>`; a folded tile has the class `folded` -- `galLayout`, `galNeighbour` skip it like `hidden`); `galDays` / `galOrder` / `galNeighbour` / `dayLabel` in app.js): a line with a label between the groups of the gallery -- Today, Yesterday,
  2 days ago, 3+ days ago (3-6), 1 / 2 / 3 weeks ago (to 29 days), 1 month ago ... 11 months ago, 1 year ago ... -- in one artist's gallery and in "All artists". **It only draws, but it puts the tiles in order first**:
  the server hands posts out newest first, not strictly (All artists lets a slow source come with a later page, whose newest posts would stand below older ones and bring "Today" back after "1 week ago"),
  so `galOrder` sorts the TILES (**v0.97 left its call at the end of a comment line and nothing sorted** -- "two users saw the gallery mixed"; `gallery_order_checks` looks for the call) (DOM only, stable, from the first one out of place; the items keep their numbers; an undated post takes its predecessor's time, one at the very start the first dated one's) and the viewer's previous / next **and a Shift-click's range** (v0.98: it took the item numbers, scattered over a sorted grid) follow
  the shown order (`galNeighbour`); switched off, the tiles go back to the server's order. Groups are calendar days in the local time (a bare date is that day here, not in UTC); a post with no date (PoiPiku,
  some forums) has no group of its own, a gallery with no dates has no lines, tiles of a site switched off do not count. The lines are `.gal-day` elements **inside `#gal-grid`** (`grid-column: 1 / -1`,
  `flex: 0 0 100%`): code that walks `grid.children` must skip them (`galLayout` ends the row at one; `galSharpen` finds no item for them) -- rebuilt by `galDays` after tiles are added, a gallery comes back from aside,
  a site chip is switched and the setting changes (`applySettings`). Checked in Chromium against made-up items (both layouts, a late batch, the viewer's order); `checks.py` has the setting.
- **The date filter only hides** (v0.105, `#gal-when`, `WHEN`, `whenOut`, `tileOut`, `galFilter`, `whenSet` in app.js; the README's plan): a span (From / To, or Last 7 / 30 days / year) hides the tiles
  outside it, as a site chip does -- **`tileOut` is the one test of "shown"** (site chips, the filter, Select all; a new filter goes into it). Nothing is asked for it: the grid pages on while the end
  stays in sight, and stops at a page that is all older than the span's start (`G.pastWhen`, *Look further* in `galEnd`). An undated post has no place in a span and is hidden while a filter is set. Kept
  across artists for the session, never stored (a filter nobody remembers setting reads as missing posts). `.menu.gal-when-pop`: `.menu` alone is `position: fixed`, and the panel opened off screen.
  Checked in Chromium against the real server and a made-up site (spans, a span far back that pages on, swapped dates, Select all).
- **Right-click on a picture**: the grid offers *Download this picture* and **Copy link** (v0.91: the post's own address, `item.post`; not for a picture that has none), the viewer also *Copy picture*
  (`#picmenu`, `galCopy`: fetched through `/api/gallery/<g>/<n>/large` -- a CDN's own picture would taint the
  canvas -- converted to PNG, the one format every program takes from the clipboard). **The viewer's bar is at
  the top** and starts with the site's mark, then the artist's picture and name, the date, Open post,
  Download and the X (red, as every X that closes a dialog). **A click on the dark around the picture closes
  it** -- but the picture is the stage's whole box with `object-fit: contain`, so "outside" is computed from
  its natural shape (`outsidePicture`), never while zoomed. **Double-click zooms** (2.5x about the cursor, again
  to reset), **the wheel zooms** (1x-8x about the cursor), a drag moves a zoomed picture (`Z`, a transform on
  the stage's images; a drag's own click must not close the view: `Z.moved`); a new picture starts unzoomed.
  *Settings > Appearance > Site mark on the pictures* (`tile_logo`) hides the mark in the corner of the
  grid's tiles (`.no-tile-logo` on `<html>`); in "All artists" the artist's name stays.
- **A tile's download shows its progress, and a tile says its file's name.** `net.watching(fn)` (a thread-local) hears
  every chunk `net._stream` writes with the Content-Length; `gallery.download` keeps `(done, total)` per item
  (`_Gallery.progress`) and `/api/gallery/progress` hands it out; the page asks every 350 ms while a download of the open
  gallery runs (`galProgress`) and draws a green ring round the tile's button (`--p`, 0-100; a turning arc when the site
  does not say how big the file is, `.indet`); the picture is not greyed. `item.fname` is the site's name for the file
  (`gallery._fname`: `Media.filename`, else the address's last part if it looks like a file, else the post's short id), shown
  along the top of a tile on hover and in the viewer's info line. **Pixiv's ugoira** plays in the viewer: the large view
  asks `site.animation(media)` (`pixiv.animation`: pixiv's viewing ZIP -- one request, `originalSrc` -- into an animated WebP
  in memory, at most 400 frames and 1280 px) while the grid keeps the still; a download still builds the lossless WebP from
  the original frames (`_fetch_ugoira`). **Double-click** on the viewer's picture zooms or, when zoomed (also by the wheel),
  fits it again; it is read from the mouse-downs too (`zoomToggle`) and a click within 700 ms of it never closes the view.
- **Gallery pictures go through one pooled session** (`net._picture_session`, `fetch_picture`):
  every request of the page runs on a thread of its own, so the per-thread `_session()` built a
  fresh TLS context and handshake for each of sixty thumbnails -- most of the wait (8 pictures:
  5.1 s -> 1.7 s). It takes no cookies; a login's go per request as ever. `gallery.picture`
  keeps the bytes **by address**, not by size (`_once`): a site whose grid picture is also the
  viewer's (a booru's sample) is asked once, and the viewer opens at once. The viewer fetches the
  next two pictures once the open one has arrived (`galPrefetch`).
- **The grid picks the picture by the tile's size -- there is no quality setting** (the user, 2026-12-08: *Quick*/*Sharp* went in
  v0.112; "large tiles must not be blurry, small ones need no large picture"). An item carries its `thumb` and, where the site
  has one, its `mid` (the largest rendition below the original: pixiv's 1200 px master, X `name=large`, Bluesky's fullsize,
  Patreon's `default_large`, a booru's sample; a downloaded picture's `/api/thumb/<id>?s=1200` beside the 480 px one). The page
  learns each source's small size from its first pictures (`G.box`, their long side) and `galPick` hands a tile that is already
  wider than that (`galTileW` x devicePixelRatio) the `mid` at once -- no blocky stage; what is not known yet, and a tile the
  slider or Full mode widens later, `galSharpen` sharpens (no slack since v0.112: 20 % showed). A site with only the original
  (Mastodon, Misskey, forums) keeps its small preview -- the original is never fetched for a grid (the one exception: Full
  mode over a forum's cropped thumbnails, *Clips, sounds...* below).
- **Grid pictures must be sharp enough for their tile**. Sources hand out their own small sizes
  and the tile decides how far it is stretched: pixiv 540 px (360 was blocky), danbooru 720,
  Gelbooru/Moebooru/e621 the sample instead of the 150 px preview. Full mode spreads a wide
  picture over a whole row, so a tile that the thumb cannot fill (width x devicePixelRatio >
  1.2 x its natural width) gets the item's `mid` -- a screen-sized rendition that is neither
  the original nor the thumb (`/api/gallery/<g>/<n>/mid`, the preview lane, no priority) --
  laid over it (`galSharpen`). An original (Mastodon's, a forum's) is never `mid`.
- **The browser opens six connections to Sourcerer, no more.** Proxied
  pictures wait in a site's polite lane; fifty asked for at once held back
  the large view, the next page and the state poll for a minute. `app.js`
  loads them four at a time (`GAL_AT_ONCE`), near the screen only -- the viewer's
  request and the state poll are the other two of the browser's six. Since v1.122 the page no longer sets the pace: the server
  fetches a page's pictures as soon as it hands the items out (twelve at once under 'normal', see *Pictures are kept by address*),
  so the page's four mostly pick up what waits in memory -- the large view shows the grid's picture until its own arrives.
- **Pikura is GPL-3.0.** Its gallery was studied for ideas (pixiv's small
  previews with a Referer); none of its code may be copied here.
