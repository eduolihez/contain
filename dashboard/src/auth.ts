import { readCookie, setCookie } from "./cookies";
import { hex, randomToken, sha256 } from "./crypto";
import { now } from "./db";
import { identify, type Account } from "./discord";
import type { Env } from "./env";

export type Session = Omit<Account, "inSupport">;

const SESSION = "__Secure-contain";
const STATE = "__Secure-contain-state";
const JOINED = "__Secure-contain-joined";
const HOUR = 3600;
const YEAR = 365 * 24 * HOUR;

const hash = async (token: string) => hex(await sha256(token));
export const sameOrigin = (request: Request, env: Env) =>
  request.headers.get("Origin") === new URL(env.PUBLIC_URL).origin;

export async function session(request: Request, env: Env): Promise<Session | null> {
  const token = readCookie(request, SESSION);
  if (!token) return null;
  const row = await env.DB.prepare(
    "SELECT user_id, username, guild_ids FROM sessions WHERE id_hash = ? AND expires_at > ?",
  ).bind(await hash(token), now()).first<{ user_id: string; username: string; guild_ids: string }>();
  return row && { userId: row.user_id, username: row.username, guildIds: JSON.parse(row.guild_ids) as string[] };
}

async function limited(request: Request, env: Env): Promise<boolean> {
  const { success } = await env.LOGIN_LIMIT.limit({ key: request.headers.get("CF-Connecting-IP") ?? "unknown" });
  return !success;
}

const tooMany = () => new Response("Too many attempts. Wait a minute.", { status: 429 });

export async function login(request: Request, env: Env): Promise<Response> {
  if (await limited(request, env)) return tooMany();
  const state = randomToken();
  const query = new URLSearchParams({
    response_type: "code", client_id: env.DISCORD_CLIENT_ID, scope: "identify guilds guilds.join",
    state, redirect_uri: `${env.PUBLIC_URL}/callback`,
  }).toString().replaceAll("+", "%20");
  return new Response(null, {
    status: 302,
    headers: { Location: `https://discord.com/oauth2/authorize?${query}`, "Set-Cookie": setCookie(STATE, state, 600) },
  });
}

export async function callback(request: Request, env: Env, fetcher: typeof fetch): Promise<Response> {
  if (await limited(request, env)) return tooMany();
  const query = new URL(request.url).searchParams;
  const state = readCookie(request, STATE);
  const code = query.get("code");
  if (!state || query.get("state") !== state || !code) {
    return new Response("Login failed. Start again from the panel.", { status: 400 });
  }
  let account: Account;
  try {
    account = await identify(env, code, fetcher, readCookie(request, JOINED));
  } catch (error) {
    console.warn("login failed", String(error));
    return new Response("Discord did not confirm the login. Try again.", { status: 502 });
  }
  const token = randomToken();
  await env.DB.prepare(
    "INSERT INTO sessions (id_hash, user_id, username, guild_ids, expires_at) VALUES (?, ?, ?, ?, ?)",
  ).bind(await hash(token), account.userId, account.username, JSON.stringify(account.guildIds), now() + HOUR).run();
  const headers = new Headers({ Location: `${env.PUBLIC_URL}/servers` });
  headers.append("Set-Cookie", setCookie(SESSION, token, HOUR));
  headers.append("Set-Cookie", setCookie(STATE, "", 0));
  if (account.inSupport) headers.append("Set-Cookie", setCookie(JOINED, account.userId, YEAR));
  return new Response(null, { status: 303, headers });
}

export async function logout(request: Request, env: Env): Promise<Response> {
  if (!sameOrigin(request, env)) return new Response("Forbidden", { status: 403 });
  const token = readCookie(request, SESSION);
  if (token) await env.DB.prepare("DELETE FROM sessions WHERE id_hash = ?").bind(await hash(token)).run();
  return new Response(null, {
    status: 303,
    headers: { Location: env.PUBLIC_URL, "Set-Cookie": setCookie(SESSION, "", 0) },
  });
}
