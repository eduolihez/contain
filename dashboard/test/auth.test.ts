import { describe, expect, it } from "vitest";
import { session } from "../src/auth";
import { BASE, ORIGIN, call, env } from "./helpers";

const GUILDS = [
  { id: "1", owner: true, permissions: "0" },
  { id: "2", owner: false, permissions: "8" },
  { id: "3", owner: false, permissions: "32" }, // Manage Server only
  { id: "4", owner: false, permissions: "2251799813685247" }, // everything, above 2^32
];

function discord() {
  const requests: { url: string; body: string; auth: string }[] = [];
  const fetcher = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    requests.push({ url, body: String(init?.body ?? ""), auth: new Headers(init?.headers).get("Authorization") ?? "" });
    if (url.endsWith("/oauth2/token")) return Response.json({ access_token: "discord-token" });
    if (url.endsWith("/users/@me")) return Response.json({ id: "5", username: "edu" });
    if (url.endsWith("/users/@me/guilds")) return Response.json(GUILDS);
    return new Response(null, { status: 200 });
  }) as typeof fetch;
  return { requests, fetcher };
}

const cookies = (response: Response) => response.headers.getSetCookie();
const pair = (cookie: string) => cookie.split(";")[0];
const callback = (query: string, cookie: string, fetcher: typeof fetch) =>
  call(`/callback?${query}`, { headers: { Cookie: cookie } }, fetcher);

async function logIn() {
  const login = await call("/login");
  const state = new URL(login.headers.get("Location")!).searchParams.get("state")!;
  const fake = discord();
  const response = await callback(`code=abc&state=${state}`, pair(cookies(login)[0]), fake.fetcher);
  const cookie = pair(cookies(response).find((c) => c.startsWith("__Secure-contain="))!);
  return { response, cookie, requests: fake.requests };
}

const who = (cookie: string) => session(new Request(BASE, { headers: { Cookie: cookie } }), env);

describe("login with Discord", () => {
  it("sends the user to Discord with a state tied to a cookie", async () => {
    const response = await call("/login");
    const to = new URL(response.headers.get("Location")!);
    expect(response.status).toBe(302);
    expect(to.origin + to.pathname).toBe("https://discord.com/oauth2/authorize");
    expect(to.searchParams.get("scope")).toBe("identify guilds");
    expect(to.searchParams.get("redirect_uri")).toBe(`${BASE}/callback`);
    expect(cookies(response)[0]).toContain(`__Secure-contain-state=${to.searchParams.get("state")}`);
    expect(cookies(response)[0]).toMatch(/Path=\/app\/contain; HttpOnly; Secure; SameSite=Lax; Max-Age=600/);
  });

  it("refuses a callback with the wrong state", async () => {
    const fake = discord();
    for (const [query, cookie] of [["code=abc&state=x", "__Secure-contain-state=y"], ["code=abc&state=x", ""],
      ["code=abc", ""], ["code=abc&state=", "__Secure-contain-state="]]) {
      expect((await callback(query, cookie, fake.fetcher)).status).toBe(400);
    }
    expect(fake.requests).toEqual([]);
  });

  it("keeps only owned or admin servers", async () => {
    const { response, cookie } = await logIn();
    expect(response.status).toBe(303);
    expect(response.headers.get("Location")).toBe(BASE);
    expect(await who(cookie)).toEqual({ userId: "5", username: "edu", guildIds: ["1", "2", "4"] });
  });

  it("revokes the Discord token", async () => {
    const { requests } = await logIn();
    const revoke = requests.find((r) => r.url === "https://discord.com/api/v10/oauth2/token/revoke")!;
    expect(new URLSearchParams(revoke.body).get("token")).toBe("discord-token");
    expect(revoke.auth).toBe(`Basic ${btoa("111:test-secret")}`);
  });

  it("stores only the session hash, never a token", async () => {
    const { cookie } = await logIn();
    const rows = (await env.DB.prepare("SELECT * FROM sessions").all()).results;
    expect(rows).toHaveLength(1);
    expect(JSON.stringify(rows)).not.toContain(cookie.split("=")[1]);
    expect(JSON.stringify(rows)).not.toContain("discord-token");
  });

  it("does not treat an expired session as a session", async () => {
    const { cookie } = await logIn();
    await env.DB.prepare("UPDATE sessions SET expires_at = 1").run();
    expect(await who(cookie)).toBeNull();
    expect(await who("__Secure-contain=made-up")).toBeNull();
  });

  it("logs out only from our own pages", async () => {
    const { cookie } = await logIn();
    const out = (origin: string) => call("/logout", { method: "POST", headers: { Cookie: cookie, Origin: origin } });
    expect((await out("https://evil.example")).status).toBe(403);
    expect(await who(cookie)).not.toBeNull();
    const response = await out(ORIGIN);
    expect(response.status).toBe(303);
    expect(cookies(response)[0]).toContain("Max-Age=0");
    expect(await who(cookie)).toBeNull();
  });
});
