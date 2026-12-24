import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { Choice } from "./Seg";
import { dateSpan, datesProblem, readSpan } from "../../lib/intervals";
import { fmtDate } from "../../lib/format";
import { importWithRetry } from "../../lib/lazyRetry";

// the date picker is the signed-in kit's: loaded when someone picks "between two dates", so the public pages with chips stay light (R8V-013)
const DateInput = lazy(() => importWithRetry(() => import("./DateInput")).then((m) => ({ default: m.DateInput })));

export type CustomUnit = { value: string; label: string; plural?: string };
/** What a custom entry becomes: the choice to use, or why it cannot be used (shown under the row, in words). */
export type CustomCheck = { value: string; label?: string } | { error: string };

const DATES = "dates";      // the unit list's last choice, where the row takes two dates

function load(key: string): Choice[] {
  try {
    const raw = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(raw) ? raw.filter((o): o is Choice => typeof o?.value === "string" && typeof o?.label === "string").slice(-8) : [];
  } catch { return []; }
}
function save(key: string, list: Choice[]) {
  try { localStorage.setItem(key, JSON.stringify(list)); } catch { /* storage off: the choice still works for this visit */ }
}

/** Many choices in one scrolling row of chips (timeframes, ranges of more than four). With `custom`, a dashed "+ Custom"
 * chip opens a number and unit box; what is added joins the row and is remembered on this device under `custom.storageKey`
 * (the chip's value is "35 minutes"-style text: `${n} ${unit.value}`). */
export function ChipBar({ label, options, value, onChange, custom, wrap }: {
  label: string; options: Choice[]; value: string; onChange: (v: string) => void;
  /** Keep wrapping onto more lines on a phone, instead of one row that scrolls: for a short row whose every chip should show. */
  wrap?: boolean;
  custom?: { storageKey: string; units: CustomUnit[]; defaultUnit?: string; max?: number; validate?: (n: number, unit: string) => CustomCheck;
    /** Also offer "between two dates", from `min` to `max` and at least `minDays` long: the choice's value is lib/intervals dateSpan. */
    dates?: { min: string; max: string; minDays?: number } };
}) {
  const [mine, setMine] = useState<Choice[]>(() => (custom ? load(custom.storageKey) : []));
  const [open, setOpen] = useState(false);
  const [n, setN] = useState("");
  const [unit, setUnit] = useState(custom?.defaultUnit ?? custom?.units[0]?.value ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const num = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (open) num.current?.focus(); }, [open]);
  // a phone's one scrolling row: the chosen chip is scrolled clear of the faded end, and the fade goes once the row is
  // scrolled to its end, so a chosen last chip ("All") doesn't read as unavailable (R92-003)
  const bar = useRef<HTMLDivElement>(null);
  const [atEnd, setAtEnd] = useState(false);
  const edge = () => { const b = bar.current; if (b) setAtEnd(b.scrollWidth - b.clientWidth - b.scrollLeft < 2); };
  useEffect(() => {
    const b = bar.current;
    const on = b?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (b && on && b.scrollWidth > b.clientWidth) {
      const r = b.getBoundingClientRect(), c = on.getBoundingClientRect(), fade = 32;
      if (c.right > r.right - fade) b.scrollLeft += c.right - r.right + fade;
      else if (c.left < r.left) b.scrollLeft -= r.left - c.left;
    }
    edge();
  }, [value, mine.length]);

  const all = [...options, ...mine.filter((m) => !options.some((o) => o.value === m.value))];
  const isMine = (v: string) => mine.some((m) => m.value === v) && !options.some((o) => o.value === v);
  // a remembered custom choice can be cleared (MOOD-1: "+ Custom ... is remembered and can be cleared"); if it was the one in use, the row
  // goes back to its last preset (the longest, "All")
  const forget = (v: string) => {
    const next = mine.filter((m) => m.value !== v);
    setMine(next);
    if (custom) save(custom.storageKey, next);
    if (v === value && options.length) onChange(options[options.length - 1].value);
  };
  // CK-2 (R18): a row of up to 12 chips wraps on a phone too, so none is cut at the edge behind a fade (ten markets, two of them in view); only a
  // long strip (14 candle sizes) scrolls
  const wrapRow = wrap || all.length <= 12;
  // up to four digits ("1000" days is a real period), and a unit typed after it; a minus sign or a part of a unit is kept in the box and
  // refused in words, never dropped so that "-3" quietly became 3 (DA-013) or "1.5y" 15 months (Release 226)
  const byDates = unit === DATES && !!custom?.dates;
  const typed = custom && !byDates && n.trim() ? readSpan(n, custom.units, unit) : null;
  const wrong = typed && "error" in typed ? typed.error : null;
  const valid = byDates ? !!from && !!to : !!typed && !wrong;
  const add = () => {
    if (!custom) return;
    let opt: Choice;
    if (byDates) {
      const bad = datesProblem(from, to, custom.dates!.minDays);
      if (bad) { setProblem(bad); return; }
      opt = { value: dateSpan(from, to), label: `${fmtDate(from)} to ${fmtDate(to)}` };
    } else {
      if (!typed) return;
      if ("error" in typed) { setProblem(typed.error); return; }
      const u = custom.units.find((x) => x.value === typed.unit);
      if (!u) return;
      const count = typed.n;
      opt = { value: `${count} ${u.value}`, label: `${count} ${count === 1 ? u.label : u.plural ?? u.label}` };
      if (custom.validate) {
        const r = custom.validate(count, u.value);
        if ("error" in r) { setProblem(r.error); return; }
        opt = { value: r.value, label: r.label ?? opt.label };
      }
    }
    setProblem(null);
    if (!all.some((o) => o.value === opt.value)) {
      const next = [...mine, opt].slice(-(custom.max ?? 8));
      setMine(next);
      save(custom.storageKey, next);
    }
    onChange(opt.value);
    setOpen(false);
    setN("");
    window.requestAnimationFrame(() => opener.current?.focus());
  };
  return (
    <div className="k-chipwrap">
      {/* "+ Custom" sits beside the scrolling row, not at its faded end, so it is never cut off at the card's edge (R7O-010) */}
      <div className={`k-chiprow${wrapRow ? " wrap" : ""}`} role="group" aria-label={label}>
        <div ref={bar} className={`k-chipbar${wrapRow ? " wrap" : ""}${atEnd ? " end" : ""}`} onScroll={edge}>
          {all.map((o) => (isMine(o.value)
            ? <span key={o.value} className="k-chip-mine">
                <button type="button" className="k-chip" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>
                <button type="button" className="k-chip-x" aria-label={`Remove ${o.label}`} onClick={() => forget(o.value)}>×</button>
              </span>
            : <button key={o.value} type="button" className="k-chip" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>))}
        </div>
        {custom && <button ref={opener} type="button" className="k-chip add" aria-expanded={open} onClick={() => setOpen((x) => !x)}>+ Custom</button>}
      </div>
      {custom && open && (
        <div className="k-custom" role="group" aria-label="Custom choice">
          {byDates ? <Suspense fallback={<><input className="k-input" disabled aria-label="From" placeholder="From" /><input className="k-input" disabled aria-label="To" placeholder="To" /></>}>
            <DateInput ariaLabel="From" value={from} min={custom.dates!.min} max={custom.dates!.max} placeholder="From" onChange={(d) => { setFrom(d); setProblem(null); }} onProblem={setProblem} />
            <DateInput ariaLabel="To" value={to} min={custom.dates!.min} max={custom.dates!.max} placeholder="To" onChange={(d) => { setTo(d); setProblem(null); }} onProblem={setProblem} />
          </Suspense> : <input ref={num} className="k-input" inputMode="text" autoComplete="off" placeholder="35" value={n} aria-label="How many" aria-invalid={!!wrong}
            onChange={(e) => { setN(e.target.value.replace(/[^\d.\-a-zA-Z ]/g, "").slice(0, 12)); setProblem(null); }}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } else if (e.key === "Escape") { e.preventDefault(); setOpen(false); opener.current?.focus(); } }} />}
          <select className="k-input" aria-label="Unit" value={unit} onChange={(e) => { setUnit(e.target.value); setProblem(null); }}>
            {custom.units.map((u) => <option key={u.value} value={u.value}>{u.plural ?? u.label}</option>)}
            {custom.dates && <option value={DATES}>between two dates</option>}
          </select>
          <button type="button" className="btn sm" disabled={!valid} onClick={add}>Use this</button>
          {(problem || wrong) && <span className="k-note k-down" role="alert">{problem ?? wrong}</span>}
        </div>
      )}
    </div>
  );
}
