import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { useLocation } from "react-router-dom";
import { EmailWay } from "../components/EmailWay";
import { Google } from "../components/IconsLite";
import { DateTile, FillBar, IconSquare, type IconName, type Tint } from "../components/kit/blocks";
import { PubBoxes } from "../components/pub/PubBoxes";
import { PublicFrame } from "../components/PublicFrame";
import { absolute } from "../content/seo";
import { chromeIntent, inAppBrowser, TAX_ASSUME, TAX_BTN_SAMPLE, TAX_BTN_FULL, TAX_BTN_UPLOAD, TAX_CALC_NOTE, TAX_MORE_BTN, TAX_QUICK_LABEL, TAX_UPLOAD_Q, TAX_FAQ, TAX_FILES_LINE, TAX_FIRST_EVENT,
  TAX_INAPP_WORDS, TAX_CAL_BTN, TAX_CAL_EVENT, TAX_LEAVE_EVENT, TAX_CAL_NOTE, TAX_LEDE, TAX_NEXT_LINES, TAX_PASS_LINE, TAX_PATH, TAX_WHO_LINE, TAX_REMIND_LABEL, TAX_REMIND_ME_CONSENT, TAX_REMIND_ME_TITLE, TAX_SAMPLE_LABEL, TAX_SAMPLE_LADDER, TAX_SAMPLE_NOTE, TAX_SAMPLE_TAX, TAX_SIGNUP_LINES,
  TAX_SIGNUP_NOTE, TAX_SIGNUP_TITLE, TAX_TRIAL_LINE, TAX_TRIAL_PAUSED, TAX_TRUST, taxSource, TAX_OTHER_ADD, TAX_OTHER_LABEL, TAX_RESULT_SALARY, TAX_SALARY_HINT, TAX_INSTANT_SIGNUP_LINE, TAX_FOCUS_EVENT,
  TAX_ALIVE_EVENT, TAX_ALIVE_SECS, TAX_EXAMPLE, TAX_EXAMPLE_ASK, TAX_EXAMPLE_CHANGE, TAX_EXAMPLE_EVENT, TAX_EXAMPLE_SALARY_NOTE, TAX_EXAMPLE_TAG,
  taxExampleAnswer, taxExampleBody, taxExampleBox, taxExampleLead, nextAdvanceTaxDue, taxBtnCalc, taxCalcTitle, taxDescription, taxHeadline, taxMissLine, taxRemindMeLine,
  taxSampleNext, dueYear, taxTitle } from "../content/taxLanding";
import { downloadCalendar } from "../lib/taxCalendar";
import { TaxCalendar } from "../components/TaxCalendar";
import { PaymentsPausedNotice } from "../components/PaymentsPaused";
import { inr } from "../lib/format";
import { doNotTrack, track, trackLeave } from "../lib/analytics";
import { readAdsOnly, readChoice, trackersFor } from "../lib/ads";
import { CONFIG } from "../lib/adsConfig";
import { pixelLead } from "../lib/track";
import { publicPost } from "../lib/http";
import { usePaused } from "../lib/payPause";
import { signedInHere, signIn, signInUnfinished } from "../lib/signin";
import { signInProblem } from "../lib/signinError";
import { applySeo } from "../lib/seo";
import { rupees, RUPEES_HELP, saidInWords } from "../lib/rupees";
import { MAX_BYTES, sendNow, trySample, tryFile, tryTyped, type Instalment, type TaxYear, type TryOut } from "../lib/taxTryout";
import "./taxlanding.css";

/* tax122: the advance-tax landing for a paid ad (/tax/advance-tax, and /tax). A tax tool for people who sell shares: facts and arithmetic, no
 * advice. Upload a broker's tax P&L or tradebook, or see the sample, with no sign-in: the server reads the file in memory with the tax report's
 * own code and keeps nothing (backend/app/tax_tryout.py), and the page shows the gains, the exemption, the F&O and intraday income, the tax
 * estimate and the advance tax by each due date. Then the way in: a free account. Its own file and stylesheet, loaded only for this view, so the
 * landing page's download stays as it was (R5V-020). Words: content/taxLanding.ts. */

const rs = (v: number | null | undefined) => inr(v);
/* The page in the site's boxes (the overhaul, 30 Dec 2026: the approved picture 112): the calculator and the due dates side by side, the email and the calendar under them, the
 * questions as boxes that open; one main button, the calculator's. On a phone the same parts in the same order as before: the calculator, the broker's file, the dates. */
interface Due { /** YYYY-MM-DD */ date: string; label: string; /** percent of the year's tax due by it */ pct: number; amount: number; next: boolean; passed?: boolean }
/** The four due dates as rows: the day's tile, the share of the year's tax by then as a bar, and the amount. */
function Ladder({ rows, caption, testId }: { rows: Due[]; caption: string; testId?: string }) {
  return (
    <table className="txl-ladder" data-testid={testId}><caption className="sr-only">{caption}</caption>
      <thead className="sr-only"><tr><th scope="col">Due</th><th scope="col">Cumulative share</th><th scope="col">Due by then</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.label} data-next={r.next ? "1" : undefined} data-status={r.passed ? "passed" : undefined}>
          <th scope="row"><span aria-hidden="true"><DateTile date={r.date} tint={r.passed ? "grey" : "gold"} /></span><span className="sr-only">{r.label}</span></th>
          <td><b>{r.pct}% of the year's tax{r.passed && <span className="muted"> (passed)</span>}</b><FillBar label={`Share of the year's tax by ${r.label}`} used={r.pct} of={100} tint={r.passed ? "grey" : "gold"} /></td>
          <td className="txl-num">{rs(r.amount)}</td></tr>))}</tbody>
    </table>);
}
/** The questions' drawings and the few words under each, in TAX_FAQ's order. */
const FAQ_LOOK: [IconName, Tint, string][] = [["info", "gold", "Tax after TDS of ₹10,000 or more"], ["calendar", "gold", "15%, 45%, 75%, then all of it"], ["percent", "blue", "And the ₹1.25 lakh you pay nothing on"],
  ["layers", "orange", "Taxed as business income"], ["warn", "red", "1% a month on what was short"]];

type Phase = { s: "idle" } | { s: "busy"; what: string } | { s: "done"; r: TryOut } | { s: "error"; message: string };

/** The instalment to put first: the next one, else the last. */
const headlineOf = (rows: Instalment[]) => rows.find((r) => r.status === "next") ?? rows[rows.length - 1];

function Row({ k, v, note }: { k: string; v: string; note?: string }) {
  return <div className="txl-row"><dt>{k}{note && <span className="txl-note small muted">{note}</span>}</dt><dd className="txl-num">{v}</dd></div>;
}

/** one160 (owner, 9 Dec: the ad's visitors read the first screen but never pressed the calculator's button): the answer under the one box, as
 * the visitor types, from the same server sum as the full result (tryTyped), so the page never has two sets of tax rules. */
/* tax165: with a salary typed in the second box the server works the gains out on top of it and takes the tax on the salary as already cut as
 * TDS, so the answer is what the gains add (`net`); with none, as before (net is then the year's tax). A ₹0 answer with no salary typed says
 * that a salary can change it (the basic exemption and the 87A rebate are what made it ₹0). */
/* calc179: with the example in the box its answer says so, both inputs and the amount (the server's answer for them, as for a typed figure),
 * and how to make it yours; while it is asked for, a line of the same height keeps the page still. */
function Example({ s }: { s: Quick }) {
  if (s.s === "busy") return <p className="txl-instant txl-example small muted" data-testid="tax-example-answer">{taxExampleLead()} → working it out…</p>;
  if (s.s !== "ok") return null;
  return (
    <p className="txl-instant txl-example" data-testid="tax-example-answer">
      <span>{taxExampleLead()} → <b className="txl-big">{taxExampleAnswer(s.r.advance, rs)}</b>.</span>
      {" "}<span className="small txl-ex-more"><b>{TAX_EXAMPLE_CHANGE}</b> <span className="muted">{TAX_EXAMPLE.other > 0 ? `${TAX_EXAMPLE_SALARY_NOTE} ` : ""}Estimate, not tax advice.</span></span>
    </p>
  );
}
/** Release 225: under a rupee box, why its text isn't an amount, or the figure taken from words ("25 lakh" is ₹25,00,000). */
function BoxNote({ text, loss }: { text: string; loss?: boolean }) {
  const v = rupees(text);
  // (a quiet status: it comes as the reader types; the alert is the calculator's own line, once, when the button is pressed)
  if (v != null && (Number.isNaN(v) || (v < 0 && !loss))) return <span className="small txl-boxbad" role="status" data-testid="tax-box-bad">{Number.isNaN(v) ? RUPEES_HELP : "This can't be below zero."}</span>;
  return v != null && saidInWords(text) ? <span className="small muted" data-testid="tax-box-read">= {rs(v)}</span> : null;
}
/** Release 225 (P2-12): why a small gain can add a large tax: the section 87A rebate the salary alone had ends or shrinks. */
function RebateLine({ r }: { r: TryOut }) {
  const e = r.rebate_ended;
  if (!e) return null;
  return <p className="small" data-testid="tax-rebate-ended">{rs(e.lost)} of it (before 4% cess) is tax on your salary: with these gains your total income is {rs(e.income)}, over {rs(e.limit)},
    so the section 156 rebate (87A before) {e.left > 0 ? `falls by that much` : "ends"}.</p>;
}
function Instant({ s, salary, onAddSalary }: { s: Quick; salary: boolean; onAddSalary: () => void }) {
  if (s.s === "idle") return null;
  if (s.ex) return <Example s={s} />;
  if (s.s === "busy") return <p className="txl-instant small muted" data-testid="tax-instant">Working it out…</p>;
  if (s.s === "err") return <p className="txl-instant small" data-testid="tax-instant">Couldn't work it out just now. Press the button for the full working.</p>;
  const a = s.r.advance, head = headlineOf(a.instalments), net = a.net ?? a.tax, onSalary = (s.r.other ?? 0) > 0;
  return (<>
    <p className="txl-instant" data-testid="tax-instant">
      {!a.due ? (onSalary ? <>No advance tax due: these gains add {rs(net)} to the year's tax, under {rs(a.threshold)}.</>
          : <>No advance tax due: the year's estimated tax, {rs(a.tax)}, is under {rs(a.threshold)}.</>)
        : head.status === "passed" ? <>{rs(head.required)} was due by {head.label}; {rs(a.by_mar?.required)} by {a.by_mar?.label}.</>
        : <>Due by {head.label}: <b className="txl-big">{rs(head.required)}</b> <span className="small muted">of {rs(net)} for the year{onSalary ? ", on top of the TDS on your salary" : ""}</span></>}
      {" "}<span className="small muted">Estimate, not tax advice.</span>
    </p>
    <RebateLine r={s.r} />
    {!a.due && !salary && <p className="small txl-hint"><button type="button" className="txl-hintbtn" onClick={onAddSalary} data-testid="tax-salary-hint">{TAX_SALARY_HINT}</button></p>}
  </>);
}
type Quick = ({ s: "idle" } | { s: "busy" } | { s: "err" } | { s: "ok"; r: TryOut }) & { ex?: boolean };

function Result({ r, busy, onSalary: withSalary }: { r: TryOut; busy: boolean; onSalary?: (salary: string) => void }) {
  const [salary, setSalary] = useState("");
  // Release 225: "nothing due" is never said flatly while a fact it rests on is missing: a sale with no purchase in the file, or no salary typed
  const missed = r.unmatched.lines, sales = `${missed} sale${missed === 1 ? "" : "s"}`;
  const y = r.year, a = r.advance;
  const head = headlineOf(a.instalments);
  // tax165: the instalments are worked out on the tax after TDS (and, with a salary typed, after the tax on the salary, taken as cut as TDS)
  const net = a.net ?? a.tax, onSalary = (r.other ?? 0) > 0;
  const year = (t: TaxYear) => `${t.label}: short-term ${rs(t.stcg.net)}, long-term ${rs(t.ltcg.net)}, estimated tax ${rs(t.tax)}`;
  return (
    <section className="lp-card txl-result" id="txl-result" tabIndex={-1} aria-labelledby="txl-res-h" data-testid="tax-result">
      <div className="txl-res-top">
        <span className={`badge ${r.sample ? "warn" : "pass"}`}>{r.sample ? TAX_SAMPLE_LABEL : r.typed ? "Your typed figures" : `${r.broker} file`}</span>
        <span className="small muted">{r.sample ? "Round figures for illustration; none of them is yours." : r.typed ? "Worked out from what you typed; nothing is kept." : `${r.read} line${r.read === 1 ? "" : "s"} read${r.fno_lines ? ` · ${r.fno_lines} F&O line${r.fno_lines === 1 ? "" : "s"}` : ""}`}</span>
      </div>
      <h2 id="txl-res-h" className="serif txl-res-h">
        {!a.due ? (missed > 0 ? <>{sales} not counted: this file has no purchase for {missed === 1 ? "it" : "them"}, so the tax for {r.label} isn't known yet</>
            : !r.sample && !onSalary ? <>No advance tax is due for {r.label} if you have no salary or other income</>
            : <>No advance tax is due on {r.sample ? "this sample" : r.typed ? "these figures" : "this file"} for {r.label}</>)
          : head.status === "passed" ? <>Advance tax for {r.label}: {rs(head.required)} by {head.label}, which has passed</>
          : <>Advance tax by {head.label}: <b className="txl-big">{rs(head.required)}</b></>}
      </h2>
      <p className="txl-res-sub">
        {!a.due && missed > 0 ? <>What could be counted comes to {rs(net)} of tax{onSalary ? " on top of the TDS on your salary" : ""}. The purchase may be in an earlier year's tradebook: upload a file that has both.</>
          : !a.due ? (onSalary ? <>These gains add {rs(net)} to your tax for {r.label} once the TDS on your salary is counted, under the {rs(a.threshold)} at which advance tax starts (section 404; 208 before).</>
            : <>The estimated tax for {r.label} is {rs(a.tax)}, under the {rs(a.threshold)} at which advance tax starts (section 404; 208 before).</>)
          : <>That is {Math.round(head.pct * 100)}% of the {rs(net)} {onSalary ? "these gains add to your tax" : r.tds ? "estimated after TDS" : "estimated"} for {r.label}, cumulative.{head.pct < 1 && <> The rest, up to {rs(a.by_mar?.required)}, is due by {a.by_mar?.label}.</>}</>}
      </p>
      {missed > 0 && a.due && <p className="txl-res-sub" data-testid="tax-not-counted"><b>{sales} not counted:</b> this file has no purchase for {missed === 1 ? "it" : "them"}, so the tax can be higher.</p>}
      <RebateLine r={r} />
      {withSalary && !onSalary && (
        <form className="txl-resal" data-testid="tax-result-salary" onSubmit={(e) => { e.preventDefault(); withSalary(salary); }}>
          <label className="txl-fld"><span>{TAX_RESULT_SALARY}</span>
            <input inputMode="decimal" autoComplete="off" placeholder="₹0" value={salary} onChange={(e) => setSalary(e.target.value)} disabled={busy} data-testid="tax-result-salary-box" /></label>
          <button type="submit" className="btn outline sm" disabled={busy || !((rupees(salary) ?? 0) > 0)}>{busy ? "Working it out…" : "Work it out again"}</button>
          <BoxNote text={salary} />
        </form>
      )}
      <div className="txl-res-two"><div className="txl-part">
      <h3 className="h3">Instalments, {r.label}</h3>
      <Ladder caption="Advance tax by due date" testId="tax-instalments" rows={a.instalments.map((i) => ({ date: i.date, label: i.label, pct: Math.round(i.pct * 100), amount: i.required, next: i.status === "next", passed: i.status === "passed" }))} />
      {a.due && (a.passed ?? 0) > 0 && (a.interest ?? 0) > 0 && <p className="small" data-testid="tax-passed-interest">If nothing was paid by the {a.passed === 1 ? "date" : `${a.passed} dates`} already passed, {rs(a.interest)} of
        interest is added so far (1% a month, section 425; 234C before).</p>}
      </div><div className="txl-part">
      <h3 className="h3">How it is worked out</h3>
      <dl className="txl-dl">
        <Row k="Short-term capital gains" v={rs(y.stcg.net)} note={y.stcg.losses ? `after ${rs(y.stcg.losses)} of losses` : undefined} />
        <Row k="Long-term capital gains" v={rs(y.ltcg.net)} />
        <Row k={`Exemption used (limit ${rs(y.exemption.limit)} a year)`} v={rs(y.exemption.used)} />
        <Row k="Long-term gains after the exemption" v={rs(y.ltcg_taxable)} />
        <Row k="Intraday income" v={rs(y.intraday.pnl)} note={y.intraday.count ? `${y.intraday.count} day${y.intraday.count === 1 ? "" : "s"} with same-day trades` : undefined} />
        <Row k="F&O income, after charges" v={y.fno ? rs(y.fno.net) : r.typed ? "none typed" : "none in this file"} />
        {onSalary && <Row k="Salary and other income" v={rs(r.other)} />}
        {onSalary && <Row k="Tax on it alone, taken as cut as TDS" v={rs(r.salary_tax)} />}
        {y.working?.map((w) => <Row key={w.label} k={w.label} v={rs(w.amount)} />)}
        <Row k={`Estimated tax for ${r.label}`} v={rs(y.tax)} />
      </dl>
      </div></div>
      {r.other_years.length > 0 && (
        <details className="txl-more"><summary>Other years in this file ({r.other_years.length})</summary>
          <ul className="txl-years">{r.other_years.map((t) => <li key={t.fy}>{year(t)}</li>)}</ul></details>
      )}
      <ul className="txl-facts small muted">
        {r.unmatched.lines > 0 && <li>{r.unmatched.lines} sale line{r.unmatched.lines === 1 ? " has" : "s have"} no matching purchase in the file (bought before it starts), so {r.unmatched.lines === 1 ? "it isn't" : "they aren't"} counted. Add the earlier file after you sign in.</li>}
        {y.gf_missing > 0 && <li>{y.gf_missing} sale{y.gf_missing === 1 ? "" : "s"} of shares bought before 1 Feb 2018 need the 31 Jan 2018 price to apply the grandfathering. You can add it after you sign in.</li>}
        {r.problem_count > 0 && <li>{r.problem_count} line{r.problem_count === 1 ? "" : "s"} in the file couldn't be read and {r.problem_count === 1 ? "is" : "are"} left out.</li>}
        <li>{r.sample ? TAX_ASSUME : r.notes[0]}</li>
      </ul>
    </section>
  );
}

/** remind145: "Email me before each due date" for a visitor, no sign-in. A box to tick (never ticked for them), then one confirmation email;
 * the reminders start only once its button is pressed (backend tax_remind). */
function RemindMe({ src }: { src: ReturnType<typeof taxSource> }) {
  const [state, setState] = useState<{ s: "idle" | "busy" | "sent" } | { s: "error"; m: string }>({ s: "idle" });
  const send = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email") ?? "").trim();
    const consent = f.get("consent") === "on";
    if (!email) { setState({ s: "error", m: "Type your email address." }); return; }
    if (!consent) { setState({ s: "error", m: "Tick the box to say you want these emails." }); return; }
    setState({ s: "busy" });
    track("tax_remind_ask", { ...src });
    try {
      await publicPost("/public/tax-reminder", { email, consent });
      setState({ s: "sent" });
    } catch (err) { setState({ s: "error", m: (err as Error).message || "That didn't work. Try again in a minute." }); }
  };
  if (state.s === "sent") {
    return <div className="lp-card txl-remindme" role="status" data-testid="tax-remind-sent"><b>Check your inbox.</b> Press the button in the email
      we just sent to start your reminders. Nothing else is sent until you do.</div>;
  }
  return (
    <form className="lp-card txl-remindme" onSubmit={send} data-testid="tax-remind-form" aria-labelledby="txl-rm-h">
      <h2 id="txl-rm-h" className="txl-calc-h">{TAX_REMIND_ME_TITLE}</h2>
      <p className="small muted">{taxRemindMeLine(nextAdvanceTaxDue())}</p>
      <div className="txl-rm-row">
        <label className="txl-fld"><span className="sr-only">Your email address</span>
          <input name="email" type="email" inputMode="email" autoComplete="email" placeholder="you@example.com" maxLength={254} disabled={state.s === "busy"} data-testid="tax-remind-email" /></label>
        <button type="submit" className="btn outline" disabled={state.s === "busy"} data-testid="tax-remind-go">{state.s === "busy" ? "Sending…" : "Email me"}</button>
      </div>
      <label className="small txl-rm-consent"><input type="checkbox" name="consent" data-testid="tax-remind-consent" /> {TAX_REMIND_ME_CONSENT}</label>
      {state.s === "error" && <p className="banner" role="alert">{state.m}</p>}
    </form>
  );
}

export function TaxLanding() {
  const { pathname, search } = useLocation();
  const src = taxSource(search);
  // tax195: the next advance-tax due date, by the calendar as the page draws (the build's static HTML names the one on its own day)
  const due = nextAdvanceTaxDue(), sampleNext = taxSampleNext(due);
  const [error, setError] = useState<string | null>(() => signInProblem(location.search, location.hash, signInUnfinished()));
  const [phase, setPhase] = useState<Phase>({ s: "idle" });
  const [remind, setRemind] = useState(false);
  const [over, setOver] = useState(false);
  const seen = useRef(false);
  const pick = useRef<HTMLInputElement>(null);
  const [inApp] = useState(() => typeof navigator !== "undefined" && inAppBrowser(navigator.userAgent));
  const [copied, setCopied] = useState(false);
  const [file, setFile] = useState<File | null>(null);          // the file last read, kept in the page only, to work it out again with a salary
  const calcRef = useRef<HTMLFormElement>(null);
  // calc136: one number first (its kind picked by a tap), the other figures one tap away
  const [qkind, setQkind] = useState<"stcg" | "ltcg" | "business">("stcg");
  const [more, setMore] = useState(false);
  // one160: the one box's live answer (asked for 600 ms after the last key, the latest answer only; once per page an event says it was seen)
  // calc179: the box starts with the example (TAX_EXAMPLE) and its answer under it; `example` is true until the visitor changes anything, and
  // while it is, nothing the page sends or keeps takes the example as theirs (no tax_instant, no Lead, the button asks for their own figure)
  const [quick, setQuick] = useState(() => taxExampleBox());
  const [example, setExample] = useState(true);
  const exampleRef = useRef(true);
  // tax165: the salary and other income box under it (optional); the live answer and the button use both
  const [other, setOther] = useState("");
  // Release 225 (P1-6): "25 lakh" is read as typed; text that isn't an amount is said under its own box and nothing is worked out from it
  const typedOther = rupees(other), otherBad = typedOther != null && !(typedOther >= 0);
  const otherAmount = otherBad ? 0 : typedOther ?? 0;
  // in quick mode the box is behind a one-line button (and the ₹0 answer's hint); opened, it stays and takes the focus
  const [otherOpen, setOtherOpen] = useState(false);
  const [focusOther, setFocusOther] = useState(0);
  const otherRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (focusOther) otherRef.current?.focus(); }, [focusOther]);
  const openOther = () => { setOtherOpen(true); setFocusOther((n) => n + 1); };
  const [instant, setInstant] = useState<Quick>(() => ({ s: "busy", ex: true }));
  const asked = useRef(0), shown = useRef(false);
  useEffect(() => {
    const v = rupees(quick) ?? 0;
    const id = ++asked.current;
    if (more || otherBad || !Number.isFinite(v) || Math.abs(v) < 1000) { setInstant({ s: "idle" }); return; }
    // calc179: the example's answer is asked for at once (no typing to wait for), with the live answer's own call; an error shows nothing
    if (example) {
      setInstant({ s: "busy", ex: true });
      tryTyped(taxExampleBody()).then((r) => { if (id === asked.current && exampleRef.current) setInstant({ s: "ok", r, ex: true }); })
        .catch(() => { if (id === asked.current && exampleRef.current) setInstant({ s: "idle" }); });
      return;
    }
    const wait = window.setTimeout(() => {
      setInstant({ s: "busy" });
      tryTyped({ stcg: 0, ltcg: 0, business: 0, tds: 0, other: otherAmount, [qkind]: v }).then((r) => {
        if (id !== asked.current) return;
        setInstant({ s: "ok", r });
        if (!shown.current) {
          shown.current = true;
          track("tax_instant", { kind: qkind, due: r.advance.due, salary: otherAmount > 0, ...src });
          // tax165: Meta's standard Lead, once, with nothing in it, only for a visitor whose choice allows the pixel here (lib/track.ts)
          pixelLead(trackersFor({ cfg: CONFIG, choice: readChoice(), path: location.pathname, dnt: doNotTrack(), adsOnly: readAdsOnly() }).pixel);
        }
      }).catch(() => { if (id === asked.current) setInstant({ s: "err" }); });
    }, 600);
    return () => window.clearTimeout(wait);
  }, [quick, otherAmount, otherBad, qkind, more, example]);          // eslint-disable-line react-hooks/exhaustive-deps
  // tax165: the first focus of either quick box, once per page (do visitors start typing at all?)
  const focused = useRef(false);
  const onBoxFocus = () => { if (focused.current) return; focused.current = true; track(TAX_FOCUS_EVENT, { ...src }); };
  // calc179: the first change of anything in the calculator ends the example, once: the example's figure leaves both boxes (what stays is only
  // what the visitor typed) and an event says so
  const endExample = (how: "box" | "salary" | "kind" | "more") => {
    if (!exampleRef.current) return;
    exampleRef.current = false;
    setExample(false);
    setInstant({ s: "idle" });          // the example's answer goes at once; the visitor's own comes as before
    if (how !== "box") setQuick("");
    track(TAX_EXAMPLE_EVENT, { kind: how, ...src });
  };
  // calc179: a tap or focus on the box while it holds the example selects it all, so the first key replaces it (again just after the focus:
  // a phone's browser may place the caret after the focus event)
  const quickRef = useRef<HTMLInputElement>(null);
  const selectExample = () => { const el = quickRef.current; if (!exampleRef.current || !el) return; el.select(); el.setSelectionRange(0, el.value.length); };
  // ...and should the selection not hold (a browser that drops it, a window without focus), the first key still replaces the example: a key
  // typed beside it keeps only the key, a deletion empties the box (the example, cut short, is not the visitor's figure)
  const onQuick = (e: ChangeEvent<HTMLInputElement>) => {
    let v = e.target.value;
    if (exampleRef.current) {
      const ex = taxExampleBox(), how = (e.nativeEvent as InputEvent).inputType ?? "";
      v = how.startsWith("delete") ? "" : v.includes(ex) ? v.replace(ex, "") : v;
      endExample("box");
    }
    setQuick(v);
  };
  // tax165: the page has been visible for 10 s, once (a visit that stayed, told apart from one that bounced); time hidden doesn't count
  const alive = useRef(false);
  useEffect(() => {
    let spent = 0, from = 0, timer = 0;
    const fire = () => { timer = 0; if (alive.current) return; alive.current = true; track(TAX_ALIVE_EVENT, { secs: TAX_ALIVE_SECS, ...src }); };
    const arm = () => { if (alive.current || timer || document.visibilityState !== "visible") return; from = performance.now(); timer = window.setTimeout(fire, Math.max(0, TAX_ALIVE_SECS * 1000 - spent)); };
    const pause = () => { if (!timer) return; window.clearTimeout(timer); timer = 0; spent += performance.now() - from; };
    const onVis = () => (document.visibilityState === "visible" ? arm() : pause());
    document.addEventListener("visibilitychange", onVis);
    arm();
    return () => { pause(); document.removeEventListener("visibilitychange", onVis); };
  }, []);          // eslint-disable-line react-hooks/exhaustive-deps
  const kind = pathname.replace(/\/+$/, "") === "/tax" ? "tax" : "advance";
  // its own title, description and canonical address, set after the visitor half's own (as the ad landing does)
  useEffect(() => {
    const title = taxTitle(due);
    document.title = title;
    applySeo({ description: taxDescription(due), canonical: absolute(TAX_PATH), index: true }, title);
  }, [due.date]);          // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (seen.current) return;
    seen.current = true;
    track("tax_landing_view", { kind, ...src });
  }, [kind, src.source, src.medium, src.campaign]);          // eslint-disable-line react-hooks/exhaustive-deps
  // perf159: how long a visitor stayed and how far down they read, as they leave (the ad's visitors: time on the page was not measured)
  const opened = useRef(performance.now()), deepest = useRef(0), acted = useRef(false);
  useEffect(() => {
    const onScroll = () => {
      const h = document.documentElement.scrollHeight - window.innerHeight;
      deepest.current = Math.max(deepest.current, h > 0 ? Math.round((window.scrollY / h) * 100) : 100);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    const stop = trackLeave(TAX_LEAVE_EVENT, () => ({ kind, secs: Math.round((performance.now() - opened.current) / 1000), scroll_pct: deepest.current,
      tried: acted.current, ...src }));
    return () => { window.removeEventListener("scroll", onScroll); stop(); };
  }, [kind, src.source, src.medium, src.campaign]);          // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (what: "sample" | "file" | "typed", go: () => Promise<TryOut>, label: string) => {
    acted.current = true;
    track("tax_tryout_run", { kind: what, ...src });
    setPhase({ s: "busy", what: label });
    try { setPhase({ s: "done", r: await go() }); }
    catch (e) { setPhase({ s: "error", message: (e as Error).message || "That didn't work. Try again." }); }
  };
  const sampleGo = () => void run("sample", trySample, "the sample");
  const typedGo = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const n = (k: string) => rupees(String(f.get(k) ?? "")) ?? 0;
    // calc136: the one quick figure goes to the kind picked; "Add my other figures" shows all four (the quick one copied into its own)
    // tax165: the salary and other income box goes with either (its own box in each)
    const v = more ? { stcg: n("stcg"), ltcg: n("ltcg"), business: n("business"), tds: n("tds"), other: n("other") }
      : { stcg: 0, ltcg: 0, business: 0, tds: 0, other: n("other"), [qkind]: n("quick") };
    if (Object.values(v).some((x) => !Number.isFinite(x))) { setPhase({ s: "error", message: Number.isNaN(v.other) ? "The salary box has no amount we can read." : "The gains box has no amount we can read. Use a minus sign for a loss." }); (Number.isNaN(v.other) ? otherRef.current : quickRef.current)?.focus(); return; }
    if (v.tds < 0) { setPhase({ s: "error", message: "TDS already paid can't be below zero." }); return; }
    if (v.other < 0) { setPhase({ s: "error", message: "Salary and other income can't be below zero." }); return; }
    if (example && !more) { setPhase({ s: "error", message: TAX_EXAMPLE_ASK }); selectExample(); quickRef.current?.focus(); return; }
    if (!v.stcg && !v.ltcg && !v.business) { setPhase({ s: "error", message: more ? "Type at least one of your gains or your F&O income, in rupees." : "Type this year's gains, in rupees, like 250000." }); return; }
    track(TAX_FIRST_EVENT, { kind: "typed", quick: !more, inapp: inApp, ...src });            // the main button (calc134: the calculator's, before the sample's)
    void run("typed", () => tryTyped(v), "your numbers");
  };
  const copyLink = () => { void navigator.clipboard?.writeText(location.href).then(() => setCopied(true)).catch(() => setCopied(false)); };
  const upload = (f: File | undefined | null) => {
    if (!f) return;
    if (f.size > MAX_BYTES) { setPhase({ s: "error", message: `That file is larger than ${MAX_BYTES / (1024 * 1024)} MB. Split the tradebook by year, or sign in to upload a larger one.` }); return; }
    // Release 225 (P0-2): the salary and TDS on the page count with the file, as they do with typed gains (the file alone said "no tax is due")
    const paid = calcRef.current ? rupees(String(new FormData(calcRef.current).get("tds") ?? "")) ?? 0 : 0;
    if (otherBad || !(paid >= 0)) { setPhase({ s: "error", message: otherBad ? "The salary box has no amount we can read." : "The TDS box has no amount we can read." }); return; }
    setFile(f);
    void run("file", () => tryFile(f, { other: example ? 0 : otherAmount, tds: paid }), f.name);
  };
  /** The same file again with a salary typed beside its result. */
  const again = (salary: string) => {
    const o = rupees(salary);
    if (!file || o == null || !(o >= 0)) return;
    endExample("salary");
    setOther(salary); setOtherOpen(true);
    void run("file", () => tryFile(file, { other: o, tds: done?.tds ?? 0 }), file.name);
  };
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files?.[0]); };

  // the next page after sign-in: the tax report, where the file is saved; with the reminder box ticked, Tax tools' advance tax tab, which turns the
  // reminders on once where the plan has them (pages/money/TaxToolsPage.tsx)
  const next = remind ? "/money/tax-tools?tab=advance&remind=1" : "/tax-report";
  const signup = async (method: "google" | "email", where: "result" | "instant" = "result") => {
    const props = { method, remind, where, ...src };
    void import("../lib/analyticsExtras").then((m) => m.rememberFrom("?from=tax")).catch(() => undefined);      // the server's "signed up" says it came from here
    if (method === "email") { track("tax_signup", props); return; }
    if (!(await sendNow("tax_signup", props))) track("tax_signup", props);
    void signIn(next).catch(() => setError("Couldn't start Google sign-in. Check your connection and try again."));
  };
  const done = phase.s === "done" ? phase.r : null;
  // a result shows under the buttons: bring it into view, or a tap on a phone seems to do nothing
  // whether new payments are paused, for the note under the tax pass's price: asked after the page is up, it is on no first screen
  useEffect(() => { void import("../lib/currency").then((m) => m.pricingRead()).catch(() => undefined); }, []);
  useEffect(() => { if (done) document.getElementById("txl-result")?.scrollIntoView({ block: "start", behavior: "smooth" }); }, [done]);
  const busy = phase.s === "busy";
  const paused = usePaused();
  // the dates' card: the visitor's own once their figure has an answer, the sample until then
  const own = instant.s === "ok" && !instant.ex && instant.r.advance.due ? instant.r.advance : null, ownNext = own && headlineOf(own.instalments);
  const sample: Due[] = dueYear(due).map((d, i) => ({ date: d.date, label: d.short, pct: TAX_SAMPLE_LADDER[i].pct, amount: TAX_SAMPLE_LADDER[i].due, next: d.short === sampleNext }));
  return (
    <PublicFrame className="lib txl" action={signedInHere() ? undefined : <a className="btn outline sm" href="/login">Sign in</a>}>
        <section className="txl-hero" aria-labelledby="txl-h1">
          <h1 id="txl-h1" className="serif txl-h1">{taxHeadline(due)}</h1>
          <div className="txl-know"><p className="txl-who" data-testid="tax-who"><span className="txl-for">Tax tool · for people who sell shares</span>{TAX_WHO_LINE}</p>
          <p className="small txl-miss" data-testid="tax-miss">{taxMissLine(due, !own)}</p></div>
          <div className="txl-two">
          <div className={`lp-card txl-in${over ? " over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
          {/* calc134 (5 Dec, the ad's visitors: 79 views, 1 tap on "See how this is worked out", 0 sign-ups): the visitor's own 15 Dec amount
              comes first, from four typed figures (the in-app browsers most of them arrive in can't pick a file); the sample is the worked example under it */}
          {/* calc136 (5 Dec: 35 views, 0 uses of the four-figure form; the ad that brings most visitors asks for their broker's tax P&L): one
              number first, its kind a tap; the other figures one tap away; the broker-file button right under it, for everyone */}
          <form className="txl-calc" ref={calcRef} onSubmit={typedGo} data-testid="tax-typed" aria-labelledby="txl-calc-h">
            <h2 id="txl-calc-h" className="txl-calc-h">{taxCalcTitle(due)}</h2>
            {!more && (<>
              <div className="txl-kinds" role="radiogroup" aria-label="Where the gains are from: short-term or long-term shares, or F&O and intraday">
                {([["stcg", "Short-term"], ["ltcg", "Long-term"], ["business", "F&O"]] as const).map(([k, l]) => (
                  <button key={k} type="button" role="radio" aria-checked={qkind === k} className={`txl-kind${qkind === k ? " on" : ""}`} onClick={() => { if (example) { endExample("kind"); quickRef.current?.focus(); } setQkind(k); }} disabled={busy}>{l}</button>
                ))}
              </div>
              <label className="txl-fld"><span>{TAX_QUICK_LABEL}</span><span className="txl-exwrap">
                <input ref={quickRef} name="quick" inputMode="decimal" autoComplete="off" placeholder="₹0" disabled={busy} data-testid="tax-quick" data-example={example ? "1" : undefined}
                  value={quick} onChange={onQuick} onFocus={() => { onBoxFocus(); selectExample(); window.setTimeout(selectExample, 0); }} onClick={selectExample} />
                {example && <span className="badge warn txl-ex-tag" data-testid="tax-example-tag">{TAX_EXAMPLE_TAG}</span>}</span></label>{!example && <BoxNote text={quick} loss />}
              {/* tax165: the salary box one tap away (a phone's first screen keeps the broker-file button: e2e/tax129); once opened it stays */}
              {otherOpen
                ? <label className="txl-fld txl-fld-other"><span>{TAX_OTHER_LABEL}</span><input ref={otherRef} name="other" inputMode="decimal" autoComplete="off" placeholder="₹0" disabled={busy} data-testid="tax-other" value={other} onChange={(e) => { endExample("salary"); setOther(e.target.value); }} onFocus={onBoxFocus} aria-invalid={otherBad || undefined} /></label>
                : <button type="button" className="txl-linkbtn small txl-other-add" onClick={openOther} disabled={busy} data-testid="tax-other-add">{TAX_OTHER_ADD}</button>}
              {otherOpen && <BoxNote text={other} />}
              <div aria-live="polite"><Instant s={instant} salary={otherAmount > 0} onAddSalary={openOther} /></div>
              {/* tax165: the way in, right under a live answer (the full result has its own sign-up card, so not once it shows) */}
              {instant.s === "ok" && !instant.ex && !done && (
                <div className="txl-isu">
                  <p className="small txl-isu-p">{TAX_INSTANT_SIGNUP_LINE}</p>
                  <button type="button" className="btn outline sm" onClick={() => void signup("google", "instant")} data-testid="tax-instant-signup"><Google />Continue with Google</button>
                  {error && <p className="banner" role="alert">{error}</p>}
                </div>
              )}
            </>)}
            {more && <div className="txl-calc-grid">
              {([["stcg", "Short-term gains on shares"], ["ltcg", "Long-term gains on shares"], ["business", "F&O and intraday income"], ["tds", "TDS already paid"]] as const).map(([k, l]) => (
                <label key={k} className="txl-fld"><span>{l}</span><input name={k} inputMode="decimal" autoComplete="off" placeholder="₹0" disabled={busy} /></label>
              ))}
              <label className="txl-fld"><span>{TAX_OTHER_LABEL}</span><input name="other" inputMode="decimal" autoComplete="off" placeholder="₹0" disabled={busy} data-testid="tax-other" value={other} onChange={(e) => setOther(e.target.value)} /></label><BoxNote text={other} />
            </div>}
            {/* Release 225 (P1-6): what is wrong with the figures is said by the button that was pressed (it was 1,400 px down the page) */}
            {phase.s === "error" && <p className="banner" role="alert" data-testid="tax-calc-error">{phase.message}</p>}
            <button type="submit" className="btn txl-cta" disabled={busy} data-testid="tax-first-cta">{instant.s === "ok" && !instant.ex && !more ? TAX_BTN_FULL : taxBtnCalc(due)}</button>
            <span className="small muted">{TAX_CALC_NOTE}</span>
            {/* conv158, moved by tax165 (owner: the offer in the first screen): the 7-day Pro trial right under the calculator's button */}
            <p className="small txl-trial" data-testid="tax-trial">{paused ? TAX_TRIAL_PAUSED : TAX_TRIAL_LINE}</p>
            {!more && <button type="button" className="txl-linkbtn small" onClick={() => { endExample("more"); setMore(true); }} data-testid="tax-more">{TAX_MORE_BTN}</button>}
          </form>
          <div className="txl-upload" data-testid="tax-upload-row">
            <IconSquare icon="upload" tint="blue" /><span className="txl-upload-q">{TAX_UPLOAD_Q}</span>
            <button type="button" className="btn outline" disabled={busy} onClick={() => { track("tax_upload_click", { inapp: inApp, ...src }); pick.current?.click(); }} data-testid="tax-upload">{TAX_BTN_UPLOAD}</button>
            <input ref={pick} id="txl-file" className="sr-only" type="file" accept=".csv,.xlsx,.xls,.zip,.txt,.tsv" aria-label="Your broker's tax P&L or tradebook"
              onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} disabled={busy} data-testid="tax-file" />
            <span className="small muted txl-free">{inApp ? "The sample's full working, free" : "Free, no sign-in · or drop your broker's file here"}</span>
          </div>
          {inApp && (
            <div className="txl-inapp small" role="note" data-testid="tax-inapp">
              <p>{TAX_INAPP_WORDS}</p>
              <div className="txl-inapp-go">
                {/android/i.test(navigator.userAgent) && <a className="btn outline sm" href={chromeIntent(location.href)} data-testid="tax-open-browser">Open in your browser</a>}
                <button type="button" className="btn outline sm" onClick={copyLink}>{copied ? "Link copied: paste it in your browser" : "Copy the link"}</button>
                <button type="button" className="btn outline sm" disabled={busy} onClick={() => pick.current?.click()}>Try picking a file here anyway</button>
              </div>
            </div>
          )}
          <div aria-live="polite" className="txl-status">
            {busy && <p className="banner" role="status">Reading {phase.what}…</p>}
          </div>
          </div>
          <section className="lp-card txl-sample" aria-labelledby="txl-sample-h" data-testid="tax-sample-ladder">
            <h2 id="txl-sample-h" className="sr-only">{own ? "Your advance tax by due date" : "A sample: advance tax by due date"}</h2>
            <div className="txl-s-top"><p className="txl-next" data-testid="tax-sample-next">{own ? <>{ownNext!.status === "passed" ? "Was due" : "Next due"} {ownNext!.label}: <b className="txl-big">{rs(ownNext!.required)}</b></> : <>Next due {sampleNext}: <b className="txl-big">{rs(TAX_SAMPLE_LADDER.find((i) => i.date === sampleNext)?.due)}</b></>}</p>
              <span className="txl-s-tags"><span className={`badge ${own ? "pass" : "warn"}`}>{own ? "Your figures" : TAX_SAMPLE_LABEL}</span><span className="small muted">{own ? instant.s === "ok" && instant.r.label : due.fy}</span></span></div>
            <Ladder caption={own ? "Your advance tax by due date" : `Sample advance tax by due date, of ${rs(TAX_SAMPLE_TAX)} for the year`}
              rows={own ? own.instalments.map((i) => ({ date: i.date, label: i.label, pct: Math.round(i.pct * 100), amount: i.required, next: i.status === "next", passed: i.status === "passed" })) : sample} />
            {!own && <p className="small muted txl-s-note">{TAX_SAMPLE_NOTE}</p>}
            <button type="button" className="btn outline txl-see" disabled={busy} onClick={sampleGo} data-testid="tax-sample-btn">{TAX_BTN_SAMPLE}</button>
          </section>
          </div>
        </section>

        {done && <Result r={done} busy={busy} onSalary={!done.sample && !done.typed && file ? again : undefined} />}

        {done && (
          <section className="lp-card txl-signup" aria-labelledby="txl-su-h" data-testid="tax-signup">
            <h2 id="txl-su-h" className="serif txl-su-h">{TAX_SIGNUP_TITLE}</h2>
            {TAX_SIGNUP_LINES.map((l) => <p key={l} className="txl-su-p">{l}</p>)}
            <ul className="txl-next-list" data-testid="tax-next">{TAX_NEXT_LINES.map((l) => <li key={l}>{l}</li>)}</ul>
            <p className="small txl-pass" data-testid="tax-pass-line">{TAX_PASS_LINE}</p>
            <PaymentsPausedNotice />
            <div className="txl-cal">
              <button type="button" className="btn outline" data-testid="tax-calendar" onClick={() => { track(TAX_CAL_EVENT, { kind: done.sample ? "sample" : "own", ...src }); downloadCalendar(done.advance.by_mar?.required ?? null, done.advance.by_mar?.date); }}>{TAX_CAL_BTN}</button>
              <span className="small muted">{TAX_CAL_NOTE}</span>
            </div>
            <label className="txl-remind"><input type="checkbox" checked={remind} onChange={(e) => setRemind(e.target.checked)} /> {TAX_REMIND_LABEL}</label>
            <div className="txl-go">
              <button type="button" className="btn txl-cta" onClick={() => void signup("google")}><Google />Continue with Google</button>
              <span onClickCapture={() => void signup("email")}><EmailWay next={next} className="txl-cta" /></span>
              <span className="small muted" data-testid="tax-signup-note">{TAX_SIGNUP_NOTE}</span>
            </div>
            {error && <p className="banner" role="alert">{error}</p>}
          </section>
        )}

        <div className="txl-two txl-later">
          {/* remind145 (owner, 6 Dec: 335 views in 14 days, 2 tries of the estimate): a visitor not ready to try or sign up can leave an address */}
          <RemindMe src={src} />
          {/* feat207cal (owner, 23 Dec): every coming due date, advance tax and the ITR, in the visitor's own calendar */}
          <section className="lp-card txl-dates" aria-labelledby="txl-dates-h">
            <h2 id="txl-dates-h" className="txl-calc-h">Put the dates in your calendar</h2>
            <p className="small muted">{dueYear(due).map((d) => d.long).join(", ")}, and the last days for the return.</p>
            <TaxCalendar channel="landing" extra={src} />
            <p className="small txl-trust" data-testid="tax-trust"><b>{TAX_TRUST[0]}</b></p>
          </section>
        </div>

        <section className="lp-card txl-faq" aria-labelledby="txl-faq-h">
          <h2 id="txl-faq-h" className="txl-calc-h">Advance tax on share sales, in short</h2>
          <PubBoxes cols={2} label="Advance tax on share sales, in short" heading="h3" boxes={[
            ...TAX_FAQ.map((f, i) => ({ id: `tax-q${i + 1}`, icon: FAQ_LOOK[i][0], tint: FAQ_LOOK[i][1], name: f.q, what: FAQ_LOOK[i][2], testId: "tax-q", body: <p>{f.a}</p> })),
            { id: "tax-files", icon: "doc", tint: "green", name: "Which files can I upload?", what: "The tax P&L or the tradebook, from 6 brokers", testId: "tax-files", body: <><p className="serif txl-lede">{TAX_LEDE}</p><p className="txl-files">{TAX_FILES_LINE}</p></> },
          ]} />
          <p className="small muted txl-trust2">{TAX_TRUST[1]}</p>
        </section>
    </PublicFrame>
  );
}
