import { env as workerEnv } from "cloudflare:workers";
import { handle } from "../src/index";
import type { Env } from "../src/env";

export const env = workerEnv as unknown as Env;
export const BASE = "https://eduolihez.com/app/contain";
export const ORIGIN = "https://eduolihez.com";

export const SETTINGS = {
  spam_channels: 3, spam_window_seconds: 60, timeout_minutes: 60, mod_log_channel_id: null as string | null,
  kick_ban: false, kick_limit: 3, kick_window_minutes: 1440, mod_watch: false,
  mod_action_limit: 3, mod_window_seconds: 60,
};

export function guild(overrides: Record<string, unknown> = {}) {
  return {
    id: "1", name: "Test server", owner_id: "9", settings: { ...SETTINGS },
    channels: [{ id: "77", name: "mod-log" }], missing: [] as string[], ...overrides,
  };
}

export const call = (path: string, init?: RequestInit, fetcher?: typeof fetch) =>
  handle(new Request(BASE + path, init), env, fetcher);

export function sync(body: unknown, key = env.BOT_API_KEY) {
  return call("/api/sync", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
}

export async function addChange(createdAt = Math.floor(Date.now() / 1000), guildId = "1") {
  const row = await env.DB.prepare(
    "INSERT INTO changes (guild_id, actor_id, fields, status, text, created_at) VALUES (?, '5', ?, 'pending', '', ?) RETURNING id",
  ).bind(guildId, JSON.stringify({ spam_channels: 4 }), createdAt).first<{ id: number }>();
  return row!.id;
}

export const changeRows = async () =>
  (await env.DB.prepare("SELECT id, guild_id, fields, status, text FROM changes ORDER BY id").all()).results;
