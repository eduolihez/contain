import type { Session } from "./auth";
import { html, Html } from "./html";

export const ROOT = "/app/contain";
export const SITE = "https://eduolihez.com/app/contain";
export const SUPPORT = "https://discord.gg/Wc3EDyRvvM";
export const SOURCE = "https://github.com/eduolihez/contain";

/** The logo: an open ring around what it holds. */
export const mark = html`<svg class="mark" viewBox="120 120 272 272" aria-hidden="true" focusable="false"><path d="M337.75 182.4 A110 110 0 1 0 337.75 329.6" fill="none" stroke="currentColor" stroke-width="52"/><circle cx="256" cy="256" r="27" fill="currentColor"/></svg>`;

export interface Layout {
  user?: Session | null;
  status?: number;
  description?: string;
  /** Path under the panel, for public pages that search engines should index. */
  canonical?: string;
  /** Replaces the plain heading. */
  head?: Html;
  /** Extra class on <body>. */
  current?: "servers";
  layout?: string;
}

const meta = (title: string, description: string, url: string) => html`<link rel="canonical" href="${url}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Contain">
<meta property="og:title" content="${title}"><meta property="og:description" content="${description}">
<meta property="og:url" content="${url}">`;

export function page(title: string, content: Html, options: Layout = {}): Response {
  const { user, current, status = 200, description, canonical, head, layout } = options;
  const landing = layout === "landing";
  const full = `${title} · Contain`;
  const account = user
    ? html`<form class="account" method="post" action="${ROOT}/logout">
      <span>${user.username}</span> <button class="quiet">Log out</button></form>`
    : html`<a class="button small" href="${ROOT}/login">Log in</a>`;
  const document = html`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
${description && html`<meta name="description" content="${description}">`}
${description && canonical !== undefined && meta(full, description, `${SITE}${canonical}`)}
<title>${full}</title><link rel="stylesheet" href="${ROOT}/style.css"></head>
<body${layout && html` class="${layout}"`}>
<a class="skip" href="#content">Skip to content</a>
<header class="topbar"><div class="wrap"><a class="brand" href="${ROOT}">${mark}<span>Contain</span></a>
<nav aria-label="Main">${landing && html`<a class="section" href="#features">Features</a><a class="section" href="#how">How it works</a><a class="section" href="#faq">FAQ</a>`}
<a href="${SUPPORT}">Support</a>${user && html`<a ${landing ? html`class="button small dash"` : current === "servers" && html`aria-current="page"`} href="${ROOT}/servers">${landing ? "Open dashboard" : "Your servers"}</a>`}${account}</nav></div></header>
<main id="content"${!landing && html` class="wrap"`}>${head ?? (!landing && html`<h1>${title}</h1>`)}${content}</main>
<footer><div class="wrap">
<div><p class="brand">${mark}<span>Contain</span></p><p>Incident response for Discord servers. Early development.</p></div>
<nav aria-label="Project"><h2>Project</h2><a href="${SOURCE}">Source code</a><a href="${SOURCE}/issues">Report a problem</a></nav>
<nav aria-label="Help"><h2>Help</h2><a href="${SUPPORT}">Support server</a><a href="${ROOT}/privacy">Privacy</a></nav>
<p class="legal">Contain is not affiliated with Discord.</p>
</div></footer>
</body></html>`;
  return new Response(document.value, { status, headers: { "Content-Type": "text/html; charset=utf-8" } });
}
