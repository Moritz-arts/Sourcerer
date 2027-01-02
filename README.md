<p align="center">
  <a href="https://github.com/Moritz-arts/Sourcerer">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="Sourcerer_files/docs/brand/banner-dark.svg">
      <img alt="Sourcerer" src="Sourcerer_files/docs/brand/banner-light.svg" width="560">
    </picture>
  </a>
</p>

# Sourcerer v1.137

[Download](#download) · [Sites](#sites) · [What changed](Sourcerer_files/docs/CHANGELOG.md) · [Planned](#planned) · [Releases](https://github.com/Moritz-arts/Sourcerer/releases)

**One card per artist, every place they post.** Sourcerer follows an artist across sites, shows all their
posts in one timeline, and downloads the originals into your library folder (a [TrackImage](https://github.com/Moritz-arts/TrackImage)
library works as it is) — each picture once, even if it is posted on several sites. Windows, macOS, Linux, Android. Early development.

<p align="center"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/artists.webp" alt="The Artists view: one row per artist with the newest pictures, favorites on top" width="900"></p>

## A look at it

**Posted on two sites, saved once.** This card follows Vincent van Gogh on Bluesky and on Mastodon, where the same paintings appear:
140 pictures found, 100 saved, 40 recognised as copies. The better copy stays (green mark).

<p align="center"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/demo.webp" alt="Animation: the card with its two sources, then the download with its progress, then a painting opened" width="900"></p>

<table>
<tr>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/timeline.webp" alt="All artists: the newest posts of every artist in one grid, grouped by day" width="100%"><br><b>One timeline over everyone</b><br>The newest posts of all your artists, whatever site they come from.</td>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/artist.webp" alt="The gallery of one artist, pictures shown whole" width="100%"><br><b>One gallery per artist</b><br>All their sites together, as squares or whole pictures, in the size you like.</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/viewer.webp" alt="An illustration opened large, with its site, date and size" width="100%"><br><b>Look first, then download</b><br>Pictures and videos open large, straight from the site. Take one, a selection, or the whole artist.</td>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/card.webp" alt="The card dialog: four sources with green dots, the folder, and what happens to duplicates" width="100%"><br><b>One card, every place they post</b><br>A dot per link shows whether it answers. Folder, layout and duplicates are set per artist.</td>
</tr>
<tr>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/merge.webp" alt="Merge sources: two cards of the same artist, and further accounts their profile names" width="100%"><br><b>Finds the other accounts</b><br>Cards that look like the same artist, and accounts a profile names that no card has yet.</td>
<td width="50%" valign="top"><img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/light.webp" alt="The gallery in the light theme" width="100%"><br><b>Light or dark</b><br>As your system has it, or as you choose.</td>
</tr>
</table>

**And on your phone:**

<p align="center">
<img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/phone-1.webp" alt="On a phone: the artists" width="32%">
<img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/phone-2.webp" alt="On a phone: the timeline of all artists" width="32%">
<img src="https://raw.githubusercontent.com/Moritz-arts/Sourcerer/main/.github/screenshots/phone-3.webp" alt="On a phone: a painting opened" width="32%">
</p>

<sub>Art in these pictures: "[2027](https://www.davidrevoy.com/article1194/2027)" (CC BY 4.0) and "[Destination Unknown](https://www.davidrevoy.com/article1193/destination-unknown)"
(CC BY-SA 4.0) by David Revoy, which keep their licences; the paintings and prints are in the public domain. The accounts shown are public and have nothing to do with Sourcerer.</sub>

## Download

| System | Download | Updates |
|---|---|---|
| **Windows** | [Sourcerer-Windows.exe](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer-Windows.exe) (installer) | by itself |
| **macOS** | [Sourcerer-macOS-arm64.dmg](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer-macOS-arm64.dmg) (Apple silicon) · [Sourcerer-macOS-x86_64.dmg](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer-macOS-x86_64.dmg) (Intel) | by itself (keep the app in Applications) |
| **Linux** | [Sourcerer-Linux.AppImage](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer-Linux.AppImage) | by itself |
| **Android** 7+ (64-bit) | [Sourcerer-Android.apk](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer-Android.apk) | *Settings › Updates* opens the download |

Nothing else to install, and your logins, cards and settings stay through every update. All files of a version: [Releases](https://github.com/Moritz-arts/Sourcerer/releases/latest).
The files are not signed, so the first start shows a warning once:
**Windows** – *More info › Run anyway*. **macOS** – Control-click the app › *Open* (macOS 15: *System Settings ›
Privacy & Security › Open Anyway*). **Linux** – `chmod +x` the AppImage; it needs `fuse3`, which
desktop systems have. **Android** – allow your browser to install apps when it asks.

**On a phone** pictures go to `Download/Sourcerer`; for another folder (*Settings › Library › Browse*) Android asks once to let Sourcerer use all files.
Downloads go on while you use other apps; swiped away, Sourcerer finishes what it is downloading and ends. *Automatic refresh* works while it is open or behind other apps.

**Linux window:** the AppImage brings what its window needs. Started from Sourcerer.zip, the window needs a few system libraries. On Debian/Ubuntu:

```bash
sudo apt install libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-xkb1 libxcb-util1
```

Without them Sourcerer opens in your browser instead, and Activity names the library that is missing (other systems: the packages that provide those libraries).

<details>
<summary>Other systems and advanced users: <b>Sourcerer.zip</b> (with Python)</summary>

The same program as plain files, run by the Python on your computer. Take it when the apps above do not fit:

- **any system with Python 3.11+** — also Linux on ARM (Raspberry Pi) or a Linux older than Ubuntu 22.04, where the AppImage does not start;
- **a Beta of every change** (the newest state of the work) — the Windows app's Beta comes with each new version, the macOS and Linux apps follow the releases only.

Install Python 3.11 or newer (the newest is best), unpack [Sourcerer.zip](https://github.com/Moritz-arts/Sourcerer/releases/latest/download/Sourcerer.zip)
(not GitHub's green *Code* button), then start `start-windows.bat`, `./start-linux.sh` or `start-macos.command`.
The first start builds a Python environment inside the folder; nothing is written elsewhere. Whenever an update
brings new packages, the next start installs the newest of them.
On macOS the script is blocked once: Control-click › *Open*.
</details>

## Use it

1. **Add an artist.** Paste the links of every place they post — any page of a profile works. A dot per link
   shows whether it answers. Per card you choose a folder, one folder or one per site, and what happens to the
   same picture from several sites (keep all, keep the best, or prefer one *master source*).
   No link at hand? **Find artist** searches Mastodon, Misskey, Bluesky, or the tags of a booru.
2. **Log in where a site needs it** (**Manage Accounts**). With *Automatically add artists I follow* on, the accounts a login follows
   appear as cards by themselves — nothing is read or downloaded for them until you open one.
3. **Browse.** The artist list is on the left, their posts on the right, newest first, straight from the sites;
   **All artists** is one timeline over everyone. Three views: **Artists** (overview), **Gallery**, **Recommended** (the artists your logged-in sites suggest, with their newest pictures — click one to see everything, follow it, make a card, or dismiss it).
   *Follow* works from Sourcerer on Mastodon, Misskey, Bluesky, pixiv, pixivFanbox and X; elsewhere the button opens the artist's page. On pixiv, pixivFanbox and X it goes through your browser login, one follow per click: these sites do not like programs acting for an account, so use it sparingly.
4. **Refresh** looks for new posts and says how many are missing. **Download** fetches them. Turn on
   **Auto-download** for an artist (a green cloud in the list) and a refresh downloads by itself; those artists are
   refreshed on their own (*Settings › Auto-download*: every 3, 6, 8, 12 hours, a day or a week — 8 by default; off if you like), at every
   start, together with the accounts your logins follow; an artist without it is read live whenever you open it. Sourcerer can even start when you log in, in the background, with an icon beside the clock (Windows), in the menu bar (macOS) or in the tray (Linux, where the desktop has one).

Files keep the name the site gives them, with the artist in front (*Settings › Library*: a number instead, the date, a suffix …). A file you deleted is not downloaded again; one already in the folder
is taken over, not copied twice. Two cards of the same artist can be merged (*Merge into…*, *Merge sources*).
*Merge sources* also lists further accounts of your artists: someone you follow on X whose profile names a pixiv account can be followed there and put on the card. Each shows its profile picture, to compare it with yours.

<details>
<summary>Keys</summary>

`↑` `↓` pick an artist · `Enter` edit · `A` auto-download · `U` refresh · `D` download · `O` open folder ·
`M` merge · `F` favorite · `Del` delete · `F5` refresh · `Ctrl+F` search · `Ctrl+,` settings ·
in a picture: `←` `→` step, `D` download, `O` open post, `Esc` close · `Ctrl` + wheel sizes the pictures.
Full list: *Settings › Keyboard & mouse*.
</details>

## Sites

| Site | Login |
|---|---|
| **Bluesky** | app password (not your real password) |
| **Mastodon** (also Pawoo), **Misskey** (fediverse) | only for members-only servers |
| **Pixiv** | for R-18 works |
| **Patreon**, **pixivFanbox**, **Fantia** | yes |
| **PoiPiku** | for the original pictures (without it 640 px copies) |
| **X**, **Instagram** | yes |
| **DeviantArt** | no (mature works are not listed) |
| **ArtStation**, **Itaku** | no; your account name (no password) brings the artists you follow |
| **Tumblr** | no (a blog's own posts, not its reblogs of others) |
| **Newgrounds**, **FurAffinity**, **Inkbunny** | no (only the works rated for everyone are listed); your account name (no password) brings the artists you follow |
| **SubscribeStar** | for the posts of your subscriptions |
| **Kemono** (an archive of Patreon, pixivFanbox, Fantia … posts) | no; with one your favourites join the list |
| **Pawchive** (an archive of Patreon, pixivFanbox and SubscribeStar posts) | no |
| **XenForo** forums (media gallery, attachment browser, albums, threads) | usually yes; behind Cloudflare, *Pass the check only* is enough where the forum shows its pages to visitors |
| **Boorus** – Danbooru, e621, Gelbooru, Rule 34, rule34.us, yande.re, Konachan … (an artist's tag search) | API key for some |

Logins open the site's own login page inside Sourcerer. Sourcerer keeps cookies or read-only tokens in
`Userdata/`, never a password. It talks only to the sites you add and to GitHub for updates.

## Data and updates

| Version | Your data (cards, logins, settings, library) |
|---|---|
| Windows | the `Userdata` folder next to the program |
| macOS | `~/Library/Application Support/Sourcerer` (downloads: `~/Pictures/Sourcerer`) |
| Linux AppImage | `~/.local/share/Sourcerer` |
| Android | inside the app, closed to other apps; uninstalling deletes it (downloads stay in `Download/Sourcerer`) |
| With Python | `Sourcerer_files/Userdata` |

What is inside the data folder: `sourcerer.db` (cards, sources, what was downloaded, the newest posts of each source as text, settings; `-wal` and `-shm` are its journal), `Accounts/` (logins: cookies and
tokens, never passwords), `Artists/` (profile pictures, 128 px, one file per artist), `Logs/`, `gallery-dl/` (its login cache; in the apps also its newest version) and `Library/` (your downloads, unless you chose another folder).
Thumbnails and previews of posts are never saved: they are fetched when you look and kept in memory only.

*Settings › Updates* tells you when a release is out. **Stable** is the latest release, **Beta** is the newest version (the Windows app takes it from the one *Beta* release).
**Install** does everything on a computer (on Android it downloads the new version, which you open to install): the new version takes the old one's place and your data stays. An app macOS runs from the disk image, or from a folder you cannot write to, says so — then replace it by hand.
Copy the data folder to back everything up.

## Gentle with sites

Sourcerer says who it is (`Sourcerer/<version>` in every request). What it does to keep its traffic small, slow and
irregular is a set of **guards**, each one a switch in *Settings › Speed & safety* — a day's budget per site, rests after
"too many requests", a bot check or a refused login, a login's own lane (one request at a time, random gaps, reading
breaks), the limits of touchy sites, the pauses of gallery-dl, caps on a first sync and on a sweep, a minimum between two
looks at a follow list, and *All artists* never asking a login site. **They are all off until you switch them on**, so
you decide how far to push Sourcerer — and the risk to an account is yours. This does not make scraping something every
site's terms allow. X, Instagram, DeviantArt, ArtStation, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono, Pawchive, Inkbunny, forums, Fantia and PoiPiku are read with
[gallery-dl](https://codeberg.org/mikf/gallery-dl), which Sourcerer updates weekly by itself (*Settings › Updates*: or now); pixivFanbox only when its own listing cannot read the site.

## Planned

Nothing at the moment — wishes go into an issue.

## For developers

```
Sourcerer/
├─ start-windows.bat · start-linux.sh · start-macos.command
├─ README.md
└─ Sourcerer_files/   the program, its docs and your data
```

Notes for contributors: `.claude/CLAUDE.md` (not in the download).

## Licence

Sourcerer is free software under the [GNU General Public License v3.0](Sourcerer_files/LICENSE.txt).
The downloads also contain other people's software under their own licences, among them gallery-dl (GPL-2.0)
and, in the Linux AppImage, PyQt6 (GPL-3.0).
