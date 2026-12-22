<p align="center"><img src="brand/readme-banner.png" alt="Contain: compromised accounts, contained" width="900"></p>

# Contain

[![CI](https://github.com/eduolihez/contain/actions/workflows/ci.yml/badge.svg)](https://github.com/eduolihez/contain/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2DD4BF.svg)](LICENSE) [![Discord](https://img.shields.io/badge/support-Discord-5865F2.svg)](https://discord.gg/Wc3EDyRvvM)

Incident response for Discord servers. Contain acts when an account is
compromised or a scam wave hits, and gives moderators a timeline of what
happened afterwards.

> **Status:** early development (alpha). Compromised-account response, the
> honeypot, `/incident` and the Contain Support ticket bot are all implemented.
> Contain Support runs on the support server; Contain's detection has not yet
> been tested against a real compromised account.

## Features

**Automatic response**
- Detect a compromised account (sudden spam of the same link across channels)
  and time it out, strip its roles, and alert moderators.
- Detect known scam links and act on them immediately.
- `/honeypot set` (admins only): Contain creates a `#honeypot` channel with a big notice, and anyone who writes in it is kicked after a DM explaining why. Moderators and bots are exempt. `/honeypot off` deletes the channel. Needs the Kick Members and Manage Channels permissions.

**Forensics for moderators**
- `/incident member:@user` (moderators only, reply visible only to you) builds a timeline from the audit log and Contain's own incident log. It needs the View Audit Log permission and reads the audit log live; nothing from it is stored.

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

If one member posts the same message in 3 or more channels within 60 seconds, Contain times them out for an hour, deletes the copies, DMs them recovery steps and alerts your moderators. Bots, webhooks and members who can moderate are never touched.

To compare messages, Contain needs the Message Content intent. It hashes each message in memory and keeps only the hash and metadata of confirmed incidents, never the text.

## Privacy

Contain stores hashes and metadata only, never message content, and purges
incident data after 30 days by default (`RETENTION_DAYS`).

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
need the Administrator permission; grant only what each feature uses.

## Support and updates

Join the [Contain | Support](https://discord.gg/Wc3EDyRvvM) server. Releases
are posted automatically to its #changelog channel.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md). Please follow the [code of conduct](CODE_OF_CONDUCT.md).

MIT licensed.
