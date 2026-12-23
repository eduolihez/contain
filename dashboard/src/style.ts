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
html { background: var(--bg); scroll-padding-bottom: 6rem; }
body { margin: 0 auto; max-width: 46rem; min-height: 100vh; padding: 0 1.25rem 2rem; display: flex; flex-direction: column;
  color: var(--text); font: 1rem/1.55 system-ui, "Segoe UI", sans-serif; -webkit-font-smoothing: antialiased; }
body.server, body.landing { max-width: 68rem; }
main { flex: 1; }
a { color: var(--accent); text-underline-offset: .2em; }
h1 { font-size: clamp(1.75rem, 5vw, 2.5rem); line-height: 1.15; letter-spacing: -.02em; margin: 1.5rem 0 1.25rem; overflow-wrap: anywhere; }
h2 { font-size: 1.1rem; margin: 0 0 .5rem; }

header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .5rem 1rem;
  min-height: 4.5rem; border-bottom: 1px solid var(--line); }
.brand { display: inline-flex; align-items: center; gap: .6rem; min-height: 2.75rem; color: var(--text); font-weight: 700;
  font-size: 1.15rem; letter-spacing: -.01em; text-decoration: none; }
.mark { width: 1.6rem; height: 1.6rem; color: var(--accent); flex: none; }
.account { display: flex; align-items: center; gap: .75rem; color: var(--muted); overflow-wrap: anywhere; }
footer { display: flex; flex-wrap: wrap; gap: .25rem 1.25rem; margin-top: 3rem; padding-top: 1.25rem;
  border-top: 1px solid var(--line); color: var(--muted); font-size: .875rem; }
footer span { margin-right: auto; }

.card { background: var(--surface); border: 1px solid var(--line); border-radius: 1rem; padding: 1.25rem; }
.card p:first-of-type { margin-top: 0; }
.card p:last-child { margin-bottom: 0; }
.prose h2 { margin-top: 1.75rem; }

button, .button { display: inline-flex; align-items: center; justify-content: center; min-height: 2.75rem; padding: .5rem 1.5rem;
  border: 1px solid transparent; border-radius: .75rem; background: var(--accent); color: var(--on-accent);
  font: inherit; font-weight: 650; text-decoration: none; cursor: pointer; }
button:hover, .button:hover { filter: brightness(1.08); }
.quiet { background: transparent; color: var(--text); border-color: var(--edge); font-weight: 500; padding: .4rem 1rem; }
.discord { background: #4752c4; color: #fff; min-height: 3.25rem; padding: .75rem 2rem; font-size: 1.05rem; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }

/* Landing */
.hero { display: flex; flex-direction: column; align-items: center; text-align: center; padding: 3.5rem 0 3rem;
  background: radial-gradient(closest-side, var(--glow), transparent); }
.hero .mark { width: 7rem; height: 7rem; animation: settle .7s ease-out both; }
.eyebrow { margin: 2rem 0 0; color: var(--accent); font-size: .8rem; font-weight: 700; letter-spacing: .18em; text-transform: uppercase; }
.hero h1 { max-width: 20ch; text-wrap: balance; margin: .75rem 0; font-size: clamp(2.25rem, 8vw, 3.75rem); }
.lead { max-width: 34rem; text-wrap: balance; margin: 0 0 1rem; color: var(--muted); font-size: 1.15rem; }
@keyframes settle { from { opacity: 0; transform: rotate(-90deg) scale(.85); } }
.features { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 1rem; margin: 0; padding: 0; list-style: none; }
.features p { color: var(--muted); }

/* Server list */
.servers { display: grid; gap: .75rem; margin: 0; padding: 0; list-style: none; }
.servers a { display: flex; align-items: center; gap: 1rem; color: var(--text); font-weight: 600; text-decoration: none; overflow-wrap: anywhere; }
.servers a:hover { border-color: var(--accent); }
.servers a::after { content: "\\203A"; margin-left: auto; color: var(--muted); font-size: 1.5rem; }
.servers a span:nth-child(2) { min-width: 0; }
.monogram { display: grid; place-items: center; flex: none; width: 2.75rem; height: 2.75rem; border-radius: 50%;
  border: 2px solid var(--accent); color: var(--accent); font-size: 1.15rem; text-transform: uppercase; }

/* Settings */
.crumb { margin: 1.25rem 0 0; }
.crumb a { display: inline-block; padding: .35rem 0; }
.crumb + h1 { margin-top: 0; }
.banner { margin: 0 0 1rem; padding: .85rem 1rem; border: 1px solid var(--line); border-left: 4px solid var(--accent);
  border-radius: .5rem; background: var(--surface); overflow-wrap: anywhere; }
.banner.warning { border-left-color: var(--warn); }
.columns { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2rem; align-items: start; }
@media (min-width: 62rem) { .columns:has(aside) { grid-template-columns: minmax(0, 1fr) 20rem; } }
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

@media (max-width: 30rem) { .savebar button { width: 100%; } footer span { width: 100%; } }
@media (forced-colors: active) { .switch input { appearance: auto; width: 1.5rem; height: 1.5rem; } .switch input::after { content: none; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
`;
