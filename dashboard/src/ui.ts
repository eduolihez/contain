/** Pieces the dashboard and the front page share, so the preview looks like the real thing. */
import { html, Html } from "./html";

export const chip = (on: boolean) => on ? html`<span class="state on">On</span>` : html`<span class="state off">Off</span>`;

/** One protection at a glance. Without \`on\` it is not something that can be switched off. */
export const tile = (title: string, text: string, on?: boolean, href?: string) => {
  const mood = on === undefined ? "info" : on ? "up" : "down";
  const body: Html = html`<span class="tile-title">${title}</span>${on !== undefined && html`<span class="flag">${on ? "On" : "Off"}</span>`}<span class="tile-text">${text}</span>`;
  return href ? html`<li class="tile ${mood}"><a href="${href}">${body}</a></li>` : html`<li class="tile ${mood}"><div>${body}</div></li>`;
};
