# Changelog

All notable changes are listed here. Each GitHub release is also posted to the
#changelog channel of the Contain | Support server.

## Unreleased

- Compromised-account response: cross-channel spam detection, timeout, cleanup, recovery DM and moderator alert.
- `/incident` command: a private timeline of one member, merging the audit log with Contain's incident log.
- Scam link detection: messages with a known scam domain are removed at once, the author gets a timeout and a DM, and moderators get an alert. Only a hash of the domains is stored.
- Project skeleton: config loading, CI, Docker image.
