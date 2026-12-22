import { botSync } from "./api";
import type { Env } from "./env";

export async function route(request: Request, env: Env, _fetcher: typeof fetch): Promise<Response> {
  const path = new URL(request.url).pathname;
  if (path === "/app/contain/api/sync" && request.method === "POST") return botSync(request, env);
  return new Response("Not found", { status: 404 });
}

export async function handle(request: Request, env: Env, fetcher: typeof fetch = fetch): Promise<Response> {
  return route(request, env, fetcher);
}

export default { fetch: (request: Request, env: Env) => handle(request, env) } satisfies ExportedHandler<Env>;
