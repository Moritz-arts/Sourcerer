# The other sites

Read before working on a new site module, `remote_key`, Mastodon, Misskey, Instagram, DeviantArt, boorus, Recommended, gallery-dl's process. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **A Mastodon account's id is asked for once** (v0.46, `mastodon._remembered`, setting `mastodon_ids`): a look used to be `accounts/lookup`
  plus `accounts/<id>/statuses` -- half of the requests to a server were lookups of ids that never change (2026-10-23: 125 lookups, 122
  statuses in six minutes against Mastodon's 300 per five). A remembered id that answers 404 (the account moved) is forgotten and looked up
  once more. **A token or login lane waits for a window the site announced nearly used up** (`_get`: `window_wait`, at most `MAX_WINDOW_WAIT`
  = 10 minutes): Mastodon's `X-RateLimit-*` and Bluesky's `RateLimit-*` come with every answer, and at one request a second Sourcerer ran at the
  limit itself. (Patreon's 403 on `/api/current_user`, `{"errors": [{"code_name": "Forbidden"}]}` from behind Cloudflare, lasted from 2026-10-22
  06:04 to the next morning and was gone on 2026-10-23 02:38 without a new login: a refusal for a while, not an expired login.)
- **A new site is one module in `sourcerer/sources/`** with `KIND`, `LABEL`,
  `match(url)` and `pages(url)` yielding lists of `Media`, newest first, then
  added to `SITES`. Always fetch the original file, never a preview: Bluesky's
  CDN recompresses, so its files come from the account's PDS (`getBlob`).
- **`remote_key` is forever.** It decides whether a file is new; changing how
  a site builds it makes every file of that site download again.
- **A source's kind is recognised from its URL on every read**, not taken from
  the column: better detection then fixes sources saved before it.
- **Profile URLs lie about their site.** pixiv's `/users/123` matched the
  fediverse pattern; `mastodon.py` keeps a list of hosts that are not.
- **A Misskey looks like a Mastodon in the address** (`https://misskey.io/@user`) **and answers nothing a
  Mastodon client asks** (404 on `/api/v1/...`): Baraag's follow list names such accounts, and they were
  cards that never worked. `sources/misskey.py` has the whole API (POST + JSON, also what only reads:
  `net.post_read`, retried like a GET) and sits before `mastodon` in `SITES`. A server is Misskey when it
  is in `misskey.HOSTS`, starts with `misskey.`, or was **learned**: a Mastodon source whose
  `accounts/lookup` gets a 404 asks `/api/meta` once (`misskey.probe`), keeps the host in the setting
  `misskey_hosts` and carries on through misskey.py -- no list to keep current, but one request per
  unknown server. `match` must stay free of requests (it runs on every read of every source). A Mastodon
  list's Misskey accounts become cards too (`follows._add`). A file's `url` is what the server serves
  (the original, or an image's public copy); its uploader's name is shared by thousands, so the stored
  name is used. A server that shows notes to members only asks for the login (`LoginRequired`, the card says so): Manage
  Accounts > Misskey (`misskey:<server>`, kind `oauth`) opens the server's **MiAuth** page in the login window
  (`misskey.start_login`); that page shows no code and has no address to read, so `accounts._watch` is given `ask(window)`
  and **asks the server** (`/api/miauth/<session>/check`, every 3 s) until it answers with the token. The token goes in the
  body as `i` (every version reads it there) *and* as a Bearer header, which is how `net` paces it (token lane). A token the
  server refuses (`AUTHENTICATION_FAILED`, even on public reads) is dropped for the run (`_dead`), as Mastodon's. The mark is
  drawn (a Tabler "notes" icon in Misskey's green): Simple Icons' Misskey mark is CC BY-NC-SA, not CC0.
- **Instagram is a gallery-dl listing with a required cookie login** (v0.94, `sources/instagram.py`): a visitor sees nothing. gallery-dl's own pace (6-12 s, `ratelimit: abort`),
  `net.HOSTS` keeps `www.instagram.com` at one request per 6 s, a day's budget of 200 (`BUDGETS`), a challenge or 429 rests the site 3-6 h -- Instagram locks accounts more readily than any
  other site here. Files come from its CDN (signed public addresses, no login). **Pinned posts (up to three) stand first whatever their date**: one older than the first unpinned post is held
  to the end of the walk (the pixivFanbox trap). A clip that plays only from a stream manifest (`ytdl:`) is left out -- **so gallery-dl is asked with `videos: "merged"`** (v0.102): with its default `True` nearly every clip (they all carry a DASH manifest) came as `ytdl:` and Instagram showed and downloaded no clip at all; `merged` hands out the clip's own mp4 (picture and sound in one file; perhaps below the DASH stream's best quality, which needs ffmpeg). Instagram has no GIFs: an animation is a clip. `remote_key` is `instagram:<media id>`. **Every picture goes through Sourcerer** (v0.101, `preview_headers={}`; the user: logged in, follows and the viewer fine, the grid empty): the items had no `thumb` and the page was handed the CDN's address, which refuses another site's page -- the grid's picture is now made in memory from the original (as a forum's), a clip's is its still (gallery-dl's `display_url`); old snapshots were dropped once (`instagram_thumbs_v1`). **Not seen against the real CDN** (no login here). **Not run against a real login.** **Its follow list** (v0.98, `instagram.following`; the user: logged in, "no card and no follower read" -- there was no `following`): gallery-dl's `/id:<ds_user_id>/following/` (the login's own id from its cookie, else the front page's `viewerId`), twelve accounts a request at gallery-dl's 6-12 s, once a day (`FOLLOWS_HOURS` 23), counted against the day's 200 from gallery-dl's own `-v` request lines (`_gdl.info(site=)`: a read Instagram stopped half way counts too -- v0.98 counted from what came back); an Instagram name keeps its dots as a handle (`follows.handle_text`, `handlesOf`) -- `artist.name` is not `artist`. **Not run against a real login either.**
  **"HTTP redirect to home page"** (gallery-dl's AbortExtraction; the user's log, 2026-12-09, the follow list): Instagram sent the session to its front page -- a login it does not take or mistrusts. `instagram._run` makes it `LoginRequired` ("log in first"), not a plain error that "the next look carries on"; the site is not rested for it (a challenge or 429 is).
  **Aethy (aethy.com) and Pawoo need nothing of their own**: both answer the Mastodon API (Aethy runs "Ruffy", a Mastodon fork; checked: a public account lists its media).
- **DeviantArt is a gallery-dl listing as a visitor** (v0.106, `sources/deviantart.py`): gallery-dl asks DeviantArt's API with its own public client, no login of the user's. **`original: False`**: the public client's "download" originals answer "Free download limit reached" after a few files, so every deviation comes as the largest picture the site shows. Journals and literature (an HTML page, no file) are left out, mature deviations need a login and are not listed. `remote_key` is `deviantart:<index>` (`:<num>` for a second file of one deviation). A link is `www.deviantart.com/<user>` or `<user>.deviantart.com` (`_NOT_USERS`: the site's own pages), stored as the first. It has no row in the card dialog until a login exists (none is offered), so a card gets it by pasting the link. Run against the real site once (a gallery listed, a profile, a file downloaded); `checks.py` (`deviantart_checks`).
- **ArtStation, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono and Inkbunny are gallery-dl listings as a visitor, one small module each** (v0.119,
  `sources/_listed.py`: the fields every one has, `pages`, `first`; a module names its listing and its `key` field, `remote_key` is `<kind>:<key>`).
  No logins yet: what a site shows members only (mature works, subscribers' posts) is not listed. **ArtStation's, FurAffinity's and Newgrounds' pages
  ask for a browser** (Cloudflare, "NG Guard"): gallery-dl passes ArtStation's, Sourcerer's own requests do not -- so their profile (the card's dot) is
  gallery-dl's first file too (`_listed.first`, `image-range` 1). ArtStation's CDN needs no pass; a file is its `8k` size, then 4k and large (`fetch`).
  FurAffinity and Newgrounds refused the machine this was written on (a data centre): **never seen working against the real sites**. **Kemono needs
  `original: True`** -- gallery-dl's default hands out its 640 px copies and leaves every attachment out; a file is keyed by its hash, and its API answers a
  program only with `Accept: text/css`. **Inkbunny's file host wants a Referer** (403 without), its pictures in the gallery too (`HEADERS`, also the
  avatar's). SubscribeStar's files are signed CloudFront links that run out within a day. `checks.py` (`more_sites_checks`).
- **Pawchive** (v1.132, `sources/pawchive.py`, for a user's wish: Kemono's own file servers n1-n4 stopped answering, only its small pictures still come)
  is listed like Kemono, by gallery-dl, without a login (its favourites are not read). **Its file servers answer 403 to every User-Agent that begins with
  `Mozilla/`** -- `config.USER_AGENT` does -- and the refusal's text states the rules: an agent that names the program, one request a second, five downloads
  at once, or a block. So `HEADERS` names Sourcerer plainly (the gallery's pictures go through Sourcerer too) and **all its file servers share one lane**
  (`net.ONE_LANE`, previews included: a GIF in the grid is the file itself); only `img.` comes like any grid. Lately archived originals are signed links of six
  hours (`temp_url`, `e=`): `resolve` asks the post again, once an hour per post; the file's sha256 is the hash in its `path`, signed or not, so the key never
  changes. Posts it has only previews of are left out by gallery-dl. Listing, renewal and keys were seen working against the real site; its file servers reset
  most connections from the data centre this was written on, whatever the TLS. Do not test against them in bulk. `checks.py` (`pawchive_checks`).
- **Tumblr is read through its old read API** (v0.119, `sources/tumblr.py`, `/api/read/json` on `<blog>.tumblr.com`, no key): gallery-dl's v2 API key is
  shared by all its users and was used up for the day when it was tried. Today's posts are text with `<img srcset>` in it; a picture is keyed by the first
  part of its address (the same whatever the size), the largest copy is 2048 px, and a larger original is asked for at the download (`s99999x99999`
  answers a page naming it -- gallery-dl's way). Reblogs of other blogs are left out. `www.tumblr.com` itself answered 429 from a data centre.
- **Recommended is what the logins' sites suggest, asked only when somebody looks** (v0.106, `recommend.py`, `/api/recommended`, `/api/recommended/dismiss`, `/api/recommended/picture/<generation>/<n>`, `renderRecommended` / `drawRecommended` in app.js; README's plan): each login's site module has `suggestions()` -- Bluesky `app.bsky.actor.getSuggestions`, Mastodon `/api/v2/suggestions`, Misskey `users/recommendation` (their APIs, documented), pixiv `ajax/discovery/users` and pixivFanbox `creator.listRecommended` (**written from the sites' pages, never run with a login**: inside `net.guess()`, an answer of another shape is logged by kinds and field names and raises -- never an empty list). The logins are asked side by side when the view opens and kept `KEPT` (30 min); Refresh asks again. Nothing reads them by itself, in a sweep or at the start. X and Patreon say they have none Sourcerer can read (X's comes from the web app's signed requests). *Dismiss* keeps an account out for good (setting `rec_dismissed`, lower-cased addresses, the newest `MAX_DISMISSED`; *Bring back* clears them). A bio is plain text (`_plain`). **A suggestion is an artist, a row like Artists'** (v1.132, the user): `_joined` puts an artist's accounts together -- what the profile declares (`links`), what the bio names only when the account names agree (`_alike`: a bio names friends as often), and two logins' suggestions by the rules of `follows._Twins` (`cards=False`: an empty one) -- never two of one site. **It is ONE list, never grouped or filtered by the site a suggestion came from** (v1.133, the user; v1.132 had a folding group per login): the logins' suggestions in turns (`itertools.zip_longest`), a login that failed is a line above it. **A row's pictures come from whatever account can be read** (`_looked`): the user's rows showed "api.fanbox.cc showed a bot check" for artists whose X account was full of pictures. In this order: what the listing brought (pixiv's answer may carry `thumbnails.illust`, read tolerantly), the snapshots of the artist's card (no request), then the accounts one after another (`ASKED`: the APIs, pixiv, X, the rest -- pixivFanbox last) until there are `ENOUGH` (4) pictures; only when none can be read does the row say why, site by site. Asked when the row is in sight, one at a time per site asked first (`lane`, `recPump`). A click opens all its accounts in the gallery **without a card** (`recommend.preview` -> `gallery._Gallery(None, preview)`, in the page `browseOpen(PREVIEW)` with `S.preview`): source ids are negative, the artist's id is None, nothing is written (no snapshot, no download: `_Source.preview`), and **only an address the listing gave is opened** (`_artists`). **Further accounts of artists the user has** (v1.133, the user: "I follow them on X ... hey, I found their pixiv", `_more`, `/api/recommended/more`): what the cards' profiles name themselves (`sources.links`), what a bio names under the same account name (`sources.mentions`, `_alike`), and a suggested artist who turns out to have a card (`twins.find`) -- less what any card has, any login follows (`followed`) or was dismissed, and never a second account of one site. **No request is made for it**, so it knows only what was read before: a card from pixiv's follow list learns its declared links when it is opened. Shown above the list (`REC_FIRST`, *Show all*), in the head of the open artist (`#br-more`) and as a dot on the tab (`#rec-dot`, until the view was opened: `sourcerer.rec.seen` counts them); *Follow* follows there **and** puts the account on the card, *Add to the card* only the second (`/api/artists/<id>/accounts`, which takes only an account that was offered for that card: `recommend.listed`). It is asked again when what *Merge sources* reads changed (`refreshTwinDot`). **Follow** is on every account (`recFollow`): done from here where `social.followable()` says so, else -- and after a refusal -- the button opens the artist's page on the site. **The pictures go by number** (`_pictures`: the generation of the last listing and its public https addresses; an older number is a 404) and are made 128 px in memory, never kept. `checks.py` (`recommend_checks`).
- **One gallery-dl reads per site at a time** (`_gdl._busy`): a gallery and
  a sync listing X at once looked like two clients on one session. The lock
  is held while a page is read, never while a caller keeps a listing
  suspended -- a gallery does, between pages, and two X accounts on one
  card (or a sync during an open gallery) deadlocked on it. It waits
  `WAIT_INFO` seconds, then raises `SlowDown` ("busy"), which is a yellow
  dot and no pause.
- **A refused Mastodon token is sent once** (`mastodon._dead`): net counts a
  login's 401s, three rest the whole server, and the visitor fallback made
  every request send the dead token first. A new login is another token.
- **An artist on a Mastodon server one has no account on is read through one's own** (v0.106, `mastodon.pages` -> `_pages_via`, `_through`, `_read`; README's plan): a server that shows its
  accounts to its own users only answers a visitor 401, and the card said "log in to that server". With a Mastodon login elsewhere (`_mine`, not when the artist's own server has a login), its
  server is asked for its copy of the account (`_their_id`: `accounts/lookup` with `user@host`, else a resolving search) and of its statuses -- **what that server knows**, which is what reached
  it, not always the whole history (said once a run in the log). The artist's own original (`remote_url`) is fetched first, and **a file keeps the key the artist's own server gives it** (Mastodon
  writes the media id into the address in groups of three digits, `_PARTITION`), so the files are not fetched again the day that server answers; an address with no id (another software) is
  keyed `via:<the login server's id>`. The walk's cursor is `via:<id>` and is only used by such a walk. `profile` goes the same way. `checks.py` (`mastodon_via_checks`); **not seen against a real
  server that refuses visitors**.
- **Originals, again:** Patreon's `image_urls.original` is a re-encode -- use
  the media's `download_url`. pixiv's original names often carry a hash
  that cannot be guessed (`<id>-<hash>_p0.jpg`): resolve them at download
  time (`Media.fetch`), never from thumbnails.
- **gallery-dl runs as a separate process** (`sources/_gdl.py`): it is
  GPL-2.0-only, and Sourcerer is GPL-3.0 (v0.105, the user's choice; `Sourcerer_files/LICENSE.txt` -- not at the root, which stays short) -- the two do not mix in one program, so it stays a process of its own. It only lists (`-N prepare:`);
  cookies reach it through a mode-600 config file per run, never the command
  line; its cache (login state) lives in `Userdata/gallery-dl/`. An expired X
  session shows up as a login-page redirect and a bare "403 Forbidden".
- **Boorus** (`sources/booru.py`): never fetch rule34.xxx itself (an image
  captcha) -- its API is api.rule34.xxx, its images wimg.rule34.xxx (api-cdn
  sometimes answers with a hotlink page; `net` refuses an HTML answer
  where a file should be). gelbooru.com answers its API only with a key
  (401, empty body); rule34 says "Missing authentication" with a 200.
  Danbooru allows two tags per search; page with `page=b<id>` and `id:<N`,
  never page numbers (capped at 1000). e926 is asked through e621.net
  with `rating:s`. Mirrors that share post ids and files (konachan.net,
  e926, safebooru.donmai.us) key their files as the main site
  (`SAME_POSTS`), so one post is one file. Moebooru gets no login: its
  API shows guests everything. realbooru's API is switched off. An old post
  can get the artist's tag years later, deep in the id order where the
  early stop never looks: booru sources are walked all the way once a week
  (`FULL_WALK_DAYS`, `sources.walked`).
- **Find an artist or a tag asks one booru at a time** (v1.132, `booru.find`, `/api/search/tags`): the site's tag list (`tags.json`, Moebooru's `tag.json`) or what its
  own search box suggests (`autocomplete2`, `autocomplete.php`, rule34.us' `autocomplete/index`), all without a key. Gelbooru's old software matches only
  the beginning of a name and does not say which tag is an artist. A result is the search's address as a card stores it. ATF Booru shows a guest its check page.
- **rule34.us has no API and is no Gelbooru** (`booru.py`, engine `rule34us`; not rule34.xxx: other ids, other files): its search pages are HTML,
  42 posts each, paged with `id:<N`, without a login. A listing names the small picture (whose name holds the file's md5) and the tags, but no file, type,
  size or date; the post's page names the file, so `booru.resolve` asks it when the file is fetched (kept per post: the viewer, then the
  download). The tags tell a clip *mostly*. An "or" search (`{a ~ b}`) finds nothing once `id:<N` is added, so it is refused. A page that failed is
  a 200 too ("There was an error loading this page"): only "No results found" ends a listing. `checks.py` (`rule34us_checks`).
- **ATF Booru logs in in a window, not with a key** (`booru.WINDOW_HOSTS`, the user's wish: a real login window).
  `accounts.kind` says "window" for it, so Manage Accounts, the cookies.txt import and `account_for` treat it like a
  cookie site; `_secrets` is None, so no Basic header is ever made of its cookies. A guest gets `_danbooru2_session`
  too: the cookie proves nothing (`describe`'s test is False), the page decides (`_PAGE_SAYS`, keyed by the full
  `booru:booru.allthefallen.moe` -- the lookup is `startswith`), and a cookies.txt is asked against `/profile.json`
  (a guest has no id). It has a DDoS check of its own: a window that shows it is no login, and its row offers Import
  always. Not tested with a real account yet.
- **A pasted link is normalised before it is stored.** `sources.normalize`
  turns any page of a profile (`/media`, a post) into the profile; dedupe
  happens after that. `remote_key` is untouched by it.
