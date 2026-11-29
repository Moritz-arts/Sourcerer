# Sourcerer — what changed

Newest first. Each entry is made from the commit subjects when a version is made, so a subject is one short,
plain sentence.

## v0.88 — 2026-11-29

- A Sourcerer in the background no longer ends when the database cannot be opened for a moment

## v0.87 — 2026-11-29

- The window has no power button any more: its X leaves Sourcerer running in the background, or ends it when that switch is off

## v0.86 — 2026-11-29

- Followed artists are no longer scanned in the background: only the follow lists and the artists with auto-download are read by themselves
- Manage Accounts: the switch is called Automatically add artists I follow, and the descriptions under it and under Login files are gone
- An available update is marked with the same orange dot as Merge sources
- File names: the artist in front is the default again where an older start had turned it into Nothing
- Settings > Auto-download: shorter descriptions of Automatic refresh and of starting with Windows
- Windows: Sourcerer in the background shows an icon beside the clock that opens it or quits it
- Settings: in a narrow window the update dot sits on the corner of the Updates icon
- Windows smoke test: the tray icon code must run and log its result without an error
- Forums: an attachment browser is read to its last page whichever way it pages, and sources that stopped after one page are walked again
- A forum whose server answers 502 twice in a row rests instead of every request waiting minutes for it
- Forums: the log says whether a forum is read through its Media Gallery or its attachment browser
- Downloads stop at 85 % of a site's day budget, so Browse still has requests left
- Settings: the daily request limits have a switch; off, requests are only counted and no site rests for them

## v0.85 — 2026-11-29

- The artist list: a card that waits in the queue shows a still ring, a card that works a spinning one
- Forums: a page the forum refuses, a spent day's budget or an old rest no longer put a site on the careful lane for a day
- A sweep's card waits for a site only where it would read it, so cards with nothing to read do not queue behind a long download
- pixivFanbox: when gallery-dl's requests for posts are refused with the site's block page, Sourcerer lists the creator itself
- Checks: the made-up master card's second source no longer holds a thread and the database busy after its test
- Manage Accounts: every Log out button is a pastel red
- Gallery: Select all ticks every loaded picture, the saved ones too
- File names: the site's own name or a number, with the artist or the date in front of it or behind it; the artist in front by default
- Settings: Sync is Auto-download, and Automatic refresh is one choice (off, 3, 6, 12 hours, a day, a week) that also sets how long an opened artist is left alone
- Refresh all is gone: Manage Accounts has Refresh follows and the switch for adding the accounts you follow, and F5 refreshes the open artist
- Windows: Sourcerer can start with the computer in the background and keep refreshing and downloading without a window
- README: F5 refreshes the artist, and the refresh settings, the file names and starting with Windows are described
- Numbered file names count from the oldest file up: 0001 is the oldest, and new posts go on from the last number

## v0.84 — 2026-11-28

- pixivFanbox: a post the site refuses is no longer an empty creator, the walk fails with the site's words
- PoiPiku: a member's originals served from img-org.poipiku.com are found
- pixivFanbox: posts the plan does not open cost no request, and the pinned post no longer ends the walk after page one
- A download asked for on the card starts with the first page it reads, instead of after the whole history

## v0.83 — 2026-11-28

- Profile pictures are kept on disk, looked for again weekly or when the artist is refreshed, and removed with the artist
- pixivFanbox: posts only a supporter may read are counted and told, so a creator's missing posts are explained

## v0.82 — 2026-11-28

- Forums: a member the gallery does not know has nothing to list, and the rest v0.81 put on a forum is lifted

## v0.81 — 2026-11-28

- pixivFanbox: the followed creators are read from whatever shape the site answers with, and a list that cannot be read is said in the log
- Forums: avatars and gallery thumbnails carry the login again, and a member the gallery does not know is read from its attachments

## v0.80 — 2026-11-28

- Fanbox is renamed pixivFanbox, and its saved login and settings move over by themselves

## v0.79 — 2026-11-28

- PoiPiku: a member's download no longer fails with 403 when the links of a long listing ran out before their files
- Gallery: Show days draws a line between the posts of Today, Yesterday, 2 days ago and so on, switched on in Settings > Appearance
- PoiPiku: the viewer and a manual download of a member's picture work again when its signed link has run out
- Start scan: a source that never became complete is no longer read to its first post at every start
- Start scan: the shallow flag of a scan defaults to off again, so the program starts
- Show days: the gallery's posts are put in order by date before the lines are drawn, and the viewer steps on in that order
- Loading: a sweep downloads at most 200 files per card, forum avatars and PoiPiku's CDN carry no login, and X is rested before its window is empty
- Code: public files, the sweep's cap and PoiPiku's link renewal are each one place, and the gallery parses a post's date once

## v0.78 — 2026-11-28

- Manage Accounts: every login that is counted shows a bar of today's requests against its daily limit
- Gallery: older posts of a complete download are listed from the library, the site is asked only for what is new

## v0.77 — 2026-11-28

- Daily limits: a site that rested for the day's budget is asked again as soon as the raised limit has room
- PoiPiku: posts an artist closed with a password are said once, and the password can be saved on the card
- Merge sources: an orange dot in the box's corner says when cards that look like one artist were found

## v0.76 — 2026-11-28

- PoiPiku: the Following feed is read in its list layout, so the accounts a login follows are found

## v0.75 — 2026-11-28

- PoiPiku: a newly followed artist is found on the next look, wherever its posts are in the feed

## v0.74 — 2026-11-28

- PoiPiku: the accounts a login follows join the list, read from its Following feed

## v0.73 — 2026-11-28

- PoiPiku: a logged-in card lists the original pictures again (signed links were dropped)

## v0.72 — 2026-11-25

- PoiPiku: artists can be added as a source (640 px copies as a visitor, originals with a login)

## v0.71 — 2026-11-24

- Forum downloads are several times faster: four files at once on Normal, and one page read per post for its attachments

## v0.70 — 2026-11-23

- An opened artist is read once and left alone for 12 hours; Refresh all no longer scans every card

## v0.69 — 2026-11-21

- Forums: clips and animated WebPs play, and Full mode shows whole pictures instead of cropped thumbnails
- Clips, sounds and attachments of every site are told by type and shown right, and the grid never downloads one as a picture
- Files with a login download several at once, and a sync that was stopped is carried on by the next one

## v0.68 — 2026-11-19

- Refresh all also looks at the accounts every login follows for new ones

## v0.67 — 2026-11-19

- Bluesky posts are dated by when Bluesky received them, not by the date the client wrote into the record
- Saved files keep the upload order: a resumed run goes below what it saved, the images of one post stay apart, and old files can be put in order from the artist's menu

## v0.66 — 2026-11-19

- Saved files get a date in the listing's order when the site gives none, so newest first matches the artist's order

## v0.65 — 2026-11-19

- Download fetches an artist's files again after their folder was deleted, instead of finishing with nothing

## v0.64 — 2026-11-19

- Saved files get their post's date as modified and created time, so a file manager's newest first matches the artist's real order

## v0.63 — 2026-11-04

- Gallery: Full shows the pictures in their own shapes again for forums, Mastodon, Misskey and boorus (their site icon no longer decides a tile's shape)
- Speed & safety: a slider for every important value and for each site's daily limit, with a clear notice that they run at your own risk

## v0.62 — 2026-11-03

- One speed choice in Settings (Careful, Normal, Fast) replaces five settings, and the pictures you look at load like in a browser
- A forum's media gallery shows each tile's own small picture instead of downloading every original
- XenForo: an attachment browser's file is fetched by the attachment its post's page names, so the viewer and a sync no longer get another member's file
- Checks: the forum's attachments, the media tiles, the speed choice and the gallery are checked against made-up sites on every pull request
- A forum that refuses a file no longer rests for hours: a file counts once and it takes eight different ones in a row, a refused page still takes three

## v0.61 — 2026-11-03

- A Windows test moves and docks the real window with the mouse
- The bar moves the window with pywebview again, and docking is done at the let-go
- The window test reads the page through a debugging port of Sourcerer's own and pulls out of a dock by the brand mark
- The window test presses where a dialog leaves the bar free, and the notes describe the docking that works
- Gallery pictures from login sites load like in a browser, and downloads from them follow a new login pace setting
- The window test fails the run when a check fails, after one more try

## v0.60 — 2026-11-03

- Windows: the window docks and snaps like any other, and its bar also works on the lock screen and under dialogs
- A second start brings the window forward without un-maximizing it
- The window check names what is missing -- a Linux library or the WebView2 runtime -- and Qt starts without the GTK probe
- pywebview 6.1 or newer: its drag regions follow classes the page adds later
- The window check runs once on a build without Qt

## v0.59 — 2026-10-27

- XenForo: a forum that leaves the member's name out of its addresses is recognised again, and a wrong login base is repaired
- A forum that stayed quiet is read a page a second, and goes back to the careful lane at its first word

## v0.58 — 2026-10-26

- XenForo: a forum without a media gallery is listed from its attachment browser, its files dated by their posts
- XenForo follows: a member's picture that a theme hangs on a class is found
- Notes: the attachment browser of a forum without a media gallery
- XenForo attachment browser: files dated by the forum's post clock, every request a guess lane, addresses built from ids
- XenForo attachment browser: simpler code, and the viewer's post time comes from the forum's clock

## v0.57 — 2026-10-23

- A bigger Sourcerer mark in the header and on the start pages, and the code review's fixes for stability and speed
- Every download is named for its system: Sourcerer-Windows.exe and Sourcerer-Linux.AppImage

## v0.56 — 2026-10-23

- README rewritten: short, plain, with a download table
- Changelog and roadmap rewritten in short, plain sentences
- Release notes list what is new and link every download
- Real artist names and handles in comments and notes replaced by templates

## v0.55 — 2026-10-23

- Source order lists an artist under every site it is on; All artists still counts each artist once
- Faster forum galleries
- New logo, app icons and brand colour

## v0.54 — 2026-10-23

- XenForo: the members you follow become cards, with their profile pictures
- A new card from a follow list is looked at once, so it is not empty
- The page's settings (view, sort order, picture size, hidden sites) survive restarts and updates

## v0.53 — 2026-10-23

- Sponsor link added

## v0.52 — 2026-10-23

- XenForo: pictures without a time on the list page are dated from their own page
- Merge sources: "Not the same" is red, the buttons sit in two columns

## v0.51 — 2026-10-23

- Merge sources: one pair at a time, no bulk merge
- XenForo: pictures show their title and are dated from the list page

## v0.50 — 2026-10-23

- Opening an artist again within minutes asks no site

## v0.49 — 2026-10-23

- New defaults: 24 parallel downloads, 32 per site, short gaps, no scan at start
- Merge: every suggestion says why, "Not the same" is remembered; Artists shows eight pictures; Images counts what was posted

## v0.48 — 2026-10-23

- Merge sources: finds cards that look like one artist; bios are read for the accounts they name

## v0.47 — 2026-10-23

- Three views: Artists, Gallery and Recommended (coming)

## v0.46 — 2026-10-23

- Fixes: pixiv stills in the gallery, fewer Mastodon requests, waits for a nearly used-up rate limit

## v0.45 — 2026-10-22

- Refresh all, automatic sync and the scan at start skip sources read recently (longer for quiet artists)

## v0.44 — 2026-10-22

- Fixes: Patreon follow lists no longer pause it on a 403; X rests until its rate-limit window reopens

## v0.43 — 2026-10-22

- Requests are counted as made; All artists never asks login sites (it shows saved snapshots, Refresh all reads them)

## v0.42 — 2026-10-22

- Fixes: a cut-off follow list is not marked done; All artists uses at most half of a login site's day; Cancel works

## v0.41 — 2026-10-22

- X follows: clearer messages; site chips show how many accounts answered

## v0.40 — 2026-10-22

- Fix: the window can be moved again
- X follow list reports what X answers

## v0.39 — 2026-10-22

- Follows: every look logs where each account went
- X follows: better diagnostics

## v0.38 — 2026-10-21

- Speed: faster library lookups, no waiting for every login check at start, saving no longer blocks requests
- X follow lists are retried within hours
- An artist's own gallery goes before All artists in the queue

## v0.37 — 2026-10-20

- All artists: every card, a one-week window with "Load older posts"
- Sites are named and iconed by themselves; a log viewer
- XenForo: cards are named by their member, with profile picture and picture details

## v0.36 — 2026-10-20

- Patreon: opening a followed creator works again

## v0.35 — 2026-10-20

- Browse: site chips no longer overlap, groups fold, no warning dialogs
- X and Patreon follows

## v0.34 — 2026-10-20

- Refresh all scans every artist in list order; half of a login site's day is kept for downloads
- Cards are named by @name; accounts of one name on several sites are combined

## v0.33 — 2026-10-19

- Sourcerer stores no pictures of its own; three artists sync at once on different sites
- Download progress rings, original file names, pixiv animations play
- The activity log links to a failed file; the same artist is found by declared profile links

## v0.32 — 2026-10-19

- Browse: Auto-download switch, right-click download and copy, favorites
- Viewer: zoom, bar on top; Settings: master password and reset
- XenForo forums in a folder or behind an index.php? guard work; Misskey login; Fanbox and Fantia
- The same artist on several sites lands on one card

## v0.31 — 2026-10-18

- Browse: order by source, with each site's logo
- Merge suggests likely twins
- Misskey as a source

## v0.30 — 2026-10-18

- The accounts a login follows join the list as cards (nothing is downloaded); cards can be merged

## v0.29 — 2026-10-18

- The Install button shows at once for a newer release

## v0.28 — 2026-10-18

- Linux: the app window comes from Qt

## v0.27 — 2026-10-18

- Windows update waits for the program to close and reports failures

## v0.26 — 2026-10-18

- Updates: clearer states, Install starts at once; a failed Windows update restarts the old version

## v0.25 — 2026-10-17

- Manage Accounts opens ready to add; XenForo cookies.txt import

## v0.24 — 2026-10-17

- Release fix: the standalone files are attached even when nothing was merged

## v0.23 — 2026-10-17

- Windows and the Linux portable are one file, with Userdata beside it

## v0.22 — 2026-10-17

- Cleaner updates (nothing stale is left), fewer files in the Windows build, English-only installer

## v0.21 — 2026-10-17

- Releases hold only the Stable version; Beta is the main branch

## v0.20 — 2026-10-17

- Merge and release on command (Publish workflow)

## v0.19 — 2026-10-17

- Downloads without Python: Setup.exe, .dmg, .AppImage, portable zips

## v0.18 — 2026-10-16

- Windows standalone build

## v0.17 — 2026-10-16

- Browse: artist picture in the head; X reads faster while a gallery is open

## v0.16 — 2026-10-16

- Browse is the only view: logo-only tiles, green downloaded mark, auto-download cloud, working shortcuts

## v0.15 — 2026-10-16

- Browse: Add artist, list order and counter, right-click delete, faster pictures

## v0.14 — 2026-10-16

- Refresh only looks, Download downloads; Auto-download switch
- Browse opens at once from saved snapshots; Squares / Full layout

## v0.13 — 2026-10-16

- Browse: artists left, posts right, with a site filter
- Add account; faster gallery

## v0.12 — 2026-10-15

- Manage Accounts: a button opens the folder where logins are kept

## v0.11 — 2026-10-15

- Manage Accounts: one row per login with a status dot

## v0.10 — 2026-10-15

- Fixes: gallery deadlock with two X accounts; pixiv keeps unfinished works

## v0.9 — 2026-10-15

- Manage Accounts: a box per login; the card dialog lists only logged-in sites

## v0.8 — 2026-10-12

- A gallery per card; protection for logged-in accounts

## v0.7 — 2026-10-11

- Updates keep your data; logins for every site; boorus; Mastodon and forum fixes

## v0.6 — 2026-10-11

- Pixiv, Patreon, X and XenForo; files already there are not downloaded again

## v0.5 — 2026-10-11

- The console closes once Sourcerer runs; a field per site in the card dialog; logins

## v0.4 — 2026-10-10

- English interface, settings, in-app updates, live link checks

## v0.3 — 2026-10-10

- Window with artist cards; Mastodon and Bluesky downloads

## v0.2 — 2026-10-10

- Launchers for every system; releases with Sourcerer.zip

## v0.1 — 2026-10-09

- First version
