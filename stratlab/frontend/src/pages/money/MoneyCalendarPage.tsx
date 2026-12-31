import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { inr, fmtDate, safeHref } from "../../lib/format";
import { kindOfDate } from "../../lib/mine";
import { resultsFor } from "../../lib/mineLayout";
import { Copy, Trash } from "../../components/Icons";
import { track } from "../../lib/analytics";
import { rupees } from "../../lib/rupees";
import { Earlier } from "../../components/Earlier";
import { Card, CardHead, CheckField, ConfirmDialog, DateField, ErrorState, Field, FormActions, FormGrid, PageHeader, PlanNote, Seg, Select, Skeleton, TitleNote } from "../../components/kit";
import { BoxRow, DATED, DATED_ICON, DateList, DateTile, EmptyBox, FactBoxes, IconSquare, Rows, SlimRow, Tag, type DatedKind, type DatedRow, type IconName, type Tint } from "../../components/kit/blocks";
import { Switch, SwitchBox } from "../../components/Switch";
import { MemberScope, useActiveMember } from "../../components/MemberScope";
import "./moneycal.css";

/* /money/calendar: tax due dates, results and dividends for your holdings and watchlist, plus your own dates, as a list
 * or a month, with a private link for any calendar app and reminders (picture 49, approved 29 Dec 2026). */

type Cat = "tax" | "holdings" | "money" | "custom" | "market";
type Ev = { id: string; date: string; title: string; cat: Cat; kind: string; detail: string; amount: number | null; symbol: string | null;
  url: string | null; event_id?: string; repeat?: Repeat; /** the filing it was read from */ link?: string };
type Repeat = "none" | "monthly" | "yearly";
type Own = { id: string; date: string; title: string; note: string; amount: number | null; repeat: Repeat };
type Feed = { path: string; amounts: boolean; created_at: string | null };
type Reminders = { on: boolean; days: number; channel: "email" | "push" | "both"; cats: Cat[] };
type View = {
  events: Ev[]; start: string; end: string; today: string; as_of: string; cats: { id: Cat; label: string }[]; own: Own[]; own_max: number;
  feed: Feed | null; reminders: Reminders; reminders_allowed: boolean; market_on?: boolean; reminders_plan: string; remind_days: number[]; notes: string[];
};
type Ask = { title: string; body: string; label: string; run: () => Promise<void> };

const CAT_LABEL: Record<Cat, string> = { tax: "Tax", holdings: "Holdings", money: "Money", custom: "Yours", market: "Market" };
const CAT_LOOK: Record<Cat, { icon: IconName; tint: Tint }> = { tax: { icon: DATED_ICON.tax, tint: DATED.tax }, holdings: { icon: DATED_ICON.dividend, tint: DATED.dividend }, money: { icon: DATED_ICON.own, tint: DATED.own }, custom: { icon: "person", tint: "purple" }, market: { icon: DATED_ICON.market, tint: DATED.market } };
const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const NOTE_LOOK: { icon: IconName; tint: Tint; name: string }[] = [{ ...CAT_LOOK.tax, name: "Tax dates" }, { ...CAT_LOOK.holdings, name: "Your holdings and watchlist" }, { ...CAT_LOOK.money, name: "Your other Money pages" }];
const many = (n: number) => (n ? `${n.toLocaleString("en-IN")} date${n === 1 ? "" : "s"}` : "none yet");
const REPEAT: Record<Repeat, string> = { none: "Once", monthly: "Every month", yearly: "Every year" };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parse = (s: string) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (s: string, n: number) => { const d = parse(s); d.setDate(d.getDate() + n); return iso(d); };
const longDay = (s: string) => fmtDate(parse(s), { weekday: true });
const monthName = (y: number, m: number) => new Date(y, m, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });

/** The feed's full address, for a calendar app (webcal:// opens the subscribe dialog on Apple devices). */
function feedUrl(path: string): string {
  // LIVE1B-071: the link is the site's own address, not the hosting provider's (every subscribed calendar would have kept it): vercel.json
  // forwards /money/calendar/feed/ to the server, as the dev and preview servers do
  return window.location.origin.replace(/\/$/, "") + path;
}

/** A results day says its quarter, as on every other calendar; the exchange's own words were "Financial Results" on each. */
const inWords = (v: View): View => ({ ...v, events: v.events.map((e) => (e.kind === "results" ? { ...e, detail: resultsFor(e.detail, e.date) || e.detail } : e)) });
/** The dates under This week, Next week and then the month, a row each: its day, what it is, its amount or its kind, and in how many days. */
const kindOf = (e: Ev): DatedKind => (e.cat === "tax" ? "tax" : e.cat === "custom" || e.cat === "money" ? "own" : e.cat === "market" ? "market" : /^results/.test(e.kind) ? "result" : /^(ex|record)_/.test(e.kind) ? "dividend" : kindOfDate(e.title, ""));
function Dates({ events, today, label = "Money dates", newest }: { events: Ev[]; today: string; label?: string; newest?: boolean }) {
  // one kind of date only (every one from your holdings): no word on every row saying so (LIVE9B-008)
  const mixed = new Set(events.map((e) => e.cat)).size > 1;
  const rows = events.map((e): DatedRow => {
    const amount = e.amount != null && !e.title.includes(inr(e.amount)) ? inr(e.amount) : null;      // not again when the title names it ("tax still unpaid: ₹5,000": UI-FIX-1, R8)
    return { id: e.id, date: e.date, kind: kindOf(e), title: e.title, to: e.url ?? undefined, amount: amount ?? (mixed ? CAT_LABEL[e.cat] : undefined), tags: amount && mixed ? <Tag tint={CAT_LOOK[e.cat].tint}>{CAT_LABEL[e.cat]}</Tag> : undefined,
      // the filing as a link beside the detail, never its address written out (LIVE9B-008)
      line: (e.detail || e.link) && <>{e.detail}{e.link && <>{e.detail ? " " : ""}<a className="link mc-file" href={safeHref(e.link)} target="_blank" rel="noopener noreferrer">Filing ↗</a></>}</> };
  });
  // site87 (owner: "scroll the specific block"): the days are a block sized to the screen, scrolling inside past it
  return <div className="rows-long"><DateList label={label} rows={rows} today={today} scroll={640} newest={newest} empty={<p className="k-small k-muted">Nothing in these dates.</p>} /></div>;
}

/** The person's own dates, each with Change and Delete. */
function OwnDates({ rows, edit, remove, label = "Your dates" }: { rows: Own[]; edit: (o: Own) => void; remove: (o: Own) => void; label?: string }) {
  return (
    <Rows label={label}>
      {rows.map((o) => (
        <BoxRow key={o.id} lead={<DateTile date={o.date} tint="gold" />} name={o.title} value={o.amount != null ? inr(o.amount) : undefined} actions={<>
          <button type="button" className="btn quiet sm" onClick={() => edit(o)} aria-label={`Change ${o.title}`}>Change</button>
          <button type="button" className="btn quiet sm" onClick={() => remove(o)} aria-label={`Delete ${o.title}`}><Trash size={16} /></button></>}>
          {[longDay(o.date), o.repeat !== "none" && REPEAT[o.repeat].toLowerCase(), o.note].filter(Boolean).join(", ")}</BoxRow>
      ))}
    </Rows>
  );
}

function Month({ y, m, events, today, picked, onPick }: { y: number; m: number; events: Ev[]; today: string; picked: string | null; onPick: (d: string) => void }) {
  const first = new Date(y, m, 1);
  const lead = (first.getDay() + 6) % 7;                 // Monday first
  const n = new Date(y, m + 1, 0).getDate();
  const by = new Map<string, Ev[]>();
  for (const e of events) by.set(e.date, [...(by.get(e.date) ?? []), e]);
  const cells: (string | null)[] = [...Array(lead).fill(null), ...Array.from({ length: n }, (_, i) => iso(new Date(y, m, i + 1)))];
  while (cells.length % 7) cells.push(null);
  return (
    <div className="mc-month" role="group" aria-label={monthName(y, m)}>
      {WEEK.map((w) => <div key={w} className="mc-wd" aria-hidden>{w}</div>)}
      {cells.map((d, i) => {
        if (!d) return <div key={i} className="mc-cell empty" aria-hidden />;
        const evs = by.get(d) ?? [];
        return (
          <button key={d} type="button" className={`mc-cell${d === today ? " today" : ""}${d === picked ? " picked" : ""}`} aria-pressed={d === picked}
            aria-label={`${longDay(d)}: ${evs.length ? `${evs.length} date${evs.length === 1 ? "" : "s"}` : "nothing"}`} onClick={() => onPick(d)}>
            <span className="mc-n">{parse(d).getDate()}</span>
            <span className="mc-dots" aria-hidden>{evs.slice(0, 4).map((e) => <i key={e.id} className="mc-dot" data-tint={CAT_LOOK[e.cat].tint} />)}</span>
            <span className="mc-titles" aria-hidden>{evs.slice(0, 2).map((e) => <span key={e.id} className="mc-t" data-tint={CAT_LOOK[e.cat].tint}>{e.title}</span>)}
              {evs.length > 2 && <span className="mc-more">+{evs.length - 2} more</span>}</span>
          </button>
        );
      })}
    </div>
  );
}

/** cal94: one filter of the one Calendar (its row of filters is `top`, under the title; `eyebrow` names the space it was opened in). */
function MoneyCalendarPageInner({ top, eyebrow = "Money · Calendar" }: { top?: ReactNode | ((own?: number) => ReactNode); eyebrow?: string } = {}) {
  const { fail, notify } = useApp();
  const acting = useActiveMember();
  const [mode, setMode] = useState<"list" | "month">(() => { try { return localStorage.getItem("stratlab.moneycal.mode") === "month" ? "month" : "list"; } catch { return "list"; } });
  const [cats, setCats] = useState<Cat[]>(["tax", "holdings", "money", "custom", "market"]);
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cursor, setCursor] = useState<{ y: number; m: number }>(() => { const d = new Date(); return { y: d.getFullYear(), m: d.getMonth() }; });
  const [picked, setPicked] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const blank = { date: "", title: "", note: "", amount: "", repeat: "none" as Repeat };
  const [form, setForm] = useState<typeof blank & { id?: string }>(blank);
  const [amounts, setAmounts] = useState(false);
  const [rem, setRem] = useState<Reminders | null>(null);
  const [ask, setAsk] = useState<Ask | null>(null);

  const range = useCallback((): [string, string] => {
    if (mode === "month") return [iso(new Date(cursor.y, cursor.m, 1)), iso(new Date(cursor.y, cursor.m + 1, 0))];
    const t = iso(new Date());
    return [addDays(t, -7), addDays(t, 90)];
  }, [mode, cursor]);

  const seq = useRef(0);     // the answer for the last window asked is the one shown: stepping months quickly can't show an earlier month
  const load = useCallback(() => {
    const [s, e] = range();
    const n = ++seq.current;
    setError(null);
    return api<View>(`/money/calendar?start=${s}&end=${e}`).then(inWords).then((v) => { if (n === seq.current) { setView(v); setRem((r) => r ?? v.reminders); } })
      .catch((err) => { if (n !== seq.current) return; setError(err instanceof Error ? err.message : "The calendar couldn't be read."); fail(err); });
  }, [range, fail]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { try { localStorage.setItem("stratlab.moneycal.mode", mode); } catch { /* storage off */ } }, [mode]);

  const shown = (view?.events ?? []).filter((e) => cats.includes(e.cat));
  const today = view?.today ?? iso(new Date());
  // a one-off date that has passed folds away; repeating ones come round again, so they stay
  const ownPast = (view?.own ?? []).filter((o) => o.repeat === "none" && o.date < today);
  const ownNow = (view?.own ?? []).filter((o) => !ownPast.includes(o));
  const toggleCat = (c: Cat) => setCats((x) => (x.includes(c) ? (x.length > 1 ? x.filter((y) => y !== c) : x) : [...x, c]));
  const step = (n: number) => { setPicked(null); setCursor(({ y, m }) => { const d = new Date(y, m + n, 1); return { y: d.getFullYear(), m: d.getMonth() }; }); };

  const saveEvent = async () => {
    // DH-041: only plain rupees ("1e3" was taken as ₹1,000); a minus sign, the typographic one too, is said as below 0
    // Release 225: "2.5 lakh" is read too (lib/rupees)
    const amount = rupees(form.amount);
    // DP2-016, DH-041: each problem said as itself, the amount's first when that's the one wrong
    if (amount != null && amount < 0) { notify("The amount can't be below 0. Leave it empty if there's none."); return; }
    if (amount != null && Number.isNaN(amount)) { notify("Enter the amount in rupees, as a number like 250000."); return; }
    if (!form.date && !form.title.trim()) { notify("Enter a date and a name; the amount is optional."); return; }
    if (!form.date) { notify("Enter a date for it."); return; }
    if (!form.title.trim()) { notify("Give it a name."); return; }
    const twin = (view?.own ?? []).find((o) => o.id !== form.id && o.date === form.date && o.title.trim().toLowerCase() === form.title.trim().toLowerCase());
    if (twin) { notify(`"${twin.title}" is already in your calendar on that date.`); return; }
    setBusy(true);
    try {
      const body = { date: form.date, title: form.title.trim(), note: form.note.trim(), amount, repeat: form.repeat };
      if (form.id) await api(`/money/calendar/events/${form.id}`, { method: "PUT", body });
      else { await api("/money/calendar/events", { method: "POST", body }); track("money calendar event added", { repeat: form.repeat }); }
      // DP2-016: a one-off date already gone says where it went (a 2020 date was taken with no word)
      const past = form.repeat === "none" && form.date < today ? " It's in the past, so it's listed under your past dates." : "";
      notify((form.id ? "Saved." : `${form.title.trim()} added to your calendar.`) + past);
      setForm(blank);
      await load();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const removeEvent = (o: Own) => setAsk({
    title: `Delete "${o.title}"?`, body: "It is removed from your calendar and its link.", label: "Delete this date",
    run: async () => { await api(`/money/calendar/events/${o.id}`, { method: "DELETE" }); await load(); },
  });

  const makeFeed = async (fresh: boolean) => {
    setBusy(true);
    try {
      const f = await api<Feed>("/money/calendar/feed", { method: "POST", body: { amounts } });
      setView((v) => (v ? { ...v, feed: f } : v));
      track("money calendar feed made", { amounts: f.amounts });
      if (fresh) notify("The new link is ready. The old one has stopped working.");
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const setFeedAmounts = async (on: boolean) => {
    setAmounts(on);
    if (!view?.feed) return;
    try {
      const f = await api<Feed>("/money/calendar/feed", { method: "PUT", body: { amounts: on } });
      setView((v) => (v ? { ...v, feed: f } : v));
    } catch (e) { fail(e); }
  };
  const stopFeed = () => setAsk({
    title: "Turn the link off?", body: "Calendars subscribed to it stop getting updates.", label: "Turn it off",
    run: async () => { await api("/money/calendar/feed", { method: "DELETE" }); setView((v) => (v ? { ...v, feed: null } : v)); notify("The link is off."); },
  });
  const newFeed = () => setAsk({
    title: "Make a new link?", body: "The current one stops working, so calendars subscribed to it stop updating.", label: "Make a new link",
    run: () => makeFeed(true),
  });
  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); notify("Link copied. Keep it private: anyone with it can see your calendar."); } catch { notify("Select the link and copy it."); }
  };

  const saveReminders = async (next = rem) => {
    if (!next) return;
    setBusy(true);
    try {
      const r = await api<{ reminders: Reminders }>("/money/calendar/reminders", { method: "PUT", body: next });
      setRem(r.reminders);
      notify(r.reminders.on ? `Reminders on: ${r.reminders.days} day${r.reminders.days === 1 ? "" : "s"} before.` : "Reminders off.");
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const deleteAll = () => setAsk({
    title: "Delete my money calendar?", body: "Your own events, the feed link and the reminder settings are removed. Tax and holdings dates come back on their own.", label: "Delete my money calendar",
    run: async () => { await api("/money/calendar", { method: "DELETE" }); setRem(null); await load(); notify("Your money calendar is deleted."); },
  });
  const confirm = async () => {
    if (!ask) return;
    setBusy(true);
    try { await ask.run(); } catch (e) { fail(e); } finally { setBusy(false); setAsk(null); }
  };

  useEffect(() => { if (view?.feed) setAmounts(view.feed.amounts); }, [view?.feed]);

  const upcoming = shown.filter((e) => e.date >= today);
  const head = (
    <>
      <PageHeader eyebrow={eyebrow} title="My money dates" asOf={view?.as_of} asOfLabel="As of" asOfPending={!view && !error}
        lede="Tax, your holdings and watchlist, and your own dates." info="Tax due dates, results and dividends for your holdings and watchlist, plus your own dates. Subscribe from any calendar app with a private link." infoLabel="About these dates" />
      {typeof top === "function" ? top(view && mode === "list" ? upcoming.length : undefined) : top}
    </>
  );
  if (!view) {
    return (
      <div className="k-page">
        {head}
        {error ? <ErrorState title="The calendar couldn't be read" action={{ label: "Try again", onClick: () => { void load(); } }}>{error}</ErrorState> : <Card><Skeleton label="Opening your money calendar" /></Card>}
      </div>
    );
  }
  const url = view.feed ? feedUrl(view.feed.path) : "";
  const dayEvents = picked ? shown.filter((e) => e.date === picked) : [];
  const editOwn = (o: Own) => setForm({ id: o.id, date: o.date, title: o.title, note: o.note, amount: o.amount == null ? "" : String(o.amount), repeat: o.repeat });

  return (
    <div className="k-page">
      {head}

      <Card>
        <CardHead title={<>{mode === "month" ? monthName(cursor.y, cursor.m) : "The next 90 days"} <TitleNote>{many(mode === "month" ? shown.length : upcoming.length)}</TitleNote></>} actions={<>
          {mode === "month" && <>
            <button type="button" className="btn quiet sm" onClick={() => step(-1)} aria-label="Previous month">‹ Prev</button>
            <button type="button" className="btn quiet sm" onClick={() => step(1)} aria-label="Next month">Next ›</button>
          </>}
          <Seg label="View" options={[{ value: "list", label: "List" }, { value: "month", label: "Month" }]} value={mode} onChange={(v) => setMode(v as typeof mode)} />
        </>} />
        <div className="mc-cats" role="group" aria-label="Show">
          {view.cats.map((c) => <SwitchBox key={c.id} {...CAT_LOOK[c.id]} name={c.label} on={cats.includes(c.id)} onChange={() => toggleCat(c.id)} line={many(view.events.filter((e) => e.cat === c.id && (mode === "month" || e.date >= today)).length)} />)}
        </div>
        {mode === "month" ? (
          <div className="k-stack">
            <Month y={cursor.y} m={cursor.m} events={shown} today={today} picked={picked} onPick={(d) => setPicked(d === picked ? null : d)} />
            {picked ? <Dates events={dayEvents} today={today} /> : <p className="k-note">Pick a day to see its dates.</p>}
          </div>
        ) : (
          <>
            {upcoming.length === 0
              ? <EmptyBox icon="calendar" name="Nothing in the next 90 days">Tax due dates, results and dividends for your holdings appear here. Add your own date below.</EmptyBox>
              : <Dates events={upcoming} today={today} />}
            <Earlier label="The past week" count={shown.filter((e) => e.date < today).length}>
              <Dates events={shown.filter((e) => e.date < today)} today={today} label="The past week's dates" newest />
            </Earlier>
          </>
        )}
      </Card>

      {/* LIVE1B-031: the form for your own dates takes the row (its boxes in one line), and the feed and the reminders share the next row
          at one height: the form beside two stacked cards left 90px of nothing under it */}
      <Card label="Your own dates">
          <CardHead title={form.id ? "Change your date" : "Add your own date"} info="A fixed deposit maturing, an insurance premium, an EMI, a rent increase: once, or every month or year." />
          <div className="mc-add"><FormGrid onSubmit={(e) => { e.preventDefault(); void saveEvent(); }} label="Your own date">
            <DateField label="Date" value={form.date} onChange={(date) => setForm({ ...form, date })} placeholder={`e.g. ${fmtDate(parse(addDays(today, 30)))}`} />
            <Field label="Name" maxLength={80} placeholder="e.g. FD matures" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <Field label="Amount" optional unit="₹" inputMode="decimal" placeholder="e.g. 250000" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
            <Field label="Repeats">{(id) => <Select id={id} value={form.repeat} onChange={(v) => setForm({ ...form, repeat: v as Repeat })} options={(Object.keys(REPEAT) as Repeat[]).map((r) => ({ value: r, label: REPEAT[r] }))} />}</Field>
            <Field label="Note" optional maxLength={200} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            <FormActions>
              <button type="submit" className="btn" disabled={busy}>{form.id ? "Save" : "Add"}</button>
              {form.id && <button type="button" className="btn quiet" onClick={() => setForm(blank)}>Cancel</button>}
            </FormActions>
          </FormGrid></div>
          {ownNow.length > 0 && <OwnDates rows={ownNow} edit={editOwn} remove={removeEvent} />}
          <Earlier label="Past dates" count={ownPast.length}>
            <OwnDates rows={ownPast} edit={editOwn} remove={removeEvent} label="Your past dates" />
          </Earlier>
        </Card>

      {acting === "me" && <div className="k-two mc-grid">
          <Card label="Calendar feed" id="feed">
            <CardHead title={<span className="mc-title"><IconSquare icon="link" tint="blue" size={34} />In your calendar app</span>} info="The link works without signing in, so treat it like a password. Make a new one if it's been shared, or turn it off. Calendar apps check it every few hours." />
            <p className="k-small k-muted">A private link with these dates for the past month and the next year.</p>
            <FactBoxes label="How to add it" facts={[{ icon: "calendar", tint: "blue", name: "Google Calendar", text: "Other calendars, then From URL" }, { icon: "calendar", tint: "grey", name: "iPhone or Mac", text: "Add a calendar subscription" }]} />
            <SlimRow icon="coins" tint="gold" name="Include my amounts" actions={<Switch label="Include my amounts" on={amounts} onChange={setFeedAmounts} />}>Left out unless this is on</SlimRow>
            {view.feed ? (
              <>
                <input className="k-input mc-url" readOnly value={url} aria-label="Your calendar link" onFocus={(e) => e.target.select()} />
                {/* LIVE1B-072: four buttons of one height in a grid that wraps two and two, not "Turn off" alone on a second row */}
                <div className="mc-actions">
                  <button type="button" className="btn" onClick={() => copy(url)}><Copy size={16} />Copy link</button>
                  <a className="btn quiet" href={url.replace(/^https?:\/\//, "webcal://")}>Open in calendar</a>
                  <button type="button" className="btn quiet" disabled={busy} onClick={newFeed}>New link</button>
                  <button type="button" className="btn quiet" onClick={stopFeed}>Turn off</button>
                </div>
              </>
            ) : <button type="button" className="btn mc-end" disabled={busy} onClick={() => makeFeed(false)}>Make a private link</button>}
          </Card>

          <Card label="Reminders">
            <CardHead title={<span className="mc-title"><IconSquare icon="bell" tint="orange" size={34} />Reminders</span>}
              actions={view.reminders_allowed && rem ? <Switch label="Remind me before my dates" on={rem.on} disabled={busy} onChange={(on) => { const next = { ...rem, on }; setRem(next); void saveReminders(next); }} /> : undefined} info="Sent through the email and phone notifications set up in Account. Reminders list the dates, not your amounts." />
            {!view.reminders_allowed ? (
              <PlanNote>A reminder by email or phone a few days before each date is on the {view.reminders_plan} plan.</PlanNote>
            ) : rem && (<>
              <p className="k-small k-muted">A message before each of your dates.</p>
              <FormGrid pair label="Reminders" onSubmit={(e) => { e.preventDefault(); void saveReminders(); }}>
                {/* DH-042: with reminders off, the choices below are off too, not ticked and live */}
                <Field label="How early">{(id) => <Select id={id} disabled={!rem.on} value={rem.days} onChange={(v) => setRem({ ...rem, days: Number(v) })} options={view.remind_days.map((d) => ({ value: d, label: d === 1 ? "The day before" : `${d} days before` }))} />}</Field>
                <Field label="By">{(id) => <Select id={id} disabled={!rem.on} value={rem.channel} onChange={(v) => setRem({ ...rem, channel: v as Reminders["channel"] })}
                  options={[{ value: "both", label: "Email and phone" }, { value: "email", label: "Email" }, { value: "push", label: "Phone notification" }]} />}</Field>
                <div className="k-field wide" role="group" aria-label="Remind me about">
                  <div className="k-label-row"><span className="k-lbl">Remind me about</span></div>
                  <div className="mc-about">
                    {view.cats.filter((c) => c.id !== "market").map((c) => (
                      <CheckField key={c.id} label={c.label} checked={rem.on && rem.cats.includes(c.id)} disabled={!rem.on}
                        onChange={(on) => setRem({ ...rem, cats: on ? [...rem.cats, c.id] : rem.cats.filter((x) => x !== c.id) })} />
                    ))}
                  </div>
                </div>
                <button type="submit" className="btn wide mc-save" disabled={busy}>Save reminders</button>
              </FormGrid></>
            )}
          </Card>
      </div>}

      <Card label="Good to know">
        <CardHead title="Good to know" />
        {view.notes.length > 0 && <FactBoxes label="Where these dates come from" facts={view.notes.map((text, i) => ({ ...NOTE_LOOK[Math.min(i, NOTE_LOOK.length - 1)], text }))} />}
        <SlimRow testId="mc-market" icon="pulse" tint="teal" name="Market dates" actions={<Link className="btn quiet sm" to="/trade/events">{view.market_on ? "Change which ones" : "Turn them on from Market events"}</Link>}>
          {view.market_on ? "Market events (RBI policy, data releases, the Fed, index changes) are in this calendar and its feed."
            : "RBI policy, data releases, the Fed and index changes can go into this calendar and its feed too."}</SlimRow>
        <SlimRow icon="lock" tint="grey" name="Only you can see your calendar" actions={<button type="button" className="btn quiet sm danger" onClick={deleteAll}><Trash size={16} />Delete my money calendar</button>}>Your own dates and amounts are kept with your account and deleted with this button.</SlimRow>
      </Card>

      {ask && <ConfirmDialog title={ask.title} confirmLabel={ask.label} onConfirm={() => void confirm()} onClose={() => setAsk(null)} busy={busy}>{ask.body}</ConfirmDialog>}
    </div>
  );
}

/** feat111: the member switcher on top, the page below drawn again for the person picked. */
export function MoneyCalendarPage(props: Parameters<typeof MoneyCalendarPageInner>[0]) {
  return <MemberScope><MoneyCalendarPageInner {...props} /></MemberScope>;
}
