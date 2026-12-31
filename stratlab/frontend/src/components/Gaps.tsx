import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { money } from "../lib/format";
import { useApp } from "../lib/app";
import { INDIA_FEED, reconnectAt, searchableNow, type DataNote } from "../lib/dataBack";
import { defaultExit, endWords, opSay, READ_MARK, readAs, refName, saysHowItEnds, saysWhenToSell, sizedWithoutStop, statedIn, suggestedStop } from "../lib/rules";
import type { Instrument, Market, Strategy } from "../lib/types";
import { InstrumentSearch } from "./InstrumentSearch";
import { Badge, Card, CardHead, Notice } from "./kit";
import "../pages/trade/trade.css";

/** What the idea didn't say, and the answers given so far: kept with the notebook, so the questions are still there
 * after the person leaves and comes back (R5O-010). */
export interface GapInfo {
  mentioned: string[]; notes: string[]; instName: string | null; usedAI: boolean; fallback: string; answered?: Record<string, string>;
  /** The market the builder gave the instrument's name ("IN" for RELIANCE): known by name while its data can't be searched (DA-004). */
  instMarket?: string | null;
  /** What didn't come out of the words as written: a rule left out, a number not in the rules (R11C-004). */
  warnings?: string[];
  /** The sides the server read from the words themselves, and what its reading supplied that the words don't say (57.1). */
  confirmed?: string[];
  assumed?: string[];
}

interface Opt { label: string; explain: string; rec?: boolean; /** offered, not what the rules hold until it is picked */ suggest?: boolean; apply: (s: Strategy) => Strategy | "pick-market" | { instrument: Instrument } }
interface Q { id: string; short: string; title: string; why: string; options: Opt[]; search?: Market }

const plain = (r: Strategy["entry"][number]["l"]) => refName(r);

function questions(s: Strategy, gaps: GapInfo, hasInstrument: boolean, defaults: Instrument[], currency: string, dataNote?: DataNote | null, markets: Market[] = []): Q[] {
  // what the idea said, at the build or in the words the rules were last rebuilt from, is never asked again (R11C-005: a
  // 3% stop given in "Edit in words" was asked again, and "Use the default answers" put 2% over it)
  const m = new Set([...gaps.mentioned, ...statedIn(s.text)]), qs: Q[] = [], r = s.risk;
  const together = s.entry.length > 1;
  const sell = s.side === "short";                 // a short idea sells first: its questions say sell, never buy (DA-006)
  if (!hasInstrument) {
    // India's data is offline (the banner says so): an Indian name is known, just not searchable until the login, at the time the banner gives (DA-004)
    // (with stored daily closes, LIVE11B-013, the Indian name is searched now, for a daily test on them)
    const india = !!gaps.instName && !!dataNote && (INDIA_FEED.has(gaps.instMarket ?? "") || /\b(nifty|sensex)\b/i.test(gaps.instName))
      && !searchableNow(markets.find((x) => x.id === (gaps.instMarket || "IN")));
    const back = reconnectAt(dataNote);
    // nothing is guessed: the rules wait for a pick, searched right here in the market the idea points to (57.1)
    const where = markets.find((x) => x.id === (gaps.instMarket || "IN") && searchableNow(x)) ?? markets.find((x) => x.status === "live");
    qs.push({ id: "inst", short: "Instrument", title: "Which stock or index?", search: india ? undefined : where,
      why: india ? `"${gaps.instName}" is an Indian listing, and Indian price data is offline right now, so it can't be looked up yet. ${back ? `It reconnects on ${back}.` : "It reconnects with the next daily data login."} Pick another market now, or come back then.`
        : gaps.instName ? `We couldn't find "${gaps.instName}". Pick one, or search every market.` : "Your idea doesn't name one, so none was picked for you. The same rules can behave very differently on different markets.",
      options: [
        ...defaults.slice(0, 5).map((i, k) => ({ label: i.symbol, rec: k === 0, explain: i.market === "CRYPTO" ? "Crypto, trades 24/7" : i.type === "INDEX" ? "Indian index" : i.exchange || "",
          apply: () => ({ instrument: i }) })),
        { label: "Something else", explain: "Search any stock or coin, or upload your own data.", apply: () => "pick-market" as const },
      ] });
  }
  s.entry.forEach((c, k) => {
    if ((c.op === "gt" || c.op === "lt") && c.r.t !== "num") {
      const w = c.op === "gt" ? "above" : "below";
      // beside another condition it is a filter, a state that holds while the other one fires: a one-time cross of it
      // would almost never fall on the same candle (R11C-006: "price above the 200-day SMA" with RSI under 30 became a
      // cross, and 0 trades in 5 years). On its own, the cross stays the default.
      const act = sell ? "Sell short" : "Buy";
      qs.push({ id: `style${k}`, short: sell ? "Entry timing" : "Buy timing", title: `${act} only when it first crosses ${w}, or any time it's ${w}?`,
        why: together
          ? `"${plain(c.l)} is ${w} ${plain(c.r)}" is one of ${s.entry.length} ${sell ? "short" : "buy"} conditions. As a state it holds on every candle it stays ${w}, so the other conditions decide when to ${sell ? "sell short" : "buy"}; a one-time cross rarely falls on the same candle as them.`
          : `"${plain(c.l)} is ${w} ${plain(c.r)}" stays true on every candle, not just once. That decides how often you trade.`,
        options: [
          { label: `Only when it first crosses ${w}`, rec: !together, explain: `${sell ? "Sells short" : "Buys"} once, on the candle where it moves across.`,
            apply: (st) => ({ ...st, entry: st.entry.map((x, i) => (i === k ? { ...x, op: x.op === "gt" ? "xa" : "xb" } : x)) }) },
          { label: `Any time it's ${w}`, rec: together, apply: (st) => st,
            explain: together ? `A filter: ${sell ? "sells short" : "buys"} when the other conditions fire while it holds.` : `${sell ? "Sells short" : "Buys"} straight away, and again after every exit while it stays there.` },
        ] });
    }
  });
  // a short is closed by buying back: its questions say so, never "when to buy but not when to sell"
  const [into, outOf, outRule] = sell ? ["sell short", "buy back", "buy-back"] : ["buy", "sell", "sell"];
  if (!m.has("exit")) {
    // the default sell rule is already in the rules (withDefaultExit), so leaving this question changes nothing
    const opts: Opt[] = [];
    const dflt = defaultExit(s);
    const ends = saysHowItEnds(r) && !s.exit.length ? endWords(r) : null;       // the idea's own way out: it stands, and a sell rule is only offered
    const spoke = saysWhenToSell(s.text);          // the words speak of selling, and nothing could be made of it (trader 9)
    if (dflt.length) {
      const d = dflt[0];
      // worded as the rule is: "crosses below", not "drops below" over a rule that says crosses (DA-006)
      opts.push({ label: `${sell ? "Buy back" : "Sell"} when ${plain(d.l)} ${opSay(d.op)} ${d.r.t === "num" ? d.r.v : plain(d.r)}`, rec: !ends,
        explain: "Exit when the entry condition no longer holds.", apply: (st) => ({ ...st, exit: defaultExit(st) }) });
    }
    if (ends) opts.unshift({ label: `Only ${ends}`, rec: true, explain: "As your idea says: nothing else closes a trade.", apply: (st) => ({ ...st, exit: [] }) });
    else opts.push({ label: r.tgt > 0 ? (r.sl > 0 ? "Only my stop loss and target" : "Only my target") : r.sl > 0 ? `No ${outRule} rule, only my stop loss` : `No ${outRule} rule`, rec: !opts.length,
      explain: r.tgt > 0 ? (r.sl > 0 ? "Exit only at a fixed loss or gain." : "Exit only at a fixed gain.") : r.sl > 0 ? "A trade closes only if the stop loss is hit, or at the end of the test." : "A trade closes only at a stop loss or a target, if you set one, or at the end of the test.", apply: (st) => ({ ...st, exit: [] }) });
    qs.push({ id: "exit", short: sell ? "Buy-back rule" : "Sell rule", title: `When should it ${outOf}?`,
      why: ends ? `Your idea says when to ${into} but not when to ${outOf}, other than ${ends}. ${spoke ? `If your words name another way to ${outOf}, it wasn't read: choose one here or add it under The rules.` : `Add a ${outRule} rule too, if you want one.`}` : spoke ? `We couldn't turn what your words say about ${sell ? "buying back" : "selling"} into a rule. ${dflt.length ? `Until you choose, the default below is the ${outRule} rule.` : "Add it under The rules, or choose one here."}` : !s.entry.length ? "No rule is written yet." : dflt.length ? `Your idea says when to ${into} but not when to ${outOf}. Until you choose, the default below is the ${outRule} rule.` : `Your idea says when to ${into} but not when to ${outOf}, and no ${outRule} rule is set.`,
      options: opts });
  }
  if (!m.has("tf")) {
    qs.push({ id: "tf", short: "Candles", title: "How long should each candle be?", why: "Your rules are checked once per candle.",
      options: [
        { label: "1 day", rec: true, explain: "Trades lasting days to weeks. Fewest signals.", apply: (st) => ({ ...st, tf: "1d" }) },
        { label: "1 hour", explain: "Trades last hours to days. More signals.", apply: (st) => ({ ...st, tf: "1h" }) },
        { label: "15 min", explain: "Intraday: several trades a day.", apply: (st) => ({ ...st, tf: "15m" }) },
      ] });
  }
  if (!m.has("sl")) {
    // none is in the rules until one is picked (owner, 26 Dec 2026): the middle one is offered, "No stop loss" is what stands
    const mid = suggestedStop(s.tf), lv = [mid / 2, mid, mid * 2];
    qs.push({ id: "sl", short: "Stop loss", title: "How big a loss will you accept on one trade?", why: `A stop loss ${sell ? "buys back" : "sells"} automatically if the price ${sell ? "rises" : "falls"} this far. ${r.sl > 0 ? "" : "Your rules have none until you pick one."}`.trim(),
      options: [
        { label: `${lv[0]}% (smallest)`, explain: "Small losses; normal wiggles may hit it.", apply: (st) => ({ ...st, risk: { ...st.risk, sl: lv[0] } }) },
        { label: `${lv[1]}% (middle)`, suggest: true, explain: "Room for normal moves; losses stay moderate.", apply: (st) => ({ ...st, risk: { ...st.risk, sl: lv[1] } }) },
        { label: `${lv[2]}% (widest)`, explain: "More room, bigger losses, smaller positions.", apply: (st) => ({ ...st, risk: { ...st.risk, sl: lv[2] } }) },
        { label: "No stop loss", rec: true, explain: s.exit.length ? `A losing trade runs until the ${outRule} rule fires.` : "A losing trade runs until the end of the test.", apply: (st) => ({ ...st, risk: { ...st.risk, sl: 0 } }) },
      ] });
  }
  if (!m.has("tgt")) {
    const sl = r.sl || suggestedStop(s.tf), times = (n: number) => (r.sl > 0 ? ` (${n}× the stop)` : ""), hasExit = s.exit.length > 0;
    // never a target the person didn't ask for: "No target" is the default, and it is what the rules hold (R5O-010)
    qs.push({ id: "tgt", short: "Target", title: "Take profit at a fixed gain?", why: hasExit ? `Your ${outRule} rule will close trades; a target also closes a trade at a fixed gain.` : `Without a ${outRule} rule, a target is what closes a trade at a gain.`,
      options: [
        { label: hasExit ? `No target, let the ${outRule} rule decide` : "No target", rec: true, explain: hasExit ? `Trades run until the ${outRule} rule fires.` : r.sl > 0 ? "Trades close at the stop loss or at the end of the test." : "Trades stay open until the end of the test.",
          apply: (st: Strategy) => ({ ...st, risk: { ...st.risk, tgt: 0 } }) },
        { label: `${+(sl * 2).toFixed(2)}%${times(2)}`, explain: r.sl > 0 ? "A gain of twice the stop." : "Closes the trade at this gain.", apply: (st) => ({ ...st, risk: { ...st.risk, tgt: +(sl * 2).toFixed(2) } }) },
        { label: `${+(sl * 3).toFixed(2)}%${times(3)}`, explain: "A bigger gain; fewer trades reach it.", apply: (st) => ({ ...st, risk: { ...st.risk, tgt: +(sl * 3).toFixed(2) } }) },
      ] });
  }
  // with no stop there is no loss to measure the risk by, and the share is not used (NO_STOP_SIZE_NOTE): nothing to ask
  if (!m.has("riskPct") && !sizedWithoutStop(r)) {
    qs.push({ id: "risk", short: "Risk per trade", title: "How much should one trade risk?", why: `If the stop loss hits, you lose about this much of ${money(r.capital, currency)}.`,
      options: [0.5, 1, 2].map((v) => ({ label: `${v}% (${money((r.capital * v) / 100, currency)})`, rec: v === 1,
        explain: v === 0.5 ? "The smallest of the three." : v === 1 ? "The middle one." : "The largest: bigger swings both ways.",
        apply: (st: Strategy) => ({ ...st, risk: { ...st.risk, riskPct: v } }) })) });
  }
  return qs;
}

export function GapsCard({ s, gaps, hasInstrument, currency, onStrategy, onInstrument, onPickMarket, onDone, onAnswered }: {
  s: Strategy; gaps: GapInfo; hasInstrument: boolean; currency: string;
  onStrategy: (s: Strategy) => void; onInstrument: (i: Instrument) => void; onPickMarket: () => void; onDone: () => void;
  /** Called with every answer so far, to keep them with the notebook. */
  onAnswered?: (answered: Record<string, string>) => void;
}) {
  const [answered, setAnsweredState] = useState<Record<string, string>>(gaps.answered ?? {});
  const latest = useRef(answered);         // several answers in one click ("Use the default answers") all count
  const setAnswered = (f: (a: Record<string, string>) => Record<string, string>) => {
    latest.current = f(latest.current);
    setAnsweredState(latest.current);
    onAnswered?.(latest.current);
  };
  // an answer given elsewhere on the page (the stop changed or removed in the rules) is an answer here too
  useEffect(() => { latest.current = gaps.answered ?? {}; setAnsweredState(latest.current); }, [gaps.answered]);
  const [defaults, setDefaults] = useState<Instrument[]>([]);
  useEffect(() => { api<Instrument[]>("/instruments/defaults").then(setDefaults).catch(() => {}); }, []);
  const { me, markets } = useApp();
  const all = questions(s, gaps, hasInstrument, defaults, currency, me?.data_note, markets);
  const read = readAs(s, { ...gaps, answered }, hasInstrument);
  const open = all.filter((q) => !answered[q.id]);
  const now = open[0];

  const choose = (q: Q, o: Opt, cur: Strategy): Strategy => {
    const res = o.apply(cur);
    if (res === "pick-market") { onPickMarket(); return cur; }
    if ("instrument" in res) { onInstrument(res.instrument); setAnswered((a) => ({ ...a, [q.id]: o.label })); return cur; }
    setAnswered((a) => ({ ...a, [q.id]: o.label }));
    return res;
  };

  return (
    <Card label="Questions about your idea">
      <div aria-live="polite" className="k-stack">
        {!gaps.usedAI && gaps.fallback && <Notice tone="warn">{gaps.fallback}</Notice>}
        {(gaps.warnings ?? []).map((w) => <Notice key={w} tone="warn" role="status">{w}</Notice>)}
        {/* what the words were read as, each line marked by how sure it is: a rule the words state is shown plain, a default or
            the AI's own reading never with the same confidence (57.1) */}
        <div className="k-stack k-tight" data-testid="read-as">
          <b>We read this as</b>
          <ul className="k-list">{read.lines.map((l) => (
            <li key={l.text} data-mark={l.mark ?? "stated"}>{l.text}{l.mark && <> <Badge tone={l.mark === "ai" ? "plain" : "warn"} dot={false}>{READ_MARK[l.mark]}</Badge></>}</li>
          ))}</ul>
          {read.assumed.length > 0 && <p className="k-small k-muted" data-testid="read-assumed"><b>We assumed:</b> {read.assumed.join(" ")}</p>}
        </div>
        {gaps.notes.length > 0 && <ul className="k-list muted">{gaps.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
        {Object.entries(answered).map(([id, label]) => (
          <div key={id} className="k-row k-small"><Badge tone="ok" dot={false}>✓</Badge>{all.find((q) => q.id === id)?.short ?? "Answer"}: <b>{label}</b></div>
        ))}
        {now ? (
          <>
            <CardHead title={now.title} actions={<span className="k-note">Question {Object.keys(answered).length + 1} of {Object.keys(answered).length + open.length}</span>} />
            <p className="k-small k-muted">{now.why}</p>
            {now.search && (
              <InstrumentSearch market={now.search} compact label="Search a stock or index" noNote
                onPick={(i) => { onInstrument(i); setAnswered((a) => ({ ...a, inst: i.symbol })); }} />
            )}
            <div className="k-starters">
              {now.options.map((o) => (
                <button type="button" key={o.label} className="k-starter" onClick={() => onStrategy(choose(now, o, s))}>
                  {o.rec && <Badge tone="ok" dot={false}>Default</Badge>}
                  {o.suggest && <Badge tone="plain" dot={false}>Suggested</Badge>}
                  <b>{o.label}</b><span className="k-small k-muted">{o.explain}</span>
                </button>
              ))}
            </div>
            <div className="k-spread k-note">
              <span>We only ask about what your idea didn't say.</span>
              <button type="button" className="btn quiet sm" onClick={() => {
                let cur = s;
                for (const q of open) {
                  const o = q.options.find((x) => x.rec) ?? q.options[0];
                  if (q.id === "inst") continue;
                  cur = choose(q, o, cur);
                }
                onStrategy(cur);
              }}>Use the default answers</button>
            </div>
          </>
        ) : (
          <div className="k-spread">
            <div><b>Every detail is filled in.</b> <span className="k-muted">Check the rules below, then run your first test.</span></div>
            <button type="button" className="btn sm quiet" onClick={onDone}>Close</button>
          </div>
        )}
      </div>
    </Card>
  );
}
