import { sameOrigin, session, type Session } from "./auth";
import { addChange, getGuild, listGuilds, recentChanges, type Change, type Guild } from "./db";
import type { Env } from "./env";
import { CHANNEL, LABELS, LIMITS, ownerOnly, parse, SWITCHES } from "./forms";
import { html, Html } from "./html";

const ROOT = "/app/contain";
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

/** Each card: its title, its settings and what they add up to right now. */
const SECTIONS: [string, string[], (guild: Guild) => string][] = [
  ["Spam detection", ["spam_channels", "spam_window_seconds", "timeout_minutes"], ({ settings: s }) =>
    `The same message in ${s.spam_channels} channels within ${duration(Number(s.spam_window_seconds))} gets a timeout of ${duration(Number(s.timeout_minutes) * 60)}.`],
  ["Alerts", [CHANNEL], ({ settings, channels }) => {
    const id = settings[CHANNEL];
    const name = channels.find((c) => c.id === id)?.name;
    if (name) return `Alerts go to #${name}.`;
    return id ? "Alerts point to a channel Contain can't write in." : "Alerts go to the default channel, if there is one.";
  }],
  ["Repeated kicks", ["kick_ban", "kick_limit", "kick_window_minutes"], ({ settings: s }) =>
    s.kick_ban
      ? `${s.kick_limit} kicks within ${duration(Number(s.kick_window_minutes) * 60)} end in a ban.`
      : "Off. Kicks never turn into a ban."],
  ["Hacked moderator accounts", ["mod_watch", "mod_action_limit", "mod_window_seconds"], ({ settings: s }) =>
    s.mod_watch
      ? `A moderator who reaches ${s.mod_action_limit} bans, kicks or deletions within ${duration(Number(s.mod_window_seconds))} gets locked.`
      : "Off. Moderator accounts are not watched."],
];

/** The logo: an open ring around what it holds. */
const mark = html`<svg class="mark" viewBox="120 120 272 272" aria-hidden="true" focusable="false"><path d="M337.75 182.4 A110 110 0 1 0 337.75 329.6" fill="none" stroke="currentColor" stroke-width="52"/><circle cx="256" cy="256" r="27" fill="currentColor"/></svg>`;

interface Layout {
  user?: Session | null;
  status?: number;
  description?: string;
  /** Replaces the plain heading. */
  head?: Html;
  /** Extra class on <body>. */
  layout?: string;
}

function page(title: string, content: Html, { user, status = 200, description, head, layout }: Layout = {}): Response {
  const account = user && html`<form class="account" method="post" action="${ROOT}/logout">
    <span>${user.username}</span> <button class="quiet">Log out</button></form>`;
  const document = html`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
${description && html`<meta name="description" content="${description}">`}
<title>${title} · Contain</title><link rel="stylesheet" href="${ROOT}/style.css"></head>
<body${layout && html` class="${layout}"`}>
<header><a class="brand" href="${ROOT}">${mark}<span>Contain</span></a>${account}</header>
<main>${head ?? html`<h1>${title}</h1>`}${content}</main>
<footer><span>Contain, incident response for Discord servers.</span>
<a href="${ROOT}/privacy">Privacy</a> <a href="https://github.com/eduolihez/contain">Source code</a></footer>
</body></html>`;
  return new Response(document.value, { status, headers: { "Content-Type": "text/html; charset=utf-8" } });
}

const back = html`<p><a class="button quiet" href="${ROOT}">Back to your servers</a></p>`;

const message = (title: string, text: string, status: number, user?: Session | null) =>
  page(title, html`<div class="card"><p>${text}</p>${back}</div>`, { user, status });

const FEATURES: [string, string][] = [
  ["Spam from hacked accounts", "The same message across several channels, or a known scam link: Contain times the account out, deletes the messages and sends its owner recovery steps."],
  ["Repeat offenders", "Turn it on and an account that keeps getting kicked in a short period is banned."],
  ["Hacked moderators", "Turn it on and a moderator account that starts banning, kicking or deleting in bulk gets locked."],
];

export async function home(request: Request, env: Env): Promise<Response> {
  const user = await session(request, env);
  if (!user) {
    return page("Settings panel", html`
      <ul class="features">${FEATURES.map(([title, text]) => html`<li class="card"><h2>${title}</h2><p>${text}</p></li>`)}</ul>`, {
      layout: "landing",
      description: "Settings panel for Contain, the Discord bot that stops scam waves from hacked accounts.",
      head: html`<div class="hero">${mark}<p class="eyebrow">Incident response for Discord</p>
        <h1>Compromised accounts, contained.</h1>
        <p class="lead">Change how Contain protects the Discord servers you own or administer.</p>
        <p><a class="button discord" href="${ROOT}/login">Log in with Discord</a></p></div>`,
    });
  }
  const guilds = await listGuilds(env, user.guildIds);
  const list = guilds.length
    ? html`<ul class="servers">${guilds.map((g) => html`<li><a class="card" href="${ROOT}/g/${g.id}"><span class="monogram" aria-hidden="true">${Array.from(g.name)[0]}</span><span>${g.name}</span></a></li>`)}</ul>`
    : html`<div class="card"><p>Contain is not in any server you administer. Add it first, then log in again.</p></div>`;
  return page("Your servers", list, { user });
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

function outcome(change: Change): Html {
  const what = Object.entries(change.fields).map(([k, v]) => `${LABELS[k] ?? k}: ${v === true ? "on" : v === false ? "off" : v}`);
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
  const content = html`
    ${guild.missing.length > 0 && html`<p class="banner warning">Contain is missing permissions here: ${guild.missing.join(", ")}.</p>`}
    ${changes.some((c) => c.status === "pending") && html`<p class="banner">Contain picks changes up within half a minute. Until then you still see the old values. <a href="${ROOT}/g/${id}">Reload</a></p>`}
    ${!isOwner && html`<p class="banner">Settings marked "Owner only" can only be changed by the server owner.</p>`}
    <div class="columns">
    <form class="settings" method="post" action="${ROOT}/g/${id}">
      <input type="hidden" name="was" value="${JSON.stringify(guild.settings)}">
      ${SECTIONS.map(([title, names, summary]) => html`<fieldset class="card"><legend>${title}</legend><p class="rule">${summary(guild)}</p><div class="fields">${names.map((n) => field(n, guild, isOwner))}</div></fieldset>`)}
      <div class="savebar"><button>Save</button></div>
    </form>
    ${changes.length > 0 && html`<aside><h2>Recent changes</h2><ul class="changes">${changes.map(outcome)}</ul></aside>`}
    </div>`;
  return page(guild.name, content, { user, layout: "server", head: html`<p class="crumb"><a href="${ROOT}">Your servers</a></p><h1>${guild.name}</h1>` });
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
    The panel keeps those for your session, which lasts one hour, and remembers you with one cookie.
    It uses Discord's access token once, then revokes it and never stores it. There are no tracking
    cookies and no analytics.</p>
    <h2>What is stored</h2>
    <p>For each server Contain is in: its name, its owner's ID, its settings, the names of the channels
    Contain can write in and the permissions it is missing. This is deleted when the bot leaves.</p>
    <p>For each change you save: your user ID, the new values and the result, for 30 days.</p>
    <p>The panel runs on Cloudflare, which processes your IP address to serve the pages and to limit
    repeated logins.</p>
    <h2>Questions</h2>
    <p>Open an issue at <a href="https://github.com/eduolihez/contain/issues">github.com/eduolihez/contain</a>.</p></div>`, {
    description: "What the Contain settings panel stores about you and your Discord server, and for how long." });
}
