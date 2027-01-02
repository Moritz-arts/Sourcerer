# Follow lists and twins

Read before working on `follows.py`: listed cards, one card per artist across sites, card names, merging. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **A login's follows are cards, but only *listed* ones** (`follows.py`, `artists.listed`):
  Bluesky (`getFollows`), Mastodon (`/following`, paged by the Link header: `net.get_json_next`),
  Misskey (`users/following` of the token's own id; a Mastodon list names Misskey accounts and the other way round, so
  `_add` takes either kind from either list), pixiv (`user/<id>/following`, public and private list), pixivFanbox
  (`creator.listFollowing` and `plan.listSupporting`: the second is a bonus, its failure is ignored), Fantia (the plans
  page `mypage/users/plans`, scraped like gallery-dl does; a fanclub the table `followed` knows costs no request for its
  name) and XenForo (v0.54, `xenforo.following`: the forum's own page `index.php?members/<me>/following/`, name and picture of every row come from the page itself so a member costs no request; the login's member id is read from `index.php?account/` at every look and never kept; a page with fewer rows than the one before is the last; a bot check answers 200 with a page of its own, so `_wall` raises `SlowDown` when a page has neither the forum's stylesheet nor `data-xf-init`; **`xenforo.match` accepts `members/<digits>` -- a forum that leaves the name out of the address -- or `follows._add` drops every member of such a forum as "other site"**; written against two real forums, a nameless one not seen in the gallery yet) and X (gallery-dl `-j` on `x.com/id:<twid>/following`: **one go, the whole list**, so `FOLLOWS_HOURS` -- a module's
  minimum between two looks, X 23 h, pixivFanbox/Fantia 11 h -- keeps it to once a day; **written from gallery-dl's source, not run
  against a real X login**) hand out pages of `{url, name, avatar}`
  through `following(key)` -- it yields `(list name, pages)` -- and each account becomes a card once.
  **ArtStation, FurAffinity, Newgrounds, Itaku, Inkbunny** (v0.119) read the public list of the name login (`_listed.follows`: gallery-dl `-j`,
  one Queue message `[6, address, fields]` per account; ArtStation `/<me>/following`, Itaku `/profile/<me>/following`, FurAffinity
  `/watchlist/by/<me>/`, Newgrounds `<me>.newgrounds.com/favorites/following`, Inkbunny `watchlist_process.php?mode=watching&user_id=<n>`,
  the number from the profile page's own link); FurAffinity, Newgrounds and Inkbunny name only addresses (FurAffinity's picture is
  `a.furaffinity.net/<user>.gif`, Newgrounds' name the subdomain -- `follows._name` takes the last path part, which a bare subdomain has not).
  **Kemono**'s list is the login's favourites (`/account/favorites/artists`, its `session` cookie). ArtStation, Itaku and Inkbunny were
  read against real public accounts; FurAffinity, Newgrounds (bot checks refused the machine) and Kemono (no login) only from gallery-dl's source.
  **X** falls back to the Following timeline (`https://x.com/home`, gallery-dl `file-range` 1-300: who posted media lately) when its
  full list does not come (no `twid` in the saved login, an empty or failed answer) and says why in the log; **Patreon** reads its
  memberships (`/api/pledges`) and the feed (`/api/stream`, `https://www.patreon.com/feed`; a 400 to `filter[is_following]` is
  retried without it) -- each alone, the other's failure is a note. `following` may yield `(name, pages, note)`: the note is
  logged as a warning. **Patreon's list works** (the user saw five creators in v0.35); X's fallback was **not yet seen against a real login**.
  An empty list is said once per run, and so is a login whose list waits (expired, site resting): a silent skip left "my follows are missing"
  with no trace. **A look that read no accounts does not hold the next one back** (`follows_seen:<key>`; gap `RETRY_HOURS` instead of
  `FOLLOWS_HOURS`): v0.34's silent empty look for X stamped a day and v0.35's fallback never ran.
  **A listed card is in no automatic sweep, and nothing reads it in the background**: `enqueue(None)` (the automatic refresh, the refresh at start) takes `listed = 0 AND auto_download = 1` and nothing else, because a
  thousand pixiv follows read in the background are a thousand requests nobody asked for. **Until v0.85 one exception was made -- a card never read at all (`last_sync IS NULL`, v0.54) was scanned once, by a sweep and by the look that
  made it (mode `scan`, `sync._peek`, `net.scan_room`) -- and it is gone** (v0.86, the user, 2026-11-29: only the follow lists and the cards with auto-download are read by themselves, the rest is loaded live when it is opened): 150 new follows
  were 150 scans at every start, the activity bar read "Waiting: ... (153 in all)", and pixivFanbox's 400, a forum's 6000 and a good part of X's day were spent before anybody opened an artist. The price is known and accepted: a card made from a
  follow list has no pictures in the Artists view and no date for "Latest activity" until it was opened once. **Never bring a background read of cards nobody opened back** -- not a scan, not a "first look" -- and never a *refresh* (four pages
  of each) for hundreds of cards on a login either: 291 new X cards would have spent X's whole day on the import. **"All artists" (`gallery._Gallery`)
  takes every card, listed ones too** (the user: "All artists" means all, and Patreon's five creators were missing in v0.36); the load is
  kept down by its time window and, since v0.43, by never asking a login site's accounts at all (it shows their snapshots; see *All artists
  never asks a login site*). **Since v0.70 nothing reaches them but the user** (opening the artist, its Refresh, auto-download), and since v0.85 there is no Refresh all at all (the user's rule, 2026-11-23:
  "an artist is updated when I open it"; 2026-11-29: the button is gone and Manage Accounts' *Refresh follows* only asks the follow lists; `enqueue`'s `everyone` and `order` are gone).
  The activity bar's Cancel drops the whole queue (`sync.cancel_all`), or a sweep over every card could only be ended by quitting. Anything the user does with the card clears
  it (`_save` on an edit, auto-download on, `enqueue` of that card by name, a merge); a card made by
  hand for an account that is listed takes the listed card over (`server._absorb_listed`). A new place
  that reads *every* card must say `WHERE listed = 0` (nothing is: the sweeps read the cards with auto-download only). What was added is remembered by lower-cased
  profile URL (`followed`): a deleted or merged card does not return. **A login removed takes its follows with it** (v0.96, `follows.drop_login`, called by `/api/accounts/logout`; the user, 2026-12-03: "else it looks like a bug"):
  the cards whose account came from that login's list go, touched or not (v0.97, the user: v0.96 kept the ones he had refreshed, "the cards still remained") -- **only a card with downloaded files keeps everything**, and a card that joined another list's account keeps that one --, **an account on a card the user made stays** (v0.101, `followed.own`: the list met it on a card of the user's -- `_add`, `int(key in have)` -- or the user typed it onto a card -- `server._save`; v0.96-v0.100 deleted a hand-made card with no download when the login followed that artist too; rows from before are told once by time, `followed_own_v1`: a card older than the list's look by more than a minute), and the list's `followed` rows and stamps
  are forgotten, so logging in again makes the cards afresh. **A login removed before v0.96 left its cards behind: `follows.drop_orphans` takes them once at the start** (`follows_orphans_v1`; a list row's login is gone when it has no file; a fediverse row from before v0.96 names no login and goes only when no Mastodon / Misskey login is saved at all). `followed.login` names the list (empty for rows made before v0.96: told by the address's login, and a fediverse row by being the only Mastodon / Misskey login). `checks.py` (`logout_follows_checks`). A list read to its end once by
  this login (`follows_read:<key>:<list>` holds the login's `saved` stamp, so another account starts
  over) is read again only up to its first page of known accounts -- the newest follows come first. A
  list ends where the site says (Bluesky's cursor, pixiv's total, no Link header), never on an empty
  page, and every walk has a page cap. Needs the setting `import_follows` (**in Manage Accounts since v0.85**, the
  switch *Automatically add artists I follow* -- no description under it, nor under the *Login files* button (v0.86, the user) -- with the **Refresh follows** button beside it: `POST /api/follows/refresh` -> `follows.look_async(asked=True)`, refused with 400 while the switch is off; the cheap lists are read at once and X,
  pixivFanbox and Fantia keep their `FOLLOWS_HOURS` minimum -- a list left alone for it says so in the activity log, `look(asked=True)`; `/api/sync` with no artist and no mode is a 400 now); started after a login
  (`accounts.CHANGED`), 90-150 s after the start when **Refresh at every start** (`scan_on_start`) is on (once the account check marked expired logins; with it off the first look comes with the schedule), every
  **in Automatic refresh's hours since v0.91** (`follows._between`: 0.85-1.2 times them, ten to fourteen hours only with it off -- the user: "all in the interval I set") and by the button. A card's own Refresh never reads a follow list, and the automatic refresh does not either.
- **The same artist on several sites is one card, automatically** (`follows._Twins`, `follows.combine`): an account that
  comes in with a followed list joins the card of the same artist when that card has no source on the same site; after every
  look (a login, the start, every 10-14 h) the *listed* cards that are twins of another card are merged into it
  (`sync.merge(..., auto=True)`: one summary line in the log, the result stays listed when both were). **Since v0.103 only what is
  sure joins by itself** (the user, 2026-12-04: "Artist" on pixiv and "Artisty" (@artist412) on X stayed apart, and now and then a stranger of the
  same name was joined): a profile's own link (below; **X's website field is one now**, `x._website`, not a bio mention), the same account
  name on two sites from `HANDLE_SURE` (6) letters or with the display names agreeing too, the name without its digits (`by_stem`, as below --
  **also where the display names agree**: v0.103's first version tried it only when no name matched, so @artist and @artist_77 who are both
  "Artist" never joined without a picture).
  **A display name in common, a name that is the other's account name or names a letter apart** (`follows.near`: one more, one less, another,
  two swapped; 5 letters, no CJK) **only say "maybe"** -- `_add` gives such an account a card of its own and `combine` joins it when
  something confirms it: **the same profile picture** (`artists.avatar_hash`, the dHash of the kept 128 px file, `imaging.picture_hash`;
  at most `PICTURE_SAME` 6 bits apart; a plain picture has no hash; **one three cards wear is a site's default unless their names link them
  all into one artist**, more than `MAX_ALIKE` never are -- `_Twins._default`, `defaultPictures` in app.js: an artist on pixiv, X and Bluesky
  wearing one picture was "nobody's"; up to `PICTURE_ASKS` pictures a combine for cards that have none kept, `avatars.fingerprint`, which
  says whether it made a request -- only a request counts -- and asks an address that gave nothing once a run, `_no_picture`; **the fetching is
  a run of its own before `_adding`** (`combine(fetch=True)` in `look`, merging nothing): under the lock it held every other look's new cards
  back; a new address drops the old hash, `sync._set_avatar`) **or a bio of one naming the other's
  account** (`sources.mentions`). More than `MAX_ALIKE` cards that "maybe" fit: nothing joins. **A pair marked "Not the same" is never
  joined automatically** (it was: `combine` did not read `apart`). The merge dialogs read the same: *names a letter apart* (`nearNames`, 3),
  *the same picture* (alone 4.8, with any name evidence 5.8), *their pictures differ* (one less, said in the reason). The hashes of pictures
  kept before come at the start (`avatars.fingerprint_all`), and a card's hash goes with its file. `checks.py` (`twin_checks`). **A display name is
  the weakest evidence** (an artist is "Mew" on one site and @artist on all of them, or known by names in two scripts), so,
  strongest first: (1) **what a profile names itself** (`sources.links`, filled by `sources.profile_links` from what the artist
  *declared*: pixiv's `social` and webpage (profile requests ask `full=1`), a Mastodon or Misskey field, pixivFanbox's `profileLinks` --
  never a bio or description, which names friends and collaborators as often as the artist; no request is made to read the
  links, only profile addresses of sites Sourcerer knows count, a pixiv work's link does not; Mastodon's, Misskey's and pixivFanbox's
  lists of follows carry them, `check_card` / `refresh_avatar` / `backfill_avatars` store them from the profile, and the lists were
  read to their end once more -- `follow_links_v1` -- so cards imported before learn theirs): an account that names a card's account, or is named by
  one, is that card's; (2) **the account name in the address** (`follows.handle_text` / `handle_key`: @artist on Mastodon, x.com/artist, Bluesky's
  handle without the domain, mewnet.fanbox.cc; at least 4 letters, never a number, only on sites whose address names the account --
  not a booru's `/posts`; `handlesOf` in app.js is its twin with a minimum of 3, for suggestions only); (3) the display name
  by `follows.name_key` (letters and digits only, NFKC, case-folded -- `nameKey` in `app.js` is its twin for the merge dialog's
  suggestions: keep them alike), at least 3 characters. Names and account names live in one index, so an account name matches a
  display name too. **The digits at the end of an account name are dropped for a second match, the weakest there is** (`follows.stem_of`,
  `_Twins.by_stem`: @artist and @artist_77 are one artist -- the number is whatever was free on the other site; the
  stem has at least 5 letters). It joins **only listed cards** (an automatic join cannot be undone, so never a card the
  user made), **only when one of the two names is the plain stem or the display names say the same too** (@name1 and
  @name2 are two people who each took a free number), **and only when exactly one card fits**. In the merge dialog
  (`stemsOf` in app.js) it is only a suggestion. **Every name a site showed stays with its account** (`sources.alias`, set when a
  card or a joined account comes in; v0.34 filled the first source from the card's name once, `aliases_v1`, for cards of one account only: a card of several does not say which account the name was), because a card is
  named by its @name now and "Artist" must still find the card whose Mastodon account is shown as Artist (`_Twins.url_keys`,
  `namesOf` in app.js, and the list's search). Where the accounts share no name at all (@artist, @other_name, a pixiv name in
  kanji) only a profile that names the other (1) or the merge dialog helps -- there is nothing more to compute.
  And **never on the same site twice**, whatever the evidence (two pixiv accounts are more likely two people, also
  when one names the other) -- a name shared by a listed card and two cards the user made is left alone. The user's own cards are
  never merged away; they only gain a source. The merge dialog's *Possibly the same artist* says why (`WHY`): 6 a profile names the
  other account, 5.5 the bios name each other, 5 a name in common (the names the sites show count), 4.5 one bio names the other,
  4 the same account name, 3 the same but for the numbers at its end, 2 a name that is the other's account name, 1 a similar name.
  **A bio alone never combines** (v0.48; since v0.103 it may confirm names that already say "maybe", never on its own; `sources.bio_links`, column `sources.mentions`, filled with `links` by
  `sync._note_links` and the follow lists: Mastodon `note`, Misskey `description`, Bluesky `description`, pixiv `comment` /
  `userComment`, pixivFanbox `description`, X's description and its expanded links; Patreon and Fantia give none): a bio names friends
  and collaborators as often as the artist, so `follows._Twins` reads `mentions` only to confirm alike names (`confirmed`), and
  `likeness` in `app.js` for the dialogs. A bio names an account by its address, without the scheme (`x.com/name`) or as `@name@server`; a bare `@name` is
  not read (which site?). `follow_mentions_v1` reads the lists to their end once more so cards imported before learn theirs.
- **A card is called by its @name** (`follows.card_name`, `rename_listed`): the account name in the address of its first account
  on a site that has one (order of `HANDLE_KINDS`: X, Bluesky, Mastodon, Misskey, Patreon, pixivFanbox, forum), without the digits at
  its end when two accounts agree on the name but for them; a card whose accounts have no @name (pixiv) keeps the name the site
  shows. A card from a follow list, one made by hand without a name typed, and -- after every look -- every *listed* card
  **with no file** (`rename_listed`; listed is cleared by an edit, a sync, auto-download or a merge, *not* by a picture saved in
  Browse, so a card with files keeps its name or its artist would be split over two folders; one the user touched keeps its
  name too) are named so. `handle_text` is "" where the address names no account: a forum routed through
  `index.php?media/users/name.12` (the member is in the query), Patreon's `/user?u=1`, a Bluesky DID.
  A name two cards would share gets the account in brackets (`_unique`).
- **Lists are read side by side, one thread per login** (`follows.look`, `_look_one`; cards are made one page at a time, `_adding`):
  X's list used to wait behind pixiv's, which takes minutes. A look that fell back to the Following timeline (`note`), a login
  skipped because its site rests, and a `gallery-dl` list cut off by an error all count as *not done*: `_retry`, `RETRY_HOURS`, no
  `follows_seen` stamp, so the full list is tried again within hours, not a day later. Switching `import_follows` on reads every list
  at once (`save_settings`). `_gdl.info(..., partial=True)` keeps the accounts read before gallery-dl's `-1` error message; a
  timeout kills the process (it would go on asking X with the account's cookies); "Rate limit" is `slow` (pause), as in `_failure`.
  Accounts whose host fails `net.public_https` are logged once per look and are **not** counted as known.
  **Every look ends with a line in `sourcerer.log` that says where each account went** (`follows._look`, `_add(..., stats)`:
  "N followed accounts read: X new card, Y joined an artist, Z known; left out: other site: pixelfed.social (3), not public: host (1)") --
  "I follow 158 on Mastodon, Sourcerer shows 106" must be answerable from the log, which is the only place a user looks
  (the Activity bar is not what they open). A Link header refused by `net.get_json_next` and a list cut at `MAX_FOLLOW_PAGES` are
  warnings there too. `follow_count_v1` read the Mastodon and Misskey lists to their end once more so the first line is a whole count.
- **A follow list is the site's word, not ours.** A link is taken only when it is a profile of the
  list's own site (`follows._add`: another site's address -- a pixiv work's -- would cost a request on
  a login inside a write transaction) and on a public https host (`net.public_https`; checked before
  the request, redirects are not); a Mastodon `Link: rel=next` is followed only on the same https host
  (`net.get_json_next`), or the login's token would go wherever the server says. A profile picture is only an address:
  the list's own, kept on the card (`artists.avatar_url`, see *Sourcerer keeps no pictures*) -- never a profile request per
  card. Names that would share a folder get the handle added.
- **Merge** (`sync.merge`, `/api/artists/<id>/merge`): the card's sources and files move to the picked
  card and the card is deleted; a link both have stays once; a file only the other card holds goes to
  the record of the same post that has none; downloaded files keep their paths (the old folder stays
  where it is). Refused while either card is syncing or just popped by the worker (`sync.Busy`,
  `_starting`: looked at and taken off the queue under one lock). **The dialog (`#dlg-merge`) merges
  many at once and asks nothing twice**: the open card is pinned and ticked, ticking others adds them,
  the button at the bottom is the confirmation (no `confirm()`), and the card marked *Stays* (the first
  ticked, or the one asked for with *Keep this one*) receives the rest through one `/merge` call each,
  in turn. At the top *Possibly the same artist* lists likely twins (`suggest` / `evidence` in `app.js`): same name
  once everything but letters and digits is gone (`nameKey`: emoji, spaces, width, case -- "👹 Artist"
  is "Artist"), same but for a trailing "(handle)", a shared account name in the links, one name inside
  the other. It is a suggestion only; nothing merges by itself. **Every suggestion says why, in the artist's own words**
  (`evidence(p, q)` returns `{s, why}`: "both go by «Artist»", "«Artist A»'s own profile links to «artist_b»'s account (x.com/artist_b)",
  "the names are a letter or two apart: «artist» and «artistx»"; `profileOf` keeps the text each name key came from, `shown`, and the
  address each account name came from, `at`) in a wrapping line under the name -- the old reason sat in the name's ellipsis and was cut off.
  **"Not the same" is kept for good** (table `apart`, `/api/apart`, `S.apart`, `markApart`): a button on every suggestion in both dialogs
  (in *Merge sources* it takes that card out of the group against every other card of it); both dialogs offer *Offer them again*
  (`forgetApart`) as the way back (no `confirm()`, no undo toast). A pair is two artist ids with `ON DELETE CASCADE` -- a row id SQLite
  hands out again never inherits an answer -- and `sync.merge` moves the merged card's pairs to the card that stays (it is the same artist now).
  **Merge sources** (the button beside *Add artist*, `#dlg-twins`, `findTwins`) is the same evidence over all cards at once
  (`evidence(profileOf(a), profileOf(b))`): candidate pairs come from an index (names, account names, stems, the addresses a profile
  or a bio names; a name that more than `MAX_SHARERS` cards have is skipped -- no all-pairs walk over a thousand cards) **and from `insidePairs`**
  (a name inside another's name, "artist" in "artistx", "Artist" in "Artist | commissions": all names in one string, searched with the
  native `indexOf`). Names count in all their forms (a card's own, every alias a site shows): until v0.49 only the card's own name was compared
  for "inside", and a pair with a weak sign (evidence 1) was never a candidate -- "I have the same artist three times and Sourcerer found two" was
  `artistx` (evidence 3: names a letter or two apart, a minimum of 6 letters; 2: a name inside another, 5 letters or 3 CJK characters).
  Pairs that share a one-account-per-artist site (`ONE_PER_SITE`: Bluesky, X, pixiv, Patreon, pixivFanbox, Fantia) were never offered; they are now,
  **with the warning** ("Both have a pixiv account, which is usually two people": a main and a second account of one artist look
  exactly so), after everything else. The groups are connected pairs of evidence 2 and up.
  Each card has **Open**: the dialog closes, the artist opens in Gallery (`twinsOpen`, `avOpen`), and a button at the bottom (`#twins-back`)
  or *Merge sources* itself brings the same list back (`C.parked`, `resumeTwins`: keepers stay, merged cards drop out). The card that stays is the user's own, then the one with most downloads
  (`stayOrder`), or the one marked with *Keep this one*. **Every card is merged on its own button, "Merge into «keeper»", one pair at a time**
  (`twinsMerge`: one `/merge` call, then the list goes on without it; the user's rule, 2026-10-23: "so no mistake can happen") -- there are no
  ticks and no button that merges many (v0.48-v0.50 had both), a card that syncs says so and stays. A new button in this dialog must never act on more than the one card it sits on.
  The buttons of a card sit in two columns (`.twin .merge-acts`, a grid): *Open* over *Not the same* (red: `--dot-bad`), *Stays* / *Keep this one* over *Merge into* --
  the keeper has the first row only, so its *Open* and *Stays* line up with the members' *Open* and *Keep this one*.
  **Below the groups: *More accounts of your artists*** (v1.134, the user: an account of a followed artist elsewhere belongs here, "with an option to follow"; `MORE`, `moreLook`, `moreRow`, `moreAct`): what
  `recommend._more` finds from the cards' profiles (no request; `traps/sites.md`), under the card it belongs to. Each account has its own four buttons: *Open* (the browser), *Add to the card*, *Not the same*
  (setting `rec_apart`, apart from Recommended's dismissals; *Offer them again* below clears it) and *Follow & add to card*, which does both (the user, 2027-01-02: as "Follow on ..." the row
  vanished and nobody knew why) -- or, where Sourcerer cannot follow or was refused, *Follow on ...*, which only opens the page.
  **Each account shows its own profile picture** (2027-01-02, the user: "so I can better judge if they are identical"; the site's logo stands behind the name, as on the cards): `recommend.face`, asked for a
  row in sight (`moreNear`), one at a time per site, kept 30 days in the table `offered` -- and for a suggestion in Recommended whose list named no picture (`recFace`). From the suggestion that named it, else the site's `profile()`; **X as a guest** (`x.profile(guest=True)`: a list of hundreds
  must not use up the login's `UserByScreenName` window). A 404 is kept as `gone`: no such account, offered no more -- that also weeds out sites whose `/@name` only looks like Mastodon's (skeb.jp and postype.com
  were offered as Mastodon accounts; known ones go into `mastodon._NOT_FEDIVERSE`). Both parts fold (`brGroupHead`, kept in `S.brFolded`); the dot counts both.
  **An orange dot in the corner of the *Merge sources* box says the dialog has something** (v0.77, `#br-combine-dot`, `refreshTwinDot`): it runs `findTwins()` itself, so the dot and the dialog never
  disagree, a moment after the page stopped reloading (`scheduleTwinDot`, 1.2 s; `load()`, `markApart` and `forgetApart` call it) and only when what the search reads changed (`twinSignature`: ids, names,
  accounts, links, mentions and the pairs marked apart -- 2 ms for 1500 cards, the search 150 ms), never at every poll of a running sync. It counts every group the dialog lists, the "two accounts of one site"
  ones too (*Not the same* is what clears those); the button's tooltip says how many. The colour is the status orange (`--dot-warn`), ringed in the page's colour so it reads on the dashed border.
