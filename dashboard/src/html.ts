/** Every value put into a template is escaped unless it is itself a template. */
export class Html {
  constructor(readonly value: string) {}
}

const ENTITIES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

function render(value: unknown): string {
  if (value instanceof Html) return value.value;
  if (Array.isArray(value)) return value.map(render).join("");
  if (value === false || value === null || value === undefined) return "";
  return String(value).replace(/[&<>"']/g, (c) => ENTITIES[c]);
}

export const html = (strings: TemplateStringsArray, ...values: unknown[]) =>
  new Html(strings.reduce((out, part, i) => out + render(values[i - 1]) + part));
