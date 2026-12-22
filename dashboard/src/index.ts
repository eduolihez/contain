import { botSync } from "./api";
import { callback, login, logout } from "./auth";
import type { Env } from "./env";

export async function route(request: Request, env: Env, fetcher: typeof fetch): Promise<Response> {
  const path = new URL(request.url).pathname;
  const is = (method: string, wanted: string) => request.method === method && path === `/app/contain${wanted}`;

  if (is("POST", "/api/sync")) return botSync(request, env);
  if (is("GET", "/login")) return login(request, env);
  if (is("GET", "/callback")) return callback(request, env, fetcher);
  if (is("POST", "/logout")) return logout(request, env);
  return new Response("Not found", { status: 404 });
}

export async function handle(request: Request, env: Env, fetcher: typeof fetch = fetch): Promise<Response> {
  return route(request, env, fetcher);
}

// The global fetch is wrapped: called as a plain reference it loses its `this` in workerd.
export default {
  fetch: (request: Request, env: Env) => handle(request, env, (input, init) => fetch(input, init)),
} satisfies ExportedHandler<Env>;
