export const STYLE = `
:root { color-scheme: light dark; --line: #8884; --accent: #5865f2; }
* { box-sizing: border-box; }
body { margin: 0 auto; max-width: 40rem; padding: 0 1rem 3rem; font: 1rem/1.55 system-ui, sans-serif; }
header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: .5rem;
  padding: 1rem 0; border-bottom: 1px solid var(--line); }
header a { font-weight: 700; text-decoration: none; }
h1 { overflow-wrap: anywhere; }
fieldset { border: 1px solid var(--line); border-radius: .5rem; margin: 0 0 1rem; padding: .5rem 1rem 1rem; }
legend { font-weight: 600; }
label { display: block; margin-top: .75rem; }
input[type=number], select { display: block; width: 100%; max-width: 20rem; font: inherit; padding: .4rem; }
.switch input { margin-right: .4rem; }
:disabled { opacity: .5; }
button, .button { font: inherit; border: 0; border-radius: .4rem; padding: .55rem 1.1rem; background: var(--accent);
  color: #fff; cursor: pointer; text-decoration: none; display: inline-block; }
button.quiet { background: none; color: inherit; border: 1px solid var(--line); padding: .25rem .7rem; }
.warning { border-left: 4px solid #d97706; padding-left: .75rem; }
.changes { list-style: none; padding: 0; }
.changes li { border-top: 1px solid var(--line); padding: .5rem 0; overflow-wrap: anywhere; }
.reason { white-space: pre-wrap; margin: .25rem 0 0; }
footer { margin-top: 2rem; font-size: .9rem; }
`;
