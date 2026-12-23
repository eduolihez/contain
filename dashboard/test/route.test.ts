import { expect, it } from "vitest";
import { handle } from "../src/index";
import { env } from "./helpers";

const status = async (path: string) => (await handle(new Request("https://eduolihez.com" + path), env)).status;

it("serves the home page with a query string and ignores look-alike paths", async () => {
  expect(await status("/app/contain?utm=1")).toBe(200);
  expect(await status("/app/containlogin")).toBe(404);
  expect(await status("/app/contain-x")).toBe(404);
});
