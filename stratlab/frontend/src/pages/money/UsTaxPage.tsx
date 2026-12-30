import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, type ApiError } from "../../lib/api";
import { useApp } from "../../lib/app";
import { ET, ago, dateOnly, dayIn, qty as qtyText } from "../../lib/format";
import { Trash, Upload } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { movedYearNote } from "../../lib/fy";
import { useAskedFy } from "../../lib/useFy";
import { useEvenPairs } from "../../lib/evenPairs";
import { tradeProblems } from "../../lib/validate";
import type { Trade, UsView } from "../../lib/usTax";
import { Card, CardHead, type Column, ConfirmDialog, DataTable, DateField, EmptyState, ErrorState, Field, FormActions, FormGrid, Notice, PlanNote, Select, Skeleton, UploadButton, useUploadProblem } from "../../components/kit";
import { SlimRow } from "../../components/kit/blocks";
import { CalmHead, Pick, PopButton } from "../../components/viz";
import { download as saveFile } from "../../lib/share";
import { MemberScope } from "../../components/MemberScope";
import { DividendsCard, ForeignList, GoodToKnow, LotsCard, SalesCard, usd, YearCard } from "./UsTaxParts";
import "../../components/holdpic.css";
import "./ustax.css";

/* /money/us-tax: US share sales in rupees the way the Income-tax Rules convert them, long or short term under the
 * 24-month rule, US dividends with the tax withheld and the foreign tax credit, and the calendar-year Schedule FA table.
 * Rebuilt to the approved design on 30 Dec 2026: its parts are in UsTaxParts.tsx, what the server sends in lib/usTax.ts. */

type ImportReply = { read: number; added: number; duplicates: number; problems: { line: number; text: string; reason: string }[]; month_first: boolean; date_note?: string | null; note?: string | null; us: UsView };

const today = () => dayIn(new Date(), ET) ?? "";      // New York's day: the US market's, not UTC's
const blank = { d: "", side: "B" as "B" | "S", sym: "", qty: "", price: "", fees: "" };
function UsTaxPageInner() {
  const { fail, notify } = useApp();
  const [v, setV] = useState<UsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  // a reload (another year, or after deleting) that failed: its error with Try again, in place of the figures it would replace
  const [reloadError, setReloadError] = useState<{ message: string; fy?: number; cy?: number } | null>(null);
  useEffect(() => { setReloadError(null); }, [v]);          // fresh figures (a trade added, a file read) replace the error
  const seq = useRef(0);                  // the answer to the last request is the one shown, whatever order they come in
  const [form, setForm] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const { problem: uploadError, clear: clearProblem, refused } = useUploadProblem();      // a refused file stays on the page, not only in a toast (RC2B-015)
  const [getting, setGetting] = useState(false);
  const [asking, setAsking] = useState(false), [adding, setAdding] = useState(false), [listed, setListed] = useState(false);
  useEvenPairs();

  const load = useCallback((fy?: number, cy?: number) => {
    const q = new URLSearchParams();
    if (fy) q.set("fy", String(fy));
    if (cy) q.set("cy", String(cy));
    const n = ++seq.current;
    setReloadError(null);
    return api<UsView>(`/money/us-tax${q.size ? `?${q}` : ""}`)
      .then((x) => { if (n === seq.current) setV(x); })
      .catch((e) => { if (n === seq.current) setReloadError({ message: (e as Error).message, fy, cy }); });
  }, []);
  const [movedFrom, setMovedFrom] = useState<number | null>(null);      // the empty year it opened past, if it did
  const asked = useAskedFy();             // a link's year ("?fy=2025") is the year it opens on
  // The Money pages' one rule (lib/fy openFy): the year a link asked for, else the year being
  // filed; when that year has no sales and another has, the latest year with sales, said in one line.
  useEffect(() => {
    let live = true;
    const n = ++seq.current;
    setError(null);
    (async () => {
      const want = asked;
      const first = await api<UsView>(`/money/us-tax${want ? `?fy=${want}` : ""}`);
      if (!live || n !== seq.current) return;
      const here = first.years.find((x) => x.fy === first.fy);
      const busy = asked == null && !here?.count ? [...first.years].sort((a, b) => b.fy - a.fy).find((x) => x.count > 0) : undefined;
      if (!busy) { setV(first); return; }
      const v = await api<UsView>(`/money/us-tax?fy=${busy.fy}`);
      if (!live || n !== seq.current) return;
      setMovedFrom(first.fy);
      setV(v);
    })().catch((e) => { if (!live) return; setError((e as Error).message); fail(e); });
    return () => { live = false; };
  }, [asked, fail, tries]);

  // each box's problem is said under it (LIVE1B-061: a negative share count was refused with no words, and a made-up ticker was kept)
  const [errs, setErrs] = useState<Partial<Record<"d" | "sym" | "qty" | "price" | "fees", string>>>({});
  const add = async () => {
    const body = { d: form.d, side: form.side, sym: form.sym.trim().toUpperCase(), qty: Number(form.qty), price: Number(form.price), fees: Number(form.fees || 0) };
    const bad = tradeProblems(form);
    setErrs(bad);
    if (Object.keys(bad).length) return;
    setBusy(true);
    try {
      setV(await api<UsView>("/money/us-tax/trades", { method: "POST", body }));
      setForm(blank);
      setErrs({});
      notify(`${body.side === "B" ? "Purchase" : "Sale"} of ${body.sym} added.`);
      track("us trade added", { side: body.side });
    } catch (e) {
      const f = (e as ApiError).fields;
      if (f && Object.keys(f).length) setErrs(f as typeof errs);       // the server's own check, under its box
      else fail(e);
    } finally { setBusy(false); }
  };
  const pick = async (files: FileList | null, reset: () => void) => {
    const f = files?.[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) { notify("That file is larger than 5 MB."); reset(); return; }
    setBusy(true);
    clearProblem();
    try {
      const r = await api<ImportReply>(`/money/us-tax/import?${new URLSearchParams({ filename: f.name.slice(0, 200) })}`, { method: "POST", file: f });
      setV(r.us);
      setAdding(false);
      setNote(`${r.added} trade${r.added === 1 ? "" : "s"} added${r.duplicates ? `, ${r.duplicates} already there (skipped)` : ""}${r.problems.length ? `, ${r.problems.length} line${r.problems.length === 1 ? "" : "s"} left out` : ""}.${r.date_note ? ` ${r.date_note}` : ""}${r.note ? ` ${r.note}` : ""}`);
      track("us trades imported", { rows: r.added });
    } catch (e) { setNote(null); if (!refused(e)) fail(e); } finally { setBusy(false); reset(); }
  };
  const removeOne = async (id: string) => {
    try { setV(await api<UsView>(`/money/us-tax/trades/${encodeURIComponent(id)}`, { method: "DELETE" })); } catch (e) { fail(e); }
  };
  const removeAll = async () => {
    setBusy(true);
    try { await api("/money/us-tax", { method: "DELETE" }); setNote(null); await load(); notify("Your US trades are deleted."); } catch (e) { fail(e); } finally { setBusy(false); setAsking(false); }
  };
  const faCsv = async () => {
    if (!v?.fa) return;
    setGetting(true);
    try {
      const r = await api<Response>(`/money/us-tax/schedule-fa.csv?cy=${v.fa.cy}`, { raw: true });
      saveFile(await r.blob(), `stratlab-schedule-FA-CY${v.fa.cy}.csv`);      // MONEY-3: the one save helper
    } catch (e) { fail(e); } finally { setGetting(false); }
  };

  const y = v?.years.find((x) => x.fy === v.fy) ?? v?.years[0];
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => {
    setForm((f) => ({ ...f, [k]: e.target.value }));
    setErrs((x) => ({ ...x, [k]: undefined }));
  };

  const tradeCols: Column<Trade>[] = [
    { key: "d", header: "Date", rowHeader: true, cell: (t) => dateOnly(t.d) },
    { key: "side", header: "Trade", cell: (t) => (t.side === "B" ? "Purchase" : "Sale") },
    { key: "sym", header: "Ticker", cell: (t) => <b>{t.sym}</b> },
    { key: "qty", header: "Shares", numeric: true, cell: (t) => qtyText(t.qty) },
    { key: "price", header: "Price", numeric: true, cell: (t) => usd(t.price) },
    { key: "fees", header: "Fees", numeric: true, cell: (t) => usd(t.fees ?? 0) },
    { key: "x", header: "", action: true, cell: (t) => (t.id ? <button type="button" className="btn quiet sm" aria-label={`Delete the ${t.sym} trade of ${t.d}`} onClick={() => removeOne(t.id)}><Trash size={14} /></button> : null) },
  ];
  const some = !!v && v.trades.length > 0, last = v ? v.trades.reduce((m, t) => (t.d > m ? t.d : m), "") : "", n = v?.trades.length ?? 0;
  const TRADES_INFO = "A trade list needs columns for the date, purchase or sale, the ticker, shares and the price in dollars (fees optional); dates are best as YYYY-MM-DD. Or add each purchase and sale below.";
  const upload = <UploadButton quiet label="Upload US trades" busy={busy} accept=".csv,.xlsx,.txt,text/csv" ariaLabel="US trades file" onFiles={pick} />;
  // one box for a trade list or a trade typed in: open on the page while nothing is added, else under the title's button
  const addBox = (
    <>
      <p className="k-small k-muted" data-testid="us-upload-help">A trade list (CSV or Excel) from your broker, or a realised-gains tax report such as Vested's yearly tax report (the .xlsx).</p>
      {uploadError && <p className="k-small k-down" role="alert" data-testid="us-upload-error">{uploadError}</p>}
      <div role="group" aria-label="Add a trade" className="us-add">
        <FormGrid onSubmit={(e) => { e.preventDefault(); void add(); }}>
          <DateField label="Date" value={form.d} max={today()} onChange={(d) => set("d")({ target: { value: d } })} ariaLabel="Trade date" error={errs.d} />
          <Field label="Trade">{(id) => <Select id={id} value={form.side} label="Purchase or sale" onChange={(x) => setForm((f) => ({ ...f, side: x as "B" | "S" }))} options={[{ value: "B", label: "Purchase" }, { value: "S", label: "Sale" }]} />}</Field>
          <Field label="Ticker" value={form.sym} onChange={set("sym")} placeholder="AAPL" maxLength={10} aria-label="Ticker" error={errs.sym} />
          <Field label="Shares" type="number" inputMode="decimal" step="any" value={form.qty} onChange={set("qty")} aria-label="Shares" error={errs.qty} />
          <Field label="Price" unit="$" type="number" inputMode="decimal" step="any" value={form.price} onChange={set("price")} aria-label="Price in dollars" error={errs.price} />
          <Field label="Fees" optional unit="$" type="number" inputMode="decimal" step="any" value={form.fees} onChange={set("fees")} aria-label="Fees in dollars" error={errs.fees} />
          <FormActions><button type="submit" className="btn" disabled={busy}>Add trade</button></FormActions>
        </FormGrid>
      </div>
    </>);
  const addPurchase = (g: UsView["gaps"][number]) => {
    setForm({ ...blank, sym: g.symbol, qty: String(g.missing), price: g.avg ? String(g.avg) : "" });
    setErrs({});
    if (some) setAdding(true);
    toForm();
  };
  const toForm = () => requestAnimationFrame(() => { const box = document.querySelector<HTMLElement>('main [aria-label="Add a trade"]'); box?.scrollIntoView({ block: "center" }); box?.querySelector<HTMLElement>("input")?.focus({ preventScroll: true }); });
  const checks = v && (v.gaps.length > 0 || v.missing_history.length > 0 || Object.keys(v.short).length > 0) && (
    <div className="ut-checks" role="group" aria-label="Holdings without purchases">
      {v.gaps.map((g) => (
        <SlimRow key={g.symbol} icon="warn" tint="orange" name={`${g.symbol}: ${qtyText(g.missing)} share${g.missing === 1 ? " has" : "s have"} no purchase`} actions={<button type="button" className="btn quiet sm" onClick={() => addPurchase(g)}>Add its purchase</button>}>
          <Link className="link" to="/holdings">My Holdings</Link> has {qtyText(g.held)} shares; your trades cover {qtyText(g.in_trades)}.</SlimRow>))}
      {Object.keys(v.short).length > 0 && (
        <SlimRow icon="warn" tint="orange" name="Sold with no purchase in your trades">{Object.entries(v.short).map(([s, q]) => `${s} (${qtyText(q)} share${q === 1 ? "" : "s"})`).join(", ")}. Their gain isn't counted; add the purchases.</SlimRow>)}
      {v.missing_history.length > 0 && (
        <SlimRow icon="warn" tint="orange" name="Splits not applied">The split history of {v.missing_history.join(", ")} couldn't be read, so no splits are applied to {v.missing_history.length === 1 ? "its" : "their"} trades; check them against your broker's statement.</SlimRow>)}
    </div>);

  return (
    <div className="k-page ut-page" data-plan-notes="own">
      <CalmHead eyebrow="Money · Tax" title="Tax on your US shares" label="US stocks tax" asOf={v?.as_of} asOfLabel="Rates up to" asOfPending={!v && !error}
        info="Your US share sales in rupees, long or short term under the 24-month rule, US dividends with the foreign tax credit, and the Schedule FA table. Sales are converted the way the Income-tax Rules say; the calendar-year Schedule FA table is for the return. Only you can see these figures." infoLabel="What this page covers">
        <Pick label="Tax year" testId="us-tax-year" value={y ? String(y.fy) : ""} disabled={!y} options={v?.years.length ? v.years.map((x) => ({ value: String(x.fy), label: x.label })) : [{ value: "", label: "…" }]} onChange={(x) => { setMovedFrom(null); void load(Number(x), v?.cy); }} />
        {/* with nothing added the box stands open on the page, and the button leads to it: the title row is the same from the first frame */}
        {v && !some ? <button type="button" className="viz-pick pop-btn" data-filled="" onClick={toForm}><Upload size={16} />Add US trades</button> : <PopButton label="Add US trades" text="Add US trades" icon={<Upload size={16} />} wide="form" filled disabled={!v} at={[adding, setAdding]} testId="us-add-trades">
          <div className="hold-box" data-arrange="off"><CardHead title="Add US trades" info={TRADES_INFO} actions={upload} />{addBox}</div></PopButton>}
      </CalmHead>

      {note && <div role="status"><SlimRow icon="check" tint="green" name="Your file was read" testId="us-note" actions={<button type="button" className="btn quiet sm" onClick={() => setNote(null)}>Close</button>}>{note}</SlimRow></div>}
      {!v && (error ? <ErrorState title="Your US stocks couldn't be opened" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : <Card><Skeleton label="Opening your US stocks" /></Card>)}
      {v && !some && (
        <>
          <EmptyState title="No US trades yet">Add your US purchases and sales below to see each sale's gain in rupees, which lots are long term, and the Schedule FA table.</EmptyState>
          <Card id="your-us-trades"><CardHead title="Your US trades" info={TRADES_INFO} actions={upload} />{addBox}</Card>
          {checks}
        </>
      )}

      {reloadError && (
        <ErrorState title="These figures couldn't be updated" action={{ label: "Try again", onClick: () => load(reloadError.fy, reloadError.cy) }}>
          {reloadError.message} The earlier figures aren't shown, since they may no longer be right.
        </ErrorState>
      )}

      {v && v.trades.length > 0 && y && !reloadError && (
        <>
          {!v.rates.available && <Notice tone="warn">The rupee rates couldn't be loaded just now, so the rupee figures are missing. Try again in a while.</Notice>}
          {movedFrom != null && movedFrom !== y.fy && <p className="k-small k-muted" data-testid="us-moved-year">{movedYearNote(movedFrom, y.fy, Math.max(...v.years.map((x) => x.fy)), "sales")}</p>}
          <YearCard v={v} y={y} />
          {v.locked ? <PlanNote>Each sale's rupee workings, US dividends with the foreign tax credit, and Schedule FA are on the {v.plan} plan.</PlanNote> : <SalesCard key={`s${y.fy}`} y={y} />}
          <div className="even-pair">{!v.locked && <DividendsCard key={`d${y.fy}`} y={y} />}<LotsCard v={v} /></div>
          {!v.locked && v.fa && <ForeignList fa={v.fa} years={v.cys} onYear={(c) => void load(v.fy, c)} getting={getting} onCsv={faCsv} />}
        </>
      )}
      {some && checks}
      {v && <GoodToKnow v={v} />}
      {v && some && (
        <Card id="your-us-trades" testId="us-trades">
          <CardHead title="Your US trades" actions={<><button type="button" className="btn quiet sm" aria-expanded={listed} onClick={() => setListed(!listed)}>{listed ? "Hide the trades" : n === 1 ? "See the trade" : `See all ${n} trades`}</button>
            <button type="button" className="btn quiet sm ut-delete" aria-label="Delete all US trades" onClick={() => setAsking(true)}><Trash size={16} />Delete all</button></>} />
          <p className="k-small k-muted">{n} trade{n === 1 ? "" : "s"} added, the last on {dateOnly(last)}{v.files.length ? `; last file ${ago(v.files[v.files.length - 1].at)}` : ""}.</p>
          {listed && <DataTable csv="US trades" stack label="US trades" columns={tradeCols} rows={v.trades} rowKey={(t) => t.id || `${t.d}${t.sym}${t.qty}${t.price}`} />}
        </Card>
      )}
      {v && <p className="k-small k-muted" role="note" aria-label="Estimate only"><b>Estimate only.</b> Arithmetic on your own trades, not tax advice, for a resident individual. Check it with a chartered accountant (CA) before you file.</p>}

      {asking && <ConfirmDialog title="Delete all your US trades?" confirmLabel="Delete all US trades" busy={busy} onConfirm={() => void removeAll()} onClose={() => setAsking(false)}>Every US trade is removed from StratLab. Your broker account isn't touched.</ConfirmDialog>}
    </div>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function UsTaxPage() {
  return <MemberScope><UsTaxPageInner /></MemberScope>;
}
