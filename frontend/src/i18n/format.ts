/**
 * Formats the Python `str.format` placeholders used in placement.i18n:
 * `{name}`, `{name:02d}`, `{name:.0f}`, `{name:.2f}` and `{name:+.2f}`.
 */
export type FormatValues = Readonly<Record<string, string | number>>;

const PLACEHOLDER = /\{([a-z_][a-z0-9_]*)(?::([^}]*))?\}/gi;
const SPEC = /^(\+)?(0)?(\d+)?(?:\.(\d+))?([df])?$/;

function applySpec(value: string | number, spec: string | undefined): string {
  if (spec === undefined || spec === "" || typeof value === "string") return String(value);
  const match = SPEC.exec(spec);
  if (match === null) return String(value);
  const [, plus, zero, width, precision, kind] = match;
  let text: string;
  if (kind === "d") text = Math.trunc(value).toString();
  else if (precision !== undefined) text = value.toFixed(Number(precision));
  else text = String(value);
  if (plus !== undefined && value >= 0) text = `+${text}`;
  if (width !== undefined) text = text.padStart(Number(width), zero !== undefined ? "0" : " ");
  return text;
}

export function pyFormat(template: string, values: FormatValues = {}): string {
  return template.replace(PLACEHOLDER, (whole, name: string, spec: string | undefined) => {
    const value = values[name];
    return value === undefined ? whole : applySpec(value, spec);
  });
}
