import { botSync } from "./api";
import { callback, login, logout } from "./auth";
import { purge } from "./db";
import type { Env } from "./env";
import { home, privacy, save, server, servers } from "./pages";
import { STYLE } from "./style";

const HEADERS = {
  "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
  "Referrer-Policy": "same-origin",
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
};

export async function route(request: Request, env: Env, fetcher: typeof fetch): Promise<Response> {
  const path = new URL(request.url).pathname.replace(/^\/app\/contain(\/|$)/, "/");
  const is = (method: string, wanted: string) => request.method === method && path === wanted;

  if (is("POST", "/api/sync")) return botSync(request, env);
  if (is("GET", "/")) return home(request, env);
  if (is("GET", "/servers")) return servers(request, env);
  if (is("GET", "/login")) return login(request, env);
  if (is("GET", "/callback")) return callback(request, env, fetcher);
  if (is("POST", "/logout")) return logout(request, env);
  if (is("GET", "/privacy")) return privacy();
  if (is("GET", "/style.css")) return new Response(STYLE, { headers: { "Content-Type": "text/css; charset=utf-8" } });
  const guildId = /^\/g\/(\d{1,20})$/.exec(path)?.[1];
  if (guildId && request.method === "GET") return server(request, env, guildId);
  if (guildId && request.method === "POST") return save(request, env, guildId);
  return new Response("Not found", { status: 404 });
}

export async function handle(request: Request, env: Env, fetcher: typeof fetch = fetch): Promise<Response> {
  const answer = await route(request, env, fetcher);
  // A copy, because redirects come with headers that cannot be edited.
  const response = new Response(answer.body, answer);
  for (const [name, value] of Object.entries(HEADERS)) response.headers.set(name, value);
  return response;
}

// The global fetch is wrapped: called as a plain reference it loses its `this` in workerd.
export default {
  fetch: (request: Request, env: Env) => handle(request, env, (input, init) => fetch(input, init)),
  scheduled: (_controller: ScheduledController, env: Env) => purge(env),
} satisfies ExportedHandler<Env>;
