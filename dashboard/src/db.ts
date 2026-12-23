import type { Env } from "./env";

export const EXPIRY_SECONDS = 600;
const RETENTION_SECONDS = 30 * 86400;
const DAY_SECONDS = 86400;

export type Settings = Record<string, number | boolean | string | null>;

export interface Guild {
  id: string;
  name: string;
  owner_id: string;
  settings: Settings;
  channels: { id: string; name: string }[];
  missing: string[];
}

export interface Change {
  id: number;
  guild_id: string;
  actor_id: string;
  fields: Settings;
  status: "pending" | "applied" | "refused" | "expired";
  text: string;
  created_at: number;
}

export interface Result {
  id: number;
  status: "applied" | "refused";
  text: string;
}

export const now = () => Math.floor(Date.now() / 1000);

export async function getGuild(env: Env, id: string): Promise<Guild | null> {
  const row = await env.DB.prepare("SELECT data FROM guilds WHERE id = ?").bind(id).first<{ data: string }>();
  return row ? (JSON.parse(row.data) as Guild) : null;
}

export async function listGuilds(env: Env, ids: string[]): Promise<Guild[]> {
  const rows = await env.DB.prepare("SELECT data FROM guilds WHERE id IN (SELECT value FROM json_each(?))")
    .bind(JSON.stringify(ids)).all<{ data: string }>();
  return rows.results.map((r) => JSON.parse(r.data) as Guild).sort((a, b) => a.name.localeCompare(b.name));
}

/** Change requests nobody collected in time are dead: never applied later by surprise. */
export async function expire(env: Env): Promise<void> {
  await env.DB.prepare("UPDATE changes SET status = 'expired' WHERE status = 'pending' AND created_at < ?")
    .bind(now() - EXPIRY_SECONDS).run();
}

export async function recentChanges(env: Env, guildId: string): Promise<Change[]> {
  await expire(env);
  const rows = await env.DB.prepare("SELECT * FROM changes WHERE guild_id = ? ORDER BY id DESC LIMIT 5")
    .bind(guildId).all<Omit<Change, "fields"> & { fields: string }>();
  return rows.results.map((r) => ({ ...r, fields: JSON.parse(r.fields) as Settings }));
}

/** False when the server already has `max` changes waiting. One statement, so posts can't race past it. */
export async function addChange(env: Env, guildId: string, actorId: string, fields: Settings, max: number): Promise<boolean> {
  await expire(env);
  const inserted = await env.DB.prepare(
    "INSERT INTO changes (guild_id, actor_id, fields, status, text, created_at) " +
    "SELECT ?1, ?2, ?3, 'pending', '', ?4 " +
    "WHERE (SELECT COUNT(*) FROM changes WHERE guild_id = ?1 AND status = 'pending') < ?5",
  ).bind(guildId, actorId, JSON.stringify(fields), now(), max).run();
  return inserted.meta.changes > 0;
}

/** Daily, so nothing outlives its retention when the bot stops syncing. */
export async function purge(env: Env): Promise<void> {
  const time = now();
  await env.DB.batch([
    env.DB.prepare("DELETE FROM changes WHERE created_at < ?").bind(time - RETENTION_SECONDS),
    env.DB.prepare("DELETE FROM guilds WHERE updated_at < ?").bind(time - RETENTION_SECONDS),
    env.DB.prepare("DELETE FROM sessions WHERE expires_at < ?").bind(time),
  ]);
}

/** Store what the bot sent and give back what it still has to do. */
export async function sync(env: Env, guilds: Guild[], results: Result[], unavailable: string[] = []) {
  const time = now();
  // Unavailable servers are still the bot's: keep what is already stored about them.
  const keep = JSON.stringify([...guilds.map((g) => g.id), ...unavailable]);
  await env.DB.batch([
    env.DB.prepare("DELETE FROM guilds WHERE id NOT IN (SELECT value FROM json_each(?))").bind(keep),
    env.DB.prepare("DELETE FROM changes WHERE guild_id NOT IN (SELECT value FROM json_each(?)) OR created_at < ?")
      .bind(keep, time - RETENTION_SECONDS),
    env.DB.prepare("DELETE FROM sessions WHERE expires_at < ?").bind(time),
    // A row is written only when it changed, or once a day so updated_at still means "last seen".
    ...guilds.map((g) =>
      env.DB.prepare(
        "INSERT INTO guilds (id, data, updated_at) VALUES (?, ?, ?) " +
        "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at " +
        "WHERE guilds.data <> excluded.data OR guilds.updated_at < excluded.updated_at - ?",
      ).bind(g.id, JSON.stringify(g), time, DAY_SECONDS)),
    ...results.map((r) =>
      env.DB.prepare("UPDATE changes SET status = ?, text = ? WHERE id = ? AND status IN ('pending', 'expired')")
        .bind(r.status, r.text, r.id)),
  ]);
  await expire(env);
  const pending = await env.DB.prepare(
    "SELECT id, guild_id, actor_id, fields FROM changes WHERE status = 'pending' ORDER BY id LIMIT 50",
  ).all<{ id: number; guild_id: string; actor_id: string; fields: string }>();
  return pending.results.map((c) => ({ ...c, fields: JSON.parse(c.fields) as Settings }));
}
