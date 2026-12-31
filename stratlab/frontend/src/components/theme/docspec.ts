/* The v2 theme page's reading of the server's web DocSpec and scenes (theme engine release 2, app/theme_engine/serve_web.py). The server
 * formats every figure and lays out every visual: this file only reads what it sent (display strings, model ids, scene primitives in
 * inches) and turns a scene into SVG primitives in points, the way the server's own SVG renderer does (render/svg.py, render/canvas.py),
 * so the page draws the same picture as the PDF. Nothing here computes a count, median, share or format of its own. */

export type Span = { text: string; ref?: string; value?: unknown; kind?: string; fmt?: string; name?: string };
export type CellObj = { text?: string; display?: string; ref?: string; name?: string; value?: unknown };
export type Cell = string | number | null | undefined | CellObj;
export type DocColumn = { id: string; label?: string; numeric?: boolean };
export type Row = Record<string, unknown>;
export type Block = {
  kind: string; id?: string; title?: string; data_refs?: string[]; rows?: Row[]; columns?: DocColumn[]; meta?: Record<string, unknown>;
  visual?: boolean; how_to_read?: string; excluded_note?: string; span?: number; priority?: number;
};
export type DocSection = { id: string; title?: string; kind?: string; headline?: string; headline_spans?: Span[]; blocks?: Block[] };
export type DocSpecWeb = {
  kind: "web" | "company_web"; theme_id: string; sections: DocSection[]; header?: Record<string, unknown>; counts?: Record<string, unknown>;
  omitted?: { id?: string; section?: string; title?: string; why?: string }[];
};
export type WebHeader = {
  theme_id: string; region: string; name: string; engine_version?: string; built_at?: string; prices_as_of?: string | null; figures_as_of?: string | null;
};

// ---------- scenes (layout/scene.py Scene.to_dict) ----------
export type SceneItem =
  | { t: "rect"; x: number; y: number; w: number; h: number; fill?: string | null; stroke?: string | null; stroke_w?: number; radius?: number; role?: string; tip?: string }
  | { t: "line"; x1: number; y1: number; x2: number; y2: number; color?: string; width?: number; dash?: number[] | null; role?: string }
  | { t: "poly"; points: [number, number][]; fill: string; role?: string }
  | { t: "circle"; cx: number; cy: number; r: number; fill: string; stroke?: string | null; role?: string; tip?: string }
  | { t: "text"; x: number; y: number; w: number; h: number; lines: string[]; size: number; color?: string; bold?: boolean; head?: boolean; align?: string; role?: string; widths?: number[] }
  | { t: "group"; x: number; y: number; scene: SceneJSON };
export type SceneJSON = {
  w: number; h: number; kind?: string; id?: string; title?: string; how_to_read?: string; items: SceneItem[]; bg?: string | null;
  dropped?: { member: string; why: string }[]; meta?: Record<string, unknown>;
};
export type SceneSet = { wide?: SceneJSON; narrow?: SceneJSON };
export type WidthClass = "wide" | "narrow";

/** What a dive carries under the engine's v2 mode (serve.py "v2"); absent otherwise, and then the page is the v1 page. */
export type V2Page = { header?: WebHeader; docspec_web?: DocSpecWeb; scenes?: Record<string, SceneSet>; engine_mode?: string; web_grade?: string; engine_web_fallback?: string;
  /** "not_ready": no build of the theme passes its checks (the map and the companies come alone) */
  engine_fallback?: string;
  /** "gated": the model without the figures read from business updates and document reads (the viewer's plan has no business updates) */
  engine_plan?: string;
  /** serve170: the version served still has P0 findings (theme_engine/known_issues.py); absent when it has none */
  known_issues?: KnownIssues };

/** serve170: the known-issues notice the server sends with a theme engine version served with a P0 finding (never for P1 or P2). */
export type KnownIssues = { count: number; p0?: number; line?: string; intro?: string; items: { what: string; where?: string }[]; more?: number; source?: string };

/** The notice's words for the page, or null when there is nothing to say (no list, or an empty one): it goes away by itself once the
 *  server serves a version without P0 findings. */
export function knownIssues(dive: V2Page | null | undefined): { title: string; intro: string; items: { what: string; where: string }[]; more: number } | null {
  const k = dive?.known_issues;
  const items = (Array.isArray(k?.items) ? k!.items : []).filter((x) => x && typeof x.what === "string" && x.what.trim());
  if (!k || !items.length) return null;
  const n = Math.max(Number(k.count) || 0, items.length);
  return {
    title: `Under review: ${n} known issue${n === 1 ? "" : "s"}`,
    intro: k.intro || "Our automatic checks flagged these points in this version. They are being reviewed, and this notice goes away by itself once a version without them is published.",
    items: items.map((x) => ({ what: x.what.trim(), where: (x.where || "").trim() })),
    more: Math.max(0, Number(k.more) || 0),
  };
}

/** The line under a v2 page made without business-update figures: the one v1's page says where its business figures are left out. */
export const PLAN_NOTE = "Operating figures that companies file between results (monthly sales, output, traffic) are on the Basic plan.";

export function planNote(dive: V2Page | null | undefined): string | null {
  return dive?.engine_plan === "gated" ? PLAN_NOTE : null;
}

/** ov252: no build of the theme passes its checks, or its page doesn't (the server then sends the map and the companies alone): said, and what comes next. */
export function heldNote(dive: V2Page | null | undefined): string | null {
  return dive?.engine_fallback === "not_ready" || (dive?.engine_web_fallback && !hasV2Page(dive))
    ? "This theme's full analysis is being checked: its newest build did not pass our checks. Its companies and their figures are here; the full page and its files open once a build passes. There is nothing you need to do." : null;
}

export const DASH = "–";

/** Whether a dive carries a v2 page to draw (a web DocSpec with at least one section): the page's one switch. */
export function hasV2Page(dive: V2Page | null | undefined): boolean {
  return !!dive?.docspec_web && Array.isArray(dive.docspec_web.sections) && dive.docspec_web.sections.length > 0;
}
const PT = 72;

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

/** A cell's printed text: the server's display string, never a number formatted here (a bare number is printed as sent). */
export function cellText(c: unknown): string {
  if (c == null) return DASH;
  if (Array.isArray(c)) return c.map((x) => (x == null ? "" : cellText(x))).join("");      // a list of spans, printed joined
  if (typeof c === "string") return c;
  if (typeof c === "number") return String(c);
  if (isObj(c)) {
    if (typeof c.text === "string") return c.text;
    if (typeof c.display === "string") return c.display;
  }
  return DASH;
}

export function cellRef(c: unknown): string | undefined {
  return isObj(c) && typeof c.ref === "string" && c.ref ? c.ref : undefined;
}

/** A block's own action title as spans (a block that opens a page of its own in the deck carries that page's finding, design round 2),
 * none when it has none. */
export function blockHeadlineSpans(b: Block): Span[] {
  const h = b.meta?.headline_spans;
  return Array.isArray(h) ? (h as Span[]).filter((x) => x && typeof x === "object" && typeof x.text === "string") : [];
}

/** The source line the deck prints at the foot of every page (gates/layout.py source_line), from the spec's header dates (the model's
 * cells, printed as sent). */
/** A day of the spec's header, or nothing when it has none: a day not known is left out of the words, never a dash in them (Apple's "exchange closes of –", 30 Dec 2026). */
export const headerDay = (header: Record<string, unknown> | undefined, key: "figures_as_of" | "prices_as_of"): string => { const t = cellText(header?.[key]).trim(); return /\d/.test(t) ? t : ""; };

/** Whether two headings say one thing: the same words but for the small ones that join them ("Tata Steel against the median of its peers" over "Tata Steel beside the median of
 *  its peers", 30 Dec 2026). */
export function sameHeading(a: string, b: string): boolean {
  const of = (t: string) => (t.toLowerCase().match(/[\p{L}\p{N}%]+/gu) ?? []).filter((w) => !/^(a|an|the|of|its|in|on|to|and|with|against|beside|versus|vs)$/.test(w)).join(" ");
  return of(a) !== "" && of(a) === of(b);
}

export function sourceLine(header: Record<string, unknown> | undefined): string {
  const fy = headerDay(header, "figures_as_of"), px = headerDay(header, "prices_as_of");
  const parts = [fy ? `company filings (years to ${fy})` : "company filings", ...(px ? [`exchange closes ${header?.prices_to ? "to" : "of"} ${px}`] : [])];
  return `Source: ${parts.join(" and ")}; StratLab analysis. Not investment advice.`;
}

/** A section's headline as spans (each figure a span naming its model id); a plain headline is one span. */
export function headlineSpans(s: DocSection): Span[] {
  if (s.headline_spans && s.headline_spans.length) return s.headline_spans;
  return s.headline ? [{ text: s.headline }] : [];
}

const plain = (t: string) => t.toLowerCase().replace(/[^\p{L}\p{N}%]+/gu, " ").trim();
/** Whether something in a section's blocks is this very sentence (a card, a line of a list, a cell). */
function saysIt(x: unknown, want: string): boolean {
  if (typeof x === "string") return plain(x) === want;
  if (Array.isArray(x)) return (x.length > 0 && x.every((i) => typeof i?.text === "string") && plain(x.map((i) => i.text).join("")) === want) || x.some((i) => saysIt(i, want));
  return !!x && typeof x === "object" && Object.values(x).some((v) => saysIt(v, want));
}
/** The headline drawn over a section: none where a block under it says the same sentence, as the first card of "What the filings show" does for a company
 *  with too few peers for a table (31 Dec 2026: the sentence stood twice, one under the other). */
export function shownHeadline(s: DocSection): Span[] {
  const head = headlineSpans(s), want = plain(head.map((x) => x.text).join(""));
  return want && saysIt(s.blocks ?? [], want) ? [] : head;
}

/** The key a block's scenes are sent under (serve_web.scenes_of): its id, else "<section id>:<kind>". */
export function blockKey(s: DocSection, b: Block): string {
  return b.id || `${s.id}:${b.kind}`;
}

/** A block's width on the 12-column grid of a wide screen: 12, 8, 6 or 4 (a phone shows every block across). */
export function spanOf(b: Block): 12 | 8 | 6 | 4 {
  const n = b.span ?? 12;
  return n >= 12 ? 12 : n >= 8 ? 8 : n >= 6 ? 6 : 4;
}

/** web205 (the cement theme's layer pages: a half-width scatter alone in its row, the right half of the card empty): the blocks' spans
 *  laid in rows of twelve as the page lays them; a row they do not fill gives its last block the rest, so no block sits beside empty space. */
export function fillRows(spans: (12 | 8 | 6 | 4)[]): (12 | 8 | 6 | 4)[] {
  const out = [...spans];
  let start = 0, sum = 0;
  const close = (end: number) => { if (end > start && sum < 12) out[end - 1] = Math.min(12, out[end - 1] + 12 - sum) as 12 | 8 | 6 | 4; };
  spans.forEach((n, i) => {
    if (sum + n > 12) { close(i); start = i; sum = 0; }
    sum += n;
  });
  close(spans.length);
  return out;
}

export type BlockRole = "visual" | "tiles" | "table" | "text" | "list";

const TILE_KINDS = new Set(["tiles", "kpi_tiles", "kpis", "stats"]);
const TEXT_KINDS = new Set(["text", "how_to_read", "note", "paragraphs", "prose"]);

/** How the page draws a block: its scene when the server sent one; tiles, a table (it has columns), text (rows of spans) or a plain list. */
export function blockRole(b: Block, scene?: SceneSet | null): BlockRole {
  if (scene && (scene.wide || scene.narrow)) return "visual";
  const rows = b.rows ?? [];
  if (TILE_KINDS.has(b.kind) || (rows.length > 0 && rows.every((r) => "label" in r && "value" in r))) return "tiles";
  if (b.visual && rows.length === 0) return "list";                         // a visual the server sent no scene for: its items as lines
  if ((b.columns ?? []).length > 0 || b.kind === "table") return "table";
  if (TEXT_KINDS.has(b.kind) || (rows.length > 0 && rows.every((r) => Array.isArray(r.spans) || typeof r.text === "string"))) return "text";
  return "list";
}

/** A row's cells by column id: docs/spec.py rows are {"key", "cells": {column id: cell}}; a flat row is its own cells. */
export function rowCells(r: Row): Record<string, unknown> {
  return isObj(r.cells) ? (r.cells as Record<string, unknown>) : r;
}

/** A row's key: the server's ("key", a symbol, a layer id or an item id), else its symbol. */
export function rowKey(r: Row, i: number): string {
  return String(r.key ?? r.symbol ?? i);
}

/** A table's columns: the block's own, else its first row's cell ids (a key, a symbol or a raw value is not a column). */
export function tableColumns(b: Block): DocColumn[] {
  if (b.columns && b.columns.length) return b.columns;
  const first = (b.rows ?? [])[0];
  if (!first) return [];
  return Object.keys(rowCells(first)).filter((k) => k !== "symbol" && k !== "key" && k !== "note" && !k.startsWith("_") && k !== "raw").map((k) => ({ id: k, label: k }));
}

/** The company a cell names ({"text", "name": SYM}), for a link to its page. */
export function cellName(c: unknown): string | undefined {
  return isObj(c) && typeof c.name === "string" && c.name ? c.name : undefined;
}

export type Tile = { label: string; value: string; ref?: string; sub?: string; series?: number[];
  /** feat207cmp: a company's colour index (its place in a comparison): the tile's top rule in its colour */
  ci?: number };
export function tiles(b: Block): Tile[] {
  const rows = (b.rows ?? []).length ? (b.rows ?? []) : Array.isArray(b.meta?.tiles) ? (b.meta?.tiles as Row[]) : [];
  return rows.map((r) => {
    const sub = r.sub == null || (Array.isArray(r.sub) && r.sub.length === 0) ? undefined : cellText(r.sub);
    // deep206web: the figure over the years, where the server sent it (the cover's "the line under a tile is the same figure over the years")
    const series = Array.isArray(r.series) ? (r.series as unknown[]).map((v) => (typeof v === "number" ? v : isObj(v) && typeof v.value === "number" ? v.value : null)).filter((v): v is number => v != null && Number.isFinite(v)) : [];
    return { label: cellText(r.label), value: cellText(r.value), ref: cellRef(r.value), sub, ...(series.length >= 2 ? { series } : {}),
      ...(typeof r.ci === "number" ? { ci: r.ci } : {}) };
  });
}

/** A text block's paragraphs, each a list of spans. */
export function paragraphs(b: Block): Span[][] {
  return (b.rows ?? []).map((r) => (Array.isArray(r.spans) ? (r.spans as Span[]) : [{ text: cellText(r.text ?? r) }]));
}

const ITEM_LISTS = ["items", "stages", "layers", "quarters", "points", "bars", "lanes", "parts", "dots", "tiles"];
const ITEM_SKIP = new Set(["key", "symbol", "value", "median", "lo", "hi", "n", "x", "q", "series", "cells", "steps", "products", "items", "parts", "a", "b", "side", "source", "metric", "color"]);

/** A plain list block's lines (rows the page has no richer reading of; a visual with no scene: its items in meta), each item's printed
 *  words and figures joined. */
export function listLines(b: Block): string[] {
  const fromRows = (b.rows ?? []).length > 0;
  const list = fromRows ? (b.rows ?? []) : (ITEM_LISTS.map((k) => b.meta?.[k]).find((v) => Array.isArray(v)) as Row[] | undefined) ?? [];
  return list.map((r) => {
    if (typeof r.text === "string") return r.text;
    const own = fromRows ? rowCells(r) : r;
    const vals = Object.entries(own).filter(([k]) => !ITEM_SKIP.has(k) && !k.startsWith("_")).map(([, v]) => cellText(v)).filter((t) => t && t !== DASH);
    return vals.join(" · ");
  }).filter(Boolean);
}

export function widthClass(phone: boolean): WidthClass {
  return phone ? "narrow" : "wide";
}

/** The scene for the width class, the other one when the server sent only one. */
export function pickScene(set: SceneSet | null | undefined, cls: WidthClass): SceneJSON | null {
  if (!set) return null;
  return set[cls] ?? set.wide ?? set.narrow ?? null;
}

// ---------- a scene as SVG primitives, in points (render/svg.py) ----------
export type Prim =
  | { t: "rect"; x: number; y: number; w: number; h: number; fill: string; stroke?: string; strokeW?: number; rx?: number; tip?: string }
  | { t: "line"; x1: number; y1: number; x2: number; y2: number; stroke: string; width: number; dash?: string }
  | { t: "poly"; points: string; fill: string }
  | { t: "circle"; cx: number; cy: number; r: number; fill: string; stroke?: string; tip?: string }
  | { t: "text"; x: number; y: number; text: string; size: number; fill: string; bold: boolean; head: boolean; anchor: "start" | "middle" | "end" };

const pt = (v: number) => Math.round(v * PT * 100) / 100;
export const color = (c: string | null | undefined) => (c ? `#${c}` : "none");
const ANCHOR = { left: "start", center: "middle", right: "end" } as const;

/** Every primitive of a scene, groups flattened, with page coordinates in points: a text's lines at their baselines, y + (i + 1) x line
 *  height - 0.28 x size (layout/scene.py Text.baselines), anchored at the box's left, middle or right. `lineHeight` is the tokens' (1.25). */
export function flatten(scene: SceneJSON, lineHeight: number, ox = 0, oy = 0, out: Prim[] = []): Prim[] {
  for (const it of scene.items ?? []) {
    if (it.t === "group") { flatten(it.scene, lineHeight, ox + it.x, oy + it.y, out); continue; }
    if (it.t === "rect") out.push({ t: "rect", x: pt(it.x + ox), y: pt(it.y + oy), w: pt(it.w), h: pt(it.h), fill: color(it.fill), stroke: it.stroke ? color(it.stroke) : undefined,
      strokeW: it.stroke ? it.stroke_w ?? 0.75 : undefined, rx: it.radius ? pt(it.radius) : undefined, tip: it.tip || undefined });
    else if (it.t === "line") out.push({ t: "line", x1: pt(it.x1 + ox), y1: pt(it.y1 + oy), x2: pt(it.x2 + ox), y2: pt(it.y2 + oy), stroke: color(it.color ?? "D8CFBA"),
      width: it.width ?? 0.75, dash: it.dash && it.dash.length ? it.dash.map(pt).join(" ") : undefined });
    else if (it.t === "poly") out.push({ t: "poly", points: it.points.map(([x, y]) => `${pt(x + ox)},${pt(y + oy)}`).join(" "), fill: color(it.fill) });
    else if (it.t === "circle") out.push({ t: "circle", cx: pt(it.cx + ox), cy: pt(it.cy + oy), r: pt(it.r), fill: color(it.fill), stroke: it.stroke ? color(it.stroke) : undefined, tip: it.tip || undefined });
    else if (it.t === "text") {
      const lh = (it.size * lineHeight) / PT;
      const align = (it.align ?? "left") as keyof typeof ANCHOR;
      const ax = it.x + ox + (align === "center" ? it.w / 2 : align === "right" ? it.w : 0);
      it.lines.forEach((ln, i) => {
        if (!ln) return;
        out.push({ t: "text", x: pt(ax), y: pt(it.y + oy + (i + 1) * lh - (it.size * 0.28) / PT), text: ln, size: it.size, fill: color(it.color ?? "1D1B17"),
          bold: !!it.bold, head: !!it.head, anchor: ANCHOR[align] ?? "start" });
      });
    }
  }
  return out;
}

/** The scene's own size in points (its viewBox). */
export function sceneBox(scene: SceneJSON): { w: number; h: number } {
  return { w: pt(scene.w), h: pt(scene.h) };
}

/** The words a scene shows, for its accessible name and its text alternative (the visual's title, then how to read it). */
export function sceneLabel(scene: SceneJSON, block?: Block): string {
  return [block?.title || scene.title, block?.how_to_read || scene.how_to_read].filter(Boolean).join(". ");
}

/** Every (model id, printed text) the page shows, in reading order: what the parity check reads (gates/parity.py does the same on the
 *  server); a test reads the page's text against it. */
export function printed(spec: DocSpecWeb): { ref: string; text: string }[] {
  const out: { ref: string; text: string }[] = [];
  const walk = (x: unknown) => {
    if (Array.isArray(x)) { x.forEach(walk); return; }
    if (!isObj(x)) return;
    const ref = x.ref, text = typeof x.text === "string" ? x.text : typeof x.display === "string" ? x.display : undefined;
    if (typeof ref === "string" && ref && text !== undefined) out.push({ ref, text });
    for (const [k, v] of Object.entries(x)) if (k !== "ref" && k !== "text" && k !== "display") walk(v);
  };
  walk(spec.header ?? {});
  for (const s of spec.sections ?? []) {
    walk(s.headline_spans ?? []);
    for (const b of s.blocks ?? []) { walk(b.rows ?? []); walk(b.meta ?? {}); }
  }
  return out;
}

/** rel206 (RELIANCE: "Why each has no value is in the table of every measure", with that table folded into its chart): words that send a
 *  reader to the table of every measure are left out where the page doesn't draw that table with its empty rows. */
export function withoutTablePointer(b: Block, tableDrawn: boolean): Block {
  if (tableDrawn || !b.rows?.length) return b;
  const points = (t: unknown) => typeof t === "string" && /^\s*Why each has no value is in the table of every measure\.$/.test(t);
  let cut = false;
  const rows = b.rows.map((r) => {
    if (!Array.isArray(r.spans)) return r;
    const spans = (r.spans as { text?: unknown }[]).filter((x) => { const p = points(x?.text); cut = cut || p; return !p; });
    return { ...r, spans };
  });
  return cut ? { ...b, rows: rows as Block["rows"] } : b;
}

/* deep206web (web205's leftover: RELIANCE's "Every oil and gas measure" had 8 of 14 rows saying "Not applicable"): in a table of measures
 * that says why a measure has no value (a "Why…" column), the rows with no figure at all are taken out of the table, three or more of
 * them, and said in a line under it, grouped by what they say ("Not applicable: A, B and C (does not apply here)."), so the table holds
 * the figures; the "Why" column goes when no row left needs it. */
export type EmptyRows = { block: Block; lines: string[] };
const hasFigure = (c: unknown) => isObj(c) && typeof c.value === "number";
const andList = (xs: string[]) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
export function splitEmptyRows(b: Block): EmptyRows {
  const cols = tableColumns(b);
  const rows = b.rows ?? [];
  const why = cols.find((c) => /^why\b/i.test(c.label ?? ""));
  if (!why || cols.length < 3) return { block: b, lines: [] };
  const [nameCol, statusCol] = [cols[0], cols.find((c, i) => i > 0 && c !== why)!];
  const empty = (r: Row) => { const cs = rowCells(r); return !Object.values(cs).some(hasFigure) && cellText(cs[statusCol.id]) !== DASH; };
  const gone = rows.filter(empty);
  if (gone.length < 3 || gone.length === rows.length) return { block: b, lines: [] };
  const groups = new Map<string, { status: string; why: string; names: string[] }>();
  for (const r of gone) {
    const cs = rowCells(r);
    const status = cellText(cs[statusCol.id]), w = cellText(cs[why.id]);
    const k = `${status}|${w}`;
    const g = groups.get(k) ?? { status, why: w === DASH ? "" : w, names: [] };
    g.names.push(cellText(cs[nameCol.id]));
    groups.set(k, g);
  }
  const lines = [...groups.values()].map((g) => `${g.status}: ${andList(g.names)}${g.why ? ` (${g.why.replace(/\.$/, "").replace(/^./, (x) => x.toLowerCase())})` : ""}.`);
  const kept = rows.filter((r) => !empty(r));
  const needWhy = kept.some((r) => cellText(rowCells(r)[why.id]) !== DASH);
  return { block: { ...b, rows: kept, columns: needWhy ? cols : cols.filter((c) => c !== why) }, lines };
}

/* deep206web (coordinator, HDFCBANK's "What most investors miss": 1,960 px of five stacked blocks, "Every check run" and "More checks run"
 * one list split in two, a filing table repeating the checks, all-dash checks as full rows): the section's check tables become one.
 *  - a table whose columns are a subset of an earlier table's, keyed by the same first column, joins it (its missing cells a dash). Rel236:
 *    a column is the same one only when its id AND its heading are (`sameColumn`): the statements' second five years came under the first
 *    five years' headings, as both tables number their columns y0 to y4;
 *  - a two-column table of words keyed by that first column ("Where each fact is filed"; never a column of figures) puts its sources under the names of the rows it names,
 *    each a link where the server gave one (`sources`), and goes;
 *  - in the joined table, rows that stand out come first; rows with no figure that don't stand out are said in a line under it, grouped
 *    by where they stand ("Checked, nothing to show. Not filed in the filings stored: A and B."). */
export type LinkPart = { text: string; url?: string };
const keyText = (r: Row, col: string) => cellText(rowCells(r)[col]);
const heading = (c: DocColumn) => (c.label ?? c.id).trim().toLowerCase();
/** The one rule for putting a table's rows under another's headings: each column has the same id, the same heading and the same kind. */
export const sameColumn = (a: DocColumn, b: DocColumn) => a.id === b.id && heading(a) === heading(b) && !!a.numeric === !!b.numeric;
export function composeCheckTables(all: Block[]): { blocks: Block[]; lines: Map<Block, string[]> } {
  const lines = new Map<Block, string[]>();
  const tables = all.filter((b) => b.kind === "table" && tableColumns(b).length >= 2);
  let out = [...all];
  for (const main of tables) {
    if (!out.includes(main)) continue;
    const mc = tableColumns(main), key = mc[0].id;
    if (mc.slice(1).every((c) => c.numeric)) continue;             // a table of figures (a statement, a span of years) is no list of checks: it stays whole
    let merged: Block = main;
    let changed = false;
    for (const t of tables) {
      if (t === main || !out.includes(t) || out.indexOf(t) < out.indexOf(main)) continue;
      const tc = tableColumns(t);
      if (tc[0].id !== key) continue;
      if (tc.length >= 3 && tc.every((c) => mc.some((m) => sameColumn(m, c)))) {
        merged = { ...merged, rows: [...(merged.rows ?? []), ...(t.rows ?? [])] };
        out = out.filter((b) => b !== t); changed = true;
        continue;
      }
      const names = new Set((merged.rows ?? []).map((r) => keyText(r, key)));
      if (tc.length === 2 && !tc[1].numeric && (t.rows ?? []).length > 0 && (t.rows ?? []).every((r) => names.has(keyText(r, key)))) {
        const col = tc[1];
        const by = new Map<string, LinkPart[]>();
        for (const r of t.rows ?? []) {
          const c = rowCells(r)[col.id];
          const url = isObj(c) && typeof c.url === "string" ? c.url : undefined;
          const list = by.get(keyText(r, key)) ?? [];
          list.push({ text: cellText(c), url });
          by.set(keyText(r, key), list);
        }
        // (each source under its check's name, a link where the server gave one: no column of its own, mostly empty)
        const first = (c: unknown) => (isObj(c) ? c : { text: cellText(c) });
        merged = { ...merged, rows: (merged.rows ?? []).map((r) => { const ps = by.get(keyText(r, key)); return ps ? { ...r, cells: { ...rowCells(r), [key]: { ...first(rowCells(r)[key]), sources: ps, sources_label: col.label } } } : r; }) };
        out = out.filter((b) => b !== t); changed = true;
      }
    }
    if (!changed) continue;
    // what stands out first, then the rest as the server ordered them; rows with no figure and nothing standing out said in a line
    const cols = tableColumns(merged);
    const outCol = cols.find((c) => /^stands out$/i.test(c.label ?? ""));
    const whereCol = cols.find((c) => /^where it stands$/i.test(c.label ?? ""));
    const figCols = cols.filter((c) => (merged.rows ?? []).some((r) => typeof (rowCells(r)[c.id] as { value?: unknown } | undefined)?.value === "number"));
    const stands = (r: Row) => !!outCol && /^yes$/i.test(keyText(r, outCol.id));
    const quiet = (r: Row) => !stands(r) && figCols.length > 0 && figCols.every((c) => keyText(r, c.id) === DASH) 
      && !Object.values(rowCells(r)).some((c) => isObj(c) && Array.isArray(c.sources));     // (a row with its filing's link stays a row)
    let rows = [...(merged.rows ?? [])].sort((a, b) => Number(stands(b)) - Number(stands(a)));
    const q = whereCol ? rows.filter(quiet) : [];
    let said: string[] = [];
    if (q.length >= 2 && q.length < rows.length) {
      const groups = new Map<string, string[]>();
      for (const r of q) { const w = keyText(r, whereCol!.id); groups.set(w, [...(groups.get(w) ?? []), keyText(r, key)]); }
      rows = rows.filter((r) => !quiet(r));
      said = [`Checked, nothing to show. ${[...groups.entries()].map(([w, ns]) => `${w}: ${andList(ns)}.`).join(" ")}`];
    }
    merged = { ...merged, rows };
    if (said.length) lines.set(merged, said);
    out = out.map((b) => (b === main ? merged : b));
  }
  return { blocks: out, lines };
}

/** What a table is called to a screen reader: its title and the section it is in, numbered when that section has two of the same title. A page's
 *  parts each have "Figures to read with care" and "What the largest do", and nine tables answered to one name (Release 236). */
export function tableName(section: DocSection, block: Block): string {
  const own = String(block.title || "Table").trim(), part = String(section.title || "").trim();
  const same = (section.blocks ?? []).filter((b) => String(b.title || "Table").trim() === own);
  const nth = same.indexOf(block) + 1;
  return `${own}${part && part !== own ? `: ${part}` : ""}${same.length > 1 && nth > 0 ? ` (${nth})` : ""}`;
}
