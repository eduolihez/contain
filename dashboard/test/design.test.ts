import { describe, expect, it } from "vitest";
import { hex, sha256 } from "../src/crypto";
import { duration } from "../src/pages";
import { SETTINGS, call, env, guild, sync } from "./helpers";

async function get(path: string, userId: string) {
  const token = `design-${userId}`;
  await env.DB.prepare("INSERT OR REPLACE INTO sessions VALUES (?, ?, 'edu', ?, ?)")
    .bind(hex(await sha256(token)), userId, JSON.stringify(["1"]), Math.floor(Date.now() / 1000) + 60).run();
  return (await call(path, { headers: { Cookie: `__Secure-contain=${token}` } })).text();
}

describe("durations", () => {
  it("reads like a person would say them", () => {
    expect([duration(60), duration(90), duration(3600), duration(86400), duration(172800), duration(1)])
      .toEqual(["1 minute", "90 seconds", "1 hour", "24 hours", "2 days", "1 second"]);
  });
});

describe("design", () => {
  it("tells a visitor what Contain does before asking them to log in", async () => {
    const page = await (await call("")).text();
    expect(page).toContain("<h1>Compromised accounts, contained.</h1>");
    expect(page).toContain("<svg");
    expect(page).not.toContain("style=");
  });

  it("sums up each rule with the values in force", async () => {
    await sync({ guilds: [guild({ settings: { ...SETTINGS, kick_ban: true, mod_log_channel_id: "77" } })], results: [] });
    const page = await get("/g/1", "9");
    expect(page).toContain("The same message in 3 channels within 1 minute gets a timeout of 1 hour.");
    expect(page).toContain("3 kicks within 24 hours end in a ban.");
    expect(page).toContain("Alerts go to #mod-log.");
    expect(page).toContain("Off. Moderator accounts are not watched.");
    expect(page).not.toContain("Owner only");
  });

  it("marks what only the owner can change", async () => {
    await sync({ guilds: [guild()], results: [] });
    expect(await get("/g/1", "5")).toContain("Owner only");
  });
});

describe("landing page", () => {
  it("says next to the login that it also joins the support server", async () => {
    const page = await (await call("")).text();
    expect(page.match(/also adds you to (the )?Contain Support/g)!.length).toBeGreaterThanOrEqual(2);
    expect(page).toContain('href="https://discord.gg/Wc3EDyRvvM"');
  });

  it("is honest that invites are closed", async () => {
    const page = await (await call("")).text();
    expect(page).not.toContain("Add to Discord");
    expect(page).toContain("Invites are not open yet");
  });

  it("describes itself to search engines and link previews", async () => {
    const page = await (await call("")).text();
    expect(page).toContain('<link rel="canonical" href="https://eduolihez.com/app/contain">');
    expect(page).toContain('property="og:title"');
    expect(page).toMatch(/<title>[^<]*Discord[^<]*<\/title>/);
  });

  it("tells the privacy page reader about the join", async () => {
    expect(await (await call("/privacy")).text()).toContain("Contain Support");
  });
});

describe("server page", () => {
  it("shows which protections are on and links to each section", async () => {
    await sync({ guilds: [guild({ settings: { ...SETTINGS, kick_ban: true } })], results: [] });
    const page = await get("/g/1", "9");
    for (const id of ["spam", "alerts", "kicks", "moderators"]) {
      expect(page).toContain(`href="#${id}"`);
      expect(page).toContain(`id="${id}"`);
    }
    expect(page.match(/class="state on"/g)).toHaveLength(2);
    expect(page.match(/class="state off"/g)).toHaveLength(1);
  });
});

