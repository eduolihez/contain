<p align="center"><img src="brand/contain-banner.png" alt="Contain" width="680"></p>

# Contain

[![CI](https://github.com/eduolihez/contain/actions/workflows/ci.yml/badge.svg)](https://github.com/eduolihez/contain/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2DD4BF.svg)](LICENSE) [![Discord](https://img.shields.io/badge/support-Discord-5865F2.svg)](https://discord.gg/Wc3EDyRvvM)

Incident response for Discord servers. Contain acts when an account is
compromised or a scam wave hits, and gives moderators a timeline of what
happened afterwards.

> **Status:** early development. The skeleton is in place; the features below
> are planned, not shipped.

## Planned features

**Automatic response**
- Detect a compromised account (sudden spam of the same link across channels)
  and time it out, strip its roles, and alert moderators.
- Detect scam waves and contain them before they spread.
- Honeypot channel: anyone who writes there is kicked, with a clear notice.

**Forensics for moderators**
- `/incident` builds a timeline from the audit log and recent activity.

## Privacy

Contain stores hashes and metadata only, never message content, and purges
incident data after 30 days by default (`RETENTION_DAYS`).

## Run it

```
cp .env.example .env   # add your bot token
docker build -t contain .
docker run --env-file .env contain
```

You need a bot application from the Discord Developer Portal. Contain does not
need the Administrator permission; grant only what each feature uses.

## Support and updates

Join the [Contain | Support](https://discord.gg/Wc3EDyRvvM) server. Releases
are posted automatically to its #changelog channel.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md). Please follow the [code of conduct](CODE_OF_CONDUCT.md).

MIT licensed.
