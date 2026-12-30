/** A long note from the server in parts of a few sentences each, none much over `max` letters: every part is a line of its own (HowMade boxes each). A sentence is never cut. */
export function noteParts(text: string, max = 330): string[] {
  const out: string[] = [];
  for (const s of text.trim().split(/(?<=[.?!])\s+(?=[A-Z])/)) {
    const last = out[out.length - 1];
    if (last && last.length + s.length < max) out[out.length - 1] = `${last} ${s}`;
    else if (s) out.push(s);
  }
  return out;
}
