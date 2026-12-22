import type { Env } from "./env";

const API = "https://discord.com/api/v10";
const ADMINISTRATOR = 8n;

export interface Account {
  userId: string;
  username: string;
  guildIds: string[];
}

/** Use the code once to learn who this is, then revoke: no Discord token is ever stored. */
export async function identify(env: Env, code: string, fetcher: typeof fetch): Promise<Account> {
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
    return {
      userId: user.id,
      username: user.username,
      guildIds: guilds.filter((g) => g.owner || (BigInt(g.permissions) & ADMINISTRATOR) !== 0n).map((g) => g.id),
    };
  } finally {
    await form("/oauth2/token/revoke", { token, token_type_hint: "access_token" }).catch(() => undefined);
  }
}
