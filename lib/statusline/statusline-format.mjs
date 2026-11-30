const graphemes = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
const separator = ' | ';

export function cleanLabel(value) {
  const text = String(value ?? '').replace(/[\p{Cc}\p{Bidi_Control}\u2028\u2029]/gu, '').trim();
  return [...text].slice(0, 160).join('');
}

// Count non-ASCII graphemes conservatively for terminals with different width rules.
function cellWidth(segment) {
  return /^[\x20-\x7e]$/.test(segment) ? 1 : 2;
}

export function statusWidth(text) {
  let width = 0;
  for (const { segment } of graphemes.segment(text)) width += cellWidth(segment);
  return width;
}

function shorten(text, limit) {
  if (statusWidth(text) <= limit) return text;
  let result = '';
  let remaining = limit - 1;
  for (const { segment } of graphemes.segment(text)) {
    remaining -= cellWidth(segment);
    if (remaining < 0) break;
    result += segment;
  }
  return `${result}~`;
}

export function fitStatusLine(fields, extras, limit) {
  const textOf = field => typeof field === 'string' ? field : field?.text;
  const render = (field, text) => field.render?.(text) ?? text;
  const primary = fields.filter(textOf);
  while (primary.length > 1 && primary.length + (primary.length - 1) * separator.length > limit) primary.pop();
  if (!primary.length) return '';

  const widths = primary.map(field => statusWidth(textOf(field)));
  let used = widths.reduce((sum, width) => sum + width, 0) + (primary.length - 1) * separator.length;
  while (used > limit) {
    const longest = widths.indexOf(Math.max(...widths));
    widths[longest]--;
    used--;
  }

  const fitted = primary.map((field, index) => shorten(textOf(field), widths[index]));
  let line = fitted.map((text, index) => render(primary[index], text)).join(separator);
  used = statusWidth(fitted.join(separator));
  for (const field of extras.filter(textOf)) {
    const text = textOf(field);
    const width = separator.length + statusWidth(text);
    if (used + width > limit) continue;
    line += separator + render(field, text);
    used += width;
  }
  return line;
}

export const isNumber = value => typeof value === 'number' && Number.isFinite(value);
const percent = value => `${Math.round(value)}%`;

export function contextLabel(used, remaining) {
  const parts = [isNumber(used) && `${percent(used)} used`, isNumber(remaining) && `${percent(remaining)} left`];
  return `ctx ${parts.filter(Boolean).join(' / ') || 'n/a'}`;
}

export function identityFields({ host, project, branch, provider, model, effort }) {
  return [cleanLabel(host), cleanLabel(project), branch && `[${cleanLabel(branch)}]`,
    cleanLabel(provider), cleanLabel(model), cleanLabel(effort)];
}

export function costLabel(value) {
  if (!isNumber(value) || value < 0) return '';
  return value > 0 && value < 0.01 ? 'est. <$0.01' : `est. $${value.toFixed(2)}`;
}
