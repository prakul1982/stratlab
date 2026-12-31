import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

/* 30 Dec 2026: the squares of Past briefs (and of Filings, the screener's moves, sectors, an X-ray's overlaps) are as strong as their figure is large, and in the dark the strongest
 * were too bright for the light words on them (3.6 to 1). One rule for all of them: the strength times --deep, which the dark theme sets (kit/blocks/blocks.css). */
const root = new URL("../src/", import.meta.url), read = (p) => readFileSync(new URL(p, root), "utf8");
const files = (dir) => readdirSync(new URL(dir, root), { withFileTypes: true }).flatMap((d) => (d.isDirectory() ? files(`${dir}${d.name}/`) : d.name.endsWith(".css") ? [`${dir}${d.name}`] : []));
const styles = read("styles.css"), css = files("").map((f) => [f, read(f)]);
const block = (from) => styles.slice(styles.indexOf(from), styles.indexOf("\n}", styles.indexOf(from)));
const LIGHT = styles.slice(0, styles.indexOf(':root[data-theme="dark"]')), DARK = block(':root[data-theme="dark"]');
const token = (theme, name) => new RegExp(`--${name}: (#[0-9A-Fa-f]{6})`).exec(theme)[1];
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const lum = (c) => { const [r, g, b] = c.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const mix = (a, b, k) => a.map((v, i) => v * k + b[i] * (1 - k));
// the same mixing in oklab, as a fund's squares are drawn
const lin = (v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4), gam = (v) => 255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * Math.max(v, 0) ** (1 / 2.4) - 0.055);
const lab = (c) => { const [r, g, b] = c.map(lin), l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]; };
const unlab = ([L, a, b]) => { const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s].map(gam); };
const okmix = (a, b, k) => unlab(mix(lab(a), lab(b), k));
const deep = Number(/\[data-theme="dark"\] \{ --deep: ([\d.]+); \}/.exec(read("components/kit/blocks/blocks.css"))[1]);
/** the strongest a square is drawn, in the pages' own code */
const MOST = Math.max(...["components/brief/PastBriefs.tsx", "components/viz/HeatWeeks.tsx", "pages/Screens.tsx"].map((f) => { const m = /Math\.round\((\d+) \+ [\s\S]{0,60}?\* (\d+)\)\}%/.exec(read(f)); return Number(m[1]) + Number(m[2]); }));

test("words on a square of any strength read at 4.5 to 1, in both themes", () => {
  assert.ok(MOST >= 60 && MOST <= 70, String(MOST));
  for (const [name, theme, by] of [["light", LIGHT, 1], ["dark", DARK, deep]])
    for (const tone of ["up", "down", "blue", "q-weakening"])
      for (let k = 4; k <= MOST; k += 1) {
        for (const [how, m] of [["srgb", mix], ["oklab", okmix]]) {
          const at = ratio(rgb(token(theme, "ink")), m(rgb(token(theme, tone)), rgb(token(theme, "card")), (k / 100) * by));
          assert.ok(at >= 4.5, `${name}, ${tone} at ${k}% in ${how}: ${at.toFixed(2)}`);
        }
      }
});

test("every square of a variable strength goes by the one rule", () => {
  let seen = 0;
  for (const [f, s] of css) for (const m of s.matchAll(/color-mix\(in \w+, var\(--[\w-]+(?:, var\(--[\w-]+\))?\) ([^;{}]*?), var\(--card\)\)/g)) {
    if (!/var\(--(k|h|o)\b/.test(m[1]) || f.endsWith("company/dcf.css") || f.endsWith("viz/viz.css")) continue;      // those two set their own strengths, 42% at most or with dark words on the strongest
    seen += 1;
    assert.match(m[1], /^calc\(var\(--\w+(, \d+%)?\) \* var\(--deep, 1\)\)$/, f);
  }
  assert.ok(seen >= 10, String(seen));
  assert.match(read("components/kit/blocks/blocks.css"), /prefers-color-scheme: dark\) \{ :root:not\(\[data-theme\]\) \{ --deep: ([\d.]+); \} \}/);
});

test("on Filings, gold is a filing worth a closer look and red a red flag, wherever either stands: the figure, the squares, the key and the tags", () => {
  const f = read("pages/FilingsPage.tsx");
  assert.match(f, /label: "Red flags"[^}]*tint: "red", tone: totals!\.red \? "down"/);
  assert.match(f, /label: "Worth a closer look"[^}]*tint: "gold", tone: totals!\.amber \? "gold"/);
  assert.match(f, /<Tag tint=\{r\.severity === "red" \? "red" : "gold"\}>/);
  for (const theme of [LIGHT, DARK]) for (const t of ["t-gold-ink", "down", "t-red-ink"]) assert.ok(ratio(rgb(token(theme, t)), rgb(token(theme, "box"))) >= 4.5, t);
  for (const theme of [LIGHT, DARK]) for (const t of ["gold", "red", "orange", "blue", "green", "purple"]) if (theme.includes(`--t-${t}-ink:`)) assert.ok(ratio(rgb(token(theme, `t-${t}-ink`)), rgb(token(theme, `t-${t}`))) >= 4.5, `a tag's words on its own colour: ${t}`);
});

test("the plans' lines stand in one box, and on the landing page it doesn't share its name with the questions under it", () => {
  assert.match(read("pages/Login.tsx"), /<Box title=\{top \? "Good to know" : "About the plans"[^}]*\} testId="plans-know">/);
});
