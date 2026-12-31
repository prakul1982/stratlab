import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { price } from "../lib/format";
import { alertPriceHint, farLevel, type Shut } from "../lib/alerts";
import { marketState } from "../lib/marketHours";
import { researchApi, type Region } from "../lib/research";
import { CONDITIONS, CONDITION_GROUP, CONDITION_GROUP_ORDER, EVENT_KINDS, MA_PERIODS, alertsApi, conditionKey, fittingConditions, type AlertBody, type AlertFits, type AlertsPage, type StockAlert } from "../lib/alerts";
import { Bell } from "./Icons";
import { Modal } from "./ui";
import { CheckField, Field, FormActions, FormGrid, Notice, PlanNote, Select, StockPicker } from "./kit";
import { limitLine, planIdOf } from "../lib/lockText";
import { planOf } from "../lib/plans";
import { type ApiError } from "../lib/api";
import { numberProblem } from "../lib/validate";

/** The plan's alerts are all on: what the pop-up says in the form's place, wherever it is opened. A company page's own let a person fill the whole
 * form and refused it at the last press. Null while there is room. */
export function useAlertsFull(page: Pick<AlertsPage, "count" | "limit"> | null): React.ReactNode {
  const { me } = useApp();
  if (!page || page.count < page.limit) return null;
  const l = limitLine(planIdOf(me?.plan), "stock_alerts", `Your ${me?.plan_info.name ?? "plan"} plan has ${page.limit} alert${page.limit === 1 ? "" : "s"} on at a time. Delete one to add another`, "alerts");
  return l.next ? <PlanNote plan={l.next}>{l.text}</PlanNote> : <Notice>{l.text}</Notice>;
}

type Saved = AlertsPage & { alert: StockAlert; note: string | null };

/** The kinds of alert on a paid plan, and the plan feature each needs (the server's ALERT_FEATURE). */
const KIND_FEATURE: Partial<Record<string, string>> = { etfgap: "etf_gaps", bizupdate: "biz_updates", mwpl: "stock_futures", mtf: "mtf" };
const KIND_NAME: Partial<Record<string, string>> = { etfgap: "ETF gap alerts", bizupdate: "Business update alerts", mwpl: "MWPL alerts", mtf: "Margin funding alerts" };

/** Create or edit one alert. A stock passed in is fixed; `choices` offers a list (the watchlist) instead. */
export function AlertForm({ region: r0 = "IN", symbol: s0 = "", editing, choices, onSaved, condition, nowhere, link = true }: {
  region?: Region; symbol?: string; editing?: StockAlert; choices?: { region: Region; symbol: string }[]; onSaved: (r: Saved) => void;
  condition?: string;
  /** Nothing is set up to send an alert yet (no phone, Telegram or confirmed email): said before it's set. */
  nowhere?: boolean;
  /** Offer "Where alerts go" (once: in the notice when nothing is set up, else beside the button). A page that already
   * has that link on it passes false. */
  link?: boolean;
}) {
  const { fail, notify, markets, me } = useApp();
  const fixed = !editing && !!s0 && !choices;
  const [region, setRegion] = useState<Region>(editing?.region ?? r0);
  const [symbol, setSymbol] = useState(editing?.symbol ?? (s0 || choices?.[0]?.symbol || ""));
  const [picked, setPicked] = useState(editing?.symbol ?? (s0 || ""));        // what the stock box shows after a pick (typing alone leaves it be)
  const [cond, setCond] = useState(editing ? conditionKey(editing) : condition ?? "price_above");
  const [value, setValue] = useState(editing?.value != null && editing.kind !== "stage" ? String(editing.value) : "");
  const [period, setPeriod] = useState(editing?.period && editing.kind === "ma" ? editing.period : 50);
  const [stage, setStage] = useState(editing?.kind === "stage" ? editing.value ?? 0 : 0);
  const [repeat, setRepeat] = useState(editing?.repeat ?? false);
  const [note, setNote] = useState(editing?.note ?? "");
  const [now, setNow] = useState<number | null>(null);
  const [nowAt, setNowAt] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // what's wrong, under the box it belongs to (not a toast that outlives the fix)
  const [errs, setErrs] = useState<{ symbol?: string; value?: string }>({});
  const sym = symbol.trim().toUpperCase();
  // only the kinds that fit the instrument: no NAV gap for a plain stock, no MWPL without futures (DD-024)
  const [fits, setFits] = useState<AlertFits | null>(null);
  const editKey = editing ? conditionKey(editing) : undefined;
  const offered = fittingConditions(region, fits, editKey);
  const c = offered.find((x) => x.key === cond) ?? offered[0] ?? CONDITIONS[0];
  // a kind this plan doesn't have is offered with its plan in the label, and picking it says so with the price, before
  // anything is typed (DP2-020, DP1-007: the refusal came only after Set alert); the alert being edited keeps its kind
  const lockedOf = (kind: string) => { const f = KIND_FEATURE[kind]; return f && me?.plan_info.features?.[f] === false ? planOf(f) : null; };
  const locked = editing ? null : lockedOf(c.kind);
  const ccy = region === "IN" ? "INR" : "USD";
  // out of hours the price is the last close, and the alert waits for the next open: said beside the price (R13-007)
  const mkt = markets.find((m) => m.id === region);
  const st = mkt ? marketState(mkt) : null;
  const shut: Shut | null = st && !st.open && !st.offline ? {
    day: nowAt ? new Date(nowAt).toLocaleDateString("en-GB", { timeZone: mkt!.tz, day: "numeric", month: "short" }).replace("Sept", "Sep") : null,
    next: st.change ? st.change.toLocaleDateString("en-GB", { timeZone: mkt!.tz, weekday: "short", day: "numeric", month: "short" }).replace(/,/g, "").replace("Sept", "Sep") : null,
  } : null;

  useEffect(() => {
    setFits(null);
    if (region !== "IN" || !/^[A-Z0-9&._-]{1,20}$/.test(sym)) return;
    let live = true;
    const t = window.setTimeout(() => alertsApi.fits(region, sym).then((f) => live && setFits(f)).catch(() => undefined), 350);
    return () => { live = false; window.clearTimeout(t); };
  }, [region, sym]);

  // the price now, so the level can be set against it
  useEffect(() => {
    setNow(null); setNowAt(null);
    if (!/^[A-Z0-9&._-]{1,20}$/.test(sym)) return;
    let live = true;
    const t = window.setTimeout(() => researchApi.quotes(region, [sym]).then((q) => { if (live) { setNow(q[sym]?.price ?? null); setNowAt(q[sym]?.at ?? null); } }).catch(() => undefined), 350);
    return () => { live = false; window.clearTimeout(t); };
  }, [region, sym]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const n = Number(value);
    const needsValue = c.kind === "price" || c.kind === "move" || c.kind === "rsi" || c.kind === "etfgap" || c.kind === "mtf";
    const bad = {
      symbol: sym ? undefined : "Type a name or ticker, then pick the company.",
      value: needsValue ? numberProblem(value, c.kind === "rsi" ? { min: 1, max: 99 } : { min: 0, above: true }) ?? undefined : undefined,
    };
    setErrs(bad);
    if (bad.symbol || bad.value) return;
    const body: AlertBody = {
      region, symbol: sym, kind: c.kind, op: c.op, repeat, note: note.trim() || null,
      value: needsValue ? n : c.kind === "stage" ? stage : null, period: c.kind === "ma" ? period : null,
    };
    setBusy(true);
    try {
      const r = editing ? await alertsApi.update(editing.id, body) : await alertsApi.create(body);
      notify(r.note ?? (editing ? "Alert saved." : `Alert set on ${sym}.`));
      onSaved(r);
    } catch (err) {
      const f = (err as ApiError).fields;
      if (f?.value || f?.symbol) setErrs({ value: f.value, symbol: f.symbol }); else fail(err);
    } finally { setBusy(false); }
  };

  const hint = c.kind === "etfgap"
    ? "Checked through the trading day: the live price against the fund's last published NAV."
    : c.kind === "mwpl"
    ? "Checked each evening against the exchange's combined open interest file: fires when the stock's MWPL use crosses 80%, up or down. From 95% the stock is in the F&O ban period."
    : c.kind === "mtf"
    ? "Checked each evening against the exchange's margin trading disclosure (published the next trading day): fires when the funded shares cross your level."
    : c.kind === "surveillance"
    ? "Checked twice each trading day against the exchange's surveillance lists (ASM, GSM, ESM, trade-to-trade, F&O ban, price bands). The alert says which list, which stage and the list's date."
    : c.kind === "bizupdate"
    ? "Checked each evening against the company's exchange filings. The alert gives the update's headline figure and its change on the year, as filed."
    : EVENT_KINDS.includes(c.kind)
    ? "Checked once each evening against that day's exchange disclosures. The alert says who, which way, how many and when."
    : c.kind === "move" || c.kind === "high52" || c.kind === "low52"
    ? "Checked through the trading day with the live price."
    : c.kind === "stage"
    // a Stage change is read from the daily candles, not a level crossed (DP2-024: it had the crossing alert's words)
    ? "Checked during market hours on the daily candles, today's price as the latest: the first check notes the stage it's in (from its 150-day average and that average's slope), then it fires when the stage changes."
    : "Fires when it crosses during market hours: the first check notes which side it's on, then it waits for a cross.";
  const far = c.kind === "price" ? farLevel(Number(value), now) : null;

  const takeValue = (v: string) => { setValue(v); setErrs((x) => ({ ...x, value: undefined })); };

  return (
    <FormGrid onSubmit={save} label="Alert">
      {nowhere && !editing && (
        <div className="k-form-wide">
          <Notice role="status" action={link ? { label: "Where alerts go", to: "/settings#notifications" } : undefined}>
            Nothing is set up to send alerts yet, so this one will only show on the Alerts page when it fires.
          </Notice>
        </div>
      )}
      {fixed ? (
        <p className="k-small k-form-wide"><b>{sym}</b> <span className="k-muted">· {region === "IN" ? "India" : "US"}{now != null ? ` · ${alertPriceHint(null, price(now, ccy), shut, true)}` : ""}</span></p>
      ) : (
        <>
          <Field label="Market" wide>{(id) => <Select id={id} value={region} disabled={!!choices} onChange={(v) => setRegion(v as Region)} options={[{ value: "IN", label: "India" }, { value: "US", label: "United States" }]} />}</Field>
          {choices ? (
            <Field label="Stock" wide>
              {(id) => <Select id={id} value={`${region}:${symbol}`} onChange={(v) => { const [rg, s] = v.split(":"); setRegion(rg as Region); setSymbol(s); }}
                options={choices.map((x) => ({ value: `${x.region}:${x.symbol}`, label: x.symbol }))} />}
            </Field>
          ) : (
            <Field label="Stock" wide error={errs.symbol} hint={now != null ? alertPriceHint(sym, price(now, ccy), shut) : undefined}>
              {(id, tie) => <StockPicker id={id} tie={tie} market={region} value={picked} placeholder={region === "IN" ? "Name or symbol, like RELIANCE" : "Name or ticker, like AAPL"}
                onText={(t) => { setSymbol(t); setErrs((x) => ({ ...x, symbol: undefined })); }} onPick={(s, r) => { setRegion(r); setSymbol(s); setPicked(s); setErrs((x) => ({ ...x, symbol: undefined })); }} />}
            </Field>
          )}
        </>
      )}
      <Field label="Alert me when" wide>
        {(id) => <Select id={id} value={c.key} onChange={setCond} options={[...offered].sort((a, b) => CONDITION_GROUP_ORDER.indexOf(CONDITION_GROUP[a.kind]) - CONDITION_GROUP_ORDER.indexOf(CONDITION_GROUP[b.kind])).map((x) => {
          const plan = editing ? null : lockedOf(x.kind);
          return { value: x.key, label: plan ? `${x.label} (${plan === "pro" ? "Pro" : "Basic"})` : x.label, group: CONDITION_GROUP[x.kind] };
        })} />}
      </Field>
      {c.kind === "price" && <Field label="Price level" unit={region === "IN" ? "₹" : "$"} inputMode="decimal" value={value} onChange={(e) => takeValue(e.target.value)}
        placeholder={now != null ? String(Math.round(now)) : ""} error={errs.value} hint={now != null ? alertPriceHint(null, price(now, ccy), shut) : undefined} />}
      {far && !errs.value && <p className="k-small k-warn-text k-form-wide" role="status" data-testid="alert-far">{far}</p>}
      {c.kind === "move" && <Field label="Move in a day" unit="%" inputMode="decimal" value={value} onChange={(e) => takeValue(e.target.value)} placeholder="5" error={errs.value} />}
      {c.kind === "etfgap" && <Field label="Gap to its last NAV" unit="%" inputMode="decimal" value={value} onChange={(e) => takeValue(e.target.value)} placeholder="2" error={errs.value} />}
      {c.kind === "mtf" && <Field label="Level" unit="% of shares" inputMode="decimal" value={value} onChange={(e) => takeValue(e.target.value)} placeholder="1" info="As a percent of the shares issued." error={errs.value} />}
      {c.kind === "rsi" && <Field label="RSI level" inputMode="decimal" value={value} onChange={(e) => takeValue(e.target.value)} placeholder={c.op === "above" ? "70" : "30"} rule="1 to 99" error={errs.value} />}
      {c.kind === "ma" && <Field label="Moving average">{(id) => <Select id={id} value={period} onChange={(v) => setPeriod(Number(v))} options={MA_PERIODS.map((p) => ({ value: p, label: `${p}-day average` }))} />}</Field>}
      {c.kind === "stage" && <Field label="Which change">{(id) => <Select id={id} value={stage} onChange={(v) => setStage(Number(v))}
        options={[{ value: 0, label: "Any change of stage" }, ...[1, 2, 3, 4].map((s) => ({ value: s, label: `Enters Stage ${s}` }))]} />}</Field>}
      {locked ? <div className="k-form-wide"><PlanNote plan={locked === "pro" ? "pro" : "basic"}>{KIND_NAME[c.kind] ?? "This alert"} are on the {locked === "pro" ? "Pro" : "Basic"} plan.</PlanNote></div>
        : <p className="k-note k-form-wide">{hint}</p>}
      <Field label="Note for yourself" optional wide value={note} onChange={(e) => setNote(e.target.value)} maxLength={120} placeholder="Why you set it" />
      <div className="k-form-wide">
        <CheckField checked={repeat} onChange={setRepeat}
          label={EVENT_KINDS.includes(c.kind) ? "Repeat: keep it on after it fires (one message a day at most)" : "Repeat: keep it on after it fires (at most once a day)"} />
      </div>
      <FormActions>
        <button className="btn" disabled={busy || !!locked}>{busy ? "Saving…" : editing ? "Save alert" : "Set alert"}</button>
        {link && !(nowhere && !editing) && <Link to="/settings#notifications" className="btn quiet sm">Where alerts go</Link>}
      </FormActions>
    </FormGrid>
  );
}

/** "Set alert" for a company page, the deep dive or the watchlist: opens the form in a pop-up. */
export function AlertButton({ region, symbol, choices, label = "Set alert", condition, showOn = false }: {
  region: Region; symbol?: string; choices?: { region: Region; symbol: string }[]; label?: string; condition?: string;
  /** A company page: how many of your alerts watch this stock, beside the button, linking to them (LIVE10A-032 / LIVE10B-023: an alert
   *  set on SBIN left the page with a plain "Set alert" and nothing saying one was on) */
  showOn?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [on, setOn] = useState(0);
  const [seen, setSeen] = useState(0);
  useEffect(() => {
    if (!showOn || !symbol) return;
    let live = true;
    alertsApi.list().then((r) => { if (live) setOn(r.active.filter((a) => a.region === region && a.symbol === symbol).length); }).catch(() => undefined);
    return () => { live = false; };
  }, [showOn, region, symbol, seen]);
  return (
    <>
      <button className="btn quiet sm" onClick={() => setOpen(true)} disabled={choices && !choices.length}><Bell size={17} />{label}</button>
      {showOn && on > 0 && <Link className="k-chip" to="/alerts" data-testid="alerts-on">{on} alert{on === 1 ? "" : "s"} on</Link>}
      {open && <AlertDialog region={region} symbol={symbol} choices={choices} condition={condition} onClose={() => { setOpen(false); setSeen((n) => n + 1); }} />}
    </>
  );
}

/** The alert form in a pop-up, for a page that opens it from its own menu (a company page's More). */
export function AlertDialog({ region, symbol, choices, condition, onClose }: {
  region: Region; symbol?: string; choices?: { region: Region; symbol: string }[]; condition?: string; onClose: () => void;
}) {
  // Release 225: a person with no phone, Telegram or confirmed email read "Alert set" and heard nothing when it fired; the Alerts page said
  // so, this pop-up didn't
  const [page, setPage] = useState<AlertsPage | null>(null), nowhere = !!page && !page.channels?.length, full = useAlertsFull(page);
  useEffect(() => { let live = true; alertsApi.list().then((r) => { if (live) setPage(r); }).catch(() => undefined); return () => { live = false; }; }, []);
  return (
    <Modal title={full ? "Your alerts are full" : symbol ? `Alert on ${symbol}` : "Set an alert"} onClose={onClose}>
      <div className="k-stack">
        {full || <AlertForm nowhere={nowhere} region={region} symbol={symbol} choices={choices} condition={condition} onSaved={onClose} />}
        <p className="k-note">See and change all your alerts on the <Link className="link" to="/alerts">Alerts page</Link>.</p>
      </div>
    </Modal>
  );
}
