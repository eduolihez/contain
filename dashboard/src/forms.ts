import type { Guild, Settings } from "./db";
import rules from "./limits.json";

export const LIMITS = rules.limits as unknown as Record<string, [number, number]>;
export const SWITCHES: string[] = rules.switches;
export const CHANNEL = "mod_log_channel_id";

/** Whether only the server owner may change this setting, as things stand now. */
export const ownerOnly = (name: string, settings: Settings) =>
  rules.owner.includes(name) || (settings.mod_watch === true && rules.watched.includes(name));

export type Parsed = { fields: Settings } | { error: string; status: 400 | 403 };

const invalid = (error: string): Parsed => ({ error, status: 400 });

/**
 * What the person changed: the submitted values that differ from the ones the form was
 * rendered with. A browser leaves out disabled inputs and unchecked boxes.
 */
export function parse(body: URLSearchParams, guild: Guild, isOwner: boolean): Parsed {
  let was: Settings;
  try {
    was = JSON.parse(body.get("was") ?? "") as Settings;
  } catch {
    return invalid("The form was incomplete. Reload the page and try again.");
  }
  if (typeof was !== "object" || was === null) return invalid("The form was incomplete. Reload the page.");

  const fields: Settings = {};
  for (const [name, [low, high]] of Object.entries(LIMITS)) {
    const raw = body.get(name);
    if (raw === null || raw === String(was[name])) continue;
    const value = Number(raw);
    if (!/^\d+$/.test(raw) || value < low || value > high) {
      return invalid(`${LABELS[name]} has to be a whole number from ${low} to ${high}.`);
    }
    fields[name] = value;
  }
  for (const name of SWITCHES) {
    if (!body.has(name) && !isOwner && ownerOnly(name, guild.settings)) continue;
    const value = body.has(name);
    if (value !== was[name]) fields[name] = value;
  }
  const channel = body.get(CHANNEL);
  if (channel && channel !== was[CHANNEL]) {
    if (!guild.channels.some((c) => c.id === channel)) return invalid("I can't write in that channel.");
    fields[CHANNEL] = channel;
  }
  if (!isOwner && Object.keys(fields).some((name) => ownerOnly(name, guild.settings))) {
    return { error: "Only the server owner can change that setting.", status: 403 };
  }
  return { fields };
}

export const LABELS: Record<string, string> = {
  spam_channels: "Same message in this many channels",
  spam_window_seconds: "Within this many seconds",
  timeout_minutes: "Timeout (minutes)",
  [CHANNEL]: "Channel for moderator alerts",
  kick_ban: "Ban after repeated kicks",
  kick_limit: "Ban at this many kicks",
  kick_window_minutes: "Within this many minutes",
  mod_watch: "Lock moderator accounts that look hacked",
  mod_action_limit: "Lock at this many bans, kicks or deletions",
  mod_window_seconds: "Within this many seconds",
};
