# Sync and the queue

Read before working on `sync.py`: refresh vs download, sweeps, the queue, streaming, resuming, snapshots. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **Hot paths must not scan `files`.** `files` has indexes for the page's counts (`source_id, path` / `artist_id, path`) and for
  lookups by `path` and by `sha256` alone; without them /api/state took seconds with a thousand cards. `sync._decide` looks the sha
  up and stats only other sources' phash candidates; `sync._adopt` globs and hashes **outside** the global `_save` lock. `net._store`
  only marks state dirty, `_flush()` writes it outside `net._lock` (every request takes it). `accounts.load` caches the file text by
  mtime. `/api/state` leaves out `pending_keys`.
- **A sweep leaves a source alone for Automatic refresh's hours after it was read** (v0.45, flat since v0.70, the hours are the user's choice since v0.85: `sync._cooling`, `db.refresh_hours`, `sources.looked_at`): the user's rule
  (2026-11-23) -- an artist rarely posts every few hours, so a source read less than that long ago is not read again by a *sweep* (the automatic refresh, the refresh at start),
  on every site, whatever the artist's activity and whatever a backlog (v0.45-v0.69 graded the gap by `sources.latest`:
  12 / 24 / 72 h on a login site, 1 / 6 / 24 h on the others, the shortest for a backlog -- dropped: one rule the user can say in a sentence; a stopped download
  is carried on by the next sweep *after* those hours, or at once by Refresh / Download on the card). **Never held back:** a card somebody asked
  for by name (Refresh or Download on a card: `enqueue([ids])` is not a sweep, `_auto` marks the sweep's cards) and a source never read. **`looked_at` is set only by a
  read that worked** (`look()` without an error, and `snapshots.save`, so Browse's first page counts too): a look that failed, or met a resting site, is
  no reason to wait; `db.init` fills it once from `last_checked` for looks without an error (`looked_at_v1`). A sweep says once, when it is done,
  "N sources were left alone, read lately (X 120, Pixiv 40, ...) -- a sweep reads one again after 8 hours" (`_cooled`; 12 until v0.91) -- "nothing happened at the start" must be answerable
  from the log; the per-card Refresh always reads.
  **Opening an artist in Browse counts as a read, so it must download what it shows** (v1.126, `gallery._download_new`; the user, 2026-12-26: "artists on auto-download show new pictures that are never
  downloaded"): the gallery's first page sets `looked_at` (`snapshots.save`), the sweeps then left the card alone for the hours, and every opening began them again -- a card somebody looked at daily was never
  swept. Now a card with auto-download whose first page in Browse holds a post the library lacks (not one given up on, `GIVE_UP`) is queued like its own Refresh (`enqueue([id])`). `checks.py` (`browse_download_checks`).
  **One time for everything** (v0.85, Settings > Auto-download > **Automatic refresh**: Off, 3, 6, **12** (the default), 24 or 168 hours; `db.refresh_hours`, `config.REFRESH_CHOICES`, anything else is the default): it is the look gap of a sweep
  (`_cooling`), the interval of the automatic refresh (`sync._auto_due`, `next_auto`, drawn 0.85-1.2 times the hours so it is no clock; **a `next_auto` that is missing -- a first start, the hours just changed -- is drawn from now, never
  due at once**, or the refresh at start and the automatic one would both fire) and how long an artist opened on its own is shown from its snapshot (`gallery.fresh_artist`), so "an artist is read when I open it and its last look is older
  than this, or by its own Refresh" is one sentence. **Off (0) means nothing is read by itself**: no sweep at the start, no automatic one, a source that was read is left alone by every sweep, an opened artist keeps its snapshot for as
  long as there is one to show (`fresh_artist` is infinite; `SEED_AGE` still drops one that old) -- a source never read is still read, and a card's own Refresh always reads; the follow lists have their own switch and schedule
  (Manage Accounts). The old pair (`auto_sync`, `auto_hours`) moved over once (`refresh_v1`: a choice made on purpose is kept, the hours as the nearest choice; nothing chosen is the new default of twelve hours).
  Checked by `.github/checks.py` (`cooling_checks`, `settings_move_checks`, `queue_checks`).
- **Sync and download are two jobs** (`sync.enqueue(mode=...)`, `_sync_artist`).
  *Sync* (`refresh`) only looks: `_glance` reads at most `REFRESH_ITEMS` posts /
  `REFRESH_PAGES` pages of each source, keeps them as the source's snapshot, and
  `_looked` stores how many are not in the library -- **per source**
  (`sources.pending`; `artists.pending` is their sum, the card's "N to download", via
  `_set_pending`), so a source that failed, rests or was left alone keeps its count and one
  that was not asked about (Browse's filter) is not forgotten; no walk through the history,
  nothing marked complete. A download sets each source it read to what is left of it (failed,
  cut off, rested).
  *Download* walks and downloads as before. With no mode asked for, the card
  decides: `artists.auto_download` on = a sync (the button, the automatic refresh, the refresh at
  start) downloads too, off = it only looks. Queue rules (`enqueue`): a full
  download covers whatever waits; a restricted one (Browse's Download all) joins a
  restricted wait and is dropped from a full one -- and **nothing widens a restricted
  download** (a plain sync asked meanwhile changes nothing: it would download the sources the
  filter left out). A download the wait or the running job cannot take -- a look is waiting or
  running, a restricted download of other sources runs -- is kept in `_followup` and
  enqueued when that job ends (`_work`), so it is asked for, never lost; `enqueue` counts it
  as added, `cancel` drops it. A download asked while the card's look is running is queued behind it.
  Download buttons (Download all, Browse's Download selected source(s), the menu's Download, Create & download)
  always send `mode: "download"`. **Existing cards keep downloading**: `db.init`
  switches `auto_download` on once for every card that exists (setting
  `auto_download_migrated`); a card made later starts with it off. A single
  picture saved in Browse takes one off `pending` only when the last look counted it
  (`sources.pending_keys`, the first `PENDING_KEYS` of them; `sync.pending_down`).
- **Snapshots are the shared "newest posts"** (`snapshots.py`, table
  `snapshots`, one row per source, at most `KEEP` posts, merged so a short look
  does not throw away a longer one). Sync (`_scan` of a site that does not skip
  known posts, `_glance`) and Browse write them;
  Browse reads them. They are **pickled `Media`** (pixiv's
  `fetch` is a `functools.partial`; a closure or lambda would not pickle -- the
  snapshot is then simply not kept), read back through an unpickler that builds
  only what `snapshots.ALLOWED` names (`Media`, the fetch functions of pixiv, ArtStation and Tumblr,
  `functools.partial`) -- **a new site whose `Media` carries a `fetch` must add it there** (`checks.py`, `snapshot_fetch_checks`; ArtStation's and Tumblr's were forgotten until v1.137: snapshots refused, nothing of them in Browse or the overview until the site had answered); any
  other callable of Sourcerer's own (`_gdl._start` is a bare `Popen`) would run a command out
  of a Userdata that somebody else made. Dropped when `Media`'s fields changed (`SHAPE`).
  `save` merges so that the newest page leads, older posts beyond its reach follow (while
  they were last seen less than `TAIL_AGE` ago: `snapshots.tail`, kept apart from `fetched`
  because a merge carries posts over without seeing them again and their links expire), one it
  skips over (deleted on the site) goes, and a page that shares nothing replaces the
  snapshot (no gap is kept); it never raises into the look that made it. Their URLs can be stale: Browse always checks the
  site again, hands out the live copy of a post whose link may have changed, and does
  not show a snapshot older than `gallery.SEED_AGE` (Patreon's thumbnail links expire).
- **A sync scans first, then downloads -- except a download asked for on the card, which streams** (v0.86, `sync._sync_artist`: `stream`, `hand_over`, `_scan(emit=)`, `_stamp_run`; the user: "Checking sources" of an artist with
  thousands of files took minutes before the first file came). The classic path reads the whole listing, then `_hold_rest`, `_timeline`, downloads: the card can show "downloading 87 / 240" and a sweep is capped.
  A streamed run gives each page's new files to the download pool the moment `_scan` has read the page (`emit`, after the site's cap), so the window says *Downloading 12 / 340+* (`cur["scanning"]` while a source is still
  being read; the total grows) from the first page on. **What the end of the classic path does with the whole list is done per page** (`hand_over`): the source is set `complete = 0` at its first files
  (stopped half way, its early stop would skip what was never saved), `net.clean_parts` once per folder, the per-source counts of what is left (`remaining`, `unsettled`, which `_set_pending` and `_held` read). **Not streamed:**
  a sweep (the automatic refresh, the refresh at start: capped at `SWEEP_FILES` and held by `_hold_rest`, which needs the whole list) and several sources under `master` (the master's copies must be there first).
  **Times:** `_timeline` needs the whole listing (the images of one post a few milliseconds apart, an undated post between its dated neighbours, a file saved again at the time it had), so a streamed file is saved with what it carries
  (its post's date, else the time it was saved) and `_stamp_run` puts the run's times on the files when the downloads are done. A run that never gets there (the program closed) leaves those first times; *Put files in upload
  order* sets them right. The listing and the downloads of one site now run at the same time (lanes of their own: pages on the login lane, files on the bulk lane / another host), but they count against one daily budget.
  Artists wait in a queue; cancelling stops after the current file. A source is
  marked complete only after a sync went all the way without a failure. `checks.py` (`stream_checks`: a listing that waits before its third page; Cancel; a failing listing; a sweep; `master`).
- **Refresh at every start** (setting `scan_on_start`, default **on** again since v0.70 -- off from v0.49 to v0.69; "Look for new posts at every start" until v0.85; `sync.scheduler`, 20-60 s after the start, after the login check): the
  same as Refresh -- cards with auto-download download what they find, listed cards are left out; a source read within Automatic refresh's hours is left alone (`_cooling`), so a restart within the day asks no site; **and every login's
  follow list is looked at** (`follows.start`'s first look, 90-150 s after the start; with the setting off the first look comes one interval later -- Automatic refresh's hours since v0.91, 10-14 h before -- the user's wish, 2026-11-29). With Automatic refresh **off** the start reads no artist but still looks at the follows. Sourcerer's own updates
  are checked at every start too (the orange dot on the settings button and beside *Updates* -- v0.86: the same `.br-dot` as *Merge sources*, the page's one "something waits for you" mark; it was violet; in the icons-only rail of a narrow window it sits on the icon's corner, beside it it pushed the icon off centre).
  **A sweep takes what is new, and a bounded amount of it** (v0.79, `sync._scan(shallow=)`, `SWEEP_FILES`, `_sync_artist(auto=True)`; the user's choice, 2026-11-28, after a start sat 10+ minutes on one forum artist).
  (1) A source that is not `complete` -- a few files that never came keep it so -- was read page by page to its very first post at EVERY start (the early stop belongs to a complete source). In a sweep (the refresh at start,
  the automatic refresh) such a source stops at its first known post too: `_scan` answers `walked = None` (no word about completeness; its pending count is left alone), the old backlog is fetched by the card's
  own *Download* / Refresh (`auto=False`: the whole history, no limit). **Not while the card has unfinished files** (`pending`: a backlog held below, or files that failed fewer than `GIVE_UP` times): then the sweep walks
  on. **A source with nothing saved has no known post to stop at**, so a sweep still walks a new card to its end. (2) **That was not the stall in the log** (the user's log of 2026-11-28: the attachment browser's page count
  stayed at 24 while attachments went 219 -> 634 and post pages 77 -> 198 in 35 minutes): it was a DOWNLOAD of a backlog of hundreds of files, which holds its site's exclusive lane while the cards behind it wait. So a
  sweep downloads at most `SWEEP_FILES` (200) files of one card, the newest first; the rest is held (`_held`: `failures` rows with count 0, so `pending` is not empty and the next sweep walks on), its sources are not
  complete, the card says "N of M new files this time", and the sources are NOT stamped as read lately (`looked_at = NULL`: the next sweep -- the next start, the automatic refresh -- goes on at once, not after the hours).
  `checks.py` (`sweep_checks`). **Download whole artist walks a COMPLETE source to its end too** (`_scan(whole=)`, set for `mode == "download"`: the button, the menu, the card's
  "download now"; 2026-12-08, the user: "it downloads only what is loaded and visible, the gallery shows newer pictures when I scroll that are never downloaded"). A
  complete source stopped at its first page with a known post -- right only if everything older was saved, wrong for a source called complete with posts missing
  (a walk that ended early, a picture saved from the gallery on top). A sweep and a card's Refresh keep the early stop. **On every press, with no
  pause between two** (the user, 2026-12-09: "Download whole artist simply downloads the whole artist"; an hour's pause per source, tried in between, was dropped):
  a big forum's pages are all read again each time, what is saved already is only listed, never fetched again. The automatic refresh that falls due within `SWEEP_GAP` (30 minutes) of a sweep (`sync._swept`, set by `enqueue`) is skipped (its next time is set ahead).
- **Refresh works on up to `WORKERS` (3) cards at once -- on different sites** (`sync._pick`, `_spawn`, `_running`,
  `_cancels`; the page's `S.sync.active`): a card never starts while another running one shares an *exclusive* site
  (`sync._exclusive`: a cookie login's, or one gallery-dl reads -- `GDL_KINDS` -- whose lock would turn a second listing
  away -- **but only for the sources a sweep would read**: a sweep's card whose source it would leave alone, read less than 12 h ago (`_cooling`), asks nothing there and does not wait for the site (`_pick`, v0.85; 25 cards
  sat behind one forum download to learn in a millisecond that there was nothing to do; a card asked for by name always waits) -- so an X artist's long download no longer holds pixiv up and nobody reads one account's site twice at once; the
  other sites' lanes (`net`) pace whoever comes. A card just picked counts as running (`_starting`) before its sync begins,
  or two workers would both take pixiv. Cancel is per card (`_cancels[artist_id]`, `_cancelled(cur)`); "Cancel" in the
  activity bar cancels every running card and drops the queue (`sync.cancel_all`). The queue is taken in order, except that the card Browse just opened goes first
  (`/api/sync/focus` from `browseOpen`; its sites' pauses are the short `FOCUS_GAP`) and a card whose *careful*-login site
  is still cooling from the last card yields to the first of the next `PICK_FROM` whose sites are not (so 100 pixiv cards
  no longer hold the Bluesky ones up).
  A card's sources on different sites are read side by side (`_sync_artist.look_site`; the ones on one site one after the
  other); a look stops at the first page whose oldest post is in the library (`_glance`: an up-to-date card is one request per
  source -- 2 s for three sources, it was a minute). **Only a cookie login is spaced out between artists**
  (`accounts.careful`: pixiv, X, Patreon, pixivFanbox, Fantia, forums; the speed row's `gap`, `sync.next_card()`; `net.HOSTS` keeps the touchy hosts
  lower): a token or key (Bluesky, Mastodon, Misskey, boorus) is an API
  client with published limits and only gets `net.TOKEN_PACE` between requests, no reading breaks, no gap between cards
  (`net._carries_login` says `True` / `"token"` / `False`; the token lane has its own key in `_hosts`). Galleries use
  the same test.
- **A stopped sync is carried on by the next one** (v0.69; `sync._sync_artist`, `_fetch`, `net.clean_parts`, `_auto_due`): the user asked whether closing the window or losing the
  connection mid-download is picked up again. Files are saved one by one (a `.part` file renamed when whole, its row written after), so what was saved stays; what
  was not is found by the next sync -- **unless the source was `complete`**, whose early stop at the first page with a known post skips older posts that were never
  saved (a backlog stopped half way: the newest are known, the oldest are not). So a source that has something to download is set `complete = 0` when the download
  begins and set back only when the sync went all the way without a failure or a Cancel (the rule the code always said, `Complete only after a sync went all the way`, but
  never enforced for a source that was complete already). **A connection that drops is not the file's fault** (`ConnectionError`, `Timeout`, a body cut off --
  `ChunkedEncodingError`): not counted towards `GIVE_UP`, logged once, and `OFFLINE_AFTER` (4) in a row with none coming through in between leave the rest of the sync untried
  ("The connection is down ... waits for the next sync") instead of 48 workers asking for hours. `_stream` compares the bytes with `Content-Length` (no compression): a
  cut-off picture is an error, never a kept file. A `.part` older than an hour in a card's folder is removed when it downloads (`net.clean_parts`). The automatic refresh is
  `_auto_due` (Settings > Auto-download not off and its time come, kept in `next_auto`, so also after Sourcerer was closed for days): it queues the cards with auto-download that are
  not only listed (`enqueue(auto=True)`), turning auto-download on takes a listed card in, and a sweep still leaves a source alone that was read within the hours (`_cooling`): "every 6 hours" is the sweep,
  not a promise to read every source that often. Checked by `.github/checks.py` (`resume_checks`: a made-up site whose connection drops, then comes back).
- **A file whose connection drops goes on from where it stopped** (v1.127, `net._stream`, `_rest_of`, `RESUMES`): a clip of hundreds of MB that dropped once was thrown away and began at 0 at the next sync, on
  a poor line for ever. The rest is asked for in the same download with `Range` + `If-Range` (the file's strong ETag, else its Last-Modified) and taken only as a 206 that starts at our byte of a file of the same
  length; anything else -- a site without ranges, a changed file, no ETag and no date -- is the dropped connection it was. Nothing is kept between two runs: a `.part` a crash leaves is still cleaned
  up. `checks.py` (`carry_on_checks`).
- **A full disk is not the file's fault either** (v1.127, `net._room`, `DiskFull`, `no_room`, `DISK_RESERVE`; `sync._fetch`): with no room left every file was asked of its site, thrown away and
  counted as failed, and after `GIVE_UP` syncs all of them were given up on -- skipped by every later sync, room or not. `net.download` looks at the free space before it asks (200 MB stay free) and again once the
  length is known; a full disk ends the rest of the sync like a dead connection, a single file too big for what is left does not stop the others. Neither counts towards `GIVE_UP`. A drive that
  reports a size of 0 (some network drives) is not judged. `checks.py` (`disk_checks`).
- **A long walk goes on where it stopped, by the site's own cursor** (v0.106, `sources.Page`, `sync._Frontier`, `_resume_at`, column `sources.resume`; the README's plan): a source that is
  not complete has no early stop, so a first sync of thousands of posts that stopped half way (the window closed, Cancel, the connection, `MAX_PAGES`, a site's cap) read every page
  from the top again at the next sync -- and one past `MAX_PAGES` never got further. A site that pages by a cursor yields `Page`s (`after`: what `pages(url, after=...)` takes;
  Mastodon `max_id`, Misskey `untilId`, Bluesky `cursor`, a booru's lowest id); `_Frontier` keeps `<kind>:<cursor>` behind the last page **whose new files all settled** (saved, a duplicate,
  adopted, given up on) with every page before it -- written as the downloads settle, so a process that dies leaves it; a file that failed, was held (`_hold_rest`, a cap) or never came
  stops it at its page, so **nothing listed but not saved is ever jumped over**. The next download reads from the top to the first page with a known post (what came since), then from the
  cursor; the pages above the jump write no cursor (it would go back). Cleared when the source becomes complete, and wherever a full walk is wanted (`complete = 0` for a new login,
  a PoiPiku password, a dearer pixivFanbox plan: `resume = NULL` with it). A cursor of another kind is not used (a server learned to be a Misskey). Not for a refresh (`_glance`) or *Put
  files in upload order* (it needs every page), and gallery-dl's listings (X, forums, Patreon, PoiPiku, Fantia, Instagram, pixivFanbox's fallback) and pixiv have none. With numbered names
  the files go oldest first, so the cursor only moves once the top has settled: little is kept of a run cut short there. `checks.py` (`walk_resume_checks`).
- **pixiv skips what is saved, but not unfinished works** (`SKIPS_KNOWN`,
  `sync._sync_artist`): a chunk of works whose first pages are all saved is
  not even listed. A work with a page that failed, was not tried (cancel,
  pause, MAX_NEW cut) or is still being retried (`failures`, count below
  `GIVE_UP`) is taken out of that set, or its missing page would be lost for
  good; one given up on is put in, or it would be listed on every sync.
- **The download pool is kept between artists, and nothing else may be called `pool`** (v1.125, `sync._pool`, `_finish`): `hand_over` submits to the name `pool` of `_sync`, and the
  looks of an artist on two or more sites ran in `with ThreadPoolExecutor(len(by_site)) as pool` -- the same name, so a streamed run's files went to those two or three looking threads,
  behind the looks, instead of the level's 24 (the looking pool is `lookers` now). A pool per artist also started cold threads, and every thread builds its own session (`net._session`):
  a new TLS handshake per worker and host for every artist. `_pool(n)` keeps one pool per size for good; `_finish` waits for all its futures, then raises the first error, as leaving a `with` did.
