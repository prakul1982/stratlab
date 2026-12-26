import { Link } from "react-router-dom";
import { dateOnly, pctPlain } from "../lib/format";
import { DataTable, Notes, type Column } from "../components/kit";
import { BehindPart, type BehindRow } from "../components/viz";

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


/** The parts under the X-ray's picture that these three make: by theme, the checks of the filings, what changed. */
export function themeRows(ft: FlagsThemes): BehindRow[] {
  const { themes: t, flags: f, changes: c } = ft;
  const rows = [...t.themes, ...(t.none ? [{ theme: t.none.label, url: "", market: "", value: t.none.value, pct: t.none.pct, holdings: [] as Held[] }] : [])];
  return [
    { id: "x-themes", name: "Your stocks by theme", tab: "Themes", count: t.themes.length, what: "the share of the money in the stocks you hold directly", testId: "xray-themes", csv: { name: "holdings by theme", columns: THEME_COLS, rows },
      body: () => (<BehindPart label="Your stocks by theme">
        <p className="k-note">The share of the money in the stocks you hold directly.</p>
        {t.themes.length === 0 && !t.none ? <p className="k-note">No stocks to place in themes.</p> : <DataTable label="Your stocks by theme" columns={THEME_COLS} rows={rows} rowKey={(r) => r.theme} />}
        <Notes items={[t.note, ...(t.more ? [`${t.more} more theme${t.more === 1 ? "" : "s"} not listed.`] : [])]} />
      </BehindPart>) },
    ...(f ? [{ id: "x-checks", name: "What most investors miss, across your holdings", tab: "Checks on filings", count: f.carry, what: "the checks of the filings that stand out on your holdings' own decks", testId: "xray-flags", csv: { name: "holdings filing checks", columns: FLAG_COLS, rows: f.holdings },
      body: () => (<BehindPart label="Checks of the filings">
        <p className="k-note">{`${f.carry} of the ${f.decks} holdings with a company deck built carry a check that stands out.`}</p>
        {f.holdings.length === 0 ? <p className="k-note">None of your holdings has a company deck built yet: open one from its company page.</p>
          : <DataTable label="Checks of the filings across your holdings" columns={FLAG_COLS} rows={f.holdings} rowKey={(r) => r.symbol} />}
        <Notes items={[f.note, `Read for your ${f.read} largest of ${f.count} stocks.`]} />
      </BehindPart>) } satisfies BehindRow] : []),
    ...(c.cards.length ? [{ id: "x-changes", name: "What changed since the last deck", tab: "What changed", count: c.cards.length, what: "your holdings whose company deck has a newer version, or a results-day note", testId: "xray-changes",
      body: () => (<BehindPart label="What changed">
        <p className="k-note">Your holdings whose company deck has a newer version, or a results-day note.</p>
        {c.cards.map((k) => (
          <div key={k.symbol} className="xr-block">
            <h3 className="k-sub">{company(k)} <span className="k-note">{k.kind === "results_day" ? "results-day note of" : "deck of"} {dateOnly(k.date)}{k.since ? `, since ${dateOnly(k.since)}` : ""}</span></h3>
            <ul className="k-list xr-said">{k.lines.map((l) => <li key={l}>{l}</li>)}</ul>
            {k.filing?.url && <p className="k-note"><a href={k.filing.url} target="_blank" rel="noreferrer">Results filing{k.filing.date ? ` of ${dateOnly(k.filing.date)}` : ""}</a></p>}
          </div>))}
        <Notes items={["From each company's filings and stored figures, as its own deck states them."]} />
      </BehindPart>) } satisfies BehindRow] : []),
  ];
}

const THEME_COLS: Column<Theme>[] = [
  { key: "t", header: "Theme", rowHeader: true, wrap: true, cell: (r) => (r.url ? <a href={r.url}>{r.theme}</a> : r.theme), sortValue: (r) => r.theme, csv: (r) => r.theme },
  { key: "p", header: "Share of your stocks", numeric: true, cell: (r) => pct(r.pct), sortValue: (r) => r.pct, csv: (r) => r.pct },
  { key: "h", header: "Your holdings in it", wrap: true, cell: (r) => (r.holdings.length ? r.holdings.map((h, i) => <span key={h.symbol}>{i ? ", " : ""}{company(h)}</span>) : "–"), csv: (r) => r.holdings.map((h) => h.name).join(", ") },
];
const FLAG_COLS: Column<FlagRow>[] = [
  { key: "n", header: "Holding", rowHeader: true, wrap: true, cell: (r) => company(r), sortValue: (r) => r.name, csv: (r) => r.name },
  { key: "c", header: "Checks that stand out", wrap: true, cell: (r) => (r.stand_out.length ? r.stand_out.map((c) => c.name).join("; ") : "No check stands out"), sortValue: (r) => -r.stand_out.length },
  { key: "p", header: "Positives filed", wrap: true, cell: (r) => (r.positives.length ? r.positives.map((c) => c.name).join("; ") : "–") },
  { key: "d", header: "Deck of", cell: (r) => (r.built_at ? dateOnly(r.built_at) : "–"), sortValue: (r) => r.built_at, csv: (r) => r.built_at },
];
