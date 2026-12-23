import path from "node:path";
import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    cloudflareTest(async () => ({
      wrangler: { configPath: "./wrangler.jsonc" },
      miniflare: {
        bindings: {
          TEST_MIGRATIONS: await readD1Migrations(path.join(import.meta.dirname, "migrations")),
          BOT_API_KEY: "test-bot-key-test-bot-key-test-bot-key",
          DISCORD_CLIENT_ID: "111",
          DISCORD_CLIENT_SECRET: "test-secret",
          DISCORD_BOT_TOKEN: "test-bot-token",
        },
      },
    })),
  ],
  test: { setupFiles: ["./test/setup.ts"] },
});
