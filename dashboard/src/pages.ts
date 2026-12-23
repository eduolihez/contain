import { sameOrigin, session, type Session } from "./auth";
import { addChange, getGuild, listGuilds, recentChanges, type Change, type Guild } from "./db";
import type { Env } from "./env";
import { CHANNEL, LABELS, LIMITS, ownerOnly, parse, SWITCHES } from "./forms";
import { html, Html } from "./html";
import { landing } from "./landing";
import { mark, page, ROOT, SUPPORT } from "./layout";
import { chip, tile } from "./ui";

const MAX_PENDING = 5;
// The real form is well under 2 KB.
const MAX_FORM_BYTES = 16 * 1024;

const count = (n: number, unit: string) => `${n} ${unit}${n === 1 ? "" : "s"}`;

/** Seconds as a person would say them. A single day stays "24 hours". */
export function duration(seconds: number): string {
  if (seconds % 86400 === 0 && seconds > 86400) return count(seconds / 86400, "day");
  if (seconds % 3600 === 0) return count(seconds / 3600, "hour");
  if (seconds % 60 === 0) return count(seconds / 60, "minute");
  return count(seconds, "second");
}

const UNITS: Record<string, string> = {
  spam_channels: "channels", spam_window_seconds: "seconds", timeout_minutes: "minutes",
  kick_limit: "kicks", kick_window_minutes: "minutes", mod_action_limit: "actions", mod_window_seconds: "seconds",
};

interface Section {
  id: string;
  title: string;
  names: string[];
  /** What the settings add up to right now. */
  summary: (guild: Guild) => string;
  /** Protections say whether they are on; alerts are not one. */
  on?: (guild: Guild) => boolean;
}

const SECTIONS: Section[] = [
  {
    id: "spam", title: "Spam detection", names: ["spam_channels", "spam_window_seconds", "timeout_minutes"],
    on: () => true,
    summary: ({ settings: s }) =>
      `The same message in ${s.spam_channels} channels within ${duration(Number(s.spam_window_seconds))} gets a timeout of ${duration(Number(s.timeout_minutes) * 60)}.`,
  },
  {
    id: "alerts", title: "Alerts", names: [CHANNEL],
    summary: ({ settings, channels }) => {
      const id = settings[CHANNEL];
      const name = channels.find((c) => c.id === id)?.name;
      if (name) return `Alerts go to #${name}.`;
      return id ? "Alerts point to a channel Contain can't write in." : "Alerts go to the default channel, if there is one.";
    },
  },
  {
    id: "kicks", title: "Repeated kicks", names: ["kick_ban", "kick_limit", "kick_window_minutes"],
    on: ({ settings }) => settings.kick_ban === true,
    summary: ({ settings: s }) => s.kick_ban
      ? `${s.kick_limit} kicks within ${duration(Number(s.kick_window_minutes) * 60)} end in a ban.`
      : "Off. Kicks never turn into a ban.",
  },
  {
    id: "moderators", title: "Hacked moderator accounts", names: ["mod_watch", "mod_action_limit", "mod_window_seconds"],
    on: ({ settings }) => settings.mod_watch === true,
    summary: ({ settings: s }) => s.mod_watch
      ? `A moderator who reaches ${s.mod_action_limit} bans, kicks or deletions within ${duration(Number(s.mod_window_seconds))} gets locked.`
      : "Off. Moderator accounts are not watched.",
  },
];

const back = html`<p><a class="button quiet" href="${ROOT}/servers">Back to your servers</a></p>`;

const message = (title: string, text: string, status: number, user?: Session | null) =>
  page(title, html`<div class="card"><p>${text}</p>${back}</div>`, { user, status });

export async function home(request: Request, env: Env): Promise<Response> {
  return landing(await session(request, env));
}

const monogram = (name: string) => html`<span class="monogram" aria-hidden="true">${Array.from(name)[0]}</span>`;

const overview = (guild: Guild, link?: string) => html`<ul class="tiles">${SECTIONS.map(({ id, title, summary, on }) =>
  tile(title, summary(guild), on?.(guild), link && `${link}#${id}`))}</ul>`;

async function serverCard(env: Env, guild: Guild): Promise<Html> {
  const [last] = await recentChanges(env, guild.id);
  const url = `${ROOT}/g/${guild.id}`;
  return html`<li class="server-card">
    <div class="server-head">${monogram(guild.name)}<h2>${guild.name}</h2><a class="button" href="${url}">Manage</a></div>
    ${guild.missing.length > 0 && html`<p class="banner warning">Contain is missing permissions here: ${guild.missing.join(", ")}.</p>`}
    ${overview(guild, url)}
    <div class="last"><h3>Last change</h3>${last ? html`<ul class="changes">${outcome(last, guild)}</ul>` : html`<p>No changes yet.</p>`}</div></li>`;
}

export async function servers(request: Request, env: Env): Promise<Response> {
  const user = await session(request, env);
  if (!user) return Response.redirect(env.PUBLIC_URL, 303);
  const guilds = await listGuilds(env, user.guildIds);
  // A list of one has nothing to choose from.
  if (guilds.length === 1) return Response.redirect(`${env.PUBLIC_URL}/g/${guilds[0].id}`, 303);
  const content = guilds.length
    ? html`<ul class="servers">${await Promise.all(guilds.map((g) => serverCard(env, g)))}</ul>`
    : html`<div class="card empty">${mark}<h2>No servers to show</h2>
      <p>Contain is not in any server you own or administer. It is still in early development and invites are closed.</p>
      <p><a class="button" href="${SUPPORT}">Ask in the support server</a></p></div>`;
  return page("Your servers", content, { user, layout: "app", current: "servers" });
}

/** The server and whether the visitor owns it, or null when it is none of their business. */
async function access(env: Env, user: Session, id: string) {
  const guild = user.guildIds.includes(id) ? await getGuild(env, id) : null;
  return guild && { guild, isOwner: guild.owner_id === user.userId };
}

const forbidden = (user: Session) =>
  message("No access", "You don't administer that server, or Contain is not in it.", 403, user);

function field(name: string, guild: Guild, isOwner: boolean): Html {
  const value = guild.settings[name];
  const locked = !isOwner && ownerOnly(name, guild.settings);
  const disabled = locked && html` disabled`;
  const lock = locked && html` <span class="lock">Owner only</span>`;
  if (SWITCHES.includes(name)) {
    return html`<label class="switch"><input type="checkbox" role="switch" name="${name}"${value === true && html` checked`}${disabled}> <span>${LABELS[name]}${lock}</span></label>`;
  }
  if (name === CHANNEL) {
    const known = guild.channels.some((c) => c.id === value);
    return html`<label class="field wide"><span>${LABELS[name]}${lock}</span><select name="${name}"${disabled}>
      ${!known && html`<option value="" selected>${value ? "A channel I can't write in" : "Default channel, if there is one"}</option>`}
      ${guild.channels.map((c) => html`<option value="${c.id}"${c.id === value && html` selected`}>#${c.name}</option>`)}
    </select></label>`;
  }
  const [low, high] = LIMITS[name];
  return html`<div class="field"><label for="${name}">${LABELS[name]}${lock}</label>
    <input type="number" id="${name}" name="${name}" min="${low}" max="${high}" step="1" required value="${value}" aria-describedby="${name}-range"${disabled}>
    <small id="${name}-range">${low} to ${high} ${UNITS[name]}</small></div>`;
}

function changeValue(key: string, value: unknown, { channels }: Guild) {
  if (key !== CHANNEL) return value === true ? "on" : value === false ? "off" : value;
  if (!value) return "default channel";
  const name = channels.find((c) => c.id === value)?.name;
  return name ? `#${name}` : "a channel that is no longer listed";
}

function outcome(change: Change, guild: Guild): Html {
  const what = Object.entries(change.fields).map(([k, v]) => `${LABELS[k] ?? k}: ${changeValue(k, v, guild)}`);
  const state = { pending: "Waiting for Contain", applied: "Saved", refused: "Refused", expired: "Contain did not answer" };
  return html`<li class="${change.status}"><strong class="badge">${state[change.status]}</strong> <span>${what.join(", ")}</span>
    ${change.status === "refused" && html`<p class="reason">${change.text}</p>`}</li>`;
}

export async function server(request: Request, env: Env, id: string): Promise<Response> {
  const user = await session(request, env);
  if (!user) return Response.redirect(env.PUBLIC_URL, 303);
  const found = await access(env, user, id);
  if (!found) return forbidden(user);
  const { guild, isOwner } = found;
  const changes = await recentChanges(env, id);
  const content = html`<div class="shell">
    <div class="side">
      <div class="server-head">${monogram(guild.name)}<h1>${guild.name}</h1></div>
      <nav class="jump" aria-label="Settings">${SECTIONS.map(({ id, title }) => html`<a href="#${id}">${title}</a>`)}</nav>
    </div>
    <div class="panel">
      ${guild.missing.length > 0 && html`<p class="banner warning">Contain is missing permissions here: ${guild.missing.join(", ")}.</p>`}
      ${changes.some((c) => c.status === "pending") && html`<p class="banner">Contain picks changes up within half a minute. Until then you still see the old values. <a href="${ROOT}/g/${id}">Reload</a></p>`}
      ${!isOwner && html`<p class="banner">Settings marked "Owner only" can only be changed by the server owner.</p>`}
      <div class="columns">
      <form class="settings" method="post" action="${ROOT}/g/${id}">
        <input type="hidden" name="was" value="${JSON.stringify(guild.settings)}">
        ${SECTIONS.map(({ id, title, names, summary, on }) => html`<fieldset class="card" id="${id}"><legend>${title}</legend>
          ${on && html`<p>${chip(on(guild))}</p>`}
          <p class="rule">${summary(guild)}</p><div class="fields">${names.map((n) => field(n, guild, isOwner))}</div></fieldset>`)}
        <div class="savebar"><button>Save</button></div>
      </form>
      ${changes.length > 0 && html`<aside><h2>Recent changes</h2><ul class="changes">${changes.map((change) => outcome(change, guild))}</ul></aside>`}
      </div>
    </div></div>`;
  return page(guild.name, content, { user, layout: "server", head: html`` });
}

/** The request body as text, or null once it passes MAX_FORM_BYTES. Content-Length can be absent or wrong. */
async function readForm(request: Request): Promise<string | null> {
  const decoder = new TextDecoder();
  let size = 0;
  let text = "";
  for await (const chunk of request.body ?? []) {
    size += chunk.byteLength;
    if (size > MAX_FORM_BYTES) return null;
    text += decoder.decode(chunk, { stream: true });
  }
  return text + decoder.decode();
}

export async function save(request: Request, env: Env, id: string): Promise<Response> {
  if (!sameOrigin(request, env)) return new Response("Forbidden", { status: 403 });
  const user = await session(request, env);
  if (!user) return Response.redirect(env.PUBLIC_URL, 303);
  const found = await access(env, user, id);
  if (!found) return forbidden(user);
  const body = await readForm(request);
  if (body === null) return message("Not saved", "That form is too large.", 413, user);
  const parsed = parse(new URLSearchParams(body), found.guild, found.isOwner);
  if ("error" in parsed) return message("Not saved", parsed.error, parsed.status, user);
  if (Object.keys(parsed.fields).length > 0) {
    if (!(await addChange(env, id, user.userId, parsed.fields, MAX_PENDING))) {
      return message("Not saved", "Contain still has changes waiting. Try again in a minute.", 429, user);
    }
  }
  return Response.redirect(`${env.PUBLIC_URL}/g/${id}`, 303);
}

export function privacy(): Response {
  return page("Privacy", html`<div class="card prose">
    <p>This panel changes the settings of the Contain Discord bot. It keeps as little as it can.</p>
    <h2>Logging in</h2>
    <p>Discord tells the panel your user ID, your username and which servers you own or administer.
    The panel keeps those for your session, which lasts one hour, and remembers you with a cookie.
    It uses Discord's access token during the login, then revokes it and never stores it. There are
    no tracking cookies and no analytics.</p>
    <h2>Joining Contain Support</h2>
    <p>Logging in also adds you to Contain Support, the project's Discord server. That is why Discord
    asks you to let the panel join servers for you. It is only used for that one server, and you can
    leave it whenever you want. A second cookie with your user ID remembers for a year that this was
    done, so logging in again from the same browser does not add you back.</p>
    <h2>What is stored</h2>
    <p>For each server Contain is in: its name, its owner's ID, its settings, the names of the channels
    Contain can write in and the permissions it is missing. This is deleted when the bot leaves.</p>
    <p>For each change you save: your user ID, the new values and the result, for 30 days.</p>
    <p>The panel runs on Cloudflare, which processes your IP address to serve the pages and to limit
    repeated logins.</p>
    <h2>Questions</h2>
    <p>Ask in <a href="${SUPPORT}">Contain Support</a>, or open an issue at <a href="https://github.com/eduolihez/contain/issues">github.com/eduolihez/contain</a>.</p></div>`, {
    description: "What the Contain settings panel stores about you and your Discord server, and for how long.", canonical: "/privacy" });
}
