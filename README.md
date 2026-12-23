<p align="center"><img src="brand/readme-banner.png" alt="Contain: compromised accounts, contained" width="900"></p>

# Contain

[![CI](https://github.com/eduolihez/contain/actions/workflows/ci.yml/badge.svg)](https://github.com/eduolihez/contain/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2DD4BF.svg)](LICENSE) [![Discord](https://img.shields.io/badge/support-Discord-5865F2.svg)](https://discord.gg/Wc3EDyRvvM)

Incident response for Discord servers. Contain acts when an account is
compromised or a scam wave hits, and gives moderators a timeline of what
happened afterwards.

> **Status:** early development (alpha), and not open for invites yet. On our own
> support server we have tested the response to a spamming account, the honeypot
> kick, and the moderator lock with `/restore`. Bans after repeated kicks are in the
> code but have not run on a live server. The Contain Support ticket bot runs there too.

## Features

**Automatic response**
- When an account posts the same message across several channels, or a link to a
  known scam site, Contain times it out, deletes the messages, sends the person
  recovery steps by DM and alerts your moderators.
- `/settings kicks` (off by default) bans an account that is kicked several times
  in a short period: 3 kicks within 24 hours unless you change it. Kicks by your
  moderators and by the honeypot both count.
- `/settings moderators` (off by default) covers hacked moderator accounts. See
  [When a moderator's account is hacked](#when-a-moderators-account-is-hacked).
- `/honeypot set` (admins only): Contain creates a `#honeypot` channel with a big notice, and anyone who writes in it is kicked after a DM explaining why. Moderators and bots are exempt. `/honeypot off` deletes the channel. Needs the Kick Members and Manage Channels permissions.
- If one of Contain's own roles has Create Invite, that DM also has an invite to your server
  that works once and expires after 7 days, for members who wrote there by mistake. Create
  Invite from `@everyone` doesn't count, so taking it off Contain's role stops the invites.
  A hacked account gets the invite too; turn on `/settings kicks` (off by default) to ban it
  if it keeps coming back. A ban DM never has one.

**Settings per server**
- `/settings show` lists the current values. `/settings detection`, `alerts`,
  `kicks` and `moderators` change them. Administrators can use all of them except
  `moderators`, which only the server owner can change. While the moderator lock
  is on, only the owner can change `detection` too.
- When someone other than the owner changes settings, turns the honeypot on or
  off, or uses `/restore`, Contain tells the owner by DM.

**Forensics for moderators**
- `/incident member:@user` (moderators only, reply visible only to you) builds a timeline from the audit log and Contain's own incident log. It needs the View Audit Log permission and reads the audit log live; nothing from it is stored.

## Web panel

The same settings can be changed at `eduolihez.com/app/contain` after logging in
with Discord. Logging in also adds you to the Contain
support server.

It lists the servers you own or administer that Contain is in, and follows the
`/settings` rules about what only the owner can change. A saved change reaches the
bot within 30 seconds, the bot checks again that you are still an administrator,
and the server owner gets a DM about it, including when the change is their own.
To run your own copy, see [dashboard/README.md](dashboard/README.md).

## Contain Support

A second, separate bot for the support server. Members pick a category in the
ticket panel, fill in a short form and get a private thread with the staff.
Anyone on the staff roles can claim, add people to or close it. When a ticket
closes, the bot posts its details (number, category, who opened, handled and
closed it, how long it took) to the ticket log, along with an HTML copy of the
thread and the files people shared in it, then deletes the thread. If it can't save
a full copy (the thread is too long, a file is too big or an upload fails), it
locks and archives the thread instead.

- Commands: `/ticket panel`, `/ticket close`, `/ticket claim`, `/ticket add`, `/ticket remove`.
- One open ticket per person, with a 60-second cooldown after closing.
- Needs the Message Content intent to copy tickets. Its database keeps ticket numbers and dates for 30 days and never the subject or messages.
- Run it with `python -m contain_support`. It reads `SUPPORT_DISCORD_TOKEN`, `SUPPORT_STAFF_ROLE_IDS` and `TICKET_LOG_CHANNEL_ID` from the environment.
- Invite it with the permissions in `contain_support/permissions.py`: view channels, send messages (also in threads), create private threads, manage threads, embed links, attach files and read history.

## How detection works

If one member posts the same message in 3 or more channels within 60 seconds, Contain times them out for an hour, deletes the copies, DMs them recovery steps and alerts your moderators. You can change all three numbers with `/settings detection`. Contain ignores bots and webhooks. It also ignores members who can moderate, unless the server owner turns on `/settings moderators`.

To compare messages, Contain needs the Message Content intent. It hashes each message in memory and keeps only the hash and metadata of confirmed incidents, never the text.

## When a moderator's account is hacked

With `/settings moderators` on, Contain locks a moderator's account if it posts
the same message across channels, posts a known scam link, or makes 3 bans, kicks
or deletions of channels or roles within 60 seconds. Both numbers can be changed.
Members removed by a prune count one each. Anyone who can kick, ban, time out,
delete messages or manage the server, its channels, roles or webhooks counts as a
moderator here.

It can't tell a hacked account from a busy one. Banning 3 raiders in a minute,
posting one announcement in 3 channels or quoting a scam link will lock a
moderator. `/restore` undoes it.

1. It saves the account's roles and removes every role it can.
2. It times the account out and deletes the messages, if there were any.
3. It tells the moderator by DM what it did and how to recover the account.
4. It posts an alert, and also sends it to the server owner by DM.

Once the account is safe, `/restore member:@user` gives the roles back and ends
the timeout. The owner and administrators can use it, but never on themselves,
and administrators can only return roles below their own. If an account is
locked twice within 24 hours, it returns the roles from both.

What it can't do:

- Contain can only remove roles below its own, so put its role above your
  moderators' roles. The alert names any powerful role it had to leave, and any
  dangerous permission that @everyone has.
- Discord doesn't let a bot touch the server owner. If the owner's account looks
  hacked, Contain deletes the messages and sends the alert, nothing more.
- It doesn't undo bans or bring back deleted channels.
- It doesn't watch what other bots do, webhooks, changes to permissions or
  channel overwrites, or bots being added. Someone who spreads bans or deletions
  out over more than the time window stays under the limit.

## Privacy

Contain stores hashes and metadata only, never message content. It deletes these
after 30 days by default (`RETENTION_DAYS`):

- Incidents: user and channel IDs, a hash, what Contain did and the time.
- Kicks, only while `/settings kicks` is on: who was kicked and when. Turning it
  off deletes them.
- The role IDs removed from a locked moderator. `/restore` deletes the ones it
  gives back. After 30 days it can no longer return them.

Each server's settings stay until you change them.

The web panel keeps a copy of each server's settings, its name, its owner's ID and
the names of the channels Contain can write in, until the bot leaves. It keeps
saved changes, with the ID of who made them, for 30 days. A login is kept for an
hour: your user ID, your username and the IDs of the servers you administer.
Logging in also adds you to the Contain support server, and a cookie with your
user ID remembers that for a year, so leaving is not undone by logging in again
from the same browser. The panel stores no Discord token.

Contain Support builds each ticket's HTML copy and downloads its files in
memory, and never writes either to disk. Both end up only in your ticket log
channel, so keep that channel staff-only.

## Run it

```
cp .env.example .env   # add your bot tokens and IDs
docker compose up -d --build
```

This starts both bots: `contain` and `support`. Each keeps its own database in a
Docker volume. To run only one, name it: `docker compose up -d contain`.

You need a bot application from the Discord Developer Portal. Contain does not
need the Administrator permission; grant only what each feature uses. Bans after
repeated kicks need View Audit Log and Ban Members. The moderator lock needs View
Audit Log, Manage Roles and Moderate Members. Without Embed Links, Contain posts its
alerts and the honeypot notice as plain text. The pictures in its messages load from
this repository on GitHub.

## Support and updates

Join the [Contain | Support](https://discord.gg/Wc3EDyRvvM) server. Releases
are posted automatically to its #changelog channel.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md). Please follow the [code of conduct](CODE_OF_CONDUCT.md).

MIT licensed.
