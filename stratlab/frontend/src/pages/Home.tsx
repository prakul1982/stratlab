import { Explore } from "../components/Explore";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { findPrefill, type Prefill } from "../lib/prefill";
import { useApp } from "../lib/app";
import { blankStrategy, parseStrategyText, riskForCurrency, followNames, STARTERS } from "../lib/rules";
import type { Instrument, Notebook } from "../lib/types";
import { HELP } from "../lib/help";
import { sipTestLink } from "../lib/sip";
import { InstrumentSearch } from "../components/InstrumentSearch";
import { IdeaComposer, type Built } from "../components/IdeaComposer";
import { ImportStrategy } from "../components/ImportStrategy";
import { Upload } from "../components/Icons";
import { Badge, ChipBar, Notice, } from "../components/kit";
import { Box, BoxIcon, BoxRow, KeptBox, Tag, type Tint } from "../components/kit/blocks";
import { StepNo } from "../components/trade/PickBoxes";
import { CalmHead } from "../components/viz";
import { Info } from "../components/ui";
import "./trade/trade.css";
import "./newnotebook.css";
import { scrollBehavior } from "../lib/motion";
import { offlineTail, searchableNow, storedDailyLine } from "../lib/dataBack";

export type Where = { market: string; instrument: Instrument | null };

export function useCreateNotebook(where?: Where | null) {
  const nav = useNavigate();
  const loc = useLocation();
  const { refreshNotebooks, fail, notify } = useApp();
  /** Make the notebook and open it. True once it is made; false when it couldn't be (said), so the words or the pasted
   * script that built it stay to try again. */
  return async (b: Built): Promise<boolean> => {
    // what you picked above wins over what the idea text mentions
    const instrument = where?.instrument ?? (where?.market === "CSV" ? null : b.instrument);
    const strategy = instrument ? { ...b.strategy, risk: riskForCurrency(b.strategy.risk, instrument.currency, { market: instrument.market, type: instrument.type, tf: b.strategy.tf }) } : b.strategy;
    // picked above and not what the words name: the name and the question say what is tested (Release 226, trader 12)
    const f = instrument && b.instrument && instrument.id !== b.instrument.id
      ? followNames({ name: strategy.name, question: b.question, strategy, instrument: b.instrument }, { name: strategy.name, question: b.question, strategy, instrument }) : {};
    const picked = { ...(f.name ? { name: f.name, strategy: { ...strategy, name: f.strategyName } } : {}), ...(f.question ? { question: f.question } : {}) };
    let nb: Notebook;
    try {
      nb = await api<Notebook>("/notebooks", {
        method: "POST",
        body: { name: strategy.name, question: b.question, strategy, instrument: instrument?.id ?? null, ...picked },
      });
    } catch (e) {
      fail(e);
      return false;
    }
    try {
      if (b.group && !where?.instrument) {
        // the notebook exists by now: a group that couldn't be attached is said, not a reason to leave it unopened (a second try would make a second notebook)
        try { await api(`/notebooks/${nb.id}`, { method: "PUT", body: { group: b.group } }); }
        catch { notify("The notebook was made, but its group couldn't be set. Pick it under Testing on."); }
      }
      await refreshNotebooks();
      if (new URLSearchParams(loc.search).get("then") === "group" && !b.group) nav(`/n/${nb.id}/market#group`);
      else if (where?.market === "CSV") nav(`/n/${nb.id}/market`, { state: { market: "CSV" } });
      else nav(`/n/${nb.id}`, { state: { gaps: { ...b.gaps, mentioned: instrument ? [...b.gaps.mentioned, "instrument"] : b.gaps.mentioned } } });
    } catch (e) {
      fail(e);            // the notebook is made (a second try would make a second one): it is opened, and the rest said
      nav(`/n/${nb.id}`);
    }
    return true;
  };
}

/** Step 1 of a new notebook: the market and instrument to test on. */
function WhereToTest({ where, setWhere }: { where: Where; setWhere: (w: Where) => void }) {
  const { markets, me } = useApp();
  const usable = markets.filter((m) => m.status !== "soon");
  const soon = markets.filter((m) => m.status === "soon");
  const market = markets.find((m) => m.id === where.market);
  return (
    <section aria-label="Where to test">
      <BoxRow lead={<StepNo n={1} now />} name="Where do you want to test it?" tags={<Info label="About markets">{HELP.markets} Picking a stock or coin is optional: if your idea names one, we'll find it for you.</Info>} below={<div className="nn-in">
      <ChipBar label="Market" value={where.market} onChange={(id) => setWhere({ market: id, instrument: null })}
        options={usable.map((m) => ({ value: m.id, label: `${[...m.symbol].length === 1 && m.symbol !== "+" ? m.symbol + " " : ""}${m.name}${offlineTail(m)}` }))} />
      {soon.length > 0 && <p className="k-note">Coming soon: {soon.map((m) => m.name).join(", ")}. Until then, use "Your own data" with a CSV.</p>}
      {/* LIVE10A-028: while the markets are read, the chips and the search box keep their place, so step 2 doesn't move down when they come */}
      {!markets.length ? <div className="k-where-wait" role="status" aria-busy="true" aria-label="Reading the markets"><span className="lp-skel" /><span className="lp-skel" /></div>
        : where.market === "CSV" ? (
        <p className="k-small k-muted">You'll upload your CSV of candles right after the notebook is created.</p>
      ) : where.instrument ? (
        <div className="k-row">
          <Badge tone="ok">{where.instrument.symbol} · {market?.name}</Badge>
          <button type="button" className="btn quiet sm" onClick={() => setWhere({ ...where, instrument: null })}>Pick another</button>
          {(() => { const to = sipTestLink({ ...where.instrument, market: where.instrument.market ?? where.market });
            return to ? <Link className="btn quiet sm" to={to}>Test as a SIP instead</Link> : null; })()}
        </div>
      ) : market && market.status === "live" ? (
        <InstrumentSearch market={market} compact onPick={(i) => setWhere({ market: where.market, instrument: i })} />
      ) : market && searchableNow(market) ? (
        // LIVE11B-013: offline overnight, an Indian daily test still runs, on the stored daily closes
        <>
          <InstrumentSearch market={market} compact onPick={(i) => setWhere({ market: where.market, instrument: i })} />
          <p className="k-note" data-testid="stored-daily-note">{storedDailyLine(market.name, me?.data_note)}</p>
        </>
      ) : market ? (
        <Notice tone="warn">{market.name} data is offline right now. Pick another market, or write your idea now and choose later.</Notice>
      ) : null}
      {/* the "optional" hint is behind the (i) in the heading, not a line far from the search box (VR1-042) */}
      </div>} />
    </section>
  );
}

function Starters({ where }: { where?: Where | null }) {
  const create = useCreateNotebook(where);
  const start = (i: number) => {
    const st = STARTERS[i];
    const p = parseStrategyText(st.text);
    const s = blankStrategy(st.title);
    create({
      strategy: { ...s, text: st.text, entry: p.entry, exit: p.exit, risk: { ...s.risk, ...p.risk } },
      instrument: null, question: st.question,
      // a ready-made idea's rules are read word for word here, never by the AI: no "AI's reading" tag on them (LIVE10B-037)
      gaps: { mentioned: ["exit", "tf", ...Object.keys(p.risk)], notes: [], instName: null, usedAI: false, fallback: "" },
    });
  };
  return (
    <div className="nn-classics">
      {STARTERS.map((st, i) => (
        <BoxRow key={st.title} name={st.title} onOpen={() => start(i)} actions={<Tag tint={LEVEL[i] ?? "grey"}>{st.level}</Tag>}
          below={<><Sketch i={i} /><p className="k-note">{st.why}</p></>} />
      ))}
    </div>
  );
}
const LEVEL: Tint[] = ["green", "blue", "orange"];
/** What a classic idea looks for, drawn small: the price (or the short average) in the idea's colour against the average it is held to. A sketch, not a stock's prices. */
const LINES = ["M0 62L46 54L82 60L128 42L164 46L210 22L256 28L302 6L366 2", "M0 66C60 70 100 50 150 38S260 22 366 2", "M0 46L58 36L104 30L140 62L176 38L222 16L268 20L304 44L366 0"];
function Sketch({ i }: { i: number }) {
  return (
    <svg className="nn-sketch" data-tint={LEVEL[i]} viewBox="-2 -4 370 78" preserveAspectRatio="none" aria-hidden="true">
      <path className="avg" d="M0 48C50 54 90 46 130 36S210 34 250 28S320 12 366 14" vectorEffect="non-scaling-stroke" /><path className="own" d={LINES[i]} vectorEffect="non-scaling-stroke" />
    </svg>);
}

const LAST_MARKET = "stratlab.lastMarket";


/** When Research hands over a company (and maybe an idea), pick its market and instrument up front. A public company
 * page links here as /new?market=IN&symbol=RELIANCE. */
function usePrefill(setWhere: (w: Where) => void, setMissing: (s: string) => void): Prefill | null {
  const loc = useLocation();
  const q = new URLSearchParams(loc.search);
  const market = (q.get("market") || "").toUpperCase(), symbol = q.get("symbol") || "";
  const prefill = (loc.state as { prefill?: Prefill } | null)?.prefill
    ?? (/^(IN|US)$/.test(market) && /^[A-Za-z0-9&.-]{1,20}$/.test(symbol) ? { market, symbol } : null);
  useEffect(() => {
    if (!prefill) return;
    let live = true;
    setWhere({ market: prefill.market, instrument: null });
    setMissing("");
    (async () => {
      const inst = await findPrefill(prefill, api);
      if (!live) return;
      if (inst) setWhere({ market: prefill.market, instrument: inst });
      else if (prefill.symbol) setMissing(`Couldn't find ${prefill.symbol} in ${prefill.market}. Pick the instrument below.`);
    })();
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loc.key]);
  return prefill;
}

/** auto105 (loop 1): /new?guest=<idea>&inst=<instrument>, the page a visitor's guest test asked to open after sign-in (components/GuestTry):
 *  the test is saved in the new account as a notebook with its result (POST /guest/save, once per account), then the notebook opens. */
function useGuestSave(): boolean {
  const loc = useLocation();
  const nav = useNavigate();
  const { notify, fail, refreshNotebooks } = useApp();
  const started = useRef(false);
  const q = new URLSearchParams(loc.search);
  const idea = q.get("guest"), inst = q.get("inst");
  const [saving, setSaving] = useState(Boolean(idea && inst));
  useEffect(() => {
    if (!idea || !inst || started.current) return;
    started.current = true;
    api<{ id: string; name: string }>("/guest/save", { method: "POST", body: { idea, instrument: inst } })
      .then((nb) => {
        void refreshNotebooks();
        notify(`Saved your test as "${nb.name}". Change its rules and test again, or write your own idea below it.`);
        nav(`/n/${nb.id}`, { replace: true });
      })
      .catch((e: { status?: number; message?: string }) => {
        setSaving(false);
        if (e?.status === 409) notify(e.message || "Your test is already saved in your notebooks.");
        else fail(e);
        nav("/new", { replace: true });
      });
  }, [idea, inst]); // eslint-disable-line react-hooks/exhaustive-deps
  return saving;
}

/** `hide`: tools the page around it already links to (on the Trade home, the strip's Import card), offered once. */
export function NewNotebook({ hide = [] }: { hide?: string[] }) {
  const savingGuest = useGuestSave();
  const { markets } = useApp();
  const [where, setWhere] = useState<Where>({ market: "", instrument: null });
  const [missing, setMissing] = useState("");
  const prefill = usePrefill(setWhere, setMissing);
  const loc = useLocation();
  const [importing, setImporting] = useState(new URLSearchParams(loc.search).has("import"));
  const importRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (importing && new URLSearchParams(loc.search).has("import")) importRef.current?.scrollIntoView({ behavior: scrollBehavior() }); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (where.market || !markets.length) return;
    // start where you left off last time, if that market is usable
    let last = "";
    try { last = localStorage.getItem(LAST_MARKET) || ""; } catch { /* private mode */ }
    const usable = (id: string) => markets.some((m) => m.id === id && m.status !== "soon");
    setWhere({ market: usable(last) ? last : markets.find((m) => m.id === "IN" && searchableNow(m)) ? "IN" : "CRYPTO", instrument: null });
  }, [markets, where.market]);
  // "where you left off" is the market of the last notebook made here, not of the last chip glanced at: a look at Crypto made the page open on
  // Crypto for good for a person with no crypto notebook (LIVE1A-003)
  const make = useCreateNotebook(where);
  const create = async (b: Built) => {
    const ok = await make(b);
    if (ok && where.market) try { localStorage.setItem(LAST_MARKET, where.market); } catch { /* private mode */ }
    return ok;
  };
  return (
    <div className="k-page">{/* the same 1080px column as every app page (VR1-040: a 920px column ended 160px short of the rest) */}
      <CalmHead eyebrow="Trade · Strategies" title="What trading idea do you want to test?" lede="Free to try. No code."
        info="Say an idea in your own words. It becomes exact rules you can read and change, tried on past prices. Past results don't tell you what comes next." infoLabel="About this page">
        {!hide.includes("import") && <button type="button" className="btn outline sm" onClick={() => { setImporting(true); window.setTimeout(() => importRef.current?.scrollIntoView({ behavior: scrollBehavior() }), 50); }}>
          <Upload size={16} />Import a strategy
        </button>}
      </CalmHead>
      {new URLSearchParams(loc.search).get("then") === "group" && !prefill?.symbol && (
        <Notice>Testing on a group: describe the rules here (or name the group, like "on NIFTY 50 stocks"). Next you'll pick the stocks or coins.</Notice>
      )}
      {savingGuest && <Notice><span data-testid="guest-saving">Saving the test you ran before signing up…</span></Notice>}
      {missing && <Notice tone="warn">{missing}</Notice>}
      {prefill?.symbol && <Notice>From Research: testing {prefill.text ? "an idea" : "a strategy"} on {prefill.symbol}. Check the rules below, then build.</Notice>}
      {/* no "1, 2, 3" strip here: the two numbered steps below are the steps (VR1-041: "1. Describe it" over "1. Where do you want to test it?") */}
      <Box label="A new notebook">
        <WhereToTest where={where} setWhere={setWhere} />
        <section aria-label="Describe your idea">
          <BoxRow lead={<StepNo n={2} now />} name="Say it the way you would to a friend" below={<div className="nn-in">
            <IdeaComposer key={prefill?.text ?? ""} initial={prefill?.text ?? ""} onBuilt={create} market={where.market} symbol={where.instrument?.symbol}
              foot={!prefill?.symbol && <p className="idea-ex-more"><i data-tint="blue"><BoxIcon name="building" size={18} /></i><span>Not sure? <Link to="/research" className="link">Read a company first</Link>, it suggests ideas</span></p>} /></div>}>
            We turn it into exact rules, and ask about anything missing</BoxRow>
        </section>
      </Box>
      {importing && (
        <div ref={importRef}>
          <KeptBox id="import" name="Import a strategy" tools={<><Info label="About imports">A StratLab export, TradingView Pine Script, Python, MetaTrader, AmiBroker, or a written description. It becomes a notebook you can test like any other.</Info><button type="button" className="btn quiet sm" onClick={() => setImporting(false)}>Close</button></>}>
            <ImportStrategy onBuilt={create} market={where.market} /></KeptBox>
        </div>
      )}
      <section id="classic-ideas" aria-label="Classic ideas">
        <KeptBox id="classics" name="Or start from a classic idea" note="press one, then change it"><Starters where={where} /></KeptBox>
      </section>
      {/* the import button is in the header and the library is in the menu: each is offered once here (LIVE1A-003) */}
      <Explore title="More you can do" hide={[...hide, "/import", "/library"]} space="trade" />
    </div>
  );
}
