# Zugzwang Friends — Privacy policy

Version 6, effective the day Zugzwang's **website** (https://zugzwangapp.com) opens with the app in the browser. Version 6 adds
the website: what your browser fetches, that nothing of yours is uploaded, its anonymous visit count, and error reports sent
from it ("The website" below). Version 5 (effective with the first release that reads the rules file) added the **rules file**: a
small signed file the app reads from Zugzwang's server, a request that carries nothing about you; and the update check runs every 4
hours while the app is open, not only when it starts. Version 4 (effective with
0.1.0-beta.36) added error reports you choose to send, and flags you send to the developer. Version 3 (effective with 0.1.0-beta.33) added the anonymous
count of active installs made through the update check. Version 2 (effective with 0.1.0-beta.6) added games against friends:
challenges, live games and chat.

This policy covers **Friends**: the part of Zugzwang that lets you add friends by a handle, see when they
are online, look at their public games, and play them; the **update check**, with its anonymous count of active
installs; the **rules file** the app reads; **error reports** and flags, sent only when you choose to; and the **website**,
Zugzwang in your browser, with its anonymous visit count. Everything else in Zugzwang runs on your computer (or, on the website, in your browser)
and sends nothing to us: your games, analysis, puzzles
and settings stay in the app's own files.

**Who runs it.** Zugzwang and its Friends server are published by the developer of Zugzwang
(https://github.com/SolomonSherrill/zugzwang-app). Contact: **privacy@zugzwangapp.com**.

## What the Friends server stores

The server is a Cloudflare Worker with one database, and, for games against friends, a lobby and one
object per live game (Cloudflare Durable Objects, each with its own small storage). It stores these things
and nothing else:

| What | Why | Kept until |
|---|---|---|
| Your **handle** (the name you chose, 3–20 letters, numbers, `_` and `-`) | so friends can find you | you delete your account |
| Your **public key** (a 32-byte Ed25519 key) | to check that requests come from your computer; the private key never leaves it | you delete your account |
| The **date you signed up** | a record of when the account began | you delete your account |
| **Linked accounts**: a Chess.com or Lichess username you link, and whether it was proven yours | so friends see your ratings and games | you unlink it or delete your account |
| **Friend requests** you send or receive, and when | to show and answer them | answered, cancelled, or your account deleted |
| **Friendships**: who you are friends with, and since when | the friends list | either of you removes the other, or an account is deleted |
| **Blocks**: accounts you blocked, and when | so they cannot reach you | you unblock, or an account is deleted |
| **Presence**: when the app last checked in (about once a minute while it is open) and your "Appear offline" switch | to show friends whether you are online | overwritten at each check-in; deleted with your account |
| Your **"Chat in friend games"** switch | to keep chat off when you turned it off | you change it or delete your account |
| **Challenges**: who challenged whom, the time control and colour asked for, when it was sent and when it expires | to show and answer them | answered, cancelled or expired (one minute), or an account deleted |
| **Live games**: the two handles, their proven linked usernames and chat switches, the moves, the clocks and the result | to run the game and its clocks, and so both apps can save it | both apps have saved the finished game, or 24 hours after it ended |

**Not stored:** your email (none is asked for), a password (there is none), your IP address, the
contents of any request (except an error report you choose to send: see "Error reports" below), chat messages, the Lichess sign-in token, and the Chess.com code. The server also keeps the **rules file** (see "The rules file" below), one copy for everyone, which holds nothing about anyone.

- **Lichess sign-in.** When you link Lichess, Lichess gives the app a sign-in token. The server uses it
  once to read your Lichess username, then revokes it at once. It is never saved.
- **Chess.com code.** To link Chess.com you put a short code in your public Chess.com profile's Location
  until the app finds it there; the server reads your public profile to find it. Chess.com can take up to
  12 hours to show a change to a profile, so the code lasts 24 hours and the app checks for it every 15
  minutes while it is open. The server does not save the code (it is worked out again from a server
  secret); the app keeps it on your computer until the link is made or cancelled, or the code expires.
  Remove it from your profile afterwards: Chess.com shows your profile to anyone.
- **Chat** (in games against friends): text only, at most 200 characters a message. It is passed to your
  opponent and held only in the memory of the game's server object (lost even earlier if that object
  goes idle), deleted when the game ends, and never logged or written to any storage. Messages sent
  after the game ends are passed on and held nowhere. With "Chat in friend games" off you neither see nor
  send messages, and your friends see that your chat is off; you can also mute a game, or block a friend.

**What your friends see:** your handle, whether you are online (or when you were last seen, unless you
turned on "Appear offline"), your proven linked usernames, when you became friends, and whether your chat in
friend games is on. Your opponent in a game sees your handle, your
proven linked usernames (the app uses them to show your rating at the game's start), your moves and your
messages. People who are
not your friends can learn only whether a handle is taken.

## The update check and the anonymous install count

Zugzwang checks for a new version when it starts, every 4 hours while it is open until it finds one, and when you press **Check now** (before one is found) in
Settings → About. It asks Zugzwang's server (api.zugzwangapp.com) first, which answers with the description of the latest
release published on GitHub (or of the release the rules file names instead, or that there is no update, when a release is
withdrawn); if that server cannot be reached, does not start answering within 20 seconds, answers with an error, or answers
with JSON that is not a release's description, the app asks GitHub directly. (Zugzwang's server answers only with GitHub's
own description, read whole and checked, with "no update", or with an error.) If an answer starts and then breaks off, that check ends there,
and the next one asks again. The address the app asks Zugzwang's server names
the app's version and platform (for example `0.1.0-beta.33` and `darwin-aarch64`); GitHub's address names neither.

On the first update check of a calendar day, of a week (Monday to Sunday) and of a month, by your computer's calendar, the
app also sends that day, week or month, for example `day=2026-12-09, week=2026-W50, month=2026-12`. The server adds 1 to
the count kept for that period, version and platform, and stores **nothing else**: a count reads, for example, "12
installs of 0.1.0-beta.33 on darwin-aarch64 checked for updates on 9 December 2026". No network address, no identifier
of your computer or of your install, no account and no user agent is stored with it, so a count cannot tell one install
from another, or whose it is. The counts are kept as totals, without an end date. If the app has to ask GitHub directly,
that request carries the same dates (and so does each of GitHub's own redirects it follows, to GitHub's download host),
and GitHub's privacy statement applies to it.

**To turn it off:** Settings → About → **"Count this install in Zugzwang's anonymous daily total"**. With it off the
app sends no dates and nothing is counted; updates work the same. Development builds of the app never send them.

## The rules file

When it starts, and before a Sync when it last read the file more than 10 minutes before, Zugzwang reads a small file from
Zugzwang's server (`https://api.zugzwangapp.com/v1/rules`). The request carries **nothing about you**: no identifier of your
computer or your install, no count, no date marker, no username and nothing about your games; only what any request to a web
address carries (your network address, which the server uses to answer and does not store, and a User-Agent that reads
"Zugzwang"). The server stores the file itself, one copy for everyone, and nothing about who reads it.

The file is signed with a key only Zugzwang's developer holds, and the app checks the signature before it uses it. It holds
rules, never code: whether Sync with Chess.com and with Lichess is on (and the message shown when one is off), where Sync
fetches each site's games (only addresses on Chess.com's and Lichess's own servers), how to read a game's id in each site's
data, the oldest version of Zugzwang that may still sync, which version the update check offers, and an optional short notice
shown in the app. It cannot make the app run anything, open other addresses, or send anything anywhere. If the file cannot be read, the app
uses the last one it read, or the copy that came with it.

## The website

Zugzwang's website (https://zugzwangapp.com) is the app's own review running in your browser: Stockfish 18 and the app's code run
on your device, and **nothing of yours is uploaded**. Your games, their reviews, your Practice items and your settings are kept
in your browser's own storage for this site (its private file storage, its cache and its local storage), on your device only.
Settings → Your library → **Download my library** saves them as one file (which the app can import), and **Delete
everything** there removes them from this browser, with your settings; only the visit count's switch (when you turned it off) and
the last day, week and month it sent stay, so the count keeps your choice and does not count you twice. The site sets **no cookies**.

**What your browser fetches.** The site's own files from zugzwangapp.com (the app, Stockfish 18, the Python runtime the app's
code runs in, the opening book and the puzzles, in pieces as they are needed); your games, straight from Chess.com's and
Lichess's public APIs, when you sync or check a username (those sites see the request as any visitor's); and the rules file
(above) from `https://api.zugzwangapp.com/v1/rules`, a request that carries nothing about you. The download page
(zugzwangapp.com/download/) also asks GitHub's API for the latest release, to point its buttons at the installers; GitHub sees
that request as any visitor's. Like any web host, Cloudflare receives your network address with each request in order to answer
it.

**The anonymous visit count.** On your first visit of a calendar day, of a week and of a month, by your device's calendar, the
site sends Zugzwang's server (`https://api.zugzwangapp.com/v1/count/web`) the site's version and those periods, for example
`{"version": "0.1.0-beta.38", "count": "day=2026-12-12, week=2026-W50, month=2026-12"}`. The server adds 1 to the count kept for
that period and version, under the platform `web`, and stores **nothing else**: no network address, no identifier, no cookie,
no account and no user agent, as for the app's install count above. The site remembers, in this browser's local storage, the
last day, week and month it sent. **To turn it off:** Settings → About → **"Count this browser in Zugzwang's anonymous daily
total"** (on until you turn it off). With it off the site sends nothing for the count.

**Error reports from the website.** When something goes wrong on the website, it offers the same "Send a report" as the app:
it shows you **exactly the text that would be sent**, and nothing is sent unless you press **Send**. The website never sends a
report without asking. A report from the website holds the same fields as the app's (below), with `platform` `web` and `os`
`browser`, and the same things taken out of it.

## Error reports

When something goes wrong in Zugzwang (a screen that cannot be drawn, an unexpected error in the app's engine room), the app
shows a quiet line with **"Send a report"**. Pressing it shows you **exactly the text that would be sent**, with **Send** and
**Don't send**. Nothing is sent unless you press Send, or turn on Settings → About → **"Send error reports automatically"**
(off unless you turn it on). Development builds of the app never send reports.

An error report holds these things and nothing else:

| Field | What it holds | Example |
|---|---|---|
| `report` | that it is an error report | `error` |
| `app` | the app's version | `0.1.0-beta.36` |
| `platform` | the operating system and the processor's architecture | `windows-x86_64` |
| `os` | the operating system's name and major version only | `Windows 11` |
| `where` | the screen, or the part of the app, where it happened | `screen review` |
| `error` | the kind of error | `TypeError` |
| `message` | the error's message, with anything of yours taken out (below), at most 300 characters | `Cannot read properties of undefined (reading '…')` |
| `frames` | up to 20 places in Zugzwang's own code the error passed through, as file and line in the app, and first a line counting the places outside it | `… 2 frames outside the app`, `zugzwang/core/db/games.py:88 in get_game` |

Before you see it, the app takes out of the message and the frames: every file or folder path outside the app's own code,
your home folder, your user name and your computer's name, web addresses, email addresses, quoted text (except a single name from Zugzwang's own code or from Python, such as `'NoneType'` or `'ply'`), chess positions and
moves, game ids, and every player name, username and handle the app knows of (yours, your friends', and those in your games).
**A report never holds** your games, positions, PGN, usernames or handles, game ids, account details, the contents of any
file, your network address, or anything that identifies you, your install or your computer.

**Flags.** In a beta build, "Flag this" beside a label or an explanation saves your flag to a file on your computer, as
before. Beside "Save flag", **"Send to the developer"** sends it instead, after showing you the text: that it is a flag (`report`), what you flagged
(`flag`), the text that was shown (`shown`, at most 1000 characters) and the move's label (`label`), your note (`note`, at most
300 characters), and the app's version,
platform, operating system and the versions of its move labels and explanations (`versions`). Player names, paths,
addresses, positions and game ids are taken out of the shown text and the note as above; the moves named in the shown text
stay. **Only if you tick "Include the game's link"** (off unless you tick it) does it also hold the game's page on Chess.com
or Lichess (`link`) and the move's number (`move`); that page shows the players' names. Flags are never sent automatically.

**What the server keeps:** each report as it was sent, the day it arrived, and how many identical reports arrived that day.
No network address, no identifier of your computer or install, no account and no user agent is stored with it. Reports are
**deleted 90 days after the day they arrived** (a daily cleanup), and can remain up to 30 more days in the database's
automatic backups. They are read only by Zugzwang's developer, to find and fix what went wrong.

**To turn it off:** reports are never sent unless you press Send or turn on "Send error reports automatically"; to stop
automatic reports, turn that switch off in Settings → About.

## Who else handles the data

- **Cloudflare** runs the server and its database (as our processor), for Friends, for the update check and for error
  reports, and hosts the website (Cloudflare Pages) and its visit count.
  Like any web host it receives the network address your requests come from in order to answer them and to
  count requests against abuse limits; our code does not store it. Cloudflare's own logs and retention are described in Cloudflare's
  privacy policy (https://www.cloudflare.com/privacypolicy/). Deleted rows can remain in the database's
  automatic point-in-time backups for up to 30 days before they are gone for good.
- **GitHub** hosts Zugzwang's releases: an update is downloaded from GitHub, and the app asks GitHub for the
  latest release in the cases named in "The update check and the anonymous install count" above, and the website's download
  page asks GitHub's API for it too. GitHub's privacy statement
  (https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement) applies to those requests.
- **Chess.com and Lichess.** On the website, your browser fetches your games straight from those sites' public APIs.
  The app fetches your friends' public games and ratings straight from those
  sites' public APIs, from your computer, so those sites see the request as any visitor's. Their own
  privacy policies apply to what they publish and log.

## What stays on your computer

- The **recovery secret** your key is made from, in your operating system's keychain (the macOS
  Keychain or the Windows Credential Manager). It is never put in the app's database or its backups.
- Your handle and the Friends switches ("Appear offline", "Chat in friend games"), in the app's settings
  file.
- While you link Chess.com: the Chess.com username, its code, when the code expires and when the app last
  checked, in the app's settings file, until the link is made or cancelled, or the code expires.
- Your friends' **public games and ratings**, fetched from Chess.com and Lichess, kept in their own
  tables of the app's database, apart from your games. They never appear in your Games or Insights.
- For the update check's count: the count switch, and the last day, week and month the app sent, in the
  app's own storage.
- For error reports: the "Send error reports automatically" switch, in the app's own storage. A report you did not send
  is not kept.
- On the website: everything the website keeps is in your browser's storage for zugzwangapp.com (above), with the visit
  count's switch and the last day, week and month it sent.
- Your **games against friends**, saved to your library like your other games (the "Friends" source),
  with both players' ratings at the game's start when the app could find them. The chat is not saved.

## Your choices

- **See it:** the Friends screen and Settings → Friends show everything the server holds about you.
- **Change it:** unlink or relink an account; turn "Appear offline" or "Chat in friend games" on or off;
  block or remove friends.
  A handle cannot be changed yet.
- **Delete it:** Settings → Friends → **Delete account** removes every row about you from the server
  (your handle, links, friends, requests, blocks, presence, switches and challenges) at once;
  a game you are playing is resigned, and kept only until your opponent's app has saved it. Your games stay on your computer.
- **The install count:** turn it off in Settings → About ("Count this install in Zugzwang's anonymous daily
  total"); it is on until you do.
- **Error reports:** nothing is sent unless you press Send in the report's window; "Send error reports automatically" in
  Settings → About sends them without asking, and is off until you turn it on. Flags are sent only from "Send to the
  developer", the game's link only if you tick it.
- **The website:** turn its visit count off in Settings → About ("Count this browser in Zugzwang's anonymous daily
  total"); Settings → Your library → "Delete everything" removes everything else the website keeps.
- **Recovery code:** it is the only way back into your account on another computer. We cannot recover it
  or reset it for you, because we never had it.

## Children

Friends is for people **13 or older**; sign-up asks you to confirm it. If we learn that an account
belongs to someone younger, we delete it.

## Security

There are no passwords to steal: every Friends request about your account is signed by a key made on your
computer, and the server keeps only the public half; signed requests are valid for one minute. The update check
is not signed: it carries no account and nothing about you beyond the app's version, platform and the dates above. Nor is an
error report: it carries no account and nothing about you beyond what "Error reports" above lists. Nor is the website's
visit count: it carries the site's version and the dates above, and nothing else.
Every request is sent over HTTPS.

## Changes

If this policy changes, the new version will be in the app and at
https://github.com/SolomonSherrill/zugzwang-app with its date, and the notes of the release that brings it
("What's new") will say so.
