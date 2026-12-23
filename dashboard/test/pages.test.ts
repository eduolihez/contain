import { describe, expect, it } from "vitest";
import { hex, sha256 } from "../src/crypto";
import { BASE, ORIGIN, SETTINGS, addChange, call, changeRows, env, guild, sync } from "./helpers";

async function cookie(userId: string, guildIds = ["1"]) {
  const token = `token-${userId}-${guildIds.join("-")}`;
  await env.DB.prepare("INSERT OR REPLACE INTO sessions VALUES (?, ?, 'edu', ?, ?)")
    .bind(hex(await sha256(token)), userId, JSON.stringify(guildIds), Math.floor(Date.now() / 1000) + 60).run();
  return `__Secure-contain=${token}`;
}

const get = async (path: string, who?: string) => call(path, { headers: who ? { Cookie: who } : {} });

/** The body a browser would send for the form, starting from `was`. */
function form(overrides: Record<string, string | null> = {}, was: Record<string, unknown> = SETTINGS) {
  const body = new URLSearchParams({ was: JSON.stringify(was) });
  for (const [name, value] of Object.entries(was)) {
    if (typeof value === "boolean") value && body.set(name, "on");
    else body.set(name, value === null ? "" : String(value));
  }
  for (const [name, value] of Object.entries(overrides)) value === null ? body.delete(name) : body.set(name, value);
  return body.toString();
}

const post = (who: string, body: string, origin = ORIGIN, id = "1") =>
  call(`/g/${id}`, {
    method: "POST", body,
    headers: { Cookie: who, Origin: origin, "Content-Type": "application/x-www-form-urlencoded" },
  });

const fields = async () => (await changeRows()).map((r) => JSON.parse(r.fields as string));
const snapshot = (overrides = {}) => sync({ guilds: [guild(overrides)], results: [] });
const OWNER = "9";
const ADMIN = "5";

describe("pages", () => {
  it("offers to log in when there is no session", async () => {
    const response = await get("");
    expect(response.status).toBe(200);
    expect(await response.text()).toContain('href="/app/contain/login"');
    expect((await get("/g/1")).status).toBe(303);
    const servers = await get("/servers");
    expect(servers.status).toBe(303);
    expect(servers.headers.get("Location")).toBe(BASE);
  });

  it("shows the front page to someone logged in, with a way into the dashboard", async () => {
    const text = await (await get("", await cookie(ADMIN))).text();
    expect(text).toContain("Compromised accounts, contained.");
    expect(text).toContain('href="/app/contain/servers"');
    expect(text).toContain("Open dashboard");
    expect(text).not.toContain("Log in with Discord");
  });

  it("goes straight to the settings when there is only one server", async () => {
    await sync({ guilds: [guild()], results: [] });
    const res = await get("/servers", await cookie(OWNER));
    expect(res.status).toBe(303);
    expect(res.headers.get("Location")).toBe(`${BASE}/g/1`);
  });

  it("sums up each server on the dashboard", async () => {
    await sync({ guilds: [guild(), guild({ id: "2", name: "Second" })], results: [] });
    const text = await (await get("/servers", await cookie(OWNER, ["1", "2"]))).text();
    expect(text).toContain("Spam detection");
    expect(text).toContain("Repeated kicks");
    expect(text).toContain('href="/app/contain/g/1"');
    expect(text).toContain("No changes yet");
  });

  it("says so when there is no server to show", async () => {
    const text = await (await get("/servers", await cookie(ADMIN, ["9"]))).text();
    expect(text).toContain("No servers to show");
  });

  it("lists only the servers you administer and Contain is in", async () => {
    await sync({ guilds: [guild(), guild({ id: "2", name: "Not yours" }), guild({ id: "3", name: "Also mine" })], results: [] });
    const text = await (await get("/servers", await cookie(ADMIN, ["1", "3"]))).text();
    expect(text).toContain("Test server");
    expect(text).not.toContain("Not yours");
  });

  it("gives an outsider 403 on get and post", async () => {
    await snapshot();
    const who = await cookie(ADMIN, ["2"]);
    expect((await get("/g/1", who)).status).toBe(403);
    expect((await post(who, form({ spam_channels: "5" }))).status).toBe(403);
    expect((await get("/g/2", who)).status).toBe(403); // admin there, but Contain is not
    expect(await changeRows()).toEqual([]);
  });

  it("refuses a post from another origin", async () => {
    await snapshot();
    const response = await post(await cookie(ADMIN), form({ spam_channels: "5" }), "https://evil.example");
    expect(response.status).toBe(403);
    expect(await changeRows()).toEqual([]);
  });

  it("saves only changed fields", async () => {
    await snapshot();
    const response = await post(await cookie(ADMIN), form({ spam_channels: "5", mod_log_channel_id: "77" }));
    expect(response.status).toBe(303);
    expect(response.headers.get("Location")).toBe(`${BASE}/g/1`);
    expect(await fields()).toEqual([{ spam_channels: 5, mod_log_channel_id: "77" }]);
  });

  it("queues nothing when nothing changed", async () => {
    await snapshot();
    await post(await cookie(ADMIN), form({ mod_watch: null, mod_action_limit: null, mod_window_seconds: null }));
    expect(await changeRows()).toEqual([]);
  });

  it("turns a switch off when the box is unchecked", async () => {
    const settings = { ...SETTINGS, kick_ban: true };
    await snapshot({ settings });
    await post(await cookie(ADMIN), form({ kick_ban: null }, settings));
    expect(await fields()).toEqual([{ kick_ban: false }]);
  });

  it("does not let an admin send owner fields", async () => {
    await snapshot();
    const who = await cookie(ADMIN);
    expect((await post(who, form({ mod_watch: "on" }))).status).toBe(403);
    expect((await post(who, form({ mod_action_limit: "9" }))).status).toBe(403);
    expect(await changeRows()).toEqual([]);
    await post(await cookie(OWNER), form({ mod_watch: "on" }));
    expect(await fields()).toEqual([{ mod_watch: true }]);
  });

  it("locks the watched fields for admins while mod watch is on", async () => {
    const settings = { ...SETTINGS, mod_watch: true };
    await snapshot({ settings });
    const who = await cookie(ADMIN);
    const page = await (await get("/g/1", who)).text();
    expect(page).toMatch(/name="spam_channels"[^>]*disabled/);
    expect(page).not.toMatch(/name="kick_limit"[^>]*disabled/);
    expect((await post(who, form({ spam_channels: "9" }, settings))).status).toBe(403);
    // A browser leaves disabled inputs out: that is not a change, and not "owner only" either.
    const body = form({ kick_limit: "4", spam_channels: null, spam_window_seconds: null, timeout_minutes: null,
      mod_watch: null, mod_action_limit: null, mod_window_seconds: null }, settings);
    expect((await post(who, body)).status).toBe(303);
    expect(await fields()).toEqual([{ kick_limit: 4 }]);
  });

  it("does not undo a change made after the form was loaded", async () => {
    await snapshot({ settings: { ...SETTINGS, spam_channels: 7 } });
    await post(await cookie(ADMIN), form({ kick_limit: "4" }));
    expect(await fields()).toEqual([{ kick_limit: 4 }]);
  });

  it("refuses values out of range", async () => {
    await snapshot();
    const who = await cookie(OWNER);
    const bad: [string, string][] = [["spam_channels", "1"], ["spam_channels", "11"], ["spam_channels", "3.5"],
      ["spam_channels", ""], ["timeout_minutes", "-1"], ["mod_log_channel_id", "88"], ["was", "nonsense"]];
    for (const [name, value] of bad) {
      expect((await post(who, form({ [name]: value }))).status, `${name}=${value}`).toBe(400);
    }
    expect(await changeRows()).toEqual([]);
  });

  it("stops after five pending changes", async () => {
    await snapshot();
    for (let i = 0; i < 5; i++) await addChange();
    expect((await post(await cookie(ADMIN), form({ kick_limit: "4" }))).status).toBe(429);
    expect(await changeRows()).toHaveLength(5);
  });

  it("never queues more than five, even when posts arrive at once", async () => {
    await snapshot();
    const who = await cookie(ADMIN);
    for (let i = 0; i < 4; i++) await addChange();
    const all = await Promise.all(Array.from({ length: 5 }, () => post(who, form({ kick_limit: "4" }))));
    expect(all.map((r) => r.status).sort()).toEqual([303, 429, 429, 429, 429]);
    expect(await changeRows()).toHaveLength(5);
  });

  it("refuses an oversized form", async () => {
    await snapshot();
    const response = await post(await cookie(ADMIN), form({ kick_limit: "4" }) + "&x=" + "a".repeat(20000));
    expect(response.status).toBe(413);
    expect(await changeRows()).toEqual([]);
  });

  it("shows what happened to each change, with the missing permissions", async () => {
    await snapshot({ missing: ["Ban Members"] });
    const id = await addChange();
    await sync({ guilds: [guild({ missing: ["Ban Members"] })], results: [{ id, status: "refused", text: "<b>no</b>" }] });
    await addChange();
    const page = await (await get("/g/1", await cookie(ADMIN))).text();
    expect(page).toContain("&lt;b&gt;no&lt;/b&gt;");
    expect(page).toContain("Waiting for Contain");
    expect(page).toContain("Ban Members");
  });

  it("names the alert channel in the recent changes", async () => {
    await snapshot();
    for (const id of ["77", "88", null]) {
      await env.DB.prepare("INSERT INTO changes (guild_id, actor_id, fields, status, text, created_at) VALUES ('1', '5', ?, 'applied', '', 1)")
        .bind(JSON.stringify({ mod_log_channel_id: id })).run();
    }
    const changes = (await (await get("/g/1", await cookie(ADMIN))).text()).split("Recent changes")[1];
    expect(changes).toContain(": #mod-log");
    expect(changes).toContain(": a channel that is no longer listed");
    expect(changes).toContain(": default channel");
    expect(changes).not.toMatch(/: (77|88|null)/);
  });

  it("escapes server and channel names", async () => {
    const evil = '"><script>alert(1)</script>';
    await sync({ guilds: [guild({ name: evil, channels: [{ id: "77", name: evil }] }), guild({ id: "2" })], results: [] });
    await env.DB.prepare("INSERT INTO changes (guild_id, actor_id, fields, status, text, created_at) VALUES ('1', '5', ?, 'applied', '', 1)")
      .bind(JSON.stringify({ mod_log_channel_id: "77" })).run();
    const who = await cookie(ADMIN, ["1", "2"]);
    for (const path of ["/servers", "/g/1"]) {
      const page = await (await get(path, who)).text();
      expect(page).not.toContain("<script>");
      expect(page).toContain("&quot;&gt;&lt;script&gt;");
    }
  });

  it("sets the security headers everywhere", async () => {
    for (const path of ["", "/privacy", "/style.css", "/nothing", "/login"]) {
      const headers = (await get(path)).headers;
      expect(headers.get("Content-Security-Policy"), path).toBe(
        "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
      expect(headers.get("Referrer-Policy")).toBe("same-origin");
      expect(headers.get("Cache-Control")).toBe("no-store");
      expect(headers.get("X-Content-Type-Options")).toBe("nosniff");
    }
    expect((await get("/style.css")).headers.get("Content-Type")).toContain("text/css");
    expect((await call("/", {})).status).toBe(200);
  });
});

describe("search engines", () => {
  it("get a description on the two public pages", async () => {
    for (const path of ["", "/privacy"]) {
      const body = await (await call(path)).text();
      expect(body).toMatch(/<meta name="description" content="[^"]{50,160}">/);
    }
  });
});
