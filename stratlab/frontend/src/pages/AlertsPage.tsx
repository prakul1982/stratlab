import { useCallback, useEffect, useMemo, useState } from "react";
import { TrendWords } from "../components/TrendWords";
import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { ago, fmtDate, istToday, pct, price } from "../lib/format";
import { CHANNEL_NAME, CONDITIONS, alertsApi, reminderNext, type AlertsPage as Page, type AnyAlert, type StockAlert } from "../lib/alerts";
import { ALERT_ALLOWED, ALERT_FILTERS, ALERT_MARKETS, ALERT_REPEATS, ALERT_SET, ALERT_SORTS, ALERT_VIEW, ALERT_WITHIN, KIND_NAMES, alertSortDown, closestOf, daysText, filterAlerts, goText, isNear, lineOf, noneOn, scansOn, most, nextAlertSort, sortAlerts,
  type AlertLine } from "../lib/alertPage";
import { AlertForm } from "../components/AlertForm";
import { AlertPicture } from "../components/AlertPicture";
import { Bell, Pencil, Trash } from "../components/Icons";
import { Modal } from "../components/ui";
import { LOCAL_TZ, dayIn, splitToday } from "../components/Earlier";
import { Badge, Card, ConfirmDialog, CsvButton, DataTable, EmptyState, ErrorState, Notice, PlanNote, Skeleton, Spark, usePhone, type Column } from "../components/kit";
import { BehindPart, CalmHead, ColumnPick, FilterBar, FindBox, HowMade, Pick, ViewControls, filterChips, shownColumns } from "../components/viz";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { limitLine, planIdOf } from "../lib/lockText";
import { useAlertReads } from "../lib/alertReads";
import { planOf } from "../lib/plans";
import { ruleLine } from "../lib/ruleAlert";
import { changeDay } from "../lib/freeChange";
import { useViewState } from "../lib/viewState";
import "../components/holdpic.css";
import "./alerts.css";
import { Figures } from "../components/invest/Figures";
import { AlertRows, FiredRows, KindBoxes } from "../components/invest/AlertRows";
import { Box, BoxRow, DateTile, EmptyBox, Rows, SlimRow, dateTint, inDays } from "../components/kit/blocks";
import { useEvenPairs } from "../lib/evenPairs";

const EXTRA = ["days", "note", "set", "sent"];
/** The kinds of alert on a paid plan, and the feature each needs (the form says the same). */
const PAID: Record<string, string> = { etfgap: "etf_gaps", bizupdate: "biz_updates", mwpl: "stock_futures", mtf: "mtf" };

/** What an alert's buttons are called: a stock can have several, so its own words come with it. */
const alertName = (a: AnyAlert) => `the alert on ${a.symbol}: ${a.text}`;
/** The alerts the user set on stocks (Release 246, the picture first): how far each price has to move, the ones on, the ones that fired, and a form for a new one. */
export function AlertsPage() {
  const { fail, notify, me } = useApp();
  const phone = usePhone();
  const { view: f, set } = useViewState("alerts", ALERT_VIEW, ALERT_ALLOWED, ["q"]);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false), [cond, setCond] = useState<string | undefined>();      // the kind the new alert starts with, when one of the boxes was pressed
  const [editing, setEditing] = useState<StockAlert | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [asking, setAsking] = useState<AnyAlert | null>(null);       // the alert waiting for "Delete alert"

  const load = useCallback(() => { setError(null); return alertsApi.list().then((p) => { setPage(p); }).catch((e) => setError((e as Error).message)); }, []);
  useEffect(() => { load(); }, [load]);

  const { levels, quotes, wait } = useAlertReads(page?.active);

  const remove = async (a: AnyAlert) => {
    setAsking(null);
    setBusy(a.id);
    try { setPage(await alertsApi.remove(a.id)); notify(`Alert on ${a.symbol} deleted.`); } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const clear = async () => {
    setBusy("clear");
    try { setPage(await alertsApi.clearTriggered()); } catch (e) { fail(e); } finally { setBusy(null); }
  };
  const full = !!page && page.count >= page.limit;
  // the one lock wording (DP2-022, DP1-018): the plan and its count, what the next plan gives; the note adds the price
  const plan = planIdOf(me?.plan);
  const limit = page ? limitLine(plan, "stock_alerts", `Your ${me?.plan_info.name ?? "plan"} plan has ${page.limit} alert${page.limit === 1 ? "" : "s"} on at a time. Delete one to add another`, "alerts") : null;
  const today = dayIn(new Date().toISOString(), LOCAL_TZ), known = levels && levels !== "failed" ? levels : null;
  // closest first can't be told before the prices: the rows wait for them (three seconds at the most) rather than change places under the pointer
  const [late, setLate] = useState(false);
  useEffect(() => { const t = setTimeout(() => setLate(true), 3000); return () => clearTimeout(t); }, []);
  const held = wait && !late && !["new", "-new", "old", "name", "-name"].includes(f.sort);
  const line = useCallback((a: AnyAlert) => lineOf(a, known, quotes?.[`${a.region}:${a.symbol}`]), [known, quotes]);
  const all = useMemo(() => (page?.active ?? []).map(line), [page, line]);
  const left = useMemo(() => sortAlerts(filterAlerts(all, wait ? { ...f, in: "" } : f, today), f.sort), [all, f, wait, today]);
  // fired today in view; the ones that fired before today folded under one line (one with no time counts as earlier)
  const fired = splitToday(page?.triggered ?? [], (a) => a.triggered_at || "", LOCAL_TZ), firedAll = page?.triggered ?? [];
  const stocks = [{ value: "", label: "All" }, ...[...new Set((page?.active ?? []).map((a) => a.symbol))].sort().map((x) => ({ value: x, label: x }))];
  const kinds = [{ value: "", label: "All" }, ...[...new Set((page?.active ?? []).map((a) => a.kind))].map((k) => ({ value: k, label: KIND_NAMES[k] }))];
  const drop = (k: (typeof ALERT_FILTERS)[number]) => () => set({ [k]: "" });
  const wipe = () => set(Object.fromEntries(ALERT_FILTERS.map((k) => [k, ""])));
  const near = f.near === "way" ? "3" : f.near, features = me?.plan_info?.features, ownKinds = [...new Set(CONDITIONS.map((c) => c.kind))], open = ownKinds.filter((k) => !PAID[k] || features?.[PAID[k]] !== false);
  const sentBy = page?.channels.map((c) => CHANNEL_NAME[c] ?? c).join(", ") || "This page only";

  const who = (a: AnyAlert, name?: string) => <><Link className="link" to={`/research/${a.region}/${encodeURIComponent(a.symbol)}`}><b>{a.symbol}</b></Link>{" "}<span className="alert-tags"><Badge tone="plain" dot={false}>{a.region === "IN" ? "India" : "US"}</Badge>
    {a.repeat && <Badge tone="ok" dot={false}>Repeats</Badge>}{a.status === "triggered" && <Badge tone="plain">Fired</Badge>}</span>{name && (name !== a.symbol || wait) && <span className="k-sub-line k-clip alert-name">{name === a.symbol ? "\u00a0" : name}</span>}</>;
  const words = (a: AnyAlert) => <>{a.text}
    {/* an alert on a notebook's own rules shows each rule as it reads (Release 240) */}
    {a.kind === "rule" && a.rule.lines.map((l) => <span key={l.side} className="k-sub-line k-any">{ruleLine(l)}</span>)}
    {a.last_text && <span className="k-sub-line k-any">{a.status === "triggered" ? "" : "Last: "}{a.last_text}{a.triggered_at ? ` · ${ago(a.triggered_at)}` : null}</span>}
    {a.note && <span className="k-sub-line k-any">{a.note}</span>}</>;
  const acts = (a: AnyAlert) => <span className="alert-acts">
    {a.kind === "rule"
      ? <Link className="btn quiet sm" to={`/n/${a.rule.notebook}`} aria-label={`Open the notebook of ${alertName(a)}`}>Open notebook</Link>
      : <button className="btn quiet sm" onClick={() => setEditing(a)} aria-label={`Edit ${alertName(a)}`}><Pencil size={16} />Edit</button>}
    <button className="btn quiet sm" disabled={busy === a.id} onClick={() => setAsking(a)} aria-label={`Delete ${alertName(a)}`}><Trash size={16} />{phone && "Delete"}</button></span>;
  /** One that went off: "Set again" opens it as it was, and saving it turns it back on. */
  const firedActs = (a: AnyAlert) => (a.kind === "rule" ? acts(a) : <span className="alert-acts"><button className="btn quiet sm" onClick={() => setEditing(a)} aria-label={`Set again: ${alertName(a)}`}>Set again</button>
    <button className="btn quiet sm" disabled={busy === a.id} onClick={() => setAsking(a)} aria-label={`Delete ${alertName(a)}`}><Trash size={16} />{phone && "Delete"}</button></span>);
  const cur = (r: AlertLine) => (r.a.region === "IN" ? "INR" : "USD"), ask = wait ? "…" : "–";
  const cols: Column<AlertLine>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, sortable: true, csv: (r) => r.a.symbol, cell: (r) => who(r.a, r.name) },
    { key: "text", header: "Tell me when", wrap: true, sortable: false, csv: (r) => r.a.text, cell: (r) => <span className="alert-words">{words(r.a)}</span> },
    { key: "level", header: "Level", numeric: true, tight: false, sortable: true, csv: (r) => (r.level == null ? null : Math.round(r.level * 100) / 100), cell: (r) => (r.level != null ? <>{price(r.level, cur(r))}{r.what && <span className="k-sub-line">{r.what}</span>}</> : r.now ? <span className="k-muted">{r.now}</span> : ask) },
    { key: "price", header: "Price now", numeric: true, tight: false, sortable: true, csv: (r) => r.price, cell: (r) => (r.price == null ? ask : price(r.price, cur(r))) },
    { key: "go", header: "To go", numeric: true, sortable: true, csvHeader: "To go (%)", csv: (r) => (r.go == null ? null : Math.round(r.go * 100) / 100), cell: (r) => (r.go == null ? (r.past ? <span className="k-sub-line">Past it now</span> : ask) : <><span className={isNear(r, near) ? "alert-near" : undefined}>{goText(r)}</span>{r.past && <span className="k-sub-line">Past it now</span>}</>) },
    { key: "days", header: "In usual days", numeric: true, sortable: true, csvHeader: "To go (usual days' moves)", csv: (r) => (r.days == null ? null : Math.round(Math.abs(r.days) * 10) / 10), cell: (r) => daysText(r) ?? ask },
    { key: "spark", header: "Past year", narrow: false, sortable: false, csv: null, cell: (r) => (r.line.length > 20 ? <span className="hold-year"><Spark values={r.line} height={24} tone={r.line[r.line.length - 1] >= r.line[0] ? "up" : "down"} label={`${r.a.symbol}, the past year: ${pct((r.line[r.line.length - 1] / r.line[0] - 1) * 100)}`} /></span> : ask) },
    { key: "new", header: "Set on", narrow: false, sortable: true, csv: (r) => r.a.created_at.slice(0, 10), cell: (r) => fmtDate(r.a.created_at, { year: false }) },
    { key: "note", header: "Your note", wrap: true, sortable: false, cell: (r) => r.a.note ?? "–" },
    { key: "set", header: "Times fired", numeric: true, sortable: false, cell: (r) => r.a.fired },
    { key: "sent", header: "Sent to", sortable: false, cell: () => sentBy },
    { key: "act", header: "", action: true, cell: (r) => acts(r.a) },
  ];
  const firedCols: Column<AnyAlert>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, csv: (a) => a.symbol, cell: (a) => who(a) },
    { key: "text", header: "What it watched", wrap: true, csv: (a) => a.last_text ?? a.text, cell: (a) => <span className="alert-words">{words(a)}</span> },
    { key: "at", header: "Fired", csv: (a) => a.triggered_at, sortValue: (a) => a.triggered_at ?? "", cell: (a) => (a.triggered_at ? fmtDate(a.triggered_at, { year: false }) : "–") },
    { key: "act", header: "", action: true, cell: acts },
  ];
  const row = () => ({ className: "alert-row" });
  const shown = shownColumns(cols, f.cols, EXTRA), firedNow = fired.today.length, next = closestOf(all), nearN = all.filter((r) => isNear(r, near)).length;
  const sorts = ALERT_SORTS.some((o) => o.value === f.sort) ? ALERT_SORTS : [...ALERT_SORTS, { value: f.sort, label: `${cols.find((c) => c.key === f.sort.replace("-", ""))?.header ?? ""}${f.sort.startsWith("-") ? ", turned round" : ""}` }];
  useEvenPairs();

  return (
    <div className="k-page">
      {/* no eyebrow: this page is in Invest's map and in My space's menu, and the breadcrumb above says where it was opened from (LIVE1B-044: "INVEST · WATCH" over "My space › Stock alerts") */}
      <CalmHead title="Your stock alerts" lede="How far each price is from the level you set" infoLabel="About stock alerts"
        info={<><p>A message when a stock crosses a price, an average or an RSI level, moves a lot in a day, or makes a 52-week high or low, checked every minute while its market is open. Alerts on a notebook's own rules are checked after each close. Your plan's limit counts the alerts that are on: ones that already fired don't count, and repeating ones count once.</p><TrendWords only="stage" /></>}>
        {/* the button stays on at the limit and opens the limit's note, as Net worth's does (DP2-022: one pattern) */}
        <button type="button" className="viz-pick pop-btn" data-filled="" disabled={!page} onClick={() => { setCond(undefined); setAdding(true); }}><Bell size={16} />New alert</button>
      </CalmHead>
      {error && <ErrorState title="Your alerts couldn't be opened" action={{ label: "Try again", onClick: load }}>{error}</ErrorState>}
      {!page && !error && <Card className="viz-card"><div className="alert-opening"><Skeleton label="Opening your alerts" lines={4} /></div></Card>}
      {page && <>
        {page.active.length > 0 && <FilterBar onReset={wipe} moreSet={Number(!!f.set) + Number(!!f.rep)} chips={filterChips([
          { label: "Market", value: f.mkt, options: ALERT_MARKETS, onRemove: drop("mkt") }, { label: "Kind", value: f.kind, options: kinds, onRemove: drop("kind") }, { label: "Stock", value: f.stock, options: stocks, onRemove: drop("stock") },
          { label: "To go", value: f.in, options: ALERT_WITHIN, unit: "%", onRemove: drop("in") }, { label: "Set", value: f.set, options: ALERT_SET, onRemove: drop("set") }, { label: "Repeats", value: f.rep, options: ALERT_REPEATS, onRemove: drop("rep") }, { label: "Find", value: f.q, onRemove: drop("q") }])}
          more={[{ name: "When and how often", children: <><Pick label="Set" value={f.set} fallback="" options={ALERT_SET} custom={{ kind: "dates", min: page.active.reduce((d, a) => (a.created_at < d ? a.created_at : d), today).slice(0, 10), max: today }} onChange={(v) => set({ set: v })} testId="alert-set" /><Pick label="Repeats" value={f.rep} fallback="" options={ALERT_REPEATS} onChange={(rep) => set({ rep })} /></> }]}>
          <Pick label="Market" value={f.mkt} fallback="" options={ALERT_MARKETS} onChange={(mkt) => set({ mkt })} />
          <Pick label="Kind" value={f.kind} fallback="" options={kinds} onChange={(kind) => set({ kind })} />
          <Pick label="Stock" value={f.stock} fallback="" options={stocks} onChange={(stock) => set({ stock })} />
          <Pick label="To go" value={f.in} fallback="" options={ALERT_WITHIN} custom={{ kind: "number", unit: "%", min: 0.1, max: 100, step: 0.1 }} onChange={(v) => set({ in: v })} testId="alert-in" />
          <FindBox label="Find an alert" value={f.q} onChange={(q) => set({ q })} />
        </FilterBar>}
        <Card className="viz-card inv-board" label="Your alerts">
          {/* picture 103 (the owner's approval, 30 Dec 2026): how many are on, the closest, today's, and where they go; then each alert as a box with its bar */}
          {(page.active.length > 0 || firedAll.length > 0) && <Figures label="Your alerts in figures" wait={wait ? 4 : 0} cols={4} figures={[
            { label: "On now", value: String(page.count), note: `of ${page.limit} on your plan`, icon: "bell", tint: "blue" },
            { label: "Closest", value: next?.symbol ?? "–", note: next ? `${next.go} to go, ${nearN} within ${most(near) ?? 3}%` : "none still on its way", icon: "pulse", tint: "orange" },
            { label: "Fired today", value: String(firedNow), note: firedNow ? fired.today.map((a) => a.symbol).slice(0, 3).join(", ") : fired.earlier.length ? `${fired.earlier.length} before today` : "none before today", icon: "check", tint: "green" },
            { label: "Sent by", value: page.channels.length ? sentBy[0].toUpperCase() + sentBy.slice(1) : "This page only", note: page.channels.length ? "change it in Settings" : "nothing else is set up", icon: "mail", tint: "grey" }]} />}
          {page.active.length === 0
            ? <EmptyState title={noneOn(page.scans, "No alerts on", page.ipos)}>Set one with New alert, or with Set alert on any company page or your watchlist. For your own buy and sell rules, use Alert me in a notebook.</EmptyState>
            : left.length === 0 ? <EmptyState title="No alert meets these filters" action={{ label: "Clear filters", onClick: wipe }}>{page.active.length} {page.active.length === 1 ? "alert is" : "alerts are"} on; none meets every filter{f.q ? `, and no alert on matches "${f.q.trim()}"` : ""}.</EmptyState>
            : <div className="viz-part"><div className="viz-headline"><h2>Alerts that are on</h2><span className="k-note">{left.length}</span>
              <ViewControls label="The order"><Pick label="Sort" value={f.sort} fallback="near" options={sorts} onChange={(sort) => set({ sort })} testId="alert-sort" /></ViewControls></div>
              <AlertRows rows={left} near={near} wait={wait} held={held} words={words} acts={acts} /></div>}
          {!!page.scans?.length && <SlimRow testId="alerts-scans" icon="pulse" tint="orange" name={`${page.scans.length} trend scan alert${page.scans.length === 1 ? " is" : "s are"} on`} actions={<Link className="btn quiet sm" to="/research/scan">Open the trend scan</Link>}>{scansOn(page.scans)}: after each close, for your watchlist, outside the count above</SlimRow>}
          {/* one sentence row, not two stats beside a three-line note with the settings link alone under them (VR1-130); where a
              fired alert goes, in plain words (DP2-023, DP1-023: "Sent by: Nowhere yet") */}
          <div className="viz-part alert-foot">
          <p className="k-small" data-testid="alerts-summary"><b>{page.count} of {page.limit}</b> alerts on · {page.channels.length ? <>Sent by <b>{page.channels.map((c) => CHANNEL_NAME[c] ?? c).join(", ")}</b></> : <>Shown <b>on this page only</b></>}
            {" · "}<Link className="link" to="/settings#notifications">Where alerts go and what to send</Link></p>
          {/* one note for the state, not two: an address that isn't confirmed is the reason nothing is sent, so it is said once, with what to do (RC5-005) */}
          <p className="k-note">{page.channels.length ? "At most a few messages an hour: alerts that fire faster wait and go out together."
            : page.email && !page.email_confirmed ? "Your email isn't confirmed, and no phone or Telegram is set up, so a fired alert is listed here and nowhere else. Confirm the address in Settings (Notifications) and alerts go to it."
            : "No phone, Telegram or confirmed email is set up, so a fired alert is listed here and nowhere else."}</p>
          {full && limit && (limit.next ? <PlanNote plan={limit.next}>{limit.text}</PlanNote> : <Notice>{limit.text}</Notice>)}
          {/* an account in its grace hears here, where it bites, what becomes of its alerts on the day its Free counts change (LIVE9B-026:
              said on Account only) */}
          {(() => {
            const fc = me?.free_change, row = fc?.rows.find((r) => r.key === "stock_alerts");
            const over = fc?.over?.find((x) => /alert/i.test(x));
            return fc && row && row.before !== row.after && page.count > (row.after ?? Infinity)
              ? <p className="k-note" data-testid="alerts-grace">From {changeDay(fc.on)} your Free plan has {row.after} alerts on at a time: {over ? `${over.charAt(0).toLowerCase()}${over.slice(1)}.` : `you have ${page.count} on now.`}</p> : null;
          })()}
          {/* the address itself stays in Settings, not printed on this page (DP1-023) */}
          {page.channels.length > 0 && page.email && !page.email_confirmed && <p className="k-note">Alerts go to your email too once you've confirmed the address in Settings (Notifications).</p>}
          </div>
        </Card>
        {/* the reminders set on an IPO's own page are found again here, beside every other alert (31 Dec 2026) */}
        {page.ipos && <Box title="IPO reminders" note={page.ipos.issues.length || undefined} testId="alerts-ipos" tools={<Link className="btn quiet sm" to="/invest/ipos">{page.ipos.on ? "IPO alerts" : "All IPOs"}</Link>}>
          {!page.ipos.allowed && <PlanNote plan="basic">IPO alerts are on the {page.ipos.plan} plan, so these are kept and not sent.</PlanNote>}
          <Rows label="IPO reminders">
            {page.ipos.on && <BoxRow icon="bell" tint="blue" name="Every IPO" to="/invest/ipos">In {page.ipos.markets.map((m) => (m === "IN" ? "India" : "the US")).join(" and ")}, on the dates picked on the IPOs page</BoxRow>}
            {page.ipos.issues.map((r) => <BoxRow key={r.id} {...(r.date ? { lead: <DateTile date={r.date} tint={dateTint("ipo", r.date, istToday())} />, under: inDays(r.date, istToday()) } : { icon: "check" as const, tint: "grey" as const })} name={r.name} to={`/invest/ipos/${r.id}`}>{reminderNext(r)}</BoxRow>)}
          </Rows>
        </Box>}
        {/* today's and earlier ones both stand open (the owner, 30 Dec 2026), one box each: set it again or delete it */}
        <div className="even-pair" data-testid="alerts-fired">
          <Box title="Fired today" note={firedNow || undefined} tools={firedAll.length > 0 && <><CsvButton name="fired alerts" label="Fired alerts" columns={firedCols} rows={firedAll} /><button className="btn quiet sm" title="Takes every fired alert off this page, today's and earlier ones" disabled={busy === "clear"} onClick={clear}>Clear the list</button></>}>
            {firedNow === 0 ? <EmptyBox icon="check" tint="grey" name="None today">An alert that goes off is listed here, with what it found</EmptyBox> : <FiredRows label="Fired today" rows={fired.today} words={words} acts={firedActs} />}
          </Box>
          {fired.earlier.length > 0 && <Box title="Fired earlier" note={fired.earlier.length}><FiredRows label="Fired earlier" rows={fired.earlier} words={words} acts={firedActs} dated /></Box>}
        </div>
        <Box title="Kinds you can set" note={open.length < ownKinds.length ? `${open.length} of ${ownKinds.length} on your plan, the rest on ${planOf("etf_gaps") === "basic" ? "Basic" : "a paid plan"}` : "press one to start"} testId="alerts-kinds"><KindBoxes onPick={(c) => { setCond(c); setAdding(true); }} /></Box>
        {/* all shut: each alert is said once above, and its scale and its full list are the same alerts again */}
        <TradeBoxes page="alerts" label="More on your alerts" rows={[
          left.length > 0 && { id: "scale", testId: "alerts-scale", icon: "pulse", tint: "orange", name: "How far each price has to move", what: "all on one scale, by percent or in usual days", body: () => <AlertPicture rows={left} view={f} set={set} wait={wait} /> },
          left.length > 0 && { id: "list", testId: "alerts-list", icon: "list", tint: "blue", name: "The full list", count: left.length, what: "every column, with your notes, and a download", csv: { name: "stock alerts", label: "Your alerts", columns: shown, rows: left },
            body: () => <BehindPart label="The full list" tools={!phone && <ViewControls label="The list's columns"><ColumnPick all={cols} extra={EXTRA} value={f.cols} onChange={(c) => set({ cols: c })} /></ViewControls>}>
              <div className={held ? "alert-held" : undefined} aria-busy={held || undefined}><DataTable label="Alerts that are on" stack rows={left} rowKey={(r) => r.id} columns={shown} rowAttrs={row} sort={{ key: f.sort.replace("-", ""), desc: alertSortDown(f.sort), onSort: (k) => set({ sort: nextAlertSort(f.sort, k) }) }} /></div>
            </BehindPart> },
          { id: "made", name: "How these figures are made", what: "where each level comes from, in plain words", body: () => <HowMade>
            <p className="k-note">To go is how far the price now is from the level, as a share of the price: a bar is full at its level and empty 15% or more away. A price alert uses the level you typed. An average is worked out from the stored daily closes with the price now as the last one, so its level moves a little each day. A day's move is measured from the previous close. The 52-week high and low are the company page's.</p>
            <p className="k-note">Usual days compares the distance with the size of that stock's average daily change over its last 60 sessions. It says how big the move is, not how likely.</p>
            <p className="k-note">An alert fires when the price crosses its level, so one already past it waits for the next crossing. RSI, trend stage, filings, surveillance, F&O and margin funding alerts have no price level: they are in the list with what they wait for.{levels === "failed" ? " The stored closes couldn't be read just now, so averages have no level." : ""} Facts to read, not advice.</p></HowMade> },
        ]} />
      </>}
      {asking && (
        <ConfirmDialog title={`Delete the alert on ${asking.symbol}?`} confirmLabel="Delete alert" onConfirm={() => void remove(asking)} onClose={() => setAsking(null)}>
          {asking.text}. It stops watching the stock and is removed from this list.
        </ConfirmDialog>
      )}
      {/* the new alert in a pop-up, like editing one, not a long block pushed into the page (DP2-023) */}
      {adding && page && (
        <Modal title={full ? "Your alerts are full" : "New alert"} onClose={() => setAdding(false)}>
          {full && limit
            ? (limit.next ? <PlanNote plan={limit.next}>{limit.text}</PlanNote> : <Notice>{limit.text}</Notice>)
            : <AlertForm condition={cond} nowhere={!page.channels.length} link={false} onSaved={(r) => { setPage(r); setAdding(false); }} />}
        </Modal>
      )}
      {editing && (
        <Modal title={`Edit alert on ${editing.symbol}`} onClose={() => setEditing(null)}>
          <div className="k-stack">
            <AlertForm editing={editing} link={false} onSaved={(r) => { setPage(r); setEditing(null); }} />
            {editing.status === "triggered" && <p className="k-note">Saving turns it back on.</p>}
          </div>
        </Modal>
      )}
    </div>
  );
}
