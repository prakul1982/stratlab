import { useEffect, useId, useState } from "react";
import { publicGet, publicPost, type ApiError } from "../lib/http";
import { signIn } from "../lib/signin";
import { track } from "../lib/analytics";
import { Google } from "./IconsLite";
import { EmailWay } from "./EmailWay";
import { LIMITS } from "../lib/planCore";
import { rememberFrom, signupFrom } from "../lib/analyticsExtras";
import { tryChannel, wantsTryOut } from "../lib/entry";
import { DemergerNote, type DemergerSaid } from "./DemergerNote";

/** auto105 (loop 1): the page to open after sign-in, carrying the visitor's pick. The pick goes through the sign-in in the page to come back
 * to (lib/returnTo, kept in this browser); the new account's /new saves it as a notebook (POST /guest/save), nothing before that. */
export const guestSavePath = (idea: string, inst: string): string => `/new?guest=${encodeURIComponent(idea)}&inst=${encodeURIComponent(inst)}`;

/* Try one idea without signing in (conv101, P1): one of a few of the library's well-known rule sets on one of a few well-known stocks or
 * Bitcoin, run by the server's real backtest and verdict on five years of daily prices after costs (backend app/guest_try.py). Nothing is
 * saved; a few tries a day per visitor. The verdict is shown as the engine gives it, a loss as plainly as a gain, and the way to keep, change
 * or paper trade it is a free account. Loaded only when a visitor opens it (the landing page's own download stays under its budget). */

type Idea = { id: string; name: string; plain?: string; text: string };
type Inst = { id: string; market: string; symbol: string; name: string };
type Options = { ideas: Idea[]; instruments: Inst[]; per_day: number; days: number };
type Check = { id: string; status: "pass" | "warn" | "fail" | string };
type Result = {
  idea: Idea; instrument: Inst & { currency?: string | null }; range?: { from: string; to: string } | null; left: number; kept: boolean;
  verdict: { verdict: string; headline: string; summary?: string; passed: number; total: number; checks: Check[] };
  demerger_note?: DemergerSaid | null;
  stats: { ret?: number | null; buy_hold?: number | null; mdd?: number | null; trades?: number | null; unseen?: number | null;
    unseen_hold?: number | null; buy_hold_matched?: number | null; exposure?: number | null; dividends?: string | null };
};

const CHECK_NAME: Record<string, string> = { unseen: "Unseen years", nearby: "Nearby settings", shuffle: "Bad-luck drawdown", sample: "Enough trades" };
const STATUS: Record<string, string> = { pass: "Passed", warn: "Warning", fail: "Failed" };
const MARKET: Record<string, string> = { IN: "India", US: "US", CRYPTO: "Crypto" };

/** A percentage with its sign and an arrow: ▲ green for a gain, ▼ red for a loss (the site's one rule for moves). */
function Pct({ v }: { v?: number | null }) {
  if (v == null || !Number.isFinite(v)) return <span className="muted">–</span>;
  const up = v >= 0;
  return <span className={`k-delta ${up ? "up" : "down"}`}>{up ? "▲" : "▼"} {up ? "+" : "−"}{Math.abs(v).toFixed(1)}%</span>;
}

const year = (iso?: string) => (iso ? new Date(iso).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" }) : "");

/** A rule set's name in plain words, everywhere the try-out names one (Release 236: the landing's buttons had the trader's names). */
const plainName = (i: Idea) => i.plain ?? i.name;
/** What the picked rule does, the name traders use for it, and the way to the words. */
const RuleText = ({ i, id }: { i: Idea; id: string }) => (
  <p className="small muted gt-rule" id={id}>{i.text}{i.plain && i.plain !== i.name ? ` Traders call it: ${i.name}.` : ""} <a className="link" href="/help#words">What the words mean</a></p>
);

/** `compact`: the first-visit try-out (/new and the ad landing): the rules in plain words, the stock in one list, one Run button, and the result
 * leads with after-cost return against buy and hold and the skill-or-luck verdict. Without it, the landing's fuller block. */
export function GuestTry({ symbol: wanted, market: wantedMarket, where = "landing", compact = false }: { symbol?: string | null; market?: string | null; where?: string; compact?: boolean } = {}) {
  const [opts, setOpts] = useState<Options | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [idea, setIdea] = useState<string>("");
  const [inst, setInst] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<Result | null>(null);
  // the tests run before this one, a line each, so two stocks or two rule sets can be read side by side: picking another cleared the last (Release 226)
  const [ran, setRan] = useState<Result[]>([]);
  const [problem, setProblem] = useState<{ msg: string; limit: boolean } | null>(null);
  const base = useId();
  useEffect(() => {
    let live = true;
    publicGet<Options>("/public/try").then((o) => {
      if (!live) return;
      setOpts(o);
      setIdea(o.ideas[0]?.id ?? "");
      // a stock page's "test a strategy on X" link names the stock: picked here when it is one of these
      const pre = wanted ? o.instruments.find((i) => i.symbol.toUpperCase() === wanted.toUpperCase() && (!wantedMarket || i.market === wantedMarket.toUpperCase())) : null;
      setInst(pre?.id ?? o.instruments[0]?.id ?? "");
    }).catch((e: ApiError) => { if (live) setFailed(e?.message || "Couldn't load the ideas. Try again in a minute."); });
    return () => { live = false; };
  }, [wanted, wantedMarket]);

  const run = async () => {
    if (!idea || !inst || busy) return;
    setBusy(true); setProblem(null);
    const pick = opts?.instruments.find((i) => i.id === inst);
    track("guest try run", { kind: idea, region: pick?.market, source: where, channel: tryChannel(location.search) });
    try {
      const r = await publicPost<Result>("/public/try", { idea, instrument: inst });
      setRes(r);
      setRan((x) => [r, ...x.filter((y) => y.idea.id !== r.idea.id || y.instrument.id !== r.instrument.id)].slice(0, 5));
    }
    catch (e) { const x = e as ApiError; setProblem({ msg: x?.message || "The test couldn't run. Try again in a minute.", limit: x?.status === 429 }); }
    finally { setBusy(false); }
  };
  const join = () => { track("guest try signup", { source: where, channel: tryChannel(location.search) }); void signIn("/new"); };
  // the sign-up says it came from a guest test (the server's "signed up" event carries it), unless the visit already came from somewhere
  // (a visit from an ad keeps "ad" as where it came from, so the account's sign-up event says so)
  const fromTry = () => { if (!signupFrom()) rememberFrom(wantsTryOut(location.search) ? "?from=ad" : "?from=guest-try"); };
  const save = (r: Result) => { fromTry(); track("guest try signup", { source: where, kind: "save", channel: tryChannel(location.search) }); void signIn(guestSavePath(r.idea.id, r.instrument.id)); };

  const nextStep = (r: Result) => (
          <div className="gt-next stack g8" data-testid="guest-next">
            <b>Save this test and try your own rule: free account, {LIMITS.free.backtests_per_month} backtests a month</b>
            <div className="row wrap g12">
              <button type="button" className="btn lp-cta" onClick={() => save(r)}><Google />Sign up free with Google</button>
              <span onClickCapture={fromTry}><EmailWay next={guestSavePath(r.idea.id, r.instrument.id)} /></span>
            </div>
            <span className="small muted">This test is saved to your account once you sign in. No card.{r.left > 0 ? ` ${r.left} more ${r.left === 1 ? "try" : "tries"} today without an account.` : ""}</span>
          </div>
  );

  const before = ran.filter((r) => r !== res);
  const earlier = before.length > 0 && (
    <div className="stack g8 small gt-earlier" data-testid="guest-earlier">
      <b>Tested before this one</b>
      {before.map((r) => (
        <div key={`${r.idea.id}${r.instrument.id}`} className="spread g8 wrap"><span>{plainName(r.idea)} · {r.instrument.symbol}</span>
          <span>After costs <Pct v={r.stats.ret} />, buy and hold <Pct v={r.stats.buy_hold} />{r.stats.trades != null ? `, ${r.stats.trades} trade${r.stats.trades === 1 ? "" : "s"}` : ""}</span></div>
      ))}
    </div>
  );

  if (failed) return <p className="small muted" role="status">{failed}</p>;
  if (!opts) return <div className="lp-card gt-card" aria-busy="true"><span className="lp-skel lp-skel-p" /><span className="lp-skel lp-skel-p" /></div>;
  const chosen = opts.ideas.find((i) => i.id === idea);
  if (compact) return (
    <div className="lp-card gt-card gt-compact stack g12" data-testid="guest-try">
      <div className="gt-chips" role="radiogroup" aria-label="Rule">
        {opts.ideas.map((i) => (
          <button key={i.id} type="button" role="radio" aria-checked={idea === i.id} className={`gt-chip${idea === i.id ? " on" : ""}`}
            onClick={() => { setIdea(i.id); setRes(null); }}>{plainName(i)}</button>
        ))}
      </div>
      {chosen && <RuleText i={chosen} id={`${base}-rule`} />}
      <div className="gt-run">
        <label className="small gt-stock"><span className="sr-only">Stock</span>
          <select value={inst} onChange={(e) => { setInst(e.target.value); setRes(null); }} aria-label="Stock">
            {opts.instruments.map((i) => <option key={i.id} value={i.id}>{i.symbol} · {i.name} ({MARKET[i.market] ?? i.market})</option>)}
          </select>
        </label>
        <button type="button" className="btn lp-cta" onClick={() => void run()} disabled={busy} aria-describedby={`${base}-rule`}>{busy ? "Running…" : "Run"}</button>
      </div>
      <span className="small muted">Five years of daily prices, after every charge. Nothing is saved.</span>
      {problem && (
        <div className="stack g8" role="alert">
          <p className="small">{problem.msg}</p>
          {problem.limit && <div className="row wrap g12"><button type="button" className="btn lp-cta" onClick={join}><Google />Sign up free with Google</button><EmailWay next="/new" /></div>}
        </div>
      )}
      {res && (
        <div className="gt-result stack g12" data-testid="guest-result" aria-live="polite">
          <span className="eyebrow">{plainName(res.idea)} · {res.instrument.name} ({res.instrument.symbol}){res.range ? ` · ${year(res.range.from)} to ${year(res.range.to)}` : ""}</span>
          <dl className="gt-stats gt-stats-two">
            <div><dt className="small muted">Return after costs</dt><dd><Pct v={res.stats.ret} /></dd></div>
            <div><dt className="small muted">Buy and hold, same years</dt><dd><Pct v={res.stats.buy_hold} /></dd></div>
          </dl>
          <div className="stack g8" data-testid="guest-verdict">
            <span className="small muted">Skill or luck?</span>
            <b className="serif gt-headline">{res.verdict.headline}</b>
            <span className="small muted">{res.verdict.passed} of {res.verdict.total} luck checks passed.</span>
            <DemergerNote note={res.demerger_note} className="small muted" />
          </div>
          <details className="small">
            <summary>The four checks and the buy-and-hold note</summary>
            <div className="stack small lp-checklist">
              {res.verdict.checks.map((c) => <div key={c.id} className="spread"><span>{CHECK_NAME[c.id] ?? c.id}</span><span className={`badge ${c.status}`}>{STATUS[c.status] ?? c.status}</span></div>)}
            </div>
            <p className="small muted" data-testid="guest-hold-note">
              {res.stats.dividends === "added" ? "Buy and hold includes the dividends stored for this company." : "Buy and hold is from prices alone: no dividends are stored for this instrument."}
            </p>
          </details>
          <p className="small muted">Facts about the past, not advice: a result says nothing about what comes next.</p>
          {nextStep(res)}
        </div>
      )}
      {earlier}
    </div>
  );
  return (
    <div className="lp-card gt-card stack g18" data-testid="guest-try">
      <fieldset className="gt-pick">
        <legend className="small"><b>1. Pick a rule set</b></legend>
        <div className="gt-chips" role="radiogroup" aria-label="Rule set">
          {opts.ideas.map((i) => (
            <button key={i.id} type="button" role="radio" aria-checked={idea === i.id} className={`gt-chip${idea === i.id ? " on" : ""}`}
              onClick={() => { setIdea(i.id); setRes(null); }}>{plainName(i)}</button>
          ))}
        </div>
        {chosen && <RuleText i={chosen} id={`${base}-rule`} />}
      </fieldset>
      <fieldset className="gt-pick">
        <legend className="small"><b>2. Pick what to test it on</b></legend>
        <div className="gt-chips" role="radiogroup" aria-label="Stock or coin">
          {opts.instruments.map((i) => (
            <button key={i.id} type="button" role="radio" aria-checked={inst === i.id} className={`gt-chip${inst === i.id ? " on" : ""}`}
              title={`${i.name} (${MARKET[i.market] ?? i.market})`} onClick={() => { setInst(i.id); setRes(null); }}>{i.symbol}</button>
          ))}
        </div>
      </fieldset>
      <div className="row wrap g12">
        <button type="button" className="btn" onClick={() => void run()} disabled={busy} aria-describedby={`${base}-rule`}>
          {busy ? "Testing on five years of prices…" : "Run the test"}</button>
        <span className="small muted">Five years of daily prices, after every charge. Nothing is saved.</span>
      </div>
      {problem && (
        <div className="stack g8" role="alert">
          <p className="small">{problem.msg}</p>
          {problem.limit && <div className="row wrap g12"><button type="button" className="btn lp-cta" onClick={join}><Google />Sign up free with Google</button><EmailWay next="/new" /></div>}
        </div>
      )}
      {res && (
        <div className="gt-result stack g12" data-testid="guest-result" aria-live="polite">
          <div className="spread g8 wrap">
            <span className="eyebrow">{plainName(res.idea)} · {res.instrument.name} ({res.instrument.symbol}){res.range ? ` · ${year(res.range.from)} to ${year(res.range.to)}` : ""}</span>
            <span className="lp-sample">Real test, not saved</span>
          </div>
          <b className="serif gt-headline">{res.verdict.headline}</b>
          {res.verdict.summary && <p className="small muted">{res.verdict.summary}</p>}
          <DemergerNote note={res.demerger_note} className="small muted" />
          <dl className="gt-stats">
            <div><dt className="small muted">After costs</dt><dd><Pct v={res.stats.ret} /></dd></div>
            <div><dt className="small muted">Buy and hold</dt><dd><Pct v={res.stats.buy_hold} /></dd></div>
            <div><dt className="small muted">On unseen years</dt><dd><Pct v={res.stats.unseen} /></dd></div>
            <div><dt className="small muted">Trades</dt><dd>{res.stats.trades ?? "–"}</dd></div>
          </dl>
          {/* bt114: the yardstick of the luck checks, and the dividends said where buy and hold is shown */}
          <p className="small muted" data-testid="guest-hold-note">
            {res.stats.buy_hold_matched != null && res.stats.exposure != null && <>Buy and hold with the same average capital in use ({res.stats.exposure.toFixed(0)}% of the account): <Pct v={res.stats.buy_hold_matched} />. </>}
            {res.stats.unseen_hold != null && <>The unseen-years and nearby-settings checks ask whether it beat buying and holding over the same stretch (on the unseen years, buy and hold: <Pct v={res.stats.unseen_hold} />). </>}
            {res.stats.dividends === "added" ? "Buy and hold includes the dividends stored for this company." : "Buy and hold is from prices alone: no dividends are stored for this instrument."}
          </p>
          <div className="stack small lp-checklist">
            {res.verdict.checks.map((c) => <div key={c.id} className="spread"><span>{CHECK_NAME[c.id] ?? c.id}</span><span className={`badge ${c.status}`}>{STATUS[c.status] ?? c.status}</span></div>)}
          </div>
          <p className="small muted">Facts about the past, not advice: a result says nothing about what comes next.</p>
          {nextStep(res)}
        </div>
      )}
      {earlier}
    </div>
  );
}
