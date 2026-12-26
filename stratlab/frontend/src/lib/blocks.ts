/* The words a block of a BlockMap has room for (components/viz/BlockMap.tsx), kept apart so they can be tested on their own. Nothing is shown that its edge would cut. */

type Width = (text: string, weight: number) => number;      // a text's width at 10px in the page's font

/** A name cut to what still says it: whole, then up to its first comma, then its short one if it has one, else fewer and fewer of its words with "…". */
export function nameCuts(name: string, short?: string): string[] {
  const head = name.split(/,| and others/)[0].trim(), words = head.split(/\s+/);
  const out = [name, ...(head !== name ? [`${head}…`] : [])];
  if (short) return [...out, short];
  for (let n = words.length - 1; n > 0; n--) if (words.slice(0, n).join(" ").length >= 3 && !/^(and|of|the|&)$/i.test(words[n - 1])) out.push(`${words.slice(0, n).join(" ")}…`);
  return out;
}

export interface BlockWords { name: string; /** its size in px */ px: number; /** the lines under it that fit, in order */ lines: string[]; /** the line at its foot fits too */ foot: boolean }

/** What a block of `w` × `h` px says: its name at the largest size it fits at, then its lines, then its foot. null when not even the name fits. */
export function blockWords(name: string, short: string | undefined, lines: string[], foot: string | undefined, w: number, h: number, width: Width): BlockWords | null {
  const room = w - 18, fits = (t: string, px: number, weight: number) => (width(t, weight) * px) / 10 <= room;
  const sizes = w >= 210 && h >= 130 ? [17, 14, 12] : w >= 90 && h >= 56 ? [14, 12] : h >= 24 ? [12, 11] : [];
  for (const cut of nameCuts(name, short)) {
    const px = sizes.find((p) => fits(cut, p, 600));
    if (px === undefined) continue;
    let left = h - 14 - px * 1.3;
    const said: string[] = [];
    for (const l of lines) { if (left < 17 || !fits(l, 12, 400)) break; said.push(l); left -= 17; }
    return { name: cut, px, lines: said, foot: !!foot && said.length === lines.length && left >= 21 && fits(foot, 12, 400) };
  }
  // one long word ("Cholamandalam"): its first letters, when at least four show
  const word = (short ?? name).split(/[\s,]/)[0], px = sizes[sizes.length - 1];
  if (px) for (let n = Math.min(word.length - 1, 14); n >= 4; n--) if (fits(`${word.slice(0, n)}…`, px, 600)) return { name: `${word.slice(0, n)}…`, px, lines: [], foot: false };
  return null;
}
