# Sourcerer — roadmap

Where the project is, what is decided, what comes next. Update it in the same commit as the work that changes it.
The details of *how* things work are in `.claude/CLAUDE.md`; the history is in [CHANGELOG.md](CHANGELOG.md).

## Goal

A portable app for Windows, Linux and macOS that keeps per-artist media collections in sync across sites and
drops every new file, de-duplicated across sources, into a [TrackImage](https://github.com/Moritz-arts/TrackImage) library.

## Sites

| Site | Status | Notes |
|---|---|---|
| Bluesky | works | public posts, original files incl. video; login: app password |
| Mastodon and the fediverse | works | originals; login (OAuth, read-only) for members-only servers; Pawoo is a Mastodon server and needs nothing of its own |
| Misskey | works | notes with files; login (MiAuth) per server |
| Pixiv | works | R-18 with a login; ugoira plays as an animated WebP |
| Patreon | works | originals; patron posts with a login |
| pixivFanbox, Fantia | works | cookie login |
| PoiPiku | works, with and without the login | listed by gallery-dl; a visitor gets 640 px copies, the login the originals (signed links); the accounts a login follows are the authors of its Following feed (PoiPiku has no list), only those who posted lately; a post closed with a password needs the artist's password, entered on the card (kept per account) |
| X | works with a login | listed by gallery-dl, originals |
| XenForo forums | works | media gallery or attachment browser, albums, threads; login per forum; forums behind a guard or in a folder work; clips, sounds, animated WebPs and whole (uncropped) pictures in Full mode |
| Boorus | works | Danbooru, e621, Gelbooru, Rule 34, yande.re, Konachan and more: an artist's tag search |
| DeviantArt | not started | |

## Decisions

- **Stack:** Flask on 127.0.0.1, a pywebview window (the browser when none can open), plain JavaScript, SQLite in `Userdata/`.
- **Python version and standalone version side by side:** the launchers use the system Python (3.10+) and a `venv`;
  the standalone downloads (installer, .dmg, AppImage, portable files) have Python inside. Both are built from this repository.
- **Versions and the changelog are automatic:** a workflow raises the version on every push to `main`, tags it and writes
  the changelog from the commit subjects. A release is made on command (*Actions › Publish*).
- **Stable is the latest release, Beta is `main`.** No prereleases.
- **English everywhere,** the interface included.
- **gallery-dl runs as a separate process** for X, forums, pixivFanbox, Fantia and PoiPiku (its licence stays apart from Sourcerer's; it can be
  upgraded between releases). Pixiv, Patreon, Mastodon, Misskey, Bluesky and the boorus use Sourcerer's own code on the sites' JSON.
- **Gentle with sites, always:** an honest User-Agent, few parallel requests, logins in their own slow lane with random gaps,
  daily budgets, a site that objects rests for hours. Protecting accounts comes before speed.
- **Only profile pictures are stored on disk** (small, per artist, looked for again weekly or when the artist is refreshed, removed with the artist); thumbnails and previews live in memory only.
- **Refresh and Download are separate.** Refresh looks (and keeps the newest posts as snapshots), Download fetches.
  Each artist has an Auto-download switch.
- **Browse opens from snapshots** and checks the site meanwhile. *All artists* never asks a login site: it shows the snapshots,
  and an artist is read when it is opened and its last look is older than the Automatic refresh time (12 h by default), and by its own Refresh.
- **Nothing reads an artist nobody opened.** Only the follow lists (new followed accounts) and the artists with auto-download are read by themselves; every other artist is loaded live
  when it is opened, so a login's daily requests are not spent on hundreds of cards (a new card shows pictures in the Artists view after its first opening).
- **Followed accounts become cards** (only *listed*, in no sweep until you touch them). The same artist on several sites is combined
  by evidence — what profiles name, then the account name, then the display name — and every suggestion says why; "Not the same" is kept.
- **Originals, under file names you choose.** The site's own name or a number counted from the oldest file up, with the artist or the date in front of it or behind it (`Artist_name` by default).
  The same picture from two sites is found by a difference hash; each artist chooses keep all, best quality or master source. A file already there is never downloaded again.
- **One refresh time** (Settings > Auto-download: off, 3, 6, 12, 24 hours or a week): how often the artists with auto-download refresh on their own, at the start
  and while Sourcerer runs, how long a source that was read is left alone, and how long an opened artist is shown from its last look. There is no Refresh all; *Refresh follows*
  in Manage Accounts looks for new followed accounts.
- **Background:** on Windows Sourcerer can start with the computer without a window and keep refreshing and downloading, also behind a master password. An icon beside the clock opens it
  (again into a window) or quits it.
- **No warning boxes.** An action is undone by a way back (backups, login files), not by a question.
- **Updates:** the Python version swaps its own folder (user data and `venv` carried over, old version restored on failure);
  an installed Windows copy updates through its installer; other standalone copies are replaced by hand.
- **Downloads are unsigned** for now (SmartScreen and Gatekeeper warn once).
- **Brand:** one identity across app, installer, icons and this repository (brand guide in `docs/brand/`).
- **A saved file's date is the day the source published it,** never when the work was made, and a file manager's "newest first" keeps the upload
  order: the file's modified and created time are set from the post's date, or -- where a site gives none -- from the listing's order among the
  posts around it. Files saved before are put in order from the artist's menu (*Put files in upload order*).
- **A sweep takes what is new and a bounded amount of it.** The refresh at start and the automatic refresh stop an incomplete source at its first
  known post and download at most 200 files of one card; the rest follows with the next sweep, or at once with Download on the card (no limit).
- **Show days** (Settings > Appearance, off by default): the gallery is put in order by date and divided by lines -- Today, Yesterday, 2 days ago, 3+ days ago,
  1-3 weeks ago, months, years. It only draws; no request is made for it.

## Done

**Core** — window, artist cards, background sync with queue, progress and log, original file names, parallel downloads,
settings (library, file names, automatic refresh and the refresh at start, starting with Windows, speed, theme, updates, repair, security with a master password and reset).

**Sites and logins** — every site above; one login per site in *Manage Accounts* (cookies, OAuth, app password, API key),
checked at every start; a login that ran out is flagged; each login that is counted shows a bar of today's requests against its daily limit (the daily limits can be switched off: then only the count shows and nothing rests for it).

**Follows** — the accounts a login follows become cards (Bluesky, Mastodon, Misskey, pixiv, pixivFanbox, Fantia, X, Patreon, XenForo);
the same artist on several sites is combined; merge dialogs with reasons, *Merge sources*, favorites; cards are named by the artist's @name.

**Browse** — three views (Artists, Gallery, Recommended placeholder); artists on the left, posts on the right; *All artists* with a time window;
site chips, Squares / Full layout, viewer with zoom, download one / several / whole artist, GIFs and ugoira play; settings of the page are kept across restarts.
Older posts of a complete download are listed from the library, so browsing an artist already downloaded spends no request (the site is asked for what is new).

**The window** — on Windows the page's own bar is the title bar: pywebview moves the window, and what Windows does at the screen's edge is done by the server when the
button is let go -- half, quarter or maximized -- and a docked or maximized window dragged by the bar gets its size back under the pointer; it keeps working on the
lock screen and under dialogs; a Windows test moves and docks the real window with the real mouse on every pull request; a second start brings it forward
without changing its state; Linux names the system library that is missing; a missing WebView2 runtime opens the browser. Not yet seen on a real desktop.

**Speed and safety** — snapshots, one cached listing per artist, a pooled picture session, indexes on the file table; request counting per site,
look gaps for sources read lately, rate-limit windows respected, three artists on different sites at once; **one speed choice** (Careful / Normal / Fast) rules
downloads, pauses, the gap between artists and the pace of a login's files, and the pictures you look at load like in a browser. **Sliders** under the levels for every value behind them and for each site's daily limit, with a notice that they run at your own risk.

**Downloads and updates** — Sourcerer-Windows.exe and portable zip, .dmg for both Mac types, AppImage and tar.gz, built and started by CI before they are attached;
in-app update for the Python version and the installed Windows copy; *Actions › Publish* merges and releases.

**Brand (v0.55, v0.57)** — new logo, icons for every system, README banner, accent colour; a bigger mark in the header and on the start pages.

## Next

1. **One feed per login site instead of one read per account** — X's following timeline, pixiv's `follow_latest`, Patreon's stream,
   the Mastodon / Misskey home timeline, a forum's news feed — filling a metadata-only timeline so *All artists* opens without
   asking every site. First measure with a real login whether a feed shows every post of every followed account.
2. **pixivFanbox: Sourcerer's own listing as the main path** — it exists as the fallback when gallery-dl's requests for posts are refused (it lists the creator itself and asks `post.info`
   only for posts the library lacks); still to do: use it first, an edited post (`updatedDatetime`), and perhaps one feed request that says which creators have anything new. Everything known about the
   API, its shapes and the risks is in `.claude/CLAUDE.md` ("gallery-dl's requests for posts are refused..."); it cannot be tried with a login here, so read every shape tolerantly.
3. **Recommended view** — suggestions per login (X, Bluesky, Mastodon, pixiv, pixivFanbox, Patreon), each to follow, make a card of, or dismiss.
4. **Limits, tuned by the request tally** — a daily backfill quota, the sweeps in the order of the oldest read, follow lists weekly.
5. **Standalone builds** — in-app update for macOS, the AppImage and portable copies; first runs on real desktops; signing and notarising.
6. **Forums behind a Cloudflare challenge without a login** (through the login window's browser engine).
7. **Mastodon:** an artist on a server you have no account on, read through your own server.
8. **A licence for Sourcerer** (gallery-dl stays a separate process until then).
9. **DeviantArt.**
10. **Updater:** first real run on Windows and macOS.
11. **TrackImage hand-over:** where files are passed on and how duplicates are matched.
12. **X:** resume a long first sync where it stopped. **Quiet hours** for logged-in sites. **Gallery:** a filter by date.
13. **Starting in the background on macOS and Linux** (a login item, an autostart entry) with an icon in the menu bar / tray, as Windows has.
