# Requests, speed and guards

Read before working on `net.py`: lanes, the speed levels and sliders, the guards, rests, refusals, daily budgets, TLS, cookies. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **`BUDGETS` count real HTTP requests, and the tally says what they were** (v0.43, `net.note`, `net.usage`, `net.announce`, `_gdl._Watch`): until
  v0.42 X, pixivFanbox and Fantia counted the *files* of a page (~10 per request), so "today's 1500 requests are done" was about 150 real ones -- Sourcerer's
  own unit, not X's limit (`db.init` drops that day's old counts once, `budget_units_v1`). gallery-dl runs with `-v` for these listings
  (`_gdl.items(site=, only=)`; `gdl_run.py` in mode `limits`) and every request line of its log is counted (X: `/i/api/` only, not the scripts it loads
  for the request signature); if no request line shows up at all (its log format changed) a page counts as one. `net._get` tallies every request of a
  login or token lane. **The log** (`sourcerer.log`) has "requests today on X: 150 of 600 allowed (UserMedia 90, UserByScreenName 55, ...)" every
  50 requests, "<host> says it allows N requests per window" the first time a site announces its limit (Mastodon `X-RateLimit-*`, Bluesky
  `RateLimit-*`, X `x-rate-limit-*`; its reset as the local time, X's raw Unix seconds said nothing) and a warning when under 5 % is left; Manage
  Accounts shows "N of M requests today". **A kind of request is its path without ids** (`net._endpoint`): runs of three digits and hex hashes of
  eight or more with a digit become `#` -- a forum's thumbnails (`/data/xfmg/thumbnail/1234/12345-<md5>.jpg`) were each a kind of their own, the
  day's `MAX_ENDPOINTS` filled up and the tally read "(other) 1221". A day's tally keeps its kinds until the day ends. **Measured, guest
  token, 2026-10-22: X announces UserByScreenName 150 and UserMedia 500 per 15 minutes** -- far above the daily budget, so the budget is
  Sourcerer's caution against *account reputation* (nobody publishes a number for that), not against the rate limit. The values in `net.BUDGETS`
  (X 600, pixivFanbox / Fantia 300, pixiv / Patreon 1500) are guesses; tune them by the tally. pixiv and Patreon count every request of their cookie
  lane, which is their API hosts only: the cookie domains are `pixiv.net` and `patreon.com` (`accounts.SITES`), so downloads from `i.pximg.net` and
  `patreonusercontent.com` carry no login and are not counted (v0.43's first text said they were -- wrong). **X's window, not a random hour** (v0.44):
  gallery-dl stops X's listing by itself when `x-rate-limit-remaining` falls below six (`ratelimit: abort`, "Rate limit exceeded") -- X refused nothing --
  so `x._run` rests X until the window the last answers announced reopens (`net.window_wait`, from `net.announce`; `gdl_run.py` prints the headers
  and `_Watch.limit` / `_info` read them), plus 30-120 s; where no window is known (a challenge), or X stopped the same way less than two hours ago (`x.WINDOW_AGAIN`: the
  pace is too much, and waiting it out and going on is what drains an account), it is the random hour or two. A reset header is believed only
  as seconds or milliseconds of a finite time and a window of at most an hour (`net._as_time`, `MAX_WINDOW`): a skewed clock or another unit
  would otherwise be saved as a pause of thousands of years. `x.profile()` counts one request too -- failed ones as well, and only with an X
  login saved (a guest read is nobody's budget); a profile picture per card every 7 days was X traffic the budget never saw. **X's windows are small and per kind of request** (the log of 2026-11-28: UserPhotoTimeline and UserVideoTimeline 50 per
  quarter of an hour, UserByScreenName 150, UserByRestId 500) and a first look is 3 requests: `net.announce` rests X when a kind with a window of at most 200 is down to `max(6, limit / 8)` (BEFORE it is empty: bursting down to 3 left
  ended in a 429 and a rest of 101 minutes), `x.pages` stops between pages (`_stopped`), and an account is listed **by its id** once X said it (`x._remembered`, setting `x_ids`, `https://x.com/id:<id>/media` -- gallery-dl asks UserByRestId then;
  not run against a real X login).
- **A 403 on a login is told by its answer** (`net._bot_page`, `_describe`, `_say_refusal`): an HTML page with a Cloudflare challenge's words
  (or, on the big login sites whose API only ever answers JSON, from behind Cloudflare at all) is a **bot check** -- the site rests `BOT_REST` (12-24 h),
  nothing is counted as a refused login; any other 403 is a refusal (three in 15 minutes rest the site 2-4 h) and its look is logged once per ten
  minutes ("answered 403 on /api/stream: text/html, server cloudflare, cf-ray, title ..."): kind of answer, server, title or JSON error code,
  never a value of the account. A forum's own 403 ("you may not view this") is HTML too, so the Server header alone does not make it a bot check
  there. Patreon's 403 on `/api/pledges` and `/api/stream` (v0.41) said "refused the login three times" and was probably Cloudflare; the new log
  line says which. **A guessed endpoint's 403 is no verdict on the login** (v0.44, `net.guess()`): Patreon's two follow-list reads (`/api/pledges`,
  `/api/stream`) are written from the page's requests and were never run against a real login; their 403s counted as refused logins and the
  third in 15 minutes paused Patreon for 2-4 h although the cookie was fine (the card said "Works") -- and logging in again lifted the pause
  and the next follow read tripped it again. Inside `net.guess()` a 403 is not counted (it is still logged, and a Cloudflare block page is
  still a bot check, but only by its own words -- inside it the Server header alone no longer makes one); a 401 still counts. The read's own
  note says what it could not read. `net.guess()` works through a thread-local flag, not an argument (the reads go through helpers that know
  nothing of it): **keep it around the one call**, as `patreon.following` and pixivFanbox's `plan.listSupporting` do, never around a block that
  calls a helper which makes other requests. **A 403 on a *file* is about that file, not the login** (`_get(file=True)` from `download`,
  `fetch_picture`, `fetch_bytes`; `net._refusal`): a forum numbers its attachments one after the other, so three attachments of one post behind a
  permission came in a row and "it refused the login three times in a row" rested a forum for 3-4 hours while its login worked (the user's log, 2026-11-03,
  twice -- the first time through the wrong-attachment bug, whose guesses hit strangers' files in sections the account may not see). A file now
  counts once however often it is asked for, `FILE_REFUSALS` (8) different ones in a row rest the site ("it refused 8 files in a row"; a new login
  lifts it like the others, `LOGIN_PAUSES`), a refused file is no `_unfriendly` word, and a page, a list or an API call still takes three.
  A success resets both counts. A Cloudflare challenge on a file is still a bot check.
  **A refusal's log line names what went out** (v0.91, `net._say_refusal`: "cookies sent: a, b, c; User-Agent: Sourcerer's own | the login window's" -- names only, never a value): Patreon's Cloudflare answered every API call with a JSON 403
  "Forbidden" for hours (the user's log of 2026-11-29/30, also in October) and nothing said whether the pass (`cf_clearance`, bound to the User-Agent it was given to) went out. `accounts.headers_for` sends the login window's own
  User-Agent with a saved `cf_clearance` for a forum **and Patreon** (the same identity the pass was issued to, nothing made up; `__cf_bm` is never sent: `_SHORT_LIVED`). **Not seen against a real Patreon login**: if the line says no
  `cf_clearance` was sent, the login window did not get one and a browser's TLS fingerprint is what Cloudflare reads -- no setting changes that, and a disguise to get past it is not an option (see *Be gentle with sites*).
- **A site that rests is said once, not once per picture** (v0.79): `server.gallery_picture`, `snap_thumb` and the avatar route answer a `net.SlowDown` with 503 and no log line (hundreds of 'gallery picture: ... rests until' lines in 13 minutes
  drowned the log, the user's only tool), and an avatar is not remembered as failed for ten minutes then. `net._tally_text` ends with the lane a forum is read on (`quiet lane`, `careful lane (5 of 12 quiet requests ...)`,
  `careful lane until HH:MM (the site said a word)`): 'why is it slow' -- a forum at 0.2 files/s against Normal's 3.85 -- must be answerable from the log.
- **A site whose server is down answers 502 / 504, and it rests -- nobody waits out its Retry-After** (v0.86, `net.gateway`, `GATEWAY`, `DOWN_AFTER`, `DOWN_REST`, `_down`; the user's log of 2026-11-29, "artists from one forum do not load, 30-50 pictures or
  nothing"): a forum answered 502 *with `Retry-After: 60`* to nearly every page for hours (46 of 50 requests, its front page too; static files still came: its PHP was down), and `_get` waited the 60-75 s three times per request **with the
  site's lane held** -- 3.5 minutes for every request that queued behind it, so a gallery showed what loaded before the outage and then nothing, a sweep spent four minutes per card on an avatar, a login check and a follow list failed after minutes.
  Now **two 502 / 504 in a row with nothing that went through between** (any answer that is no 5xx ends the count: `_down.pop`) make the site rest, `DOWN_REST` (2 minutes) at first, **the first answer after a rest renews it, twice as long**
  (up to 10 minutes: a forum that is still down is asked once per rest, and one that is back is asked again within ten), `SlowDown` is raised, and every request after it fails at once. One 502 is a blip and is retried as ever. **Such a rest is
  no word against Sourcerer**: `pause` skips `_unfriendly` for it (`DOWN_WORDS`, like the day's budget: no careful lane for six hours afterwards), and only the first rest of a streak goes to the activity log (`say`). gallery-dl's own 502 (a forum
  listed through the Media Gallery) is told to `net.gateway` by `xenforo.pages`. Not the same as a 503, which is the site asking (`it asked Sourcerer to slow down`, an hour or more, after the retries). `checks.py` (`gateway_checks`).
  **The day's tally names what a forum behind `index.php?` was asked** (`net._endpoint`): `/forum/index.php?media/full`, `?members/following`, `?attachments` -- the same log line said `/forum/index.php 5894` for pages, files and everything, and "where
  did the day's 6000 requests go" could not be answered (it was one artist's downloads, one file every ~7 s all night).
  **Downloads leave the last 15 % of the day's budget to Browse** (v0.86, `net.BROWSE_RESERVE`, `_keep_for_browse`, called by `_Polite.__enter__` for the bulk lane): the same log shows the other half of "artists do not load" -- those 5900 requests
  were file downloads, at 16:57 Browse had loaded 28 pictures and the forum's 6000 were gone (`paused for 480 min: today's 6000 requests are done`), so every artist of that forum showed nothing until the user raised the limit. A file download
  past 85 % of `day_limit(site)` is refused with `SlowDown` -- **the site is not paused**, pages and small pictures go on until 100 % (`spend` pauses there as ever) --, the activity log says it once a day (`net.NOTICES`: "downloads stop for today at
  85 % of its 6000 requests -- the rest is kept for Browse (raise the limit ...)"), a download somebody waits for (a picture saved from Browse, `first`) is never refused, a raised limit gives room again, and yesterday's count is nobody's.
  The sweep and the card's Download both stop there (each remaining file counts as not fetched, as under any rest: not towards `GIVE_UP`); the next day carries on. `checks.py` (`reserve_checks`).
- **Every protection is a guard, a switch in Settings > Speed & safety, and every guard is OFF by default** (v0.91, the user, 2026-11-30: "remove every hidden safety guard and put them only in the settings, so I decide how far I can push Sourcerer and
  set the safety up anew from there"; this replaces the earlier "the default stays on" for the daily limits). `net.GUARDS` is the list (key, label, hint; the page draws it from `/api/state`'s `speed.guards`, the text is not written twice) and `net.guard(key)` the question
  -- `day_limits` (its own setting, as before), the rest in the setting `guards` (a JSON list of the keys that are ON, outside `config.DEFAULTS`; `PUT /api/speed` with `{"guards": {key: bool}}` or `{"guards_all": bool}`):
  **`rests`** (a 429, a bot check, a 409, X's lock, a Retry-After over `CAP`; pixiv never retried after a 429), **`refusals`** (three refused pages / eight refused files), **`windows`** (a site's announced rate-limit window: `announce`'s rest, `window_wait`, gallery-dl's
  `ratelimit: abort`, which becomes gallery-dl's own `wait`), **`down`** (`gateway`, the 502 / 504 breaker), **`careful`** (`_unfriendly` / `_calm`: the careful lane after a word), **`lane`** (a login's own lane in `_Polite`: one at a time, `LOGIN_PACE`, `JITTER`, the reading
  breaks, `TOKEN_PACE`; off, a login's pages go at the `pace` slider, its files at `files`, as many at once as the level says, with no jitter), **`hosts`** (`net.HOSTS`, `_own`), **`gdl_sleep`** (gallery-dl's `sleep-request`, zero in `_gdl._config`), **`chunks`** (`sync._cap`: `MAX_NEW`),
  **`sweep`** (`SWEEP_FILES`), **`follow_gap`** (`FOLLOWS_HOURS`), **`reuse`** (a snapshot that is young enough stands in for the live look of an artist you open: `gallery.fresh_for`, the one place it is asked), **`offline_all`** (All artists reads a login site live: `gallery._Source.seed`). **A rest is classified by what it says** (`net._pause_guard(why)`): `pause()` stores nothing and returns False when its guard is off (one log line
  per site and ten minutes: "no rest, the guard ... is off"), `stop()` is `pause` then `SlowDown` for the request that met it (every source module's rest goes through it, so a card never says "it rests" when nothing does), and **`_rest()` forgets a stored rest whose guard is off** (a switch turned off while it ran, or a rest begun before the guards were switches). What stays whatever
  the guards say: what is not a protection -- the honest User-Agent, the plain TLS handshake, the failure handling (`GIVE_UP`, `SKIP_LIMIT`, `OFFLINE_AFTER`), the one-gallery-dl-per-site lock, `WORKERS` -- and a request a site refuses still fails. **A new protection is a new guard**
  (an entry in `GUARDS`, its code asking `net.guard`, a line in `guard_checks`), never a hidden constant. The pace slider goes down to 0 now (a guard off and the slider at 0 is no gap at all). **Not seen against a real site**: nothing was measured with the guards off -- that is what the user tests now.
  `checks.py` runs with every guard ON (the harness switches them on after `db.init()`, as the program behaved before) and `guard_checks` looks at each on and off. The migration `guards_v1` turns the daily limits off once for an install that had them on by default.
- **Be gentle with sites; it is what keeps users unblocked.** Every request
  goes through `net.py`: an honest User-Agent, at most the speed row's `per_host`
  requests per site at once and its `pause` between them (*One speed choice*,
  below), Retry-After honoured; `HOSTS` makes a site stricter than the speed
  chosen, `STOP_HOSTS` stops a source at the first 429
  instead of retrying (pixiv's terms). Never pretend to be a browser on a
  public API (what somebody *looks at* is asked for a browser's way, below), never
  bypass `_Polite`, and give a login site gentler defaults
  than a public API -- there an account can be locked. The exceptions are
  deliberate: gallery-dl keeps its own browser emulation for X (a logged-in
  web session), and a forum's Cloudflare pass is sent with the login
  window's own User-Agent, which it is bound to.
- **A logged-in account is what gets banned, so a login has its own lane**
  (`net._Polite`, `login=True`, cookie logins only): one request at a time, `LOGIN_PACE` after
  the previous one *ended* (a slow download must not let the next request
  follow at once), every gap times a random `JITTER`, a `READ_BREAK` every
  `READ_EVERY` requests, a daily `BUDGETS` count per site. Regular timing
  is what bot detection looks for -- never make a gap fixed again.
- **One speed choice, not five** (`net.PROFILES`, `net.profile()`; Settings > **Speed & safety**: Careful / **Normal, the default** / Fast; the setting `speed`):
  Settings had parallel downloads, connections per site, the pause between requests, the gap between artists on a cookie login and (v0.61) the pace of its
  files -- five rows in two panes, and nobody could say what they added up to (the user, 2026-11-03: make them "more uniform and easier to understand").
  Each level is one row of the table -- `parallel`, `per_host`, `pause`, `gap` (`sync.next_card`), `files` / `every` / `rest`, `look`, `preview`, `browse` --
  and **nothing else reads a speed out of Settings**; the page says what the chosen level does in words from the numbers the server runs by (`/api/state`'s
  `speeds`, `speedSays`), so the text cannot drift from the table. **'normal' is what the settings were** (the user's own, 2026-10-23: 24 at once, 32 per site, 0.1 s,
  a gap of 3-15 s; files 1.0-1.6 s) **plus the pictures as a browser takes them**; 'careful' is v0.33's (8, 4, 0.25 s, 15-60 s, a file every 2-3 s with a rest);
  'fast' goes further (48, no pause, 1-6 s, 0.5-0.8 s with no rest). `db.init` maps what was chosen on purpose (`speed_v1`: the gap's word, else the files' word, else
  numbers as low as 'careful') and drops the five keys. **What no level changes**: lists, pages and API requests of a login keep `LOGIN_PACE` and the reading rests
  -- those are what an account is flagged for, a file is a file --, the daily `BUDGETS`, the pauses, and `net.HOSTS` (a touchy host keeps its own lower limit).
  **A site that said a word** (a counted refusal, any `pause()`: `_unfriendly` keeps its stamp for every site) **is read carefully for `FRIENDLY_REST` whatever is
  chosen** (`_calm`); the quiet *forum* lane of v0.59 (`_fast`) stays the forums' and 'careful' keeps what it earned. **A file download** (`net.download` ->
  `_Polite(bulk=True)`) goes at the row's `files` (`net._rhythm`); **a request somebody waits for** (`first`, `net.interactive()`: a gallery opened, a click) on a
  login lane goes `look` seconds apart at most and half of it at least (v0.61: 1.0 s on pixiv whatever was chosen: 'normal' halves it). **The pictures somebody
  looks at** -- the grid, the Artists overview, avatars: `fetch_picture` without `first`; the large view keeps its lane -- use the row's `preview` from a host that
  carries no login (the preview lane) and `browse` from a site that wants the login (`_Polite(browse=True)`: a lane of its own, a fifth element of the `_hosts` key,
  counted in the day's budget and stopped by a pause like any request): 'normal' takes **twelve at once and 'fast' sixteen, with no pause, the way a browser asks for a page of them**
  (six until v1.122; the user, 2026-12-18: "every source must fetch its pictures at once -- if Bluesky can, a forum can": a browser asks a forum over HTTP/2 for every picture of
  the page at once on one connection, `requests` opens one connection per picture, so twelve is the nearest; Settings' sliders go to 24, `_picture_session` keeps 32 per host)
  (**not even the level's `pause`**: until v1.121 `_Polite` kept it -- 0.1 s on Normal -- so a forum's grid came at ten pictures a second at most; the host's own `HOSTS` pace still holds)
  (it opens six connections to a site and asks for everything at once; at 4 at once and 0.08 s apart -- v0.60 -- a page of sixty took 7 s, from a login at 3 and 0.3 s
  24 s, and on the careful lane one picture per 2-3 s, minutes); the host's own limits still hold (`HOSTS`: pixivFanbox's file host is two at 0.6 s). The user's report that
  started it: a sync's bar read "Downloading 123 / 424 ... 15 KB/s" -- a file every 2-3 s and a rest of 15-60 s every 20-40 files on a forum's, pixivFanbox's or Fantia's lane.
  Checked by `.github/checks.py` against made-up hosts with the seconds shrunk, **not measured against a real site**; what 'fast' risks is an account, not a page.
  **Sliders under the levels** (v0.63; `net.KNOBS`, `net.speed_state`, `PUT /api/speed`, setting `speed_tune`): the user wanted every important value adjustable, a notice
  that it runs at their own risk, and the daily limits too. A level stays one row of `PROFILES`; what a slider moved is kept apart (`speed_tune`, knob -> number) and laid
  over the row (`_row`; `profile()` is the level's own dict while nothing was moved, so `net.profile() is net.PROFILES["normal"]` still holds then), and a click on a level
  takes the sliders back -- **not the daily limits** (`limit_<site>` / `limit_other`, `net.day_limit`; the defaults are `BUDGETS` / `BUDGET`: they are not part of a level).
  The page draws every slider from `KNOBS` (label, range, step, where it turns risky: `safe` = no riskier than Normal, `danger` = riskier than any level offers, `zero`)
  and colours it 0/1/2 (`knobRisk`; the pill reads Low / Raised / High, so Fast reads "raised"): the page holds no number of its own. The notice "At your own risk" is a plain
  banner at the top of the pane, no dialog (the no-warning-boxes rule). `pace` (seconds between two pages, lists and API calls with a login) is a row key now
  (`LOGIN_PACE`; **'fast' 1.0 s since v1.125**: a forum without the Media Gallery needs a page per post before its files, and the page pace was the whole speed -- Normal and Fast both 2.6 files/s); **a site that said a word is still read at the careful lane whatever the sliders say** (`_rhythm`: never faster than `LOGIN_PACE`), and a touchy
  host (`HOSTS`) keeps its own limit. The server checks, clamps and puts every value on its step (`clean_tune`); one equal to its level's own is no change. **`PUT /api/speed` checks the whole call before it writes anything** (v0.100: a slider that is no number answers 400 -- it used to reset the slider silently -- and the guards of a refused call are not saved half-way), a gap's "at most" below its "at least" is raised to it where the page sees it (`clean_tune`; `_row` used to raise it unseen), the page drops an older save's answer that comes after a newer one (`tuneSeq`), a files slider the user moved rules a quiet forum too (`_rhythm`), and `/api/state` carries the fixed tables (`knobs`, `groups`, `levels`) only when asked with `?speed=full` -- the page asks once (`load`), `/api/settings` and `/api/speed` always carry them. `every` is `(n, 2n)`
  and `rest` `(r, 4r)`: Normal's rest of 6-20 s is 6-24 s only once the rest slider was touched (an untouched knob keeps the level's exact pair). The page's reading breaks for
  pages (`READ_EVERY`, `READ_BREAK`) are no slider -- they are what accounts are flagged for. Checked by `.github/checks.py` (`tune_checks`) and in Chromium against the real server.
- **Files with a login go several at once** (v0.69; `PROFILES["login_files"]`, `net._Polite` bulk lane; supersedes the `files` numbers above): "I download at ~500 KB/s,
  Firefox would be faster" was measured, not guessed -- a made-up CDN on loopback, the real `sync._fetch` and lanes: **a host with no login 28 files/s (54 MB/s), a host
  with a login 1.5 files/s (3 MB/s)** -- the login lane let one file at a time through, a gap (`files`) after the END of each, so the gap was the whole speed: 0.65 s
  per file = ~500 KB/s for 330 KB pictures (forums, pixivFanbox, Fantia; pixiv / X / Patreon files come from hosts with no login and were never held by it). A file is a file,
  not a page or a list (what an account is flagged for), so the bulk lane (its own `_hosts` key element) now takes `login_files` at once -- careful 1, **normal 4**
  (2 until v0.70), **fast 6** (a browser opens six) -- a new one *started* `files` seconds after the last START (careful 2.0, **normal 0.2** (0.6 until v0.70), fast 0.1; the end-based gap stays where the lane is one at
  a time: pages, lists, careful). Unchanged: `HOSTS` (a touchy host keeps its own lower limit), a site that said a word (`_calm`: one file at a time, `LOGIN_PACE`), the
  daily `BUDGETS` (they count these requests too, so a fast level reaches a forum's 3000 sooner), pages / lists / API calls. Two sliders under Speed & safety ("Files at once",
  "A new file starts every"); on Fast the loopback run went from 1.5 to 7.6 files/s. Checked by `.github/checks.py` (`speed_checks`); the real sites' answer is not known.
  **v0.69 fixed Fast and left Normal where it was** (the user, 2026-11-24: "XenForo downloads are still slow, 200-500 KB/s"): it was measured on Fast only, and on Normal
  the start gap of 0.6 s (times `JITTER`, mean 0.78 s) allows 1.3 files a second whatever is at once -- the second slot never had a file to take. **Measured again** (loopback forum,
  330 KB files, the real lanes, `.github/measure_speed.py files normal`: `net.download` in 24 workers, real seconds): Normal **1.0 files/s = 334 KB/s whether the forum answers after
  0.15 s or 0.6 s** (the gap is the speed, not the forum), Fast 7.5 files/s. The rule for any number in this table: **measure the level that is the default** (`python3 .github/measure_speed.py files normal`, and `forum normal` for an attachment browser), with the real lanes, before
  saying it is faster. v0.71: Normal 4 at once and a start every 0.2 s = 3.85 files/s = 1270 KB/s (2 MB files: 7.5 MB/s), reading breaks every 150-300 files (a 6-20 s rest every 40-80 files
  at 4 files a second was a rest every 15 s and a quarter of the speed), and a lane's first rest is drawn from the level's own `every` (it came after 20-40 files whatever the level said).
  The sliders' `safe` / `danger` marks follow the table (`KNOBS`). pixivFanbox's and Fantia's file hosts keep their own two at once and 0.6 s (`HOSTS`) **and rest after as many files as take
  the same time** (`_Polite.__enter__` scales `every` by the level's pace over the host's: 50-100 files, as 40-80 were at 1.3 files a second), a site that said a word is still
  read one file at a time (`_calm`). The daily `BUDGETS` count files too, so a forum's 3000 are reached in minutes at this speed instead of an hour: the day's *number* of files is the same, the cap is not new.
- **A site that objects rests, all of it** (`net.pause`, saved in the
  setting `paused`): a 429 on a login, a bot check, three refused logins,
  X's ratelimit or lock (gallery-dl `ratelimit: abort`, `_run`). A site is
  every host one company runs (`_SITES`): a stop from pixiv's API stops
  i.pximg.net too. Never retry into a 429 on a login -- that is how
  accounts get flagged; pause and let the next sync carry on. **A rest the day's budget began ends when the limit has room again** (v0.77, `net._rest`, `BUDGET_REST`): the rest was stored
  with the limit of that moment ("today's 3000 requests are done", until tomorrow), so a user who raised the limit (Settings > Speed & safety > Daily limits; the one for forums is
  *Forums and other sites with a login*, 3000) still read "Works, but the site rests until 02:26 tomorrow" in Manage Accounts and no thumbnail loaded in the gallery. `paused()` and
  `pauses()` compare today's count with the limit as it is now -- only for a rest that says the budget's words, and only for today's count (one begun yesterday runs out by itself, as
  drawn); `checks.py` (`budget_checks`). Downloads spend the same budget as Browse's pictures (3000 forum requests are minutes at Normal), so a site whose day went to downloads shows no
  thumbnail until the limit is raised or tomorrow -- **until v0.86**: downloads now stop at 85 % and keep the rest for Browse (see *A site whose server is down*).
- **Manage Accounts draws the day's count as a bar per login** (v0.78, `accUsageBar` / `paintUsage` in app.js, `server.get_accounts`, `net.usage`): a bar under the state text with
  "N of M requests today" -- the accent while there is room, orange from 80 %, red with "N of M · limit reached" once the limit is spent -- and the tooltip says where the limit
  is set (Settings > Speed & safety > Daily limits) and the three kinds of request asked most. **M is `net.day_limit(site)` as it is set NOW** (not the default, not what a rest was stored with),
  so the bar follows the sliders. **Only a login whose requests `net.spend` counts gets a bar** (`usage` in the row, from `get_accounts`): every cookie login (pixiv, X, Patreon, pixivFanbox, Fantia,
  PoiPiku, a forum -- its own count against the "Forums and other sites" limit) and a booru whose key goes in the parameters (`booru.counted`: Gelbooru's engine; Danbooru and e621 send a Basic header, a token
  lane that is paced but not counted), never Bluesky, Mastodon, Misskey -- a bar at 0 for ever would say "no requests", which is false. **The row's markup carries no numbers**: `paintUsage` writes
  width, text, tone and tooltip in place after every `drawAccounts`, and the dialog asks `/api/accounts` every 3 s while it is open (`accPoll`, quiet on an error, ends with the dialog), so the syncs
  behind it show without redrawing a row (a redraw swallows a click on Check / Log out -- the activity bar's lesson). The state text must not carry the count again. **The count is what the account itself asks, not the pictures** (the user's "I changed from one X artist to another and it went from 215 to 218, but all pictures loaded": an artist opened on X is UserByScreenName + UserPhotoTimeline + UserVideoTimeline = 3 requests; the pictures come from `pbs.twimg.com`, which carries no login and is not counted): the bar's tooltip says so. Checked by `.github/checks.py`
  (`meter_checks`) and in Chromium (light, dark, a narrow window; a raised limit seen by the open dialog without a redraw).
- **The daily limits have a switch, and off means off** (v0.86, setting `day_limits`, the first of the safety guards since v0.91 (Settings > Speed & safety); the user, 2026-11-29: a forum's 3000 raised to 6k and then 8k, "if there is no need for a request
  limit I do not want one in Sourcerer either" -- no site tells a person browsing by hand that a day's limit is reached): the limits were never a figure of the sites', only Sourcerer's own caution against a lock on the account, so
  the user may drop them. `net.day_limit(site)` is **0 when the switch is off, and every caller reads 0 as "never"**, not as "nothing allowed" (`spend` never rests a site for the budget, `_keep_for_browse` keeps no share for Browse,
  `_room_again` ends a rest the budget began at once, `usage` says `budget: 0`, the tally line says no limit); **counting goes on** (the bar in Manage Accounts becomes "N requests today" with no bar, `.acc-usage.open`, the tooltip says
  why). The sliders keep their values while it is off (dimmed and disabled; `speed_tune` is untouched) and the risk pill reads *high*; switching on again lets the count that went on decide at the next request, so a site that
  counted 5000 rests at once. **What stays whatever the switch says** (they are the sites' own words, not ours): a 429 or a bot check or three refused logins (`pause`), X's announced windows (`announce`, `window_wait`), the 502
  circuit breaker (`gateway`), the pacing and the reading breaks of a login's lane, and `HOSTS`. **Since v0.91 the default is off like every guard's** (see *Every protection is a guard*). `checks.py` (`no_limit_checks`),
  in Chromium (both themes: the switch, the dimmed sliders, the bar's two shapes, back on).
- **The User-Agent is the crawler form** `Mozilla/5.0 (compatible;
  Sourcerer/<v>; +repo)`. pixiv's Cloudflare challenged any UA not starting
  with Mozilla/5.0 on logged-in requests.
- **Login cookies go as a Cookie header of their own**, never `cookies=`:
  requests sends those in addition to what the session caught, and pixiv
  read the guest PHPSESSID first -- a logged-in sync silently ran as a guest. **But requests drops that
  header on every redirect**, the same host's too: a forum answering `/forum/` with a 301 to
  `/forum/index.php` saw a visitor on the second hop, challenged it, and the login was marked "ran
  out" seconds after it was made (any site that redirects without challenging ran as a guest in silence).
  `net._Session.rebuild_auth` puts the header back -- for the same scheme, host and port only, with what
  the answers set meanwhile kept after it -- so nothing reaches another host and `cookies=` stays out.
- **Bot checks read the TLS handshake, not the headers.** baraag.net
  answered 403 and VerticalScope's forums 409 (`xf_is_suspected_bot`) or
  nothing to requests/urllib3 -- with any headers -- while curl passed:
  urllib3's handshake is the one every Python scraper makes. Python's own
  default context limited to TLS 1.3 passes (`net._Tls13`, and
  gallery-dl's `tls12: false` for forums). A host without TLS 1.3 is
  remembered in `net._OLD_TLS` (by host:port of the hop that failed, a
  redirect's too) and gets the usual handshake: at once when it refuses 1.3
  with an alert (gelbooru.com), only the second time when it hangs up (old
  Amazon balancers) -- one dropped handshake must not hand a bot-checked
  host the handshake it refuses for the rest of the run. It changes nothing
  about who Sourcerer says it is. A Cloudflare challenge (e926, some forums) is
  another matter: only a browser passes it -- the login window's
  `cf_clearance` for a forum.
- **With the `lane` guard off (the default) a quiet forum still earns its page a second** (v1.125, `_Polite`'s no-own-lane branch): that branch read `speed["pace"]` only, so the log said
  "reads it a page a second now" while pages stayed 2 s apart -- the guard off was slower than on. `measure_speed.py forum normal 30 2`: 1.02 -> 1.77 files/s. **A lane whose limit changes keeps its
  times** (`entry["start"]` / `["end"]`): a login's file lane falls from 4 to 1 at once when the site says a word, and the new lane began at 0 -- its next request went with no gap. **One TLS context**
  (`_CTX`) for every session: `_tls13()` per thread's session loaded the certificates again (~6 ms).
