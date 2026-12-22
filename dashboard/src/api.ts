import { sha256 } from "./crypto";
import { sync, type Guild, type Result } from "./db";
import type { Env } from "./env";

const isSnowflake = (v: unknown): v is string => typeof v === "string" && /^\d{1,20}$/.test(v);
const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

const isGuild = (v: unknown) =>
  isObject(v) && isSnowflake(v.id) && isSnowflake(v.owner_id) && typeof v.name === "string" &&
  isObject(v.settings) && Array.isArray(v.missing) && Array.isArray(v.channels) &&
  v.channels.every((c) => isObject(c) && isSnowflake(c.id) && typeof c.name === "string");

const isResult = (v: unknown) =>
  isObject(v) && Number.isInteger(v.id) && (v.status === "applied" || v.status === "refused") &&
  typeof v.text === "string";

async function authorised(request: Request, env: Env): Promise<boolean> {
  if (!env.BOT_API_KEY) return false;
  // Comparing digests keeps the comparison constant-time whatever the lengths are.
  const given = await sha256(request.headers.get("Authorization") ?? "");
  return crypto.subtle.timingSafeEqual(given, await sha256(`Bearer ${env.BOT_API_KEY}`));
}

export async function botSync(request: Request, env: Env): Promise<Response> {
  if (!(await authorised(request, env))) return new Response("Unauthorized", { status: 401 });
  const body: unknown = await request.json().catch(() => null);
  if (!isObject(body) || !Array.isArray(body.guilds) || !Array.isArray(body.results) ||
      !body.guilds.every(isGuild) || !body.results.every(isResult) ||
      !(body.unavailable === undefined || (Array.isArray(body.unavailable) && body.unavailable.every(isSnowflake)))) {
    return new Response("Bad request", { status: 400 });
  }
  const unavailable = (body.unavailable ?? []) as string[];
  return Response.json({ changes: await sync(env, body.guilds as Guild[], body.results as Result[], unavailable) });
}
