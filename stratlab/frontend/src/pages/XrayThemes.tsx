import { Link } from "react-router-dom";
import { dateOnly, pctPlain } from "../lib/format";
import { Notes, type Column } from "../components/kit";
import { BoxRow, DateTile, Rows, Tag } from "../components/kit/blocks";
import { BehindPart, Key, type BehindRow } from "../components/viz";

// cdeck4a (research pick 3): the X-ray's themes, checks of the filings and "what changed" across your holdings (GET /holdings/xray
// `flags_themes`). Facts about your own holdings, read from what StratLab stores: never a call on any of them. The checks are shown only
// to the readers the site opens them to (COMPANY_FLAGS_AUDIENCE: the server leaves `flags` out for everyone else).
type Held = { symbol: string; name: string; part?: string; url: string };
type Theme = { theme: string; url: string; market: string; value: number; pct: number | null; holdings: Held[] };
type Check = { id: string; name: string; period?: string };
type FlagRow = { symbol: string; name: string; url: string; built_at: string; checks_run: number; stand_out: Check[]; positives: Check[] };
type ChangeCard = { symbol: string; name: string; url: string; date: string; since: string; kind: string; lines: string[];
  filing: { date?: string; title?: string; url?: string } | null };
export type FlagsThemes = {
  themes: { themes: Theme[]; more?: number; total: number; none: { label: string; pct: number | null; value: number; count: number } | null; note: string };
  flags: { holdings: FlagRow[]; decks: number; read: number; count: number; carry: number; note: string } | null;
  changes: { cards: ChangeCard[]; read: number };
};

const pct = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v, 1));
const company = (h: { name: string; url: string }) => <Link to={h.url}>{h.name}</Link>;

/** The themes as parts of one bar, with the stocks in no theme last. */
export function themeShares(t: FlagsThemes["themes"]): { name: string; value: number; pct: number | null; holdings?: string[] }[] {
  return [...t.themes.map((r) => ({ name: r.theme, value: r.value, pct: r.pct, holdings: r.holdings.map((h) => h.name) })), ...(t.none ? [{ name: t.none.label, value: t.none.value, pct: t.none.pct }] : [])];
}

/** The two cards under the X-ray's picture made from your holdings' own decks: what the filings show, and what changed. */
export function themeRows(ft: FlagsThemes): BehindRow[] {
  const { flags: f, changes: c } = ft;
  return [
    ...(f ? [{ id: "x-checks", open: "main", name: "What the filings show", count: f.carry, what: "the checks of the filings that stand out on your holdings' own decks", testId: "xray-flags", csv: { name: "holdings filing checks", columns: FLAG_COLS, rows: f.holdings },
      body: () => (<BehindPart label="What the filings show">
        <p className="k-note">{`${f.carry} of the ${f.decks} holdings with a company deck built carry a check that stands out.`}</p>
        {f.holdings.length === 0 ? <p className="k-note">None of your holdings has a company deck built yet: open one from its company page.</p> : <>
          <Key items={[{ tone: "orange", text: "Stands out" }, { tone: "up", text: "Positive" }]} />
          <Rows label="What the filings show, a holding each" scroll={f.holdings.length > 6 ? 560 : undefined}>{f.holdings.map((r) => (
            <BoxRow key={r.symbol} name={company(r)} under={r.built_at ? `deck of ${dateOnly(r.built_at)}` : undefined} value={r.built_at ? "" : undefined}
              below={<div className="xr-tags">{r.stand_out.length ? r.stand_out.map((q) => <Tag key={q.id} tint="orange">{q.name}</Tag>) : <Tag>No check stands out</Tag>}{r.positives.map((q) => <Tag key={q.id} tint="green">{q.name}</Tag>)}</div>} />))}</Rows></>}
        <Notes items={[f.note, `Read for your ${f.read} largest of ${f.count} stocks.`]} />
      </BehindPart>) } satisfies BehindRow] : []),
    ...(c.cards.length ? [{ id: "x-changes", open: "side", name: "What changed since the last deck", count: c.cards.length, what: "your holdings whose company deck has a newer version, or a results-day note", testId: "xray-changes", csv: { name: "holdings what changed", columns: CHANGE_COLS, rows: changeLines(c.cards) },
      body: () => (<BehindPart label="What changed">
        <Rows label="What changed, a holding each" scroll={c.cards.length > 4 ? 560 : undefined}>{c.cards.map((k) => { const day = k.kind === "results_day"; return (
          <BoxRow key={k.symbol} lead={<DateTile date={k.date} tint={day ? "green" : "blue"} />} name={company(k)} tags={<Tag tint={day ? "green" : "blue"}>{day ? "Results day" : "New deck"}</Tag>}
            actions={k.filing?.url ? <a className="btn quiet sm" href={k.filing.url} target="_blank" rel="noreferrer">{`Results filing${k.filing.date ? ` of ${dateOnly(k.filing.date)}` : ""}`}</a> : undefined}
            below={<ul className="xr-said">{k.lines.map((l) => <li key={l}>{l}</li>)}</ul>}>{k.since ? `since ${dateOnly(k.since)}` : undefined}</BoxRow>); })}</Rows>
        <Notes items={["Your holdings whose company deck has a newer version, or a results-day note.", "From each company's filings and stored figures, as its own deck states them."]} />
      </BehindPart>) } satisfies BehindRow] : []),
  ];
}

export const THEME_COLS: Column<Theme>[] = [
  { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => (r.url ? <a href={r.url}>{r.theme}</a> : r.theme), sortValue: (r) => r.theme, csv: (r) => r.theme },
  { key: "p", header: "Share of your stocks", numeric: true, cell: (r) => pct(r.pct), sortValue: (r) => r.pct, csv: (r) => r.pct },
  { key: "h", header: "Your holdings in it", wrap: true, cell: (r) => (r.holdings.length ? r.holdings.map((h, i) => <span key={h.symbol}>{i ? ", " : ""}{company(h)}</span>) : "–"), csv: (r) => r.holdings.map((h) => h.name).join(", ") },
];
export const FLAG_COLS: Column<FlagRow>[] = [
  { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (r) => company(r), sortValue: (r) => r.name, csv: (r) => r.name },
  { key: "c", header: "Checks that stand out", wrap: true, cell: (r) => (r.stand_out.length ? r.stand_out.map((c) => c.name).join("; ") : "No check stands out"), sortValue: (r) => -r.stand_out.length },
  { key: "p", header: "Positives filed", wrap: true, cell: (r) => (r.positives.length ? r.positives.map((c) => c.name).join("; ") : "–") },
  { key: "d", header: "Deck of", cell: (r) => (r.built_at ? dateOnly(r.built_at) : "–"), sortValue: (r) => r.built_at, csv: (r) => r.built_at },
];
type ChangeLine = { name: string; kind: string; date: string; since: string; line: string; filing: string };
export const changeLines = (cards: ChangeCard[]): ChangeLine[] => cards.flatMap((k) => k.lines.map((line) => ({ name: k.name, kind: k.kind === "results_day" ? "Results day" : "New deck", date: k.date, since: k.since, line, filing: k.filing?.url ?? "" })));
export const CHANGE_COLS: Column<ChangeLine>[] = [
  { key: "n", header: "Holding", rowHeader: true, cell: (r) => r.name }, { key: "k", header: "What", cell: (r) => r.kind }, { key: "d", header: "Date", cell: (r) => r.date }, { key: "s", header: "Since", cell: (r) => r.since || "–" }, { key: "l", header: "What changed", cell: (r) => r.line }, { key: "f", header: "Results filing", cell: (r) => r.filing || "–" },
];
