import { describe, expect, it } from "vitest";
import { addChange, call, changeRows, env, guild, sync } from "./helpers";

const ids = async () => (await env.DB.prepare("SELECT id FROM guilds ORDER BY id").all()).results.map((r) => r.id);

describe("bot api", () => {
  it("rejects a sync without the key", async () => {
    for (const key of ["", "wrong", env.BOT_API_KEY + "x"]) {
      expect((await sync({ guilds: [], results: [] }, key)).status).toBe(401);
    }
    expect((await call("/api/sync", { method: "POST" })).status).toBe(401);
  });

  it("stores the snapshot and returns pending changes", async () => {
    const id = await addChange();
    const response = await sync({ guilds: [guild()], results: [] });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      changes: [{ id, guild_id: "1", actor_id: "5", fields: { spam_channels: 4 } }],
    });
    expect(await ids()).toEqual(["1"]);
  });

  it("drops servers missing from the snapshot, with their changes", async () => {
    await sync({ guilds: [guild(), guild({ id: "2" })], results: [] });
    await addChange(undefined, "2");
    await sync({ guilds: [guild()], results: [] });
    expect(await ids()).toEqual(["1"]);
    expect(await changeRows()).toEqual([]);
  });

  it("expires changes older than 600s", async () => {
    await addChange(Math.floor(Date.now() / 1000) - 601);
    const response = await sync({ guilds: [guild()], results: [] });
    expect(await response.json()).toEqual({ changes: [] });
    expect((await changeRows())[0].status).toBe("expired");
  });

  it("records results", async () => {
    const id = await addChange();
    await sync({ guilds: [guild()], results: [{ id, status: "refused", text: "No." }] });
    expect((await changeRows())[0]).toMatchObject({ status: "refused", text: "No." });
  });

  it("refuses a malformed body without touching anything", async () => {
    await sync({ guilds: [guild()], results: [] });
    for (const bad of ["not json", "null", { guilds: 1, results: [] }, { guilds: [{ id: 1 }], results: [] },
      { guilds: [], results: [{ id: "1", status: "applied", text: "" }] }]) {
      expect((await sync(bad)).status).toBe(400);
    }
    expect(await ids()).toEqual(["1"]);
  });
});
