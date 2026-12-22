import { createScheduledController } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import worker from "../src/index";
import { addChange, changeRows, env, guild, sync } from "./helpers";

const DAY = 86400;
const time = () => Math.floor(Date.now() / 1000);
const guildRows = async () =>
  (await env.DB.prepare("SELECT id, updated_at FROM guilds ORDER BY id").all<{ id: string; updated_at: number }>()).results;
const age = (seconds: number) => env.DB.prepare("UPDATE guilds SET updated_at = ?").bind(time() - seconds).run();
const push = (guilds: unknown[], unavailable?: string[]) => sync({ guilds, results: [], unavailable });

describe("servers the bot cannot see for a moment", () => {
  it("keeps their snapshot and changes", async () => {
    await push([guild(), guild({ id: "2" })]);
    await addChange(time(), "2");
    expect((await push([guild()], ["2"])).status).toBe(200);
    expect((await guildRows()).map((r) => r.id)).toEqual(["1", "2"]);
    expect(await changeRows()).toHaveLength(1);
  });

  it("rejects an unavailable list that is not IDs", async () => {
    expect((await push([guild()], ["nope"])).status).toBe(400);
  });
});

describe("writes and retention", () => {
  it("rewrites a row only when it changed or once a day", async () => {
    await push([guild()]);
    await age(3600);
    const [before] = await guildRows();
    await push([guild()]);
    expect(await guildRows()).toEqual([before]);
    await push([guild({ name: "Renamed" })]);
    expect((await guildRows())[0].updated_at).toBeGreaterThan(before.updated_at);
    await age(2 * DAY);
    await push([guild({ name: "Renamed" })]);
    expect((await guildRows())[0].updated_at).toBeGreaterThan(time() - 60);
  });

  it("purges on a schedule, even if the bot stops syncing", async () => {
    await push([guild()]);
    await age(31 * DAY);
    await addChange(time() - 31 * DAY);
    await env.DB.prepare("INSERT INTO sessions VALUES ('x', '5', 'u', '[]', ?)").bind(time() - 1).run();
    await worker.scheduled(createScheduledController(), env);
    expect(await guildRows()).toEqual([]);
    expect(await changeRows()).toEqual([]);
    expect((await env.DB.prepare("SELECT * FROM sessions").all()).results).toEqual([]);
  });
});
