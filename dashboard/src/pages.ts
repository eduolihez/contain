import { sameOrigin, session, type Session } from "./auth";
import { addChange, getGuild, listGuilds, recentChanges, type Change, type Guild } from "./db";
import type { Env } from "./env";
import { CHANNEL, LABELS, LIMITS, ownerOnly, parse, SWITCHES } from "./forms";
import { html, Html } from "./html";

const ROOT = "/app/contain";
const MAX_PENDING = 5;
// The real form is well under 2 KB.
const MAX_FORM_BYTES = 16 * 1024;

const SECTIONS: [string, string[]][] = [
  ["Spam detection", ["spam_channels", "spam_window_seconds", "timeout_minutes"]],
  ["Alerts", [CHANNEL]],
  ["Repeated kicks", ["kick_ban", "kick_limit", "kick_window_minutes"]],
  ["Hacked moderator accounts", ["mod_watch", "mod_action_limit", "mod_window_seconds"]],
];

function page(title: string, content: Html, user?: Session | null, status = 200, description?: string): Response {
  const account = user && html`<form method="post" action="${ROOT}/logout">
    <span>${user.username}</span> <button class="quiet">Log out</button></form>`;
  const document = html`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
${description && html`<meta name="description" content="${description}">`}
<title>${title} · Contain</title><link rel="stylesheet" href="${ROOT}/style.css"></head>
<body>
<header><a href="${ROOT}">Contain</a>${account}</header>
<main><h1>${title}</h1>${content}</main>
<footer><a href="${ROOT}/privacy">Privacy</a></footer>
</body></html>`;
  return new Response(document.value, { status, headers: { "Content-Type": "text/html; charset=utf-8" } });
}

const message = (title: string, text: string, status: number, user?: Session | null) =>
  page(title, html`<p>${text}</p><p><a href="${ROOT}">Back to your servers</a></p>`, user, status);

export async function home(request: Request, env: Env): Promise<Response> {
  const user = await session(request, env);
  if (!user) {
    return page("Settings panel", html`<p>Change how Contain protects the Discord servers you own or administer.</p>
      <p><a class="button" href="${ROOT}/login">Log in with Discord</a></p>`, null, 200,
      "Settings panel for Contain, the Discord bot that stops scam waves from hacked accounts.");
  }
  const guilds = await listGuilds(env, user.guildIds);
  const list = guilds.length
    ? html`<ul>${guilds.map((g) => html`<li><a href="${ROOT}/g/${g.id}">${g.name}</a></li>`)}</ul>`
    : html`<p>Contain is not in any server you administer. Add it first, then log in again.</p>`;
  return page("Your servers", list, user);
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
  if (SWITCHES.includes(name)) {
    return html`<label class="switch"><input type="checkbox" name="${name}"${value === true && html` checked`}${disabled}> ${LABELS[name]}</label>`;
  }
  if (name === CHANNEL) {
    const known = guild.channels.some((c) => c.id === value);
    return html`<label>${LABELS[name]}<select name="${name}"${disabled}>
      ${!known && html`<option value="" selected>${value ? "A channel I can't write in" : "Default channel, if there is one"}</option>`}
      ${guild.channels.map((c) => html`<option value="${c.id}"${c.id === value && html` selected`}>#${c.name}</option>`)}
    </select></label>`;
  }
  const [low, high] = LIMITS[name];
  return html`<label>${LABELS[name]}<input type="number" name="${name}" min="${low}" max="${high}" step="1" required value="${value}"${disabled}></label>`;
}

function outcome(change: Change): Html {
  const what = Object.entries(change.fields).map(([k, v]) => `${LABELS[k] ?? k}: ${v === true ? "on" : v === false ? "off" : v}`);
  const state = { pending: "Waiting for Contain", applied: "Saved", refused: "Refused", expired: "Contain did not answer" };
  return html`<li class="${change.status}"><strong>${state[change.status]}</strong> <span>${what.join(", ")}</span>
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
    ${guild.missing.length > 0 && html`<p class="warning">Contain is missing permissions here: ${guild.missing.join(", ")}.</p>`}
    ${changes.some((c) => c.status === "pending") && html`<p>Contain picks changes up within half a minute. <a href="${ROOT}/g/${id}">Reload</a></p>`}
    ${!isOwner && html`<p>Greyed out settings can only be changed by the server owner.</p>`}
    <form method="post" action="${ROOT}/g/${id}">
      <input type="hidden" name="was" value="${JSON.stringify(guild.settings)}">
      ${SECTIONS.map(([title, names]) => html`<fieldset><legend>${title}</legend>${names.map((n) => field(n, guild, isOwner))}</fieldset>`)}
      <button>Save</button>
    </form>
    ${changes.length > 0 && html`<h2>Recent changes</h2><ul class="changes">${changes.map(outcome)}</ul>`}`;
  return page(guild.name, content, user);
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
  return page("Privacy", html`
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
    <p>Open an issue at <a href="https://github.com/eduolihez/contain/issues">github.com/eduolihez/contain</a>.</p>`, null, 200,
    "What the Contain settings panel stores about you and your Discord server, and for how long.");
}
