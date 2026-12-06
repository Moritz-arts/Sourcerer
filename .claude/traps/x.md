# X

Read before working on `sources/x.py` and gallery-dl's reads of X. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **gallery-dl says an X API error only at debug level, and goes on with what it got** (`twitter._call`: an answer with HTTP 200 and `errors` is
  returned as data, and `_pagination_users` ends quietly on the KeyError of a timeline that is not there). v0.39's log showed `Following 200`,
  `HomeLatestTimeline 200`, no messages and "it said: nothing" -- the `API error` lines are debug, so `_digest` keeps them now. For the reads of X's
  follows `sourcerer/gdl_run.py` is gallery-dl's entry point (`SOURCERER_GDL_TRACE`): it writes the shape of X's answers to stderr
  (`[sourcerer][trace] Following {...}`, keys and kinds only), and reads users wherever X put them, page by page by the bottom cursor, when gallery-dl
  found none. The one-file build dispatches `--gallery-dl` through it (app.py); the plain run stays `python -m gallery_dl`.
- **The wrong X account was the whole mystery** (v0.41, 2026-10-22: the login was an account that follows nobody; after logging in as the account
  that follows, `X: 329 followed accounts read: 291 new card, 38 joined an artist`). An account that follows nobody is final: no timeline fallback and no
  retry within hours (`RuntimeError.final`, `follows._retry_soon`). A list **cut off** by an error (`_gdl.LAST["cut"]`) is kept but is a note, so `_look`
  neither stamps it "read to its end" nor holds the next look back. A Mastodon `Link: rel=next` with `http://` on the host that was just reached over
  https is asked over https; any other next link raises (the list must not look complete when it is not). `follows._prime` resolves a page's hosts
  *before* `_adding`, `combine()` runs under `_adding`, and `_add` drops a twin that was merged away meanwhile.
- **An empty X list may be the right answer for the wrong account** (v0.40's trace: `Following` = ClearCache + cursors and no user anywhere, `HomeLatestTimeline`
  = cursors only). `gdl_run.py` asks `UserByRestId` for the login's own account and logs `account {"screen_name", "follows", "followers"}`; `x._who()` puts it
  into the warning ("the login is @name, and X says that account follows nobody: log in ... with the account that follows the artists"). Timeline entries are
  traced by their kinds (`cursor-top`, `tweet`, `user`, `who-to-follow`), instructions all of them. The page's site chips say "N of M accounts answered" while
  they spin: a login site's accounts are asked one after the other (`CARD_GAP` in All artists before v0.43; All artists no longer asks a login site, so a spinning chip there is a Bluesky, Mastodon, Misskey or booru account).
- **A list that comes back empty without an error needs gallery-dl's own words** (X, v0.38: the log said "came back empty; the Following
  timeline showed no account" and nothing about why -- `_info` threw its stderr away on exit 0). `_gdl.info(..., verbose=True)` runs
  gallery-dl with `-v` and logs `gallery-dl twitter: messages {...}; requests: Following 200 1234, ...; it said: ...` (`_digest`: path's
  last part, status, size, and gallery-dl's own warnings -- `-v` prints no cookie; checked), and `x.following` logs the cookie *names* the
  login has and the ones gallery-dl is given (never values; a missing `auth_token` makes gallery-dl read as a guest). From this sandbox
  x.com is reachable, so gallery-dl's behaviour can be tried with fake cookies (`-j -v` against x.com), but not with a real login.
- **X's follows said nothing when they failed** (no `twid` cookie in the saved login, gallery-dl missing): `x.following` returned
  without a word, and "my X follows are missing" had no trace. It raises now, the log says why, and a failed look of a list
  with `FOLLOWS_HOURS` is tried again after `follows.RETRY_HOURS` (4): the stamp is set back and `start()` sleeps that
  long instead of its ten to fourteen hours. Still not run against a real X login.
- **X reads at half the scan gap while somebody waits** (`x.OPEN_SLEEP`, chosen by `net.waiting()`
  when the listing starts): an artist's gallery needs two or three requests before the first page
  and ten seconds of 2-4 s gaps was the slowest thing in Browse. "All artists" and every sync keep
  `2.0-4.0`; the gap stays random.
- **X's "locked" is gallery-dl's exact "Account temporarily locked".** A
  plain `"locked" in text` also matched "<artist> blocked your account" and
  paused X for a day for every card.
