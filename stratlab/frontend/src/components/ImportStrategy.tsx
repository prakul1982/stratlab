import { useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { IMPORTED } from "../lib/options";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { blankStrategy, riskForCurrency } from "../lib/rules";
import type { Cond, Group, GroupMember, Instrument, Risk, Session, Strategy, Tf } from "../lib/types";
import { findInstrument, type Built } from "./IdeaComposer";
import { Info } from "./ui";
import { Notice } from "./kit";
import { IconSquare, Tag } from "./kit/blocks";
import "../pages/trade/trade.css";

interface ImportOut {
  source: string; source_name: string; used_ai: boolean; kind?: "options";
  strategy?: Strategy; instrument_id?: string | null; group?: Group | null;  // a StratLab export (with the group it tested on)
  entry?: Cond[]; exit?: Cond[]; entryJoin?: "all" | "any" | "score"; side?: "long" | "short" | "both"; tf?: Tf | null; name?: string | null;
  shortEntry?: Cond[]; shortExit?: Cond[]; minScore?: number; session?: Session; product?: Strategy["product"];
  instrument?: string | null; market?: string | null; risk?: Partial<Risk>; mentioned?: string[]; notes: string[];
  universe?: { preset: string | null; symbols: string[]; maxOpen: number | null } | null;
}

/** The group an imported strategy trades: a ready-made list, or the symbols it names. */
async function groupFor(u: NonNullable<ImportOut["universe"]>, market: string): Promise<Group | null> {
  let name = "Imported group", members: GroupMember[] = u.symbols.map((symbol) => ({ symbol }));
  if (u.preset) {
    const presets = await api<{ id: string; name: string; symbols: string[] }[]>(`/groups?market=${market}`).catch(() => []);
    const p = presets.find((x) => x.id === u.preset);
    if (p) { name = p.name; members = p.symbols.map((symbol) => ({ symbol })); }
  }
  if (members.length < 2) return null;
  return { id: u.preset ?? "custom", name, market, members: members.slice(0, 50), maxOpen: Math.max(1, Math.min(u.maxOpen ?? 10, members.length, 50)) };
}

/** The most a pasted or chosen strategy can hold. A StratLab export of a large notebook is 20-30 KB. */
export const MAX_IMPORT = 60000;
const ACCEPT = ".json,.pine,.txt,.py,.afl,.mq4,.mq5,.md";
const READS = ["Pine Script", "Python", "MetaTrader", "AmiBroker", "StratLab export", "Config file", "Plain words"];
const HELP_TEXT = "Bring in a strategy you already have. A StratLab export loads exactly as it was. TradingView Pine Script, Python (Backtrader, backtesting.py and the like), MetaTrader, AmiBroker or a written description are translated into StratLab rules by the AI; Pine Script also works without it. Anything that can't be translated is listed on the notebook so you can decide what to do. Option structures (straddles, strangles, condors and the like) open in the options builder (Trade → Options builder) instead.";

/** Import a strategy from a file or pasted text, then hand it over like an idea the AI built. */
export function ImportStrategy({ onBuilt, market }: {
  /** false when the notebook wasn't made: the pasted script stays, to try again */
  onBuilt: (b: Built) => Promise<boolean | void> | boolean | void; market?: string;
}) {
  const { refreshMe, fail, notify } = useApp();
  const nav = useNavigate();
  const loc = useLocation();
  const [text, setText] = useState(() => ((loc.state as { importText?: string } | null)?.importText ?? "").slice(0, MAX_IMPORT));
  const [file, setFile] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const readFile = async (f: File | undefined) => {
    if (!f) return;
    if (f.size > 200_000) { setNote("That file is too big to be a strategy. Pick the strategy file itself (under 200 KB)."); return; }
    const t = await f.text();
    if (t.length > MAX_IMPORT) { setNote(`That file is too long to import (${t.length.toLocaleString()} characters; the limit is ${MAX_IMPORT.toLocaleString()}). Pick a shorter file.`); return; }
    setText(t);
    setFile(f.name);
    setNote(null);
  };

  const run = async () => {
    if (text.trim().length < 5) { setNote("Choose a file or paste your strategy first."); return; }
    setBusy(true);
    setNote(null);
    try {
      const out = await api<ImportOut>("/import/strategy", { method: "POST", body: { text, filename: file } });
      if (out.used_ai) refreshMe();
      if (out.kind === "options") {
        // option structures open in the options builder; there's no Options tab (DB-009)
        try { sessionStorage.setItem(IMPORTED, JSON.stringify({ strategy: out.strategy, notes: out.notes || [] })); } catch { /* storage off */ }
        notify(out.notes?.length ? "That's an options structure, so it opened in the options builder. Check the notes at the top before you start." : "That's an options structure, so it opened in the options builder.");
        nav("/options");
        return;
      }
      let strategy: Strategy, instrument: Instrument | null = null;
      if (out.strategy) {
        instrument = out.instrument_id ? await api<Instrument>(`/instruments/${encodeURIComponent(out.instrument_id)}`).catch(() => null) : null;
        strategy = out.strategy;
      } else {
        instrument = out.instrument ? await findInstrument(out.instrument, out.market || (market && market !== "CSV" ? market : null)) : null;
        const s = blankStrategy(out.name || `Imported ${out.source_name} strategy`);
        strategy = { ...s, text: `Imported from ${out.source_name}${file ? ` (${file})` : ""}`, entry: out.entry || [], exit: out.exit || [],
          entryJoin: out.entryJoin || "all", tf: out.tf || "1d", side: out.side === "short" || out.side === "both" ? out.side : "long",
          shortEntry: out.shortEntry ?? [], shortExit: out.shortExit ?? [], minScore: out.minScore ?? 0,
          session: out.session ?? s.session, product: out.product ?? "auto",
          // an import is a translation: no stop or target the script didn't have (R5O-010)
          risk: riskForCurrency({ ...s.risk, sl: 0, tgt: 0, ...(out.risk || {}) }, instrument?.currency) };
      }
      // a StratLab export of a notebook set to a group brings the group back (R11C-013)
      const group = out.group ?? (out.universe ? await groupFor(out.universe, out.market || market || "IN") : null);
      if (group) instrument = null;
      const fallback = !out.strategy && !out.used_ai ? "The AI translator was busy, so StratLab's built-in Pine Script reader was used. It covers moving averages, RSI, crossovers and percent stops." : "";
      const made = await onBuilt({
        strategy, instrument, group,
        question: `Does the imported "${strategy.name}" strategy hold up?`,
        gaps: { mentioned: out.mentioned || ["exit", "sl", "tgt", "tf", "instrument"], notes: out.notes || [], instName: out.instrument ?? null, usedAI: out.used_ai, fallback },
      });
      if (made !== false) { setText(""); setFile(""); }
    } catch (e) {
      const err = e as ApiError;
      if (["nothing_imported", "bad_import", "ai_busy", "ai_failed", "ai_limit", "ai_daily_limit"].includes(err.code || "")) setNote(err.message);
      else fail(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="k-stack">
      <div className="imp-in">
      <div className="k-drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); readFile(e.dataTransfer.files[0]); }}>
        <IconSquare icon="upload" tint="blue" />
        {file ? <b>{file}</b> : <span className="k-drop-hint"><b>Drop your file here</b><span>or</span></span>}
        <button type="button" className="btn quiet sm" onClick={() => input.current?.click()}>{file ? "Choose another file" : "Choose a file"}</button>
        <input ref={input} type="file" accept={ACCEPT} hidden onChange={(e) => readFile(e.target.files?.[0])} />
      </div>
      <label className="sr-only" htmlFor="import-text">Or paste the strategy</label>
      <textarea id="import-text" className="k-textarea k-mono" value={text} maxLength={MAX_IMPORT} spellCheck={false}
        placeholder="Or paste it here: Pine Script, Python, MetaTrader, AmiBroker, a StratLab export, or plain words"
        onChange={(e) => { setText(e.target.value); if (!e.target.value) setFile(""); }} />
      </div>
      <div className="imp-go">
        <span className="imp-reads"><span>We read</span>{READS.map((r) => <Tag key={r}>{r}</Tag>)}</span>
        <button type="button" className="btn" disabled={busy} onClick={run}>{busy ? "Reading your strategy…" : "Import and build my notebook"}</button>
      </div>
      <p className="k-small k-muted imp-uses">Uses one AI build. A StratLab export uses <span className="nowrap">none. <Info label="About imports">{HELP_TEXT}</Info></span></p>
      {note && <Notice tone="warn" role="status">{note}</Notice>}
    </div>
  );
}
