import { memo, useDeferredValue, useMemo, type ReactNode } from "react";
import { Card, CardHead, usePhone } from "../kit";
import { composeCheckTables, fillRows, splitEmptyRows, tableName, withoutTablePointer, tableColumns, blockHeadlineSpans, blockKey, blockRole, headerDay, headlineSpans, sameHeading, sourceLine, spanOf, widthClass, type Block, type DocSection, type DocSpecWeb, type SceneSet, type WidthClass } from "./docspec";
import { Spans } from "./blocks/Spans";
import { TableBlock } from "./blocks/TableBlock";
import { ListBlock, TextBlock } from "./blocks/TextBlock";
import { TilesBlock } from "./blocks/TilesBlock";
import { VisualBlock } from "./blocks/VisualBlock";
import { foldedTables, MARKET_MONEY, nativeKind, scorecardOf } from "../chart/web/model";
import { PiecesCtx, usePieces } from "./usePieces";
import "./docspec.css";

/* The theme page from the server's web DocSpec (theme engine release 2): every section is a card, its headline the server's words and
 * figures, its blocks drawn by kind (a visual from its scene, tiles, a table, text). The page formats, counts and lays out nothing of its own:
 * the figures are the model's, printed as the analysis deck and the guide print them (gates/parity.py checks that on the server). */

function roleOf(section: DocSection, block: Block, scenes: Record<string, SceneSet>) {
  // web203: a visual the page draws as a web chart from its own data is a visual whether or not a scene came with it
  return block.visual && nativeKind(block) ? "visual" : blockRole(block, scenes[blockKey(section, block)]);
}

function BlockView({ section, block, scenes, cls, region, money, span, note, lines }: { section: DocSection; block: Block; scenes: Record<string, SceneSet>; cls: WidthClass; region?: string; money?: string; span: number; note?: string; lines?: string[] }) {
  const set = scenes[blockKey(section, block)];
  const role = roleOf(section, block, scenes);
  const body = role === "visual" ? <VisualBlock block={block} scenes={set} cls={cls} region={region} money={money} note={note} />
    : role === "tiles" ? <TilesBlock block={block} />
    : role === "table" ? <TableBlock block={block} region={region} lines={lines} name={tableName(section, block)} />
    : role === "text" ? <TextBlock block={block} region={region} />
    : <ListBlock block={block} />;
  const action = blockHeadlineSpans(block);
  return (
    <div className="te-block" data-span={span} data-kind={block.kind} data-role={role} data-wide={role === "table" && tableColumns(block).length >= 7 ? "" : undefined}>
      {action.length > 0 && <p className="te-action" data-testid="te-block-headline"><Spans spans={action} region={region} /></p>}
      {block.title && role !== "visual" && <h3 className="te-block-title">{block.title}</h3>}
      {body}
      {role !== "visual" && block.how_to_read && <p className="k-note">{block.how_to_read}</p>}
      {role !== "visual" && block.excluded_note && <p className="k-note">{block.excluded_note}</p>}
    </div>
  );
}

/* cdeck4b (company plan 2.1, phase 4): the company page draws the company deck's web DocSpec ("company_web") with the same view: `subject`
 * "company" names it as the company's (its test id, its as-of line and what was left out), and `after(section)` adds the page's own
 * controls under a section (the sliders of "What the price assumes"), which only pick among the server's cells. */
/** int198 fix (ui-lint R27/R29): a table of five or more columns takes the whole row on a desktop, whatever its print span; half a row
 *  shows four columns at most, and a hidden column is a broken table. */
function webSpan(block: Block, role: string): 12 | 8 | 6 | 4 {
  return role === "table" && tableColumns(block).length >= 5 ? 12 : spanOf(block);
}

/** One section's card. Kept as it is while its own part of the page is (F5: every price read drew all 25 again). `after`: the page's own controls
 *  under it; the page keeps the same function from one drawing to the next. */
const SectionCard = memo(function SectionCard({ s, sc, cls, region, money, source, after }: { s: DocSection; sc: Record<string, SceneSet>; cls: WidthClass;
  region?: string; money?: string; source: string; after?: (section: DocSection) => ReactNode }) {
  const head = headlineSpans(s), spanText = (x: typeof head) => x.map((i) => i.text).join("");
  return (
    <Card id={`te-${s.id}`} label={s.title || s.id} testId={`te-section-${s.id}`}>
      {s.title && <CardHead title={s.title} />}
      {head.length > 0 && <p className="k-lede" data-testid="te-headline"><Spans spans={head} region={region} /></p>}
      <div className="te-blocks">
        {(() => {
          // deep206web: a table that only repeats a chart beside it is folded into that chart (its note moves under the chart)
          const composed = composeCheckTables(s.blocks ?? []);
          const all = composed.blocks;
          const fold = foldedTables(all);
          const notes = new Map<number, string>();
          fold.forEach((j, i) => { const n = [all[i].how_to_read, all[i].excluded_note].filter(Boolean).join(" "); if (n) notes.set(j, [notes.get(j), n].filter(Boolean).join(" ")); });
          // deep206web: a measures table's rows with no figure (three or more) are said in a line under it, not as rows; a line the
          // section already says (its "Not disclosed: …" text names every one of them) is not said twice
          const said = (names: string, i: number) => all.some((o, k) => k !== i && o.kind !== "table" && names.split(/, | and /).every((n) => JSON.stringify(o).includes(n)));
          const everyRow = all.some((b, i) => b.id === "lens_table" && !fold.has(i) && splitEmptyRows(b).lines.length === 0);
          const bs = all.map((b0, i) => {
            if (b0.kind !== "table") return { b: withoutTablePointer(b0, everyRow), i, lines: [] as string[] };
            const sp = splitEmptyRows(b0);
            return { b: sp.block, i, lines: [...(composed.lines.get(b0) ?? []), ...sp.lines.filter((l) => !said(l.slice(l.indexOf(": ") + 2).replace(/ \(.*$/, "").replace(/\.$/, ""), i))] };
          }).filter(({ i }) => !fold.has(i));
          const raw = bs.map(({ b }) => webSpan(b, roleOf(s, b, sc)));
          // deep206web (HDFCBANK's price grid: two columns in the left half of the card, the right half empty, the tiles under it):
          // a heat grid of three columns or fewer takes half the row, and tiles that follow it sit beside it
          bs.forEach(({ b }, k) => {
            const nx = bs[k + 1];
            if (b.kind !== "scorecard" || !nx || (nx.b.kind !== "kpi_tiles" && roleOf(s, nx.b, sc) !== "tiles")) return;
            const g = scorecardOf(b);
            if (g.heat?.mode === "grid" && g.cols.length <= 3) { raw[k] = 6; raw[k + 1] = 6; }
          });
          const spans = fillRows(raw);
          // a block named as its section, or as the headline over it, says the name once
          return bs.map(({ b, i, lines: bl }, k) => <BlockView key={b.id || `${b.kind}-${i}`} section={s} block={b.title && [s.title ?? "", spanText(head)].some((t) => sameHeading(t, b.title!)) ? { ...b, title: "" } : b} scenes={sc} cls={cls} region={region} money={money} span={spans[k]} note={notes.get(i)} lines={bl} />);
        })()}
      </div>
      {after?.(s)}
      <p className="te-source" data-testid="te-source">{source}</p>
    </Card>
  );
});

const NO_SCENES: Record<string, SceneSet> = {};
export const sectionCardId = (s: { id: string }) => `te-${s.id}`;

/** The day a spec's figures are of, and what was left out of it, in its page's own words. */
export const asOfLine = (spec: DocSpecWeb, of: string): string | null => (headerDay(spec.header, "prices_as_of") ? `${of}, prices to the ${headerDay(spec.header, "prices_as_of")} close.` : null);
export const omittedLine = (spec: DocSpecWeb, what: string): string | null => ((spec.omitted ?? []).length ? `Not shown for this ${what}: ${(spec.omitted ?? []).map((o) => `${o.title || (o.section || o.id || "").replace(/_/g, " ").replace(/kpis/, "measures")}${o.why ? ` (${o.why})` : ""}`).join("; ")}.` : null);

export function DocSpecView({ spec: given, scenes, region, subject = "theme", only, after, later, onWhole }: { /** one section, or a few that belong together, alone (a box of its page); the page says the day and what was left out itself */ only?: string | string[]; spec: DocSpecWeb; scenes?: Record<string, SceneSet> | null;
  region?: string; subject?: "theme" | "company" | "compare"; after?: (section: DocSection) => ReactNode;
  /** The ids of what the page draws under the sections once they are all in (their links wait for them), and when they are. */
  later?: string[]; onWhole?: (whole: boolean) => void }) {
  // the same page read again (newer figures) is worked out beside what is on the screen, not in one stop
  const key = Array.isArray(only) ? only.join(",") : only;
  const one = useMemo(() => (key ? { ...given, sections: given.sections.filter((s) => key.split(",").includes(s.id)), omitted: [] } : given), [given, key]);
  const spec = useDeferredValue(one);
  const sc = useDeferredValue(scenes) ?? NO_SCENES;
  const { has, whole, rest, ctx } = usePieces(spec.sections.map(sectionCardId), { later, onWhole });
  const cls = widthClass(usePhone());
  const source = sourceLine(spec.header);
  const co = subject === "company";
  // feat207cmp: a comparison of companies is drawn as a company's deck is; its test ids and words name it
  const cmp = subject === "compare";
  const tid = cmp ? "compare-v2" : co ? "company-v2" : "theme-v2";
  const asOf = only ? null : asOfLine(spec, cmp ? "Figures from each company's filings" : co ? "Figures from the company's filings" : "Figures from the theme's model"), left = omittedLine(spec, cmp ? "comparison" : co ? "company" : "theme");
  // (rel225: a page whose header names no unit counts in its own market's money, never rupees on a US page)
  const money = typeof spec.header?.unit === "string" && spec.header.unit ? spec.header.unit : MARKET_MONEY[region ?? ""];
  return (
    <div className="te-page" data-testid={only ? `${tid}-part` : tid} data-theme-id={spec.theme_id}>
      {asOf && <p className="k-note" data-testid={`${tid}-asof`}>{asOf}</p>}
      <PiecesCtx.Provider value={ctx}>{spec.sections.map((s) => has(sectionCardId(s)) && <SectionCard key={s.id} s={s} sc={sc} cls={cls} region={region} money={money} source={source} after={after} />)}</PiecesCtx.Provider>
      {rest}
      {whole && left && <p className="k-note" data-testid={`${tid}-omitted`}>{left}</p>}
    </div>
  );
}
