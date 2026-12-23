# Contain web panel

A Cloudflare Worker with a D1 database, served at `eduolihez.com/app/contain`.
The bot is the source of truth. Every 30 seconds it sends the panel its current
settings and collects the changes people saved, so it needs no open port.

```
npm ci
npm test
npm run check
```

## Deploy

1. In the Discord Developer Portal, under OAuth2, add the redirect
   `https://eduolihez.com/app/contain/callback` and copy the client secret.
2. In `wrangler.jsonc`, set `DISCORD_CLIENT_ID` to the application ID. To use
   another domain, change `routes` and `PUBLIC_URL` too.
3. Run `npx wrangler d1 create contain-panel`, put the id it prints in
   `database_id`, then run `npx wrangler d1 migrations apply contain-panel --remote`.
4. Set the two secrets with `npx wrangler secret put DISCORD_CLIENT_SECRET` and
   `npx wrangler secret put BOT_API_KEY`. The key is a random string of at least
   32 characters. Optional: `DISCORD_BOT_TOKEN` (the bot's own token) makes the
   panel add whoever logs in to the server in `SUPPORT_GUILD_ID`. The bot must be
   in that server with Create Invite. Set your own server's ID or remove the var.
5. Run `npm run deploy`.
6. Give the bot the same key: add `PANEL_URL=https://eduolihez.com/app/contain`
   and `BOT_API_KEY` to its `.env`, then `docker compose up -d --build contain`.

Without `PANEL_URL` and `BOT_API_KEY` the bot works as if there were no panel.
