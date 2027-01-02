# Sourcerer — what changed

Newest first, one section per day, named by the newest version that day made; it covers every version since the day before's.
A version's lines are made from its commit subjects when it is made, so a subject is one short, plain sentence; they join the section of the day.

## v1.137 — 2027-01-02

- Merge sources: more accounts of your artists are listed here, each with Follow, and the gallery's head is clean again
- Merge sources: the button that follows a found account is called "Follow & add to card", because it does both
- Skeb, Postype, Substack and AO3 addresses are no longer taken for Mastodon accounts
- Merge sources shows the profile picture of every further account it offers
- Sites without a logo show their own icon, and suggestions without a picture get theirs fetched

## v1.133 — 2027-01-01

- Android: Sourcerer is an app for phones too (Sourcerer-Android.apk)
- Find an artist: an artist you already follow says Following, and a click unfollows
- Gallery: new posts of an artist appear at once when you open it, without pressing a button
- Recommended: artists are shown with their newest pictures, open in the gallery before you follow them, and each site's list folds
- Pawchive: its creators can be added, like Kemono's
- Find an artist: a booru's tags can be searched and added as a card
- Follow: artists on pixiv, pixivFanbox and X can be followed from Sourcerer too
- Recommended: one list for all sites, with pictures from any account that can be read, and more accounts of artists you already have

## v1.130 — 2026-12-29

- Boorus: rule34.us is supported, without a login

## v1.129 — 2026-12-28

- Actions > Delete old releases removes the releases before v1.0 except v0.109 (#138) [skip version]
- Linux app: it starts on Mint, Zorin OS and CachyOS, where neither its window nor the browser opened

## v1.128 — 2026-12-27

- A full disk no longer makes Sourcerer give up on files: they wait and are downloaded once there is room
- Downloads: a file whose connection drops goes on from where it stopped instead of starting over
- The apps for Windows, macOS and Linux update gallery-dl by themselves, once a week or on click
- Newest packages: PyQt6 6.12.2 for the Linux window, gallery-dl 1.32.23

## v1.126 — 2026-12-26

- Manage Accounts: Check and Log out work again instead of failing with an error
- Downloads: an artist on several sites gets the level's full number of parallel downloads, and a quiet forum is read a page a second
- Auto-download: new posts an artist shows in Browse are downloaded at once

## v1.123 — 2026-12-23

- Boorus: ATF Booru is supported, logged in through a window of its own under Manage Accounts > Add account > Booru

## v1.122 — 2026-12-18

- Browse: pictures that come through Sourcerer load up to three times faster, and an artist opened again shows them at once
- Browse: twelve pictures at once on Normal and sixteen on Fast, so a forum's grid fills about as fast as in a browser
- Standalone smoke test: the tray icon's log line is waited for up to 20 seconds, not 5

## v1.121 — 2026-12-17

- Log files: each file is shown as a table with starts and days as headings, tracebacks folded
- Log files: a warning repeated on another day keeps its own row, and console warnings are no longer shown as errors
- Sourcerer is a full version now: the number goes from 0.120 to 1.120
- Checks: the name-login check no longer fails now and then
- Request tally: a forum's thumbnails and other paths with a hash are one kind of request, not one each
- Log: a site's rate-limit window says when it resets as a time of day, not as Unix seconds
- Log files: the day headings are in English like the rest of the page

## v0.119 — 2026-12-13

- Eight more sites: ArtStation, Tumblr, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono and Inkbunny are listed and downloaded
- Logins for the new sites: an account name brings its follows from ArtStation, FurAffinity, Newgrounds, Itaku and Inkbunny; Kemono's favourites and SubscribeStar's subscriber posts come with a login

## v0.118 — 2026-12-12

- Logins run out by their cookies' own date, and a source whose login ran out is no longer shown as working
- Cookie logins keep the cookies a site renews, so a login the site extends no longer runs out at its first date

## v0.117 — 2026-12-09

- The auto-download cloud stays green while an artist's saved files are only put in order
- The auto-download cloud stays amber for a folder that holds only system files and no picture
- Updates refuse an archive whose paths climb out of the folder with backslashes
- Instagram: a session sent to its front page asks for a login again instead of a plain error
- File names can carry the source in front or behind, as they can the artist and the date
- Gallery: a picture a download saved shows its green button at once, and keeps it

## v0.113 — 2026-12-08

- Gallery: posts of several sources come out in time order, a slow source's next page is waited for
- Gallery: a check that a source which never answers holds the others back only for a moment
- Files are in upload order in the file manager while a download runs, and files taken over from the folder get the upload order too
- Sourcerer says where it runs before its server answers, so a start that finds it reads the right port
- Forum files carry the time they were posted at: a download asks the forum for its posts' dates, as the gallery does
- The standalone apps get a Beta channel: one rolling Beta release with every new version
- The auto-download cloud turns amber when the artist's folder is empty or gone
- Beta is built for Windows only; macOS and Linux follow the Stable releases
- The auto-download cloud is green only when everything is downloaded, and no longer stretches its row
- The grid picks each picture's size by its tile: the picture quality setting is gone
- Browse: the auto-download cloud turns amber while an artist downloads and while something is left to download
- Download whole artist reads every page of a source, so older posts that are missing are downloaded too

## v0.105 — 2026-12-06

- Same artist on two sites joins only on sure evidence; alike names need the same profile picture or a bio that names the other
- Same artist: @name and @name_77 join again when the display names agree, and one picture on three sites still confirms a join
- A host's public-address check is kept ten minutes, not for the run; bad request bodies answer 400
- pixivFanbox: Sourcerer lists a creator itself, gallery-dl is only the fallback
- Plans: the per-login feed, guard and limit tuning, quiet hours, the TrackImage handoff and signed downloads are dropped
- Sourcerer is free software under the GNU GPL v3.0
- Gallery: a date filter shows only the posts of a chosen time span
- A long first sync goes on where it stopped instead of reading every page again
- pixivFanbox: an edited post brings its new pictures, and a sweep skips creators with nothing new in the supporters' feed
- Mastodon: an artist on a server you have no account on is read through your own server
- DeviantArt: an artist's gallery is listed and downloaded, no login needed
- Forums behind a Cloudflare check that show their pages to visitors are read with a visitor pass, no login needed
- The macOS app and the Linux AppImage update themselves: Install puts the new version in place and Sourcerer restarts
- macOS and Linux start Sourcerer in the background when you log in, with its icon in the menu bar or the tray
- Recommended: the artists your logged-in sites suggest, to follow, make a card of, or dismiss
- A file that was in the folder before Sourcerer is never deleted for a better copy
- Another site's page can no longer read Sourcerer's preferences or start requests through it
- The Sourcerer.zip update is checked against the release's checksum
- Checks for adopted files, the server's guards and the update archive
- Project notes split by area, so a session reads only the part it works on

## v0.102 — 2026-12-04

- Speed & safety: a refused slider changes nothing, sliders save in order, a gap's end stays above its start, and the page loads the slider tables once
- A logout no longer deletes a card you made yourself when the login followed that artist too
- Instagram: the gallery shows its pictures and the stills of its clips
- Instagram: clips are shown and downloaded as their own mp4
- Add account offers a list of servers and forums for Mastodon, Misskey and XenForo

## v0.99 — 2026-12-03

- Forums: a refused member page says whether the login did not take or the forum refuses the account
- Removing a login also removes the artists its follow list added, unless they were edited or downloaded
- Gallery: By date always shows the day heads (Today, Yesterday, ...); the Show days setting is gone
- Gallery: the "By source" order and "Older posts from your library" are gone; posts are always by date and listed from the site
- Removing a login removes all cards of its follow list that have no downloads; cards of logins removed earlier go once at the start
- Artist list: Source order with the sites' logos is the default; the Sources count is gone and "Source (Logo)" is called "Logo"
- Gallery: the newest posts stand on top again, in one artist and in All artists
- Instagram: the accounts the login follows become artists in the list
- Builds: the macOS disk image is made again when hdiutil says the folder is busy
- Builds: the smoke test mounts the macOS disk image again when hdiutil is busy
- Accounts: every login works without the app window; packages up to date (#107)

## v0.94 — 2026-12-02

- The note about sources a sweep left alone no longer crashes the queue when none was left alone
- Forum members without a gallery page are read from their attachment browser, and the viewer shows a forum file's post details
- The gallery is always in date order, and its day lines are on by default
- Instagram accounts can be added to a card and downloaded with an Instagram login
- Artists on Mastodon, Misskey and Bluesky can be followed, found by name and reacted to, and the gallery groups by date or by source

## v0.93 — 2026-12-01

- A failed follow list is asked again within hours whatever the guards say, and no message claims a rest that is not taken

## v0.92 — 2026-11-30

- Forums: a forum's icon is looked for on its own front page, in its folder, and every icon the page names is tried
- The changelog is one section per day, with the versions that day made
- The roadmap file is gone: what is planned is a short list in the README, and a stray screenshot is no longer shipped
- No portable copies any more: Windows is the installer, Linux the AppImage
- The release scripts are one file, and the check for names defined twice is part of checks.py
- The folder map is gone: the layout is a short section of the notes
- Forum icons: a broken link in a page is skipped, an icon is asked for again after a rest, and a root icon that stood in is replaced later
- The changelog names each day by its newest version only, not by a range
- A forum that was down for a moment gets its icon when it is back, not an hour later
- The activity bar no longer shows the auto-refresh pill, and a switched-off site says how to switch it on
- Artists: a size slider at the top right scales the entries, so more artists and pictures fit on the screen
- Full layout: rows always fill the width and stay in line, the last row is balanced
- Artist list: Alphabetic groups by letter and Latest activity by time, both fold like Source
- Artists view has the same orders and foldable groups as the artist list; Favorites with none set says so
- Profile pictures live in Userdata/Artists named for the artist; the uninstaller leaves the install folder
- An installed copy is recognised by its install folder's identity, not its spelling
- Patreon gets the login window's User-Agent with its Cloudflare pass; refusals name the cookies sent; the request counter says what it counts
- A login made again closes the galleries of its site, so a chip does not keep the old login's error
- Artists view: the size slider changes the entries' height only; avatars and names are bigger
- Checks: a saved test login no longer starts background threads, and closing galleries for a login copes with a gallery stand-in
- Right-click copies the link of a picture or an artist; new posts are shown at once when nobody has started to look
- pixivFanbox: a creator whose posts are all refused is asked three posts, not hundreds
- Every safety guard is a switch in Settings > Speed & safety, all off by default
- Automatic refresh is 8 hours, the follow lists follow it, and an artist you open is always read live

## v0.88 — 2026-11-29

- Files are named the site's own name or a number, with the artist or the date in front of it or behind it (the artist in front by default); numbers count from the oldest file up, and new posts go on from the last number
- Settings: Sync is Auto-download, and Automatic refresh is one choice (off, 3, 6, 12 hours, a day, a week) that also sets how long an opened artist is left alone; Refresh all is gone: Manage Accounts has Refresh follows and the switch for adding the accounts you follow, and F5 refreshes the open artist
- Followed artists are no longer scanned in the background: only the follow lists and the artists with auto-download are read by themselves
- Windows: Sourcerer can start with the computer and keep refreshing and downloading in the background; an icon beside the clock opens or quits it, and the window's X leaves it running (or ends it when that switch is off)
- The daily request limits have a switch (off: requests are only counted and no site rests for them), and downloads stop at 85 % of a site's day budget so Browse still has requests left
- Forums: attachment browsers are read to their last page, a server that answers 502 twice in a row rests instead of every request waiting, and a refused page or a spent budget no longer puts a forum on the careful lane for a day
- pixivFanbox: when the site refuses gallery-dl's requests for posts, Sourcerer lists the creator itself
- A Sourcerer in the background no longer ends when the database cannot be opened for a moment
- Smaller: waiting and working cards look different in the artist list, cards with nothing to read no longer queue behind a long download, Log out buttons are pastel red, Select all ticks saved pictures too, an available update shares the orange dot of Merge sources, shorter texts in Settings and Manage Accounts, README updated

## v0.84 — 2026-11-28

- Gallery: Show days draws a line between Today, Yesterday, 2 days ago and so on (Settings > Appearance); older posts of a complete download are listed from the library, and the site is asked only for what is new
- Manage Accounts: every login that is counted shows a bar of today's requests against its daily limit; a site that rested for the day's budget is asked again as soon as a raised limit has room
- Merge sources: an orange dot says when cards that look like one artist were found
- PoiPiku: the accounts a login follows join the list (read from its Following feed), a member's originals with signed links are listed and renewed when they run out, and a post an artist closed with a password can be unlocked on the card
- Fanbox is renamed pixivFanbox (its login and settings move over by themselves); followed creators are read from whatever shape the site answers, posts only a supporter may read are counted and told, a refused post is no longer an empty creator, posts the plan does not open cost no request, and the pinned post no longer ends the walk after page one
- Forums: avatars and gallery thumbnails carry the login again; a member the gallery does not know is read from its attachments, or has nothing to list; the rest an earlier version put on a forum is lifted
- Profile pictures are kept on disk, looked for again weekly or when the artist is refreshed, and removed with the artist
- A sweep downloads at most 200 files per card, a source that never became complete is no longer read to its first post at every start, and X is rested before its window is empty
- A download asked for on the card starts with the first page it reads, instead of after the whole history

## v0.72 — 2026-11-25

- PoiPiku: artists can be added as a source (640 px copies as a visitor, originals with a login)

## v0.71 — 2026-11-24

- Forum downloads are several times faster: four files at once on Normal, and one page read per post for its attachments

## v0.70 — 2026-11-23

- An opened artist is read once and left alone for 12 hours; Refresh all no longer scans every card

## v0.69 — 2026-11-21

- Forums: clips and animated WebPs play, and Full mode shows whole pictures instead of cropped thumbnails; clips, sounds and attachments of every site are told by type and shown right
- Files with a login download several at once, and a sync that was stopped is carried on by the next one

## v0.68 — 2026-11-19

- Saved files get their post's date (or their place in the listing's order) as modified and created time, so a file manager's newest first matches the artist's real order; old files can be put in order from the artist's menu
- Download fetches an artist's files again after their folder was deleted, instead of finishing with nothing
- Bluesky posts are dated by when Bluesky received them, not by the date the client wrote into the record
- Refresh all also looks at the accounts every login follows for new ones

## v0.63 — 2026-11-04

- Speed & safety: a slider for every important value and for each site's daily limit, with a clear notice that they run at your own risk
- Gallery: Full shows the pictures in their own shapes again for forums, Mastodon, Misskey and boorus

## v0.62 — 2026-11-03

- One speed choice in Settings (Careful, Normal, Fast) replaces the speed settings, and the pictures you look at load like in a browser
- A forum's media gallery shows each tile's own small picture instead of downloading every original; an attachment browser's file is fetched by the attachment its post's page names, so no other member's file is shown; a forum that refuses a file no longer rests for hours
- Windows: the window docks and snaps like any other, its bar also works on the lock screen and under dialogs, and a second start brings it forward without un-maximizing it; the window check names what is missing (a Linux library or the WebView2 runtime)
- Checks: a Windows test moves and docks the real window with the mouse, and the forum, speed and gallery checks run against made-up sites on every pull request

## v0.59 — 2026-10-27

- XenForo: a forum that leaves the member's name out of its addresses is recognised again, and a wrong login base is repaired
- A forum that stayed quiet is read a page a second, and goes back to the careful lane at its first word

## v0.58 — 2026-10-26

- XenForo: a forum without a media gallery is listed from its attachment browser, its files dated by their posts; a member's picture that a theme hangs on a class is found in follow lists

## v0.57 — 2026-10-23

- Merge sources: finds cards that look like one artist (bios are read, every suggestion says why, "Not the same" is remembered, one pair at a time)
- Three views: Artists (eight pictures per artist), Gallery and Recommended (coming); Source order lists an artist under every site it is on; Images counts what was posted
- XenForo: the members you follow become cards with their profile pictures, pictures show their title and are dated from the list page or their own page, and forum galleries are faster
- New defaults: 24 parallel downloads, 32 per site, short gaps, no scan at start; opening an artist again within minutes asks no site; the page's settings survive restarts and updates
- New logo, app icons and brand colour, a bigger mark in the header; every download is named for its system (Sourcerer-Windows.exe, Sourcerer-Linux.AppImage); README, changelog and roadmap rewritten short and plain; release notes list what is new and link every download; sponsor link
- Fixes: pixiv stills in the gallery, fewer Mastodon requests, waits for a nearly used-up rate limit

## v0.45 — 2026-10-22

- Requests are counted as made, All artists never asks login sites (it shows saved snapshots), and Refresh all, automatic sync and the scan at start skip sources read recently
- X: follow lists report what X answers and say where each account went, and X rests until its rate-limit window reopens; Patreon follow lists no longer pause it on a 403; a cut-off follow list is not marked done
- Fixes: the window can be moved again, Cancel works, All artists uses at most half of a login site's day

## v0.38 — 2026-10-21

- Speed: faster library lookups, no waiting for every login check at start, saving no longer blocks requests
- X follow lists are retried within hours; an artist's own gallery goes before All artists in the queue

## v0.37 — 2026-10-20

- All artists: every card, a one-week window with "Load older posts"; sites are named and iconed by themselves; a log viewer
- Cards are named by @name, accounts of one name on several sites are combined, and XenForo cards are named by their member with profile picture and picture details
- X and Patreon follows; opening a followed Patreon creator works again; Refresh all scans every artist in list order, and half of a login site's day is kept for downloads
- Browse: site chips no longer overlap, groups fold, no warning dialogs

## v0.33 — 2026-10-19

- Browse: Auto-download switch, right-click download and copy, favorites; the viewer zooms and has its bar on top; download progress rings, original file names, pixiv animations play
- Settings: master password and reset; the activity log links to a failed file
- XenForo forums in a folder or behind an index.php? guard work; Misskey login; Fanbox and Fantia; the same artist on several sites lands on one card (found by declared profile links)
- Sourcerer stores no pictures of its own, and three artists sync at once on different sites

## v0.31 — 2026-10-18

- The accounts a login follows join the list as cards (nothing is downloaded); cards can be merged, and Merge suggests likely twins
- Browse: order by source with each site's logo; Misskey as a source
- Updates: clearer states, Install starts at once and shows for a newer release, the Windows update waits for the program to close and reports failures, and a failed update restarts the old version
- Linux: the app window comes from Qt

## v0.25 — 2026-10-17

- Downloads without Python: Setup.exe, .dmg, .AppImage and portable zips; Windows and the Linux portable are one file with Userdata beside it
- Cleaner updates (nothing stale is left), fewer files in the Windows build, an English-only installer
- Releases hold only the Stable version, Beta is the main branch; merge and release on command (Publish workflow)
- Manage Accounts opens ready to add; XenForo cookies.txt import

## v0.18 — 2026-10-16

- Browse becomes the only view: artists left, posts right with a site filter, logo-only tiles, green downloaded mark, auto-download cloud, working shortcuts; Squares / Full layout; it opens at once from saved snapshots
- Refresh only looks, Download downloads; Auto-download switch; Add artist, list order and counter, right-click delete
- Windows standalone build; X reads faster while a gallery is open

## v0.12 — 2026-10-15

- Manage Accounts: a box and a status dot per login, and a button that opens the folder where logins are kept; the card dialog lists only logged-in sites
- Fixes: gallery deadlock with two X accounts, pixiv keeps unfinished works

## v0.8 — 2026-10-12

- A gallery per card; protection for logged-in accounts

## v0.7 — 2026-10-11

- Pixiv, Patreon, X and XenForo; logins for every site and a field per site in the card dialog; boorus; Mastodon and forum fixes
- Files already there are not downloaded again; updates keep your data; the console closes once Sourcerer runs

## v0.4 — 2026-10-10

- Window with artist cards; Mastodon and Bluesky downloads; launchers for every system; releases with Sourcerer.zip
- English interface, settings, in-app updates, live link checks

## v0.1 — 2026-10-09

- First version
