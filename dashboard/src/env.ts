export interface Env {
  DB: D1Database;
  LOGIN_LIMIT: RateLimit;
  PUBLIC_URL: string;
  DISCORD_CLIENT_ID: string;
  DISCORD_CLIENT_SECRET: string;
  /** Contain's own bot token, to add people to Contain Support. Without it nobody is added. */
  DISCORD_BOT_TOKEN?: string;
  SUPPORT_GUILD_ID: string;
  BOT_API_KEY: string;
}
