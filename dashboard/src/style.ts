export const STYLE = `
/* Colours come from the logo: deep navy and a teal ring. */
:root { color-scheme: light dark;
  --bg: #f4f7f9; --surface: #ffffff; --sunken: #e9eff3; --line: #d5dfe7; --edge: #6b7a8c;
  --text: #0b1220; --muted: #47556a; --accent: #0f766e; --on-accent: #ffffff;
  --warn: #92400e; --bad: #b91c1c; --ok: #0f766e; --glow: #0f766e14; }
@media (prefers-color-scheme: dark) { :root {
  --bg: #0b1220; --surface: #121c2e; --sunken: #0e1726; --line: #23324a; --edge: #667a96;
  --text: #f1f5f9; --muted: #9fafc3; --accent: #2dd4bf; --on-accent: #04211d;
  --warn: #fbbf24; --bad: #f87171; --ok: #34d399; --glow: #2dd4bf1f; } }
* { box-sizing: border-box; }
html { background: var(--bg); scroll-behavior: smooth; scroll-padding-top: 5rem; scroll-padding-bottom: 6rem; }
body { margin: 0; min-height: 100vh; display: flex; flex-direction: column;
  color: var(--text); font: 1rem/1.6 system-ui, "Segoe UI", sans-serif; -webkit-font-smoothing: antialiased; }
.wrap { width: 100%; max-width: 76rem; margin: 0 auto; padding-left: 1.25rem; padding-right: 1.25rem; }
main { flex: 1; }
main.wrap { padding-top: .5rem; }
body.app .wrap, body.server .wrap { max-width: 96rem; }
/* Reading pages keep a short line; the dashboard uses the whole width. */
body:not([class]) main.wrap > * { max-width: 48rem; }
a { color: var(--accent); text-underline-offset: .2em; }
h1 { font-size: clamp(1.75rem, 5vw, 2.5rem); line-height: 1.15; letter-spacing: -.02em; margin: 1.5rem 0 1.25rem; overflow-wrap: anywhere; }
h2 { font-size: 1.1rem; margin: 0 0 .5rem; }
h3 { margin: 0 0 .5rem; font-size: 1.35rem; letter-spacing: -.01em; line-height: 1.25; }
.skip { position: absolute; left: -999rem; }
.skip:focus { left: 1rem; top: 1rem; z-index: 20; padding: .5rem 1rem; border-radius: .5rem; background: var(--surface); }

/* Top bar and footer are navy in both schemes, like the logo. */
.topbar, .stage, footer { --text: #f1f5f9; --muted: #a9b9cd; --accent: #2dd4bf; --on-accent: #04211d; --edge: #66799a;
  --line: #22324b; background: #0b1220; color: var(--text); }
.topbar { position: sticky; top: 0; z-index: 10; border-bottom: 1px solid var(--line); }
.topbar .wrap { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .25rem 1rem; min-height: 4.25rem; }
.topbar nav { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem 1.25rem; }
.topbar nav > a:not(.button) { display: inline-flex; align-items: center; min-height: 2.75rem; color: var(--muted); font-weight: 550; text-decoration: none; }
.topbar nav > a:not(.button):hover { color: var(--text); }
.brand { display: inline-flex; align-items: center; gap: .6rem; min-height: 2.75rem; margin: 0; color: var(--text); font-weight: 750;
  font-size: 1.2rem; letter-spacing: -.01em; text-decoration: none; }
.mark { width: 1.6rem; height: 1.6rem; color: var(--accent); flex: none; }
.account { display: flex; align-items: center; gap: .75rem; margin: 0; color: var(--muted); overflow-wrap: anywhere; }
footer { margin-top: 4rem; border-top: 1px solid var(--line); color: var(--muted); font-size: .9rem; }
footer .wrap { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 1.5rem 2rem; padding-top: 2.5rem; padding-bottom: 2rem; }
footer h2 { margin: 0 0 .25rem; color: var(--text); font-size: .95rem; }
footer nav { display: flex; flex-direction: column; align-items: flex-start; }
footer nav a { display: inline-flex; align-items: center; min-height: 2.25rem; color: var(--muted); text-decoration: none; }
footer nav a:hover { color: var(--accent); }
.legal { grid-column: 1 / -1; margin: 0; padding-top: 1rem; border-top: 1px solid var(--line); font-size: .8rem; }

.card { background: var(--surface); border: 1px solid var(--line); border-radius: 1rem; padding: 1.25rem; }
.card p:first-of-type { margin-top: 0; }
.card p:last-child { margin-bottom: 0; }
.prose h2 { margin-top: 1.75rem; }

button, .button { display: inline-flex; align-items: center; justify-content: center; min-height: 2.75rem; padding: .5rem 1.5rem;
  border: 1px solid transparent; border-radius: .75rem; background: var(--accent); color: var(--on-accent);
  font: inherit; font-weight: 650; text-decoration: none; cursor: pointer; }
button:hover, .button:hover { filter: brightness(1.08); }
.small { padding: .4rem 1.1rem; }
.quiet { background: transparent; color: var(--text); border-color: var(--edge); font-weight: 500; padding: .4rem 1rem; }
.ghost { background: transparent; color: var(--text); border-color: var(--edge); min-height: 3.25rem; }
.discord { background: #4752c4; color: #fff; min-height: 3.25rem; padding: .75rem 1.75rem; font-size: 1.05rem; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }

/* Landing */
.stage { position: relative; overflow: hidden; isolation: isolate; padding: clamp(3.5rem, 8vw, 7rem) 0 5rem; text-align: center;
  background: radial-gradient(70rem 36rem at 50% -8rem, #2dd4bf33, transparent 70%), radial-gradient(40rem 30rem at 8% 60%, #4752c44d, transparent 70%),
    radial-gradient(40rem 30rem at 92% 70%, #2dd4bf24, transparent 70%), #0b1220; }
/* The open ring of the logo, drawn large behind the headline. */
.stage::before { content: ""; position: absolute; z-index: -1; left: 50%; top: -30rem; width: 68rem; height: 68rem; margin-left: -34rem;
  border-radius: 50%; border: 5rem solid #2dd4bf0f; border-right-color: transparent; }
.eyebrow { margin: 0; color: var(--accent); font-size: 1rem; font-weight: 700; }
.stage h1 { max-width: 12em; margin: 1rem auto 1.5rem; font-size: clamp(2.75rem, 7vw, 5.75rem); line-height: .98; letter-spacing: -.045em; text-wrap: balance; }
.lead { max-width: 40rem; margin: 0 auto 2.25rem; color: var(--muted); font-size: clamp(1.1rem, 2vw, 1.4rem); text-wrap: balance; }
.actions { display: flex; flex-wrap: wrap; gap: .75rem; margin: 0 0 .75rem; }
.pitch .actions { justify-content: center; }
.big { min-height: 3.25rem; padding: .75rem 2rem; font-size: 1.05rem; }
.fineprint { margin: 0; color: var(--muted); font-size: .85rem; }
.status { display: inline-block; margin: 1.5rem 0 0; padding: .3rem .9rem; border: 1px solid var(--line); border-radius: 2rem;
  color: #fbbf24; font-size: .85rem; }
.stage .scene { max-width: 62rem; margin: 4rem auto 0; text-align: left; }

/* Mock Discord: always dark, like the client most people use. */
.scene, .mock { --text: #e8edf4; --muted: #a3acbb; --accent: #2dd4bf; --line: #3a3f4b; color: var(--text); font-size: .9rem; line-height: 1.45; }
.scene { margin: 0; }
.scene p, .mock p { margin: 0; }
.waves { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .6rem; }
.wave { padding: .75rem; border: 1px solid var(--line); border-radius: .75rem; background: #24272f; animation: rise .5s ease-out both; }
.wave:nth-child(2) { animation-delay: .35s; }
.wave:nth-child(3) { animation-delay: .7s; }
.scam { animation: strike .4s 1.6s ease-out both; }
.removed { animation: stamp .35s 1.9s cubic-bezier(.3, 1.6, .5, 1) both; }
.wave::after { content: ""; display: block; height: 3px; margin-top: .6rem; border-radius: 2px; background: #2dd4bf; transform-origin: left;
  animation: contain .5s 1.9s ease-out both; }
@keyframes strike { from { text-decoration-color: transparent; color: #e8edf4; } }
@keyframes stamp { from { opacity: 0; transform: scale(1.5); } }
@keyframes contain { from { transform: scaleX(0); } }
.channel { margin: 0 0 .5rem !important; color: var(--muted); font-weight: 700; }
.who strong { font-weight: 650; }
.time { color: var(--muted); font-size: .75rem; }
.scam { font-size: .8rem; color: var(--muted); text-decoration: line-through; text-decoration-color: #f87171; }
.link { color: #7ab4ff; overflow-wrap: anywhere; }
.removed { margin-top: .5rem !important; color: #f87171; font-size: .75rem; font-weight: 700; }
.verdict { margin-top: .9rem; padding: 1rem; border: 1px solid #2dd4bf66; border-radius: .9rem; background: #2b2e37;
  box-shadow: 0 1.5rem 3rem #0007; animation: rise .6s 2.4s ease-out both; }
figcaption { margin-top: .9rem; color: var(--muted); font-size: .8rem; text-align: center; }
@keyframes rise { from { opacity: 0; transform: translateY(1rem); } }
.msg { display: flex; gap: .75rem; }
.msg > div { flex: 1; min-width: 0; }
.avatar { display: grid; place-items: center; flex: none; width: 2.5rem; height: 2.5rem; border-radius: 50%; background: #0b1220; }
.tag { padding: 0 .3rem; border-radius: .25rem; background: #4752c4; color: #fff; font-size: .65rem; font-weight: 700; }
.ping { padding: 0 .2rem; border-radius: .2rem; background: #4752c455; color: #c9d1ff; }
.embed { margin-top: .5rem; padding: .7rem .9rem; border-left: 4px solid; border-radius: .35rem; background: #1f2127; }
.embed.red { border-color: #f87171; }
.embed.amber { border-color: #fbbf24; }
.embed-title { font-weight: 700; }
.embed-label { margin-top: .4rem !important; font-size: .8rem; font-weight: 700; }
.embed ol { margin: .25rem 0 0; padding-left: 1.25rem; }

.block { padding-top: 6rem; }
.heading { max-width: 26ch; margin: 0 0 2.5rem; font-size: clamp(2rem, 4.5vw, 3.25rem); line-height: 1.08; letter-spacing: -.03em; text-wrap: balance; }
.bento { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.25rem; }
.feature { display: flex; flex-direction: column; align-items: flex-start; min-width: 0; padding: 1.75rem; border: 1px solid var(--line);
  border-radius: 1.5rem; background: linear-gradient(160deg, var(--glow), transparent 55%), var(--surface); }
.feature > p:not(.chip) { margin: 0 0 1.5rem; color: var(--muted); }
.feature .mock { width: 100%; margin-top: auto; }
.chip { display: inline-block; margin: 0 0 .75rem; padding: .15rem .7rem; border: 1px solid var(--edge); border-radius: 2rem;
  color: var(--muted); font-size: .8rem; font-weight: 600; }
.mock { min-width: 0; padding: 1.25rem; border: 1px solid #3a3f4b; border-radius: 1rem; background: #2b2e37; overflow-wrap: anywhere; }
.shout { font-size: 1.15rem; font-weight: 800; }
.command { margin-top: .6rem !important; padding: .5rem .75rem; border-radius: .5rem; background: #383b45; font-family: ui-monospace, Consolas, monospace; }
.command:first-child { margin-top: 0 !important; }
.timeline { margin: 1rem 0 0; padding: 0 0 0 1rem; border-left: 2px solid var(--accent); list-style: none; }
.timeline li + li { margin-top: .75rem; }
.timeline .time { display: block; }
.rules { margin: 0; padding: 0; list-style: none; }
.rules li { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .7rem 0; }
.rules li + li { border-top: 1px solid var(--line); }
.mock .state { margin: 0; }

.band { margin-top: 4.5rem; padding-bottom: 4.5rem; background: var(--sunken); }
.steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; margin: 0; padding: 0; list-style: none; counter-reset: step; }
.steps li { counter-increment: step; }
.steps li::before { content: counter(step); display: grid; place-items: center; width: 2.25rem; height: 2.25rem; margin-bottom: 1rem;
  border-radius: 50%; background: var(--accent); color: var(--on-accent); font-weight: 800; }
.steps p { color: var(--muted); }
.split { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 2rem 3.5rem; align-items: center; }
.split .heading { margin-bottom: 1rem; }
.ticks { margin: 0; padding: 0; list-style: none; }
.ticks li { display: flex; gap: .75rem; padding: .8rem 0; border-bottom: 1px solid var(--line); font-weight: 600; }
.ticks li::before { content: "\\2713"; color: var(--accent); }
.faqs { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); gap: 0 3.5rem; align-items: start; }
details { border-bottom: 1px solid var(--line); }
.faq details:first-child { border-top: 1px solid var(--line); }
summary { display: flex; justify-content: space-between; align-items: center; gap: 1rem; min-height: 3.25rem; padding: .85rem 0;
  font-weight: 650; list-style: none; cursor: pointer; }
summary::-webkit-details-marker { display: none; }
summary::after { content: "+"; color: var(--accent); font-size: 1.4rem; font-weight: 500; line-height: 1; }
[open] > summary::after { content: "\\2212"; }
details p { margin: 0 0 1.25rem; color: var(--muted); }
.closing { margin-top: 4.5rem; padding: 3rem 1.5rem; border: 1px solid var(--accent); border-radius: 1.5rem; background: var(--glow); text-align: center; }
.closing h2 { font-size: clamp(1.5rem, 4vw, 2rem); letter-spacing: -.02em; }
.closing .actions { justify-content: center; }
.closing .ghost { color: var(--text); }

/* The front page's picture of the panel */
.showcase .heading { margin-bottom: 1rem; }
.intro { max-width: 40rem; margin: 0 0 2.5rem; color: var(--muted); font-size: 1.15rem; }
.window { margin: 0; border: 1px solid var(--line); border-radius: 1.25rem; background: var(--bg); box-shadow: 0 2.5rem 5rem -2rem #0b122059; overflow: hidden; }
.window-bar { display: flex; align-items: center; gap: .4rem; padding: .7rem 1rem; background: var(--sunken); border-bottom: 1px solid var(--line); }
.window-bar i { width: .75rem; height: .75rem; border-radius: 50%; background: var(--line); }
.window-bar span { margin-left: .75rem; color: var(--muted); font-size: .8rem; }
.window-body { display: grid; grid-template-columns: 15rem minmax(0, 1fr); gap: 1.5rem; padding: 1.5rem; }
.window-side { display: flex; flex-direction: column; gap: .25rem; font-size: .9rem; }
.window-side b { margin-bottom: .5rem; font-size: 1.1rem; }
.window-side span { padding: .5rem .75rem; border-radius: .6rem; color: var(--muted); }
.window-side .here { background: var(--glow); color: var(--text); font-weight: 650; }
.window .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.window figcaption { margin: 0; padding: 0 1.5rem 1.25rem; }

/* Protections at a glance */
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr)); gap: .75rem; margin: 0; padding: 0; list-style: none; }
.tile > * { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-content: start; gap: .5rem; height: 100%; padding: 1.1rem 1.2rem;
  border: 1px solid var(--line); border-top: 4px solid var(--edge); border-radius: 1rem; background: var(--surface); color: var(--text); text-decoration: none; }
.tile.up > * { border-top-color: var(--ok); background: linear-gradient(170deg, var(--glow), transparent 70%), var(--surface); }
.tile.info > * { border-top-color: var(--accent); }
.tile a:hover { border-color: var(--accent); }
.tile-title { font-weight: 700; line-height: 1.3; }
.flag { color: var(--muted); font-size: .8rem; font-weight: 800; }
.up .flag { color: var(--ok); }
.tile-text { grid-column: 1 / -1; color: var(--muted); font-size: .9rem; line-height: 1.45; overflow-wrap: anywhere; }

/* Dashboard */
.servers { display: grid; gap: 1.5rem; margin: 0; padding: 0; list-style: none; }
.server-card { padding: clamp(1.25rem, 3vw, 2.5rem); border: 1px solid var(--line); border-radius: 1.5rem;
  background: radial-gradient(40rem 16rem at 0 0, var(--glow), transparent), var(--surface); }
.server-head { display: flex; align-items: center; gap: 1rem; margin-bottom: 1.5rem; overflow-wrap: anywhere; }
.server-head h1, .server-head h2 { min-width: 0; margin: 0; font-size: clamp(1.4rem, 3vw, 2rem); letter-spacing: -.02em; }
.server-head .button { flex: none; margin-left: auto; }
.monogram { display: grid; place-items: center; flex: none; width: 3.5rem; height: 3.5rem; border-radius: 1rem;
  background: var(--accent); color: var(--on-accent); font-size: 1.5rem; font-weight: 800; text-transform: uppercase; }
.last { margin-top: 1.5rem; }
.last h3 { font-size: .95rem; }
.last p { margin: 0; color: var(--muted); }
.shell { display: grid; grid-template-columns: 17rem minmax(0, 1fr); gap: 2.5rem; align-items: start; padding-top: 1rem; }
.side { position: sticky; top: 5.5rem; }
.panel { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.25rem; }
.panel .banner { margin: 0; }

/* Settings */
.state { display: inline-flex; align-items: center; gap: .4rem; flex: none; padding: .1rem .7rem; border: 1px solid; border-radius: 2rem; font-size: .75rem; font-weight: 700; }
.state::before { content: ""; width: .5rem; height: .5rem; border-radius: 50%; background: currentColor; }
.state.on { color: var(--ok); }
.scene .state.on, .mock .state.on { color: #34d399; }
.state.off { color: var(--muted); }
.card p.state { margin: .5rem 0 0; }
.jump { display: flex; flex-direction: column; gap: .25rem; }
.jump a { display: flex; align-items: center; min-height: 2.75rem; padding: .35rem .9rem; border-radius: .75rem; color: var(--muted);
  font-weight: 600; text-decoration: none; }
.jump a:hover { background: var(--glow); color: var(--text); }
.empty { text-align: center; padding: 2.5rem 1.25rem; }
.empty .mark { width: 4rem; height: 4rem; margin-bottom: 1rem; }

.crumb { margin: 0 0 .75rem; }
.crumb a { display: inline-block; padding: .35rem 0; }
.banner { margin: 0 0 1rem; padding: .85rem 1rem; border: 1px solid var(--line); border-left: 4px solid var(--accent);
  border-radius: .5rem; background: var(--surface); overflow-wrap: anywhere; }
.banner.warning { border-left-color: var(--warn); }
.columns { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2rem; align-items: start; }
@media (min-width: 82rem) { .columns:has(aside) { grid-template-columns: minmax(0, 1fr) 20rem; } .columns aside { position: sticky; top: 5.5rem; } }
fieldset { min-width: 0; margin: 0 0 1rem; }
legend { float: left; width: 100%; padding: 0; font-size: 1.1rem; font-weight: 700; }
legend + * { clear: both; }
.rule { margin: 0; padding: .35rem 0 1rem; color: var(--muted); overflow-wrap: anywhere; }
.card p.rule { margin: 0; }
.fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr)); gap: 1rem; align-items: end;
  padding-top: 1rem; border-top: 1px solid var(--line); }
.field { display: flex; flex-direction: column; gap: .35rem; min-width: 0; }
.field label, .field > span { font-size: .9rem; font-weight: 600; }
.wide, .switch { grid-column: 1 / -1; }
small { color: var(--muted); font-size: .8rem; }
input[type=number], select { width: 100%; min-height: 2.75rem; padding: .5rem .75rem; border: 1px solid var(--edge);
  border-radius: .6rem; background: var(--surface); color: var(--text); font: inherit; font-variant-numeric: tabular-nums; }
.switch { display: flex; align-items: center; gap: .85rem; min-height: 2.75rem; font-weight: 600; cursor: pointer; }
.switch input { appearance: none; position: relative; flex: none; width: 3.25rem; height: 2rem; margin: 0; border-radius: 2rem;
  border: 2px solid var(--edge); background: var(--sunken); cursor: pointer; transition: background .15s, border-color .15s; }
.switch input::after { content: ""; position: absolute; top: .25rem; left: .25rem; width: 1.25rem; height: 1.25rem;
  border-radius: 50%; background: var(--edge); transition: transform .15s; }
.switch input:checked { background: var(--accent); border-color: var(--accent); }
.switch input:checked::after { background: var(--on-accent); transform: translateX(1.25rem); }
:disabled { opacity: .55; cursor: not-allowed; }
input[type=number]:disabled, select:disabled { background: var(--sunken); border-style: dashed; }
.lock { display: inline-block; margin-left: .35rem; padding: 0 .5rem; border: 1px solid var(--edge); border-radius: 1rem;
  color: var(--muted); font-size: .75rem; font-weight: 600; white-space: nowrap; }
.savebar { position: sticky; bottom: 0; display: flex; justify-content: flex-end; padding: .75rem 0; background: var(--bg);
  border-top: 1px solid var(--line); }
.savebar button { min-width: 10rem; }

.changes { margin: 0; padding: 0; list-style: none; }
.changes li { padding: .85rem 0; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
.changes li > span { display: block; margin-top: .35rem; font-size: .9rem; }
.badge { display: inline-block; padding: .1rem .6rem; border: 1px solid; border-radius: 1rem; font-size: .75rem; }
.applied .badge { color: var(--ok); }
.pending .badge { color: var(--warn); }
.refused .badge { color: var(--bad); }
.expired .badge { color: var(--muted); }
.reason { margin: .35rem 0 0; color: var(--muted); font-size: .9rem; white-space: pre-wrap; }

@media (max-width: 60rem) {
  .bento, .split, .faqs, .shell, .window-body { grid-template-columns: minmax(0, 1fr); }
  .window-side { display: none; }
  .side { position: static; }
  .jump { flex-direction: row; flex-wrap: wrap; }
  .jump a { border: 1px solid var(--line); background: var(--surface); }
  .topbar .section { display: none !important; }
}
@media (max-width: 40rem) {
  .steps { grid-template-columns: minmax(0, 1fr); }
  .waves, .window .tiles { grid-template-columns: minmax(0, 1fr); }
  .panel > .tiles { display: none; }
  .server-head { flex-wrap: wrap; }
  .server-head .button { width: 100%; }
  .wave:nth-child(n+2) p:not(.channel):not(.removed) { display: none; }
  .wave:nth-child(n+2) { display: flex; justify-content: space-between; align-items: center; }
  .wave:nth-child(n+2) p { margin: 0 !important; }
  .actions .button { width: 100%; }
  footer .wrap { grid-template-columns: 1fr 1fr; }
  footer .wrap > div { grid-column: 1 / -1; }
  .account span { display: none; }
}
@media (max-width: 30rem) { .savebar button { width: 100%; } }
@media (forced-colors: active) { .switch input { appearance: auto; width: 1.5rem; height: 1.5rem; } .switch input::after { content: none; } }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } * { animation: none !important; transition: none !important; } }
`;
