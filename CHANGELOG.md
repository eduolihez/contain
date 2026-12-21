# Changelog

All notable changes are listed here. Each GitHub release is also posted to the
#changelog channel of the Contain | Support server.

## Unreleased

- Contain Support, a separate ticket bot: panel with categories, a short form, private numbered threads, claim, add, remove and close, and a metadata-only ticket log. No privileged intents, 30-day retention.
- Compromised-account response: cross-channel spam detection, timeout, cleanup, recovery DM and moderator alert.
- `/honeypot` trap channel: `set` creates the channel and posts the notice, `off` deletes it. Whoever writes there is deleted, told why by DM and kicked. Contain now asks for Kick Members and Manage Channels.
- `/incident` no longer fails on audit-log entries without a target.
- `/incident` command: a private timeline of one member, merging the audit log with Contain's incident log.
- Scam link detection: messages with a known scam domain are removed at once, the author gets a timeout and a DM, and moderators get an alert. Only a hash of the domains is stored.
- Project skeleton: config loading, CI, Docker image.
