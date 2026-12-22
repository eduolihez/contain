# Changelog

All notable changes are listed here. Each GitHub release is also posted to the
#changelog channel of the Contain | Support server.

## Unreleased

- Web panel to change a server's settings after logging in with Discord (`dashboard/`, not online yet). The bot collects changes every 30 seconds, checks them again and tells the server owner by DM.
- Contain's DMs, alerts, honeypot notice and command replies are now embeds, and the DMs and the notice have a banner. Without Embed Links, alerts and the notice are posted as plain text.
- The honeypot's kick DM has an invite back to the server that works once and expires after 7 days. Contain now asks for Create Invite on its own role, and sends the DM without a link if the role doesn't have it.
- `/settings`: each server sets its own limits, timeout length and alert channel. Alerts from one server never go to another server's channel.
- Ban after repeated kicks (`/settings kicks`, off by default): 3 kicks within 24 hours unless you change it. Contain now asks for Ban Members.
- Lock for hacked moderator accounts (`/settings moderators`, off by default, server owner only). Contain removes the account's roles, times it out and alerts the owner by DM after spam, a scam link, or 3 bans, kicks or deletions within 60 seconds. `/restore` gives the roles back. While the lock is on, only the owner can change the detection settings, and the owner hears when someone else changes settings, the honeypot or uses `/restore`. Contain now asks for Manage Roles, and its role has to be above your moderators' roles.
- Contain's DMs say which server they come from.
- Fixed: a scam link written as markdown or followed by punctuation is now recognised.
- Contain Support, a separate ticket bot: panel with categories, a short form, private numbered threads, claim, add, remove and close. Closing a ticket posts its details, an HTML copy of the thread and the files shared in it to the ticket log, then deletes the thread. If any of that can't be saved in full, the thread is locked and archived instead. Needs the Message Content intent and Attach Files. 30-day retention for ticket records.
- Compromised-account response: cross-channel spam detection, timeout, cleanup, recovery DM and moderator alert.
- `/honeypot` trap channel: `set` creates the channel and posts the notice, `off` deletes it. Whoever writes there is deleted, told why by DM and kicked. Contain now asks for Kick Members and Manage Channels.
- `/incident` no longer fails on audit-log entries without a target.
- `/incident` command: a private timeline of one member, merging the audit log with Contain's incident log.
- Scam link detection: messages with a known scam domain are removed at once, the author gets a timeout and a DM, and moderators get an alert. Only a hash of the domains is stored.
- Project skeleton: config loading, CI, Docker image.
