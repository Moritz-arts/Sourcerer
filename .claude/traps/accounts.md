# Logins

Read before working on `accounts.py`, Manage Accounts, the five ways to log in, expired logins, following and reacting as a login. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **Logins are made in "Manage your accounts" (`#dlg-accounts`) and nowhere
  else**: one row per login that exists (saved, or being made in a window), one
  under the other (never side by side): dot and name, the fields in the middle,
  the buttons at the right. A site without a login has **no row**: *Add account*
  at the end opens a row with the type to choose (`accounts.TYPES`, only sites
  Sourcerer can download from; Bluesky, Pixiv, X and Patreon are one login each
  and leave the list once added). Nothing is pre-chosen -- not the type, not the
  booru (it is chosen from a list before its fields appear); only a card's link
  that names its site fills it in. **A Mastodon / Misskey server and a forum are chosen from a list too** (v0.102, the user: "like the booru's";
  `server._login_choices`, `servers` in `/api/accounts`, the add row's `pick`): first the servers and forums the cards read (*Your artists*, a forum
  with its folder), then well-known servers (`mastodon.KNOWN`, `misskey.HOSTS` and the learned ones), and *Other...* shows the field to type one in;
  one that has a row already is not offered, and with nothing to offer (a forum, no card on one) the field is all there is. The lists in the add row
  are drawn from `S` (`accType`, `accBooru`, `accPick`) and `redrawAccounts` never puts a select's old value back. The dot: green works, orange works but the
  site rests (`rest` in `/api/accounts`, from `net.paused`), red ran out, hollow
  not logged in. The dialog **opens with the add row already open** (`openAccounts`, type empty),
  Cancel turns it back into the button. A forum may answer the embedded login window with a bare
  nginx 403 (the log says where the window was: `login window at <host><path>`): XenForo rows
  offer *Import…* (cookies.txt of a normal browser) in the app window too. **Every login can be made without Sourcerer's window** (v0.99, the review
  before leaving beta: Linux without Qt and Windows without WebView2 run in the browser, `server.WINDOW is None`): Mastodon's and Misskey's authorize
  page opens in the system's browser (`accounts.login_in_browser`; the answer's `opened` is the address, the page says so) -- MiAuth is asked every
  1.5 s until it answers, Mastodon's out-of-band code is pasted into the row (pending `code`, `accounts.finish_with_code`, POST `/api/accounts/login`
  with `code`) -- and a cookie login answers 501 "import a cookies.txt". **A cookies.txt of Fantia or a forum is judged by the page** (`accounts._site_greets`:
  the site's `still_logged_in(key, cookies=, base=)` asked with the FILE's fresh cookies, not the saved login's) where the cookie proves nothing (Fantia's
  visitor session, a forum login without "Stay logged in"): v0.98 refused every Fantia file. A logout ends a login that waits (`_tries`, `_codes`, the row).
  Checked by `.github/checks.py` (`login_ways_checks`); **not seen against a real server**. **Every Log out button is a pastel red** (`button.logout`, the same in both themes: it must not be mistaken for Check).
  **Below the rows: *Add the accounts I follow* (`import_follows`, `#set-follows`) and *Refresh follows* (`#btn-follows`, disabled while the switch is off)** -- they were Settings > Sync's (v0.85, the user's wish: "that goes into
  Manage Accounts"). Settings has no Accounts pane. The toolbar button shows
  `S.logins` (the ones that ran out) as a red count.
- **The card dialog lists a site only when a login of it is saved**
  (`fields[].logged_in` in `/api/state`, an expired one counts) -- plus
  every link already on the card, and **always one empty *Link* row** (`spare` in `renderSources`): most sites need no login, and until v1.137
  somebody without any login had no field to paste a link into. Hiding a row must never drop a saved
  source: `renderSources` keeps a row with a link, `filledRows` still saves it.
- **`net.LOGIN` is only a message; code matches `net.LOGIN_PREFIX`.** Errors
  stored by older versions end differently, and the dot must still read them.
- **Reactions and "Find artist" act as the user's login on Mastodon, Misskey and Bluesky only** (v0.94, `social.py`; each site module has `relation`,
  `follow`, `reactions`, `react`, `search`): their APIs are made for clients with a token and publish their limits. **Following is also done through the browser's login on pixiv,
  pixivFanbox and X since v1.133** (`social.BY_COOKIE`; the user decided it, 2027-01-01: "I should be able to follow every artist regardless of source" -- until then no cookie login was ever
  written to, because a write through a browser's session is what gets an account flagged). What keeps the risk small, and must stay: one click is one follow, never a sweep and never
  "follow all"; the write goes through the careful lane, is sent once and not while the site rests (`net._stopped`); a refusal is passed on and the button becomes a link to the artist's page -- **no bot
  check is answered or got round** (pixiv's page may add a reCAPTCHA score to a follow: none is made up). The requests were read from the sites' own public scripts (2027-01-01), **none was run
  with a login here**: pixiv `POST /bookmark_add.php` (`mode=add, type=user, user_id, tag, restrict=0, format=json`; `[]` is the yes) and `/rpc_group_setting.php` (`mode=del, type=bookuser, id`;
  answers the `user_id`), `x-csrf-token` = the `token` in the page's `__NEXT_DATA__`; pixivFanbox `POST api.fanbox.cc/follow.create` / `follow.delete` (JSON `creatorUserId`, from `creator.get`),
  `X-CSRF-Token` = `csrfToken` in the page's `<meta name="metadata">`, `already_followed` is a yes; X `POST /i/api/1.1/friendships/create.json` / `destroy.json` (`user_id`), sent by gallery-dl's X client
  after it read the profile (`gdl_run.follow`, trace mode `follow` / `unfollow`; code 160 = asked already). Patreon (a follow is a free membership there), Instagram, Fantia, PoiPiku (a toggle that wants the
  login's own id from a page nobody here has seen) and the forums have no request that could be checked: the page opens the artist there. **Whether such a login follows an account is never asked**
  (an opened artist would be a request each time), so **the gallery's head has Follow / Following for Mastodon, Misskey and Bluesky alone** (`social.supported`, `SOCIAL` in app.js). v1.133 answered for
  the others from the follow list's table `followed`; a list that was not read yet said "Follow" for somebody the user follows, and the head filled with buttons (the user, 2027-01-02: "as it was before").
  A follow is *not* written into `followed`: the next look at the list must find it new, that is what makes its card. `checks.py` (`social_checks`, `cookie_follow_checks`). Every call
  is one click of the user's, nothing runs by itself; a write goes through `net.post_json` (sent once, never retried like a read). **The artist may live on another
  server than the login**: the login's server is asked for its own copy (Mastodon `accounts/lookup` with `user@host`, else `/api/v2/search?resolve=true`; Misskey
  `users/show` with `host`, else `ap/show`), and a post likewise (Mastodon search by the post's address, Misskey `ap/show`). **Logins made before v0.94 can only read**
  (Mastodon `SCOPES` was `read`, Misskey `PERMISSION` `read:account`): a 401/403 on a write is `LoginRequired("log in ... again")`, nothing else breaks. Mastodon's
  scope now includes `write:statuses` -- Boost needs it, and it would also allow posting: nothing here posts. Bluesky writes records into the login's own repository
  (`createRecord` / `deleteRecord`), and its app view counts a new like a moment late, so `react` says the result itself. The reactions endpoint takes a gallery item
  (`gallery.post_of`: kind and post address), never an address from the page -- a Misskey note's address (`/notes/<id>`) names no account, so the kind comes from the source.
  The viewer asks the reactions of every picture opened on these sites (one request, `it.reactions`), the gallery head asks the follow state when an artist opens (one per such
  account, kept two minutes: `FOLLOWS`). **Not tried against a real login** (none here): the made-up servers of `social_checks` follow the APIs' documentation.
- **An expired login often fails silently.** Patreon's /api/posts answers an
  expired session_id as a guest; pixiv answers 401. Check the login itself
  (`patreon.whoami`, `sync._still_logged_in`, which asks every site module's `still_logged_in(key)`: True / False, None for no verdict) and mark it (`accounts.mark`);
  **X** reads the first page of a card's X account or, with no X card (a login made for its follows), of the login's own (`x._me`, the twid cookie);
  **PoiPiku** reads its Following feed, which shows a visitor the login page at the same address (`poipiku._LOGIN_PAGE`, seen as a visitor 2026-12-03);
  a login that ran out shows as a warning until renewed. Every start checks
  each saved login once (`sync.check_accounts_at_start`) and says the
  outcome in the activity log.
- **A cookie login runs out by its cookies' own date, asked of nobody** (v0.118, the user: "both forums keep a login for 30 days, Sourcerer
  says the source works, but nothing downloads"). The login window writes a cookie's date in its platform's form (pywebview: Windows
  `Thu, 11 Jan 2027 12:00:00 GMT`, Qt `Thu, 11-Jan-2027 ...`, macOS `2027-01-11 12:00:00 +0000`, Edge's session cookie a 1969 date);
  `_fresh` read only a cookies.txt's number, so no window login ever ran out by its date and every spent cookie still went out.
  `accounts._expires` reads all of them (before 2000 = a session cookie), `ends(key)` is the earliest end of the cookies the login's
  proof needs (`describe(key)[3]`: a forum's `<prefix>user`, Instagram's `sessionid`, X's `auth_token` and `ct0` -- not every cookie the site
  set), `_state` makes a login past it `expired` (`accounts()`, `expired(key)`, `problems()`), `check_accounts` marks it without a request and
  says one ending within `sync.SOON` (3 days) once a run; Manage Accounts shows "runs out at ..." and an orange dot then. A spent cookie no
  longer goes out at all -- a site that would still have taken it now reads as a visitor.
- **What a site's answers set for a cookie login is kept, as a browser keeps it** (v0.118, the user: "I don't have to log in to Instagram or
  pixiv on my phone all the time"; `accounts.absorb`). The login was the window's copy for good: a session the site renews as it is used (a
  new end date, a rotated value -- Instagram's `rur` and `csrftoken`, Fantia's Rails session, a forum's `xf_session`) still ran out at its
  first date. Every cookie site goes through one of two paths, and both feed `absorb`: **`net._get`** (`_keep_cookies`: the answer's and its
  redirects' `cookies`, only for a request that carried the saved login's own header -- a cookies.txt asked about first is not the login's)
  and **gallery-dl** (X, Instagram, forums, Fanbox, Fantia, PoiPiku: every run whose options carry `cookies` gets a file of its own,
  `_gdl._jar`, 0600, named in `SOURCERER_GDL_COOKIES`; `gdl_run.cookies` wraps `Extractor.request` and appends each answer's cookies at
  once, the venv build runs gallery-dl through `gdl_run.py` for it; `_take_cookies` reads it in `_items`' and `_info`' `finally`).
  **gallery-dl's own `cookies-update` is no use**: it writes only at a run's natural end (`DownloadJob.handle_finalize`; a `-j` run never),
  and Sourcerer terminates most listings at a known post. **Never on stderr**: that goes to the log. Token logins need none of this
  (Bluesky rotates its refresh token already, Mastodon/Misskey tokens and booru keys do not run out). The rules of `absorb`: the login's
  domains only (`_theirs`), never a bot check's (`_SHORT_LIVED`) or an empty value, nothing deleted (requests drops a cookie a site
  expires, so no "delete" arrives), a value or an end moved by more than an hour rewrites the file (not every answer of a sliding date),
  `saved` stays (`mark` judges by it), and **a change that would leave the login unproven is not kept** (`describe(key)[3]`): pixiv hands
  a guest a `PHPSESSID` too -- one odd answer must not end a login the next check finds working. **Not seen against a real login**; whether
  a forum's 30 days really slide depends on the forum re-sending its `<prefix>user` cookie (the log says "the site renewed the login").
- **A login a real read found dead stays red until a new login or Check** (v0.118): `_login_ran_out(..., why=sync.USED)` from a scan or a
  file; the automatic checks (start, every 5-9 h) skip it -- Instagram's front page names a viewer (`"viewerId"`) whose session its API sends
  home, so the next check turned the login green again while nothing downloaded. Check in Manage Accounts (`check_accounts([key])`) still asks.
  **A file that carries the login refused with a 403** (`account_for(media.url)` is the source's login: a forum's attachment, not X's or
  Instagram's CDN) has the site asked whether it still takes the login, once an hour (`sync._asked`). **A source whose login ran out is
  never green** (`server._artists`: `ok`/`unknown` becomes `login`; `/api/detect` likewise, `_login_note` reads `accounts.expired`).
- **Five ways to log in** (`accounts.kind`): `window` (cookies: X, Patreon,
  Pixiv, pixivFanbox, Fantia, Kemono, SubscribeStar, `xenforo:<host>`), `oauth` (Mastodon, `mastodon:<server>`: the
  server's own Authorize page in the login window, out-of-band redirect,
  read-only token; Misskey, `misskey:<server>`: MiAuth, see its trap), `password` (Bluesky: an app password opens a session;
  the account's real password is refused -- its JWT says
  `com.atproto.access` instead of `appPass`), `api_key` (`booru:<host>`), `name` (v0.119, `accounts.NAMED`: ArtStation, FurAffinity,
  Newgrounds, Itaku, Inkbunny -- the account's name alone, because whom it follows is a public list there; `server._name_login` keeps it
  only once `site.profile(site.PROFILE % name)` answers, so a typo is refused instead of reading nobody's list. Nothing secret, no
  `still_logged_in`: it never runs out. A key without a `:` -- `sync._site_url` once split every non-cookie key at it).
  Cookies go to a site's hosts through `net.py`; tokens and keys are added
  by the site's module to its API requests only. A source names its login
  with `account_key(url)` and says how much it needs one with `LOGIN` /
  `login_need(url)`, which the card dialog shows under the link.
- **A login is judged by the one that was used.** A check or sync stamps
  the login it read (`accounts.saved`) and `mark` ignores the result when a
  new login was saved meanwhile. A scan that went well proves nothing about
  a login: Mastodon and Bluesky read as a visitor when a token died, Patreon
  answers an expired session as a guest.
- **Bluesky allows only a few new sessions a day** (10 per identifier at
  the entryway). Never call createSession on your own: keep and rotate the
  refresh token; a dead one is an expired login, not a reason to log in
  again. Renew by the token's own lifetime (exp - iat from when it came),
  not the computer's clock, and once more on `ExpiredToken`.
