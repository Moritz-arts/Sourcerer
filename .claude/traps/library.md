# The library on disk

Read before working on dedupe, folders, file names and times, adopted files, profile pictures. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **The same picture from two sources** is found by a 64-bit difference hash
  (`imaging.py`, Pillow): ≤ 5 differing bits is one picture. Only *across*
  sources — two similar posts on one site are usually two versions the artist
  meant. Per artist: `keep_all`, `best` (highest resolution, then the larger
  file; a better copy replaces a worse one already saved) or `master` (the
  master source's copy wins, synced first so nothing is replaced back and
  forth). Byte-identical files are kept once except under `keep_all`.
  Replacing deletes only a file Sourcerer itself saved: **a file `_adopt` took over from the folder is marked `files.adopted`** and
  `_decide` never puts it in the list it replaces (the better copy is kept beside it) -- until v0.106 the mark did not exist and the
  user's own pictures were deleted under `best`, the default (the audit of 2026-12-06). The archive carries the mark, so a card made
  again keeps it; a row pointed at a new download (`_record`) loses it. `checks.py` (`adopted_checks`).
- **Folder layout per artist:** `together` → `<library>/<artist>/`,
  `per_source` → `<library>/<artist>/<site>/`. A change applies to new files.
- **Profile pictures are kept on disk, nothing else is** (the cards' as files, those of accounts *Merge sources* offers in the table `offered`, 30 days: `traps/follows.md`) (the user's wish, 2026-11-28, v0.83; it lifts v0.33's rule "no pictures of our own" for profile pictures only): `avatars.py`, `Userdata/Artists/<artist name>.jpg` (v0.90, the user: the folder was `Avatars`, the files `<artist id>.jpg`), 128 px JPEG (~6 KB), so the list shows its pictures from the first moment, with no site asked. **Thumbnails, previews and a post's pictures are still made in memory and never kept.** `/api/avatar/<id>` serves the file when `artists.avatar_for` (the address it was made from) is the card's `avatar_url` -- a changed address, or a row id SQLite hands out again, is no hit -- and fetches, shrinks (`imaging.avatar`) and keeps it otherwise (`server._avatar_make`; the preview lane, only a public https host: `net.public_https`; a failure not retried for 10 minutes; a resting site answers 503 and no log line). **A file older than `avatars.DAYS` (7) is shown at once and looked for again in the background** (`_avatar_again`: once at a time per card, three at once at most, a failure keeps the old file); **an artist refreshed or downloaded by name** (`sync._sync_artist`, not a sweep) looks its profile up again at once (`refresh_avatar(force=True)`) and marks the file old (`avatars.stale`: its mtime is 0, the old picture shows until the new one is there). **A file is named for its artist** (`sync.safe_name`; two cards of one name -- case aside -- or names that differ only in what a file name cannot hold each get their id behind it, "Mew (7).jpg", so no file is shared and no card is ever shown another's picture; **the name is what finds the file, so a card's row must still be there when its picture is dropped**: `delete_artist` and `merge` ask for the path BEFORE the `DELETE`). A renamed card keeps its picture without a hook at any place that renames: `artists.avatar_file` is the name it was saved under, and the next view (`read` -> `_settle`) or the start (`prune`) moves the file to the card's name now; the table of names (`_stems`) is rebuilt when the signature of all names changes. The old `Avatars/<id>.jpg` files are moved over at the first start (`_legacy`) and the folder goes. **A picture goes with its card**: `avatars.forget` (`drop` inside a transaction of its own: a second connection writing would wait for it) when the card is deleted (`server.delete_artist`) or merged away (`sync.merge`), when one of its accounts is removed in the card dialog (`server._save`: the picture may have been that account's -- `avatar_url` is cleared too and the next look takes one from what is left), `avatars.prune` at every start for files no card owns (`desktop.main`), `security.wipe` on Reset. The profile address itself is still only looked for by `sync.refresh_avatar` (`AVATAR_DAYS`), a follow list or `check_card`. A card's name is in the database. `checks.py` (`avatar_checks`). A new thing that wants a file for a *post's* picture is still a mistake.
- **`Media.posted` is the day the SOURCE published it, never when the work was made** (the user's rule, 2026-11-19: a picture drawn three years ago and uploaded
  tomorrow is dated tomorrow). Every site gives its own post / upload time (pixiv `createDate`, Mastodon / Misskey `created_at`, Patreon `published_at`,
  a booru's `created_at`, gallery-dl's `date` for X, pixivFanbox, Fantia and forums, Bluesky `indexedAt` -- not the record's `createdAt`, which is the client's word and
  keeps the old date of an imported post). Nothing reads an image's EXIF or the file's own dates; a new site must hand out the site's time, and one that gives none
  leaves `posted` empty (the run's listing order dates it, below).
- **A saved file's time is its post's date -- or its place in the listing** (v0.64 `sync._stamp`, v0.66 `sync._timeline`, v0.67 neighbours + `_ordered`): downloads
  run side by side and finish in any order, so the save time said nothing about which picture was newer and "newest first" in a file manager (or TrackImage)
  mixed an artist's latest pictures in. **TrackImage's date is the OLDER of modified and created time** (`media.get_file_date`: mtime, birthtime, and on Windows
  ctime), so `_stamp` sets both (`os.utime`; on Windows the created time through `sync._kernel32`, a `WinDLL` of its own, read back, and said once in the log when
  it did not take; long paths get the `\\?\` prefix). v0.64 only used `Media.posted`, and a forum's files have none in a sync (the attachment browser dates only
  where somebody waits): the user's log had no "saved files were dated" line, nothing changed. **`_timeline` gives every file of a run its time before the
  downloads start**: the post's date where there is one, else a place between the nearest posts around it **in the listing** (`_scan` returns the whole listing
  it walked, known posts too) that have a time -- dated posts and files saved earlier (`files.stamp`, the time each was given, else the file's own) -- STEP (2 s)
  apart. Nothing around it (a first download, or the newest posts): from now, newest on top. v0.66 put every run above a per-card cursor and so turned a cut-off, cancelled
  or retried run upside down (the older tail got newer times than the first part): never order a run against *time*, only against its neighbours. A file fetched
  again after its folder was deleted gets the time it had (`files.stamp`). **The images of one post share its date**, so `_apart` puts them milliseconds apart in the
  listing's order (the file manager would break the tie by name). **Files saved before** have the time they were downloaded at: the artist's menu *Put files in
  upload order* (`mode: "order"`, `_ordered`) walks the whole listing -- one request a page, nothing downloaded -- and hands the files' own set of times out
  again in the listing's order (a dated post's files get its date); sites whose posts all carry a date (`MAX_NEW`: booru, Patreon, pixiv, X) are skipped.
  `restamp` (setting `file_times_v1`) dated the older files with a post date once, only files Sourcerer saved and nobody touched (their time within ten minutes of
  their row's `created`): an adopted or edited file keeps its time. A post with a date in the future is undated. Checked by `.github/checks.py` (`library_checks`).
  **Every file has a time in the listing's order from the moment it is there** (v0.107, `prov` in `_sync_artist`, the stamp after `_fetch` in `one`; the user, 2026-12-08:
  a forum card made again over its old folder, "Windows Explorer shows ALL pictures completely mixed, by created and by modified time"): a streamed run's undated
  file carried the time it was saved until `_stamp_run` at the run's end -- hours on a forum, never when the run was cut off -- and a file `_adopt` took over
  kept whatever time it had, for good in a sweep (the classic path has no `_stamp_run`). Now `hand_over` gives each job a provisional time (its post's date,
  else 0.01 s below the one listed before it) and `one` puts it, or a sweep's `_timeline` time, on a kept file whose row has no `stamp` yet. A provisional time
  is never stored as `stamp` (the run's end must still place the file between its neighbours: `_timeline` keeps a stored stamp as it is); a sweep's is.
  `stream_checks` (62, 67, 68: mid-run, adopted in a download, adopted in a sweep).
- **A deleted artist folder is fetched again, a deleted file is not** (v0.65, `sync._saved_keys`): every post in `files` was "known" whether its
  file was still on disk or not, so after the user deleted a card's folder Download said "Checking 1 source ... Finished" with nothing new and made no
  folder (the user's log, 2026-11-19: `Checking` -> `Finished` in 1-6 s, three times). A card **asked for by name** (`not auto`: Refresh, Download, the
  menu) now counts a file as not saved when its *folder* is gone -- the activity log says "N saved files gone with their folder: fetched again" -- while a
  file missing from a folder that is still there was culled on purpose and stays known (the schema's old promise), a **sweep** (the automatic refresh, the
  refresh at start) never fetches again (a folder somebody moved away would cost thousands of requests), and nothing is restored while the library's own
  folder is missing (an unplugged drive is no deleted artist). `_record` points the old row at the new file, or clears its path when the copy was not kept.
  Checked by `.github/checks.py` (`library_checks`).
- **A file already there is never downloaded again** (`sync._adopt`): the
  `archive` table keeps what deleted cards had, and a file under its own name
  in the card's folder (`_local_names`, `Media.local`) is taken over -- and marked `adopted`: it is the user's, never deleted for a better copy.
- **Never key a cached picture by row id alone.** SQLite hands out a deleted
  row's id again. Card pictures of downloads are made in memory from them
  (`imaging.preview`, `?v=<sha>`).
- **File names are the site's own, or a number, with the artist or the date around them** (v0.85; `sync.naming`, `_final_path`, `_decorate`; Settings > Library: *Original name | Numbering*,
  then **Prefix** and **Suffix**, each *Nothing | Artist | Date | Source* (Source since v0.117, the user, 2026-12-09: the site's `LABEL`, as a folder per source is named; adoption reads it as `*`); pieces joined with underscores; **the default is `Artist_<original name>`** -- the user, 2026-11-29). The original is `Media.filename`, else the server's
  Content-Disposition; the date is the day the post was made (`Media.posted`; a post with none leaves it out, no stray underscore); the artist is the card's name, made safe and cut at `ARTIST_CHARS` (40) so the file's own name is what
  tells two files apart, and the whole stem at `MAX_STEM`. **Numbers count from the oldest file up** (the user, 2026-11-29: "from the back to the front -- the first, oldest picture starts with 1, the newest get the newest numbers"; `0001`, grows past
  four digits; `artists.name_counter` is the highest number given, raised with `MAX` because files finish in any order). A source lists newest first, so **a download with numbered names reads the whole list of what is new
  before the first file is fetched -- it is not streamed** (`_sync_artist`: `numbered`) --, puts it oldest first (`_by_age`: the posts by the times `_timeline` gave, the images of a post in the order its source lists them, the
  first image first; with a master source among several the sources stay one after the other, the master's first), gives the numbers out before any download starts (`_numbers`, on from the counter; `_fetch(assigned=)`) and
  dispatches the files in that order. New posts later get the next numbers. **A sweep's cap (`SWEEP_FILES`) keeps the oldest and holds the newest** when the names are numbered (`_hold_rest` is handed a list that is already
  oldest first), so a new card with a long history is numbered in the order the posts were made over several sweeps. A number is passed over where it is taken on disk; a duplicate that is not kept, a file that was adopted and one
  that fails leave their number unused -- a gap, never two files with one number; a deleted file's number is not used again; a picture saved from the gallery takes the next number. **Limit: a site that hands over its history
  in parts (`MAX_NEW`: pixiv, X, Patreon, boorus) numbers each part from its oldest file** -- a first sync takes the newest chunk, the next an older one with higher numbers; lifting the cap for the walk would break what it
  protects (pixiv's and X's request limits), and the settings page says so. Checked by `.github/checks.py` (`numbering_checks`). Collisions of original names get `_2`, `_3`. **Only new files are named so**
  (as the folder layout). **Adoption** (`_local_names`, `_adopt`): a file already in the folder is taken over under the plain name, with the date in front (v0.84's names) and with today's prefix / suffix (the date as `????-??-??`) --
  never a numbered one: a number says nothing of the file. The old choice moved over once (`names_v1`: `filenames = dated` is the date as the prefix, an `original` that was chosen on purpose is no prefix, nothing chosen is the new default). **`names_v1`'s "no prefix" was wrong for the user**
  (v0.86, 2026-11-29: Settings > Library showed *Nothing* where the default is *Artist*: an `original` stored by an older version was only the default of its day, not a choice): `names_v2` puts a prefix of `none` with no suffix back to the
  default once, anything else chosen (a date, a suffix) stays, and after it a *Nothing* the user picks stays. A migration that reads "what somebody chose" from a stored default can never tell the two apart -- do not build the next one on that.
  Checked by `.github/checks.py` (`naming_checks`, `settings_move_checks`).
- **A card's folder is `artists.folder`, or `<library>/<name>` when empty.**
  Always go through `sync.artist_folder(row)`, never build the path by hand.
