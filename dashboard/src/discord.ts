import type { Env } from "./env";

const API = "https://discord.com/api/v10";
const ADMINISTRATOR = 8n;

export interface Account {
  userId: string;
  username: string;
  guildIds: string[];
  /** In Contain Support when this login ended. */
  inSupport: boolean;
}

/** Adding a member takes a bot token of the same application the user logged in to. Never fails the login. */
async function joinSupport(env: Env, userId: string, token: string, fetcher: typeof fetch): Promise<boolean> {
  if (!env.DISCORD_BOT_TOKEN) return false;
  try {
    const response = await fetcher(`${API}/guilds/${env.SUPPORT_GUILD_ID}/members/${userId}`, {
      method: "PUT",
      headers: { Authorization: `Bot ${env.DISCORD_BOT_TOKEN}`, "Content-Type": "application/json" },
      body: JSON.stringify({ access_token: token }),
      signal: AbortSignal.timeout(5000),
    });
    // 201: added. 204: already a member.
    if (!response.ok) console.warn("support join answered", response.status);
    return response.ok;
  } catch (error) {
    console.warn("support join failed", String(error));
    return false;
  }
}

/**
 * Use the code once to learn who this is and add them to Contain Support, then revoke:
 * no Discord token is ever stored. `added` is the user this browser already added,
 * so that someone who leaves the server is not pulled back in.
 */
export async function identify(env: Env, code: string, fetcher: typeof fetch, added: string | null): Promise<Account> {
  const client = `Basic ${btoa(`${env.DISCORD_CLIENT_ID}:${env.DISCORD_CLIENT_SECRET}`)}`;
  const form = (path: string, body: Record<string, string>) =>
    fetcher(`${API}${path}`, {
      method: "POST",
      headers: { Authorization: client, "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(body).toString(),
    });

  const exchange = await form("/oauth2/token", {
    grant_type: "authorization_code", code, redirect_uri: `${env.PUBLIC_URL}/callback`,
  });
  if (!exchange.ok) throw new Error(`token exchange answered ${exchange.status}`);
  const token = ((await exchange.json()) as { access_token: string }).access_token;

  try {
    const read = async <T>(path: string) => {
      const response = await fetcher(`${API}${path}`, { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) throw new Error(`${path} answered ${response.status}`);
      return (await response.json()) as T;
    };
    const user = await read<{ id: string; username: string }>("/users/@me");
    const guilds = await read<{ id: string; owner: boolean; permissions: string }[]>("/users/@me/guilds");
    const inSupport = added === user.id || guilds.some((g) => g.id === env.SUPPORT_GUILD_ID)
      || await joinSupport(env, user.id, token, fetcher);
    return {
      inSupport,
      userId: user.id,
      username: user.username,
      guildIds: guilds.filter((g) => g.owner || (BigInt(g.permissions) & ADMINISTRATOR) !== 0n).map((g) => g.id),
    };
  } finally {
    await form("/oauth2/token/revoke", { token, token_type_hint: "access_token" }).catch(() => undefined);
  }
}
