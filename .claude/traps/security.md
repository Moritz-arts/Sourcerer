# Security

Read before working on the master password, the server's origin guards, the gallery proxy. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **The master password gates the server, not just the page** (`security.py`, `server._locked`): set in
  Settings > Security it is kept as a salted PBKDF2 hash in the settings table (a key outside
  `config.DEFAULTS`, so `/api/settings` never shows it); until somebody has unlocked, every call but
  `_OPEN` (the page, `/api/ping`, `/api/focus`, the lock's own calls and `/api/reset`) answers 401 with
  `locked: true`, which the page turns into the lock screen (`lockedNow`; it also asks before it loads
  anything at the start). An unlock is a random token in memory, sent as an HttpOnly SameSite=Strict
  cookie -- a restart locks again, another program calling the API has no cookie -- and wrong tries are
  slowed down (`Locked`, 429). It does **not** encrypt Userdata, and background syncs go on while locked
  (both said in Settings). **Reset** (`/api/reset`, typed `RESET`; works while locked, or a forgotten
  password would end the program) logs out of every site through the site's own `logout` too, deletes
  every row (`PRAGMA foreign_keys = OFF` first) and the gallery-dl cache and logs (and the folders v0.32 and older made),
  then restarts like Repair's restart. **Kept on purpose: the library** (it may be a TrackImage library
  or any folder the user chose; by default it sits inside Userdata, so Userdata is never removed
  whole) **and the backups / the updater's `_update`** ("a backup belongs to the user"). A new
  per-user thing Sourcerer stores belongs in `security.wipe`.
- **The server listens on 127.0.0.1 only.** Nothing here is for other machines.
  And only Sourcerer's own page may change anything (`server._same_origin`):
  any web page in the user's browser can POST a form to 127.0.0.1, so a
  POST with a foreign Origin or Host is refused. A *foreign Host* is refused for a GET too
  (DNS rebinding): `/api/state` holds every account the user follows. Requests without an Origin
  (launch.py's `/api/focus`) pass. **A read from another site's or another port's page is refused too** (`Sec-Fetch-Site` `cross-site` /
  `same-site`, every path but `/`): a `<script src=/api/ui.js>` would hand that page the preferences, an `<img src=/api/recommended?fresh=1>`
  makes Sourcerer ask the sites with the user's logins (the audit of 2026-12-06). `checks.py` (`security_gate_checks`: Origin, Host,
  Sec-Fetch-Site, the master password's lock and its slowed-down tries, the update archive).
- **The gallery fetches only what a listing handed out.** The proxy
  (`/api/gallery/<gallery>/<n>/thumb|large`) takes an item number, never a
  URL: any page could otherwise make Sourcerer fetch with the user's
  logins. Its GETs check Host and `Sec-Fetch-Site` (`server._own_page`);
  pictures stay in memory (`gallery.MEMORY`), `no-store` to the web view.
  CDNs the page loads itself get `referrerpolicy="no-referrer"`.
