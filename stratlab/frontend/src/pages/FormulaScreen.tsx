import { lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { api, type ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fmtDate, marketTz, price } from "../lib/format";
import { REGION_NAME, screenCap, screenNum, type Region } from "../lib/research";
import { FORMULA_SCREENS } from "../lib/planFeatures";
import "./formula.css";
import { CalmHead, PictureWait, PopButton } from "../components/viz";
import { Star, Trash } from "../components/Icons";
import {
  Card, CardHead, CheckField, ConfirmDialog, CsvButton, DataTable, Disclosure, EmptyState, ErrorState, Field, Notice, PlanNote, Select, Skeleton,
  type Column,
} from "../components/kit";

// feat118: "Backtest this screen" is its own chunk, fetched when the Backtest view is opened
const ScreenBacktest = lazy(() => import("./ScreenBacktest"));

/* feat108: a screen written as a formula ("ROCE > 20 AND Close > SMA(200)") over the stored fundamentals and the price indicators worked out
 * after each close; plain words turned into a formula by the AI builder; ready-made scans named for their rules; saved formula screens with a
 * daily message of new matches (Basic and up) and the results as a CSV (Basic and up). Loaded only when the Screener's Formula view is
 * opened, so neither the landing page nor the Screener's first load carries it. Facts only: the companies meet the person's own rules. */

interface FieldInfo { id: string; label: string; unit: string; help: string; kind: "fundamental" | "price"; periods?: number[] }
interface Scan { id: string; group: string; name: string; formula: string; region?: Region; untested?: string[] }
interface Saved { id: string; name: string; region: Region; formula: string; notify: boolean; matched_count: number; created_at: string }
interface SavedPage { items: Saved[]; limit: number | null; count: number; alerts: boolean; alerts_plan: string }
interface Meta extends SavedPage { fields: FieldInfo[]; scans: Scan[]; prices: Record<Region, { as_of: string | null; stocks: number }>; limits: { text: number } }
interface ColumnInfo { id: string; label: string; unit: string }
type Row = { symbol: string; name: string } & Record<string, number | string | null>;
interface Result {
  region: Region; formula: string; fields: string[]; columns: ColumnInfo[]; total: number; rows: Row[]; indexed: number; priced: number;
  as_of: string | null; prices_as_of: string | null; uses_prices: boolean;
}
interface Described { formula: string; notes: string[]; used_ai: boolean; error?: string; usage?: { ai_used: number; ai_limit: number | null } | null }

const START = "ROCE > 20 AND Sales growth 3Y > 15 AND Debt to equity < 0.5 AND Close > SMA(200)";

function cellOf(c: ColumnInfo, v: number | string | null, region: Region): ReactNode {
  if (v == null || typeof v === "string") return v ?? "–";
  if (c.id === "market_cap") return screenCap(v, region);
  if (c.unit === "price") return price(v, region === "IN" ? "INR" : "USD");
  if (c.unit === "%") return screenNum(v, 1, "%");
  if (c.unit === "x") return screenNum(v, 2);
  return Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en-IN") : screenNum(v, v % 1 === 0 ? 0 : 1);
}

export function FormulaScreen({ region, onRegion, switches, view = "formula" }: { region: Region; /** a saved screen opened from the other market takes the page there */ onRegion: (r: Region) => void; switches: ReactNode; /** the formula itself, or what it would have done (picture 73) */ view?: "formula" | "backtest" }) {
  const { fail, notify, me } = useApp();
  // Release 241: Backtest on the filters arrives with them written as a formula, and with the ones a formula has no field for; ?f= is a link's own formula
  const came = useLocation().state as { formula?: string; left?: string[] } | null;
  const [params, setParams] = useSearchParams(), testing = view === "backtest";
  const [left] = useState(came?.left);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null), [metaTries, setMetaTries] = useState(0);
  const [down, setDown] = useState<string | null>(null);         // the server's fault, not the formula's: never said to be a line to correct
  const [formula, setFormula] = useState(came?.formula || params.get("f")?.slice(0, 2000) || START);
  const [problem, setProblem] = useState<string | null>(null);
  const [out, setOut] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [words, setWords] = useState("");
  const [described, setDescribed] = useState<Described | null>(null);
  const [writing, setWriting] = useState(false);
  const [saved, setSaved] = useState<SavedPage | null>(null);
  const [open, setOpen] = useState<Saved | null>(null);
  const [name, setName] = useState("");
  const [daily, setDaily] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saves, setSaves] = useState(0);                        // one more with each save: the small box shuts
  const [dropping, setDropping] = useState<Saved | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    setMetaError(null);
    api<Meta>("/research/formula/meta").then((m) => { setMeta(m); setSaved(m); }).catch((e) => setMetaError((e as Error).message));
  }, [metaTries]);

  const run = (text = formula) => {
    const n = ++seq.current;
    setBusy(true); setProblem(null); setDown(null);
    api<Result>("/research/formula/run", { method: "POST", body: { region, formula: text } })
      .then((r) => {
        if (n !== seq.current) return;
        // the box takes the tidied formula only while it still holds what was run: typing while the starting answer loads is kept
        // (rel108 CI: the starting answer arrived after a typed formula and put the starting one back in the box)
        setOut(r); setFormula((cur) => (cur === text ? r.formula : cur));
      })
      .catch((e) => { if (n === seq.current) { const s = (e as ApiError).status; (s && s < 500 ? setProblem : setDown)((e as Error).message); setOut(null); } })
      .finally(() => { if (n === seq.current) setBusy(false); });
  };
  // the market switched: the same formula over the other market's companies
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, [region]);
  // the backtest runs the formula as it stands in the box. The address holds the one that was run, in both views: a reload, a link and Back from a company
  // open the same companies (31 Dec 2026: the Formula view came back with the starting formula). The starting one leaves the address as it is
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (testing && out && formula !== out.formula && !busy) run(); }, [testing]);
  useEffect(() => { if (out && params.get("f") !== out.formula && (testing || params.has("f") || out.formula !== START)) setParams((p) => { const q = new URLSearchParams(p); q.set("f", out.formula); q.set("region", out.region); return q; }, { replace: true, preventScrollReset: true }); }, [testing, out, params, setParams]);

  const describe = async () => {
    if (words.trim().length < 3) { setDescribed({ formula: "", notes: [], used_ai: false, error: "Describe the screen in a few words first." }); return; }
    setWriting(true);
    try {
      const d = await api<Described>("/research/formula/describe", { method: "POST", body: { region, text: words.trim() } });
      setDescribed(d);
      if (d.formula) setFormula(d.formula);
      if (d.formula && !d.error) run(d.formula);
    } catch (e) { fail(e); } finally { setWriting(false); }
  };

  const save = async (asNew: boolean) => {
    if (!name.trim()) { notify("Give the screen a name first."); return; }
    setSaving(true);
    try {
      const body = { name: name.trim(), region, formula, notify: daily };
      const r = await api<SavedPage & { screen: Saved }>(asNew || !open ? "/research/formula/saved" : `/research/formula/saved/${open.id}`,
        { method: asNew || !open ? "POST" : "PUT", body });
      setSaved(r); setOpen(r.screen);
      notify(asNew || !open ? `Saved “${r.screen.name}”.` : `Updated “${r.screen.name}”.`);
      setSaves((x) => x + 1);
    } catch (e) { fail(e); } finally { setSaving(false); }
  };
  const remove = async (s: Saved) => {
    try {
      setSaved(await api<SavedPage>(`/research/formula/saved/${s.id}`, { method: "DELETE" }));
      if (open?.id === s.id) setOpen(null);
      notify(`Deleted “${s.name}”.`);
    } catch (e) { fail(e); } finally { setDropping(null); }
  };
  const load = (s: Saved) => { setOpen(s); setName(s.name); setDaily(s.notify); setFormula(s.formula); if (s.region !== region) onRegion(s.region); else run(s.formula); };

  const scans = useMemo(() => (meta?.scans ?? []).filter((s) => !s.region || s.region === region), [meta, region]);
  const full = !!saved && saved.limit != null && saved.count >= saved.limit;
  const columns: Column<Row>[] = useMemo(() => {
    if (!out) return [];
    const r = out.region;
    return [
      { key: "name", header: "Company", rowHeader: true, wrap: true, sortValue: (x: Row) => x.name.toLowerCase(), cell: (x: Row) => (
        <><Link className="link" to={`/research/${r}/${encodeURIComponent(x.symbol)}`}>{x.name}</Link><span className="k-sub-line k-note">{x.symbol}</span></>),
        csv: (x: Row) => x.name, csvHeader: "Company" },
      { key: "symbol", header: "Symbol", csvOnly: true, cell: (x: Row) => x.symbol, csv: (x: Row) => x.symbol },
      ...out.columns.map((c): Column<Row> => ({
        key: c.id, header: c.label, numeric: true, sortValue: (x: Row) => (typeof x[c.id] === "number" ? (x[c.id] as number) : null),
        cell: (x: Row) => cellOf(c, x[c.id], r), csv: (x: Row) => (typeof x[c.id] === "number" ? (x[c.id] as number) : null),
        csvHeader: c.id === "market_cap" ? `Market cap (${r === "IN" ? "₹ crore" : "$ million"})` : c.unit === "%" ? `${c.label} (%)` : c.label,
      })),
    ];
  }, [out]);
  const csvOn = !!saved?.alerts;
  const prices = meta?.prices?.[region];

  if (testing) return (
    <>
      <CalmHead eyebrow="Invest · Screener" title="What this screen would have done"
        lede={<span className="bt-formula">{open && <b>{open.name}</b>}<code data-testid="bt-formula">{out?.formula ?? formula}</code><Link className="link" to="/research/screens?view=formula">Change the formula</Link></span>}>{switches}</CalmHead>
      {problem ? <Notice tone="warn" label="The formula doesn't read">{problem} <Link className="link" to="/research/screens?view=formula">Correct it in the Formula view.</Link></Notice>
        : down ? <ErrorState title="The formula couldn't be run just now" action={{ label: "Try again", onClick: () => run() }}>{down}</ErrorState>
        : out ? (
          <Suspense fallback={<section className="k-card"><PictureWait high={420} label="Opening the backtest" /></section>}>
            <ScreenBacktest key={`${out.region}|${out.formula}`} region={out.region} formula={out.formula} fields={out.fields}
              labels={Object.fromEntries(out.columns.map((c) => [c.id, c.label]))} name={open?.name} left={left} />
          </Suspense>)
          : <section className="k-card"><PictureWait high={420} label="Reading the formula" /></section>}
    </>
  );
  return (
    <>
      <CalmHead eyebrow="Invest · Screener" title="Screen with a formula" info={<>Write the conditions as a formula, or describe them in words; see every company that meets them. Nothing here scores companies.
          Reported figures from each company's results and filings; price indicators worked out from daily closes after each session. Facts, not advice.</>}>
        {switches}
          {saved && saved.items.length > 0 && (
            <PopButton key={open?.id ?? "all"} text={open ? open.name : `Your screens (${saved.items.length})`} label="Your formula screens" on={!!open} testId="your-formulas">
              <h3>Your formula screens</h3>
              {saved.items.map((s) => (
                <div key={s.id} className="scr-box-row">
                  <button className={`btn quiet sm scr-saved${open?.id === s.id ? " on" : ""}`} aria-pressed={open?.id === s.id} onClick={() => load(s)}>
                    <span>{s.name}{s.region !== region ? ` (${s.region})` : ""}{s.notify ? " · daily" : ""}</span><span className="k-note">{s.formula}</span></button>
                  <button className="btn quiet sm icon-only" aria-label={`Delete ${s.name}`} onClick={() => setDropping(s)}><Trash size={16} /></button>
                </div>
              ))}
            </PopButton>)}
          <PopButton key={`save${saves}`} icon={<Star size={17} />} text="Save" label={open ? `Formula screen: ${open.name}` : "Save this formula"} testId="formula-save">
            <h3>{open ? `Formula screen: ${open.name}` : "Save this formula"}</h3>
            <form className="k-stack" aria-label="Save this formula" onSubmit={(e) => { e.preventDefault(); void save(!open); }}>
              <Field label="Name" maxLength={60} placeholder="Like: High ROCE above the 200-day" value={name} onChange={(e) => setName(e.target.value)} />
              <CheckField label="Daily message of new matches" checked={daily} onChange={setDaily} />
              {daily && saved && !saved.alerts && <PlanNote plan="basic">Daily messages of new matches are on the {saved.alerts_plan} plan. Your screen can still be saved without them.</PlanNote>}
              <div className="scr-box-acts">
                {open && <button type="submit" className="btn" disabled={saving}>Update “{open.name}”</button>}
                <button type={open ? "button" : "submit"} className={`btn${open ? " quiet" : ""}`} disabled={saving || full} onClick={open ? () => void save(true) : undefined}>{open ? "Save as a new screen" : "Save formula"}</button>
              </div>
            </form>
            <p className="k-note">Keeps the formula; the message comes after each close and names the companies that newly match.{saved && !full && <> <span data-testid="formula-left">{saved.limit == null ? `${saved.count} saved so far.` : `${saved.count} of ${saved.limit} saved.`}</span></>}</p>
            {full && saved && saved.limit != null && (() => {
              // the one lock wording (lockText.limitLine, plans.limit_message): what the plan keeps, then what the next plan gives
              const next = me?.plan === "basic" || me?.plan === "pro" ? (me.plan === "basic" ? "pro" : null) : "basic";
              const cap = next ? FORMULA_SCREENS[next] : null;
              const text = `Your ${me?.plan_info.name ?? "plan"} plan keeps ${saved.limit} saved formula screen${saved.limit === 1 ? "" : "s"}. Delete one to save another.`
                + (next ? (cap == null ? " Pro has no limit on saved formula screens." : ` Basic gives ${cap}.`) : "");
              return next ? <PlanNote plan={next}>{text}</PlanNote> : <Notice>{text}</Notice>;
            })()}
          </PopButton>
      </CalmHead>
      <Card label="Formula">
        <CardHead title="Write a formula" info={<>Comparisons (&gt; &gt;= &lt; &lt;= = !=) between fields and numbers, joined with AND or OR, with brackets for groups.
          SMA, EMA and RSI take their length in brackets: SMA(200). Percentages are plain numbers: ROCE &gt; 20 is above 20%. A company with no figure for a field never meets a condition on it.</>}
          infoLabel="How to write a formula" />
        <form className="formula-box" aria-label="Formula" onSubmit={(e) => { e.preventDefault(); run(); }}>
          <Field label="Formula" wide error={problem}>
            {(id, tie) => <textarea id={id} {...tie} className="k-textarea short formula-text" rows={2} maxLength={meta?.limits.text ?? 600} value={formula} spellCheck={false}
              onChange={(e) => setFormula(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); run(); } }} />}
          </Field>
          <div className="formula-acts">
            <button className="btn" type="submit" disabled={busy}>Run</button>
            {scans.length > 0 && (
              <Select label="Ready-made scans" small value="" onChange={(v) => { const s = scans.find((x) => x.id === v); if (s) { setFormula(s.formula); setOpen(null); run(s.formula); } }}
                options={[{ value: "", label: `Pick one of ${scans.length}` }, ...scans.map((s) => ({ value: s.id, label: `${s.group}: ${s.name}${s.untested?.length ? ` (not backtestable yet: needs past ${s.untested.join(", ")})` : ""}` }))]} />
            )}
          </div>
        </form>
        <form className="formula-describe" aria-label="Describe a screen" onSubmit={(e) => { e.preventDefault(); void describe(); }}>
          <Field label="Describe a screen" placeholder="Like: companies with ROCE above 20 trading above their 200-day average" value={words} maxLength={600}
            onChange={(e) => setWords(e.target.value)} />
          <button className="btn quiet" type="submit" disabled={writing}>{writing ? "Writing…" : "Write the formula"}</button>
        </form>
        {described && (described.error
          ? <Notice tone="warn">{described.error}{described.formula ? " The formula is in the box to correct." : ""}</Notice>
          : described.used_ai && <p className="k-note" data-testid="formula-described">The AI builder wrote the formula above from your words; change it as you like and press Run.{described.notes.length > 0 && <> {described.notes.join(" ")}</>}</p>)}
        {meta && (
          <Disclosure summary={<span>Every field ({meta.fields.length})</span>} testId="formula-fields">
            <DataTable label="Fields a formula can use" rows={meta.fields} rowKey={(f) => f.id} columns={[
              { key: "label", header: "Name", rowHeader: true, cell: (f) => <code>{f.label}</code> },
              { key: "kind", header: "Kind", cell: (f) => (f.kind === "price" ? "Price, after each close" : "Reported figures") },
              { key: "unit", header: "Unit", cell: (f) => (f.unit === "money" ? (region === "IN" ? "₹ crore" : "$ million") : f.unit === "price" ? "Price" : f.unit || "–") },
              { key: "help", header: "What it is", wrap: true, cell: (f) => f.help },
            ]} />
          </Disclosure>
        )}
        {down && <ErrorState title="The formula couldn't be run just now" action={{ label: "Try again", onClick: () => run() }}>{down}</ErrorState>}
        {metaError && <ErrorState title="The field list couldn't be read" action={{ label: "Try again", onClick: () => setMetaTries((n) => n + 1) }}>{metaError}</ErrorState>}
      </Card>

      <Card label="Companies that match the formula">
        <CardHead title={out ? `${out.total.toLocaleString("en-IN")} compan${out.total === 1 ? "y matches" : "ies match"}` : busy ? "Checking…" : "Companies that match"}
          actions={out && out.rows.length > 0 && csvOn && <CsvButton name="formula screen" label="Companies that match the formula" columns={columns} rows={out.rows} />}
          sub={out ? <>{out.formula}</> : undefined} />
        {out?.uses_prices && (
          <p className="k-note" data-testid="formula-prices">Price indicators are worked out after each close{out.prices_as_of ? <>, as of the {fmtDate(out.prices_as_of)} close ({marketTz(region)})</> : ""}, for {out.priced.toLocaleString("en-IN")} stocks in {REGION_NAME[region]}.</p>
        )}
        {busy && !out && <Skeleton label="Finding the companies" lines={6} />}
        {out && out.total === 0 && <EmptyState title="No company meets the formula.">Try loosening one condition{prices && prices.stocks === 0 ? "; the price indicators are worked out after the next close" : ""}.</EmptyState>}
        {out && out.rows.length > 0 && (
          <DataTable label="Companies that match the formula" rows={out.rows} rowKey={(x) => x.symbol} stack columns={columns} />
        )}
        {out && out.total > out.rows.length && <p className="k-note">The first {out.rows.length} by market value; {out.total.toLocaleString("en-IN")} match in all. Add a condition to narrow it.</p>}
        {out && out.rows.length > 0 && !csvOn && <p className="k-small k-muted" data-testid="formula-csv-lock">The results as a CSV are on the {saved?.alerts_plan ?? "Basic"} plan.</p>}
      </Card>

      <p className="k-note inv-text">A formula keeps the companies that meet your own conditions; nothing here ranks or scores them. Not investment advice.</p>
      {dropping && <ConfirmDialog title={`Delete “${dropping.name}”?`} confirmLabel="Delete this formula screen" onConfirm={() => void remove(dropping)} onClose={() => setDropping(null)}>
        The saved formula{dropping.notify ? " and its daily message" : ""} go. Your other screens aren't touched.</ConfirmDialog>}
    </>
  );
}

export default FormulaScreen;
