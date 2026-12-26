import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDateTime, IST, plainDates } from "../../lib/format";
import { deckStaleText, keptSpan } from "./library";
import { bytesText, hoursText } from "../../lib/usageText";
import { Badge, Card, CardHead, ConfirmDialog, DataTable, Disclosure, EmptyState, Field, Select, Skeleton, Working, type Column, ScrollList } from "../../components/kit";

/* Admin → Decks and library (R19, owner 7 Nov: "make a tab in admin too where i can see all the data"): everything kept once for every user.
 * The shared store's kinds with their counts, sizes, hits, refreshes and the work the hits saved; the theme library row by row with
 * Refresh now and Remove; the other shared data the app keeps (company pages, analyses, results ...); people's saved searches as counts. */

type Store = { kind: string; label: string; entries: number; bytes: number; hits: number; misses: number; hit_rate: number | null; refreshes: number;
  by: Record<string, number>;
  /** false for the engines' own kinds, whose reads aren't counted; `retired`: why a kind is no longer used (admin209; older servers send neither) */
  counted?: boolean; retired?: string | null; oldest: string | null; newest: string | null; saved_seconds: number; saved_ai_calls: number };
type Theme = { id: string; label: string; q: string; region: string; aliases: string[]; members: number | null; size: number; hits: number;
  searched: number; refreshes: number; at: string | null; last: string | null; refreshing: boolean;
  /** kept under today's membership rules, so a search is served it (older servers don't send it) */
  current?: boolean };
type Stored = { prefix: string; label: string; entries: number | null; bytes: number | null; oldest: string | null; newest: string | null };
/* R27: each kept theme deck's publication check (backend deck.publication_gate): pass or fail per item and what was dropped before it shipped */
type GateItem = { id: string; label: string; ok: boolean; dropped: number; note: string };
type Gate = { passed: number; of: number; items: GateItem[]; dropped: { rule: string; slide: string; text: string; why: string }[]; dropped_n: number };
type Deck = { id: string; label: string; region: string; at: string | null; size: number; hits: number; gate: Gate | null;
  /** why it is no longer the file people get ("older version", "earlier day"), null when it is (older servers don't send it) */
  stale?: string | null };
/* deck105: a placement the AI map made that the company's own words don't fit; kept out of its layer's figures until the theme is re-mapped */
type Flagged = { theme: string; region: string; theme_id: string | null; symbol: string; name: string; layer: string; why: string };
/* deck119: a must-consider company (index/ETF list, a quarter of revenue in the theme) the theme's map doesn't hold; read on the theme's next run */
type Missing = { theme: string; region: string; theme_id: string | null; symbol: string; name: string; source: string; why: string };
/* fix125 (acc123): a company whose stored description opens on a differently named company (a read of every stored description, so it is asked for on a button) */
type Stranger = { region: string; symbol: string; name: string; names: string; opening: string };
type View = { stores: Store[]; themes: Theme[]; flagged?: Flagged[]; missing?: Missing[]; decks?: Deck[]; stored: Stored[]; saved: { kind: string; count: number }[] | null;
  /** how many kept decks match in all (the list is the newest 60), and how many of every kept deck nobody is served any more (admin90) */
  decks_total?: number; decks_old?: number };

const REGION_WORD: Record<string, string> = { IN: "India", US: "US" };

const when = (iso: string | null | undefined) => (iso ? fmtDateTime(iso, { tz: IST, zone: false, year: false }) : "–");
const span = keptSpan;
const byText = (by: Record<string, number>) => Object.entries(by).filter(([, n]) => n > 0).map(([p, n]) => `${p[0].toUpperCase()}${p.slice(1)} ${n}`).join(", ");

/** Which of the library's cards a page shows: they share one read of what is stored. */
type Part = "themes" | "decks" | "strangers" | "results";

function Library({ part }: { part: Part }) {
  const { fail, notify } = useApp();
  const [view, setView] = useState<View | null>(null);
  const [q, setQ] = useState("");
  const [region, setRegion] = useState("");
  const [again, setAgain] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Theme | null>(null);
  const [clearing, setClearing] = useState(false);
  // admin209: a kind that is no longer used, asked about, then removed a batch at a time while this page is open
  const [retiring, setRetiring] = useState<Store | null>(null);
  const [gone, setGone] = useState<{ kind: string; removed: number; left: number } | null>(null);
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);
  const removeKind = async (s: Store) => {
    setRetiring(null);
    setBusy(s.kind);
    let removed = 0;
    try {
      setGone({ kind: s.kind, removed: 0, left: s.entries });
      for (;;) {
        const r = await api<{ removed: number; left: number }>("/admin/stored/remove-kind", { method: "POST", body: { kind: s.kind } });
        removed += r.removed;
        if (!here.current) return;
        setGone({ kind: s.kind, removed, left: r.left });
        if (!r.left || !r.removed) break;
      }
      notify(`Removed ${removed.toLocaleString("en-IN")} from ${s.label}.`);
    } catch (e) { fail(e); } finally { setBusy(null); setGone(null); setAgain((n) => n + 1); }
  };
  const [strangers, setStrangers] = useState<{ rows: Stranger[]; n: number } | null>(null);
  const checkStrangers = async () => {
    setBusy("strangers");
    try { setStrangers(await api<{ rows: Stranger[]; n: number }>(`/admin/stored/description-strangers?${new URLSearchParams({ region })}`)); }
    catch (e) { fail(e); } finally { setBusy(null); }
  };
  const clearOld = async () => {
    setBusy("old-decks");
    try { const r = await api<{ removed: number }>("/admin/stored/remove-old-decks", { method: "POST" }); notify(`Removed ${r.removed} old deck${r.removed === 1 ? "" : "s"}.`); setAgain((n) => n + 1); }
    catch (e) { fail(e); } finally { setBusy(null); setClearing(false); }
  };
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => {
      api<View>(`/admin/stored?${new URLSearchParams({ q, region })}`).then((v) => live && setView(v))
        .catch((e) => { if (live) { setView({ stores: [], themes: [], decks: [], stored: [], saved: null }); fail(e); } });
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [q, region, again, fail]);
  // a theme being written again shows "Refreshing" until it's in: asked again every 10 s while one is
  useEffect(() => {
    if (!view?.themes.some((t) => t.refreshing)) return;
    const t = setTimeout(() => setAgain((n) => n + 1), 10_000);
    return () => clearTimeout(t);
  }, [view]);
  const act = async (what: "refresh" | "remove", kind: "theme" | "deck:theme", id: string) => {
    setBusy(id);
    try { await api(`/admin/stored/${what}`, { method: "POST", body: { kind, id } }); setAgain((n) => n + 1); }
    catch (e) { fail(e); }
    finally { setBusy(null); }
  };
  const missCols: Column<Missing>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, lead: true, cell: (f) => <span className="k-stack k-tight"><b>{f.name}</b><span className="k-note">{f.symbol}</span></span> },
    { key: "t", header: "Theme", wrap: true, cell: (f) => `${f.theme} (${REGION_WORD[f.region] ?? f.region})` },
    { key: "w", header: "Why it must be considered", wrap: true, cell: (f) => f.why },
    { key: "s", header: "Source", wrap: true, cell: (f) => f.source },
  ];
  const strangerCols: Column<Stranger>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, lead: true, cell: (f) => <span className="k-stack k-tight"><b>{f.name}</b><span className="k-note">{f.symbol} ({REGION_WORD[f.region] ?? f.region})</span></span> },
    { key: "n", header: "Description names", wrap: true, cell: (f) => f.names },
    { key: "o", header: "Opening of the stored description", wrap: true, cell: (f) => f.opening },
  ];
  const flagCols: Column<Flagged>[] = [
    { key: "c", header: "Company", rowHeader: true, wrap: true, lead: true, cell: (f) => <span className="k-stack k-tight"><b>{f.name}</b><span className="k-note">{f.symbol}</span></span> },
    { key: "t", header: "Theme", wrap: true, cell: (f) => `${f.theme} (${REGION_WORD[f.region] ?? f.region})` },
    { key: "l", header: "Placed in layer", wrap: true, cell: (f) => f.layer },
    { key: "w", header: "Why flagged", wrap: true, cell: (f) => f.why },
    { key: "x", header: "", action: true, cell: (f) => {
      const t = view?.themes.find((x) => x.id === f.theme_id);
      return <button type="button" className="btn quiet sm" disabled={!f.theme_id || busy === f.theme_id || !!t?.refreshing} onClick={() => { void act("refresh", "theme", f.theme_id ?? ""); }}>{t?.refreshing ? "Re-mapping…" : "Re-map"}</button>;
    } },
  ];
  const total = view ? view.stores.reduce((a, s) => ({ hits: a.hits + s.hits, sec: a.sec + s.saved_seconds, calls: a.calls + s.saved_ai_calls, bytes: a.bytes + s.bytes }), { hits: 0, sec: 0, calls: 0, bytes: 0 }) : null;

  const storeCols: Column<Store>[] = [
    { key: "l", header: "What", rowHeader: true, wrap: true, lead: true, cell: (s) => (
      <span className="k-stack k-tight">{s.label}{s.entries > 0 && <span className="k-note">Kept {span(s.oldest, s.newest)}</span>}
        {s.retired && <span className="k-stack k-tight" data-testid="retired-kind"><span className="k-note">{s.retired}. The storage cleaner removes them at night.</span>
          <span><button type="button" className="btn quiet sm" disabled={busy === s.kind} onClick={() => setRetiring(s)} aria-label={`Remove all: ${s.label}`}>
            {gone?.kind === s.kind ? `Removing… ${gone.left.toLocaleString("en-IN")} left` : "Remove all"}</button></span></span>}</span>) },
    { key: "n", header: "Kept", numeric: true, cell: (s) => s.entries.toLocaleString("en-IN") },
    { key: "b", header: "Size", numeric: true, cell: (s) => bytesText(s.bytes) },
    { key: "h", header: "Served (hit rate)", numeric: true, wrap: true, cell: (s) => s.counted === false || s.retired ? "Not counted" : `${s.hits.toLocaleString("en-IN")}${s.hit_rate == null ? "" : ` (${s.hit_rate}%)`}` },
    { key: "f", header: "Refreshes", wrap: true, cell: (s) => (s.refreshes ? `${s.refreshes.toLocaleString("en-IN")} (${byText(s.by)})` : "0") },
    { key: "s", header: "Work saved", wrap: true, cell: (s) => (s.hits ? `${hoursText(s.saved_seconds)}${s.saved_ai_calls ? `, ${s.saved_ai_calls.toLocaleString("en-IN")} AI calls` : ""}` : "–") },
  ];
  const themeCols: Column<Theme>[] = [
    { key: "n", header: "Theme", rowHeader: true, wrap: true, lead: true, cell: (t) => (
      <span className="k-stack k-tight"><Link className="link" to={`/research/themes?q=${encodeURIComponent(t.label)}&region=${t.region}`}><b>{t.label}</b></Link>
        <span className="k-note">{REGION_WORD[t.region] ?? t.region}{t.aliases.length > 0 ? ` · also ${t.aliases.filter((a) => a !== t.q).join(", ") || t.q}` : ""}</span>
        {t.current === false && <span className="k-note">Not served: kept under older rules</span>}</span>) },
    { key: "m", header: "Companies", numeric: true, cell: (t) => (t.members ?? "–") },
    { key: "a", header: "Last read", cell: (t) => (t.refreshing ? <Working label="Refreshing" inline /> : when(t.at)) },
    { key: "s", header: "Searched", numeric: true, cell: (t) => t.searched.toLocaleString("en-IN") },
    { key: "f", header: "Refreshes", numeric: true, cell: (t) => t.refreshes },
    { key: "z", header: "Size", numeric: true, cell: (t) => bytesText(t.size) },
    { key: "x", header: "", action: true, cell: (t) => (
      <span className="k-row">
        <button type="button" className="btn quiet sm" disabled={busy === t.id || t.refreshing} onClick={() => { void act("refresh", "theme", t.id); }}>{t.refreshing ? "Refreshing…" : "Refresh now"}</button>
        <button type="button" className="btn quiet sm" disabled={busy === t.id} onClick={() => setRemoving(t)}>Remove</button>
      </span>) },
  ];
  const itemLabel = (g: Gate, id: string) => g.items.find((i) => i.id === id)?.label ?? id;
  const deckCols: Column<Deck>[] = [
    { key: "n", header: "Deck", rowHeader: true, wrap: true, lead: true, cell: (d) => (
      <span className="k-stack k-tight"><b>{plainDates(d.label)}</b><span className="k-note">{REGION_WORD[d.region] ?? d.region} · made {when(d.at)}</span>
        {deckStaleText(d.stale) && <span className="k-note">{deckStaleText(d.stale)}</span>}</span>) },
    { key: "c", header: "Check", cell: (d) => (!d.gate ? <span className="k-note">Kept before the check</span>
      : <Badge tone={d.gate.passed === d.gate.of ? "ok" : "warn"}>{`${d.gate.passed} of ${d.gate.of} passed`}</Badge>) },
    { key: "i", header: "Each item", wrap: true, cell: (d) => {
      if (!d.gate) return "–";
      const failed = d.gate.items.filter((i) => !i.ok);
      return (
        <Disclosure summary={failed.length ? `Failed: ${failed.map((i) => i.label).join("; ")}` : "Every item passed"}>
          <ul className="adm-gate" data-testid="deck-gate-items">
            {[...failed, ...d.gate.items.filter((i) => i.ok)].map((i) => (
              <li key={i.id}><span className={i.ok ? undefined : "fail"}>{i.ok ? "Pass" : "Fail"} · {i.label}{i.dropped ? ` (${i.dropped} dropped)` : ""}</span>
                {i.note ? <span className="k-note">{i.note}</span> : null}</li>))}
          </ul>
        </Disclosure>);
    } },
    { key: "d", header: "Dropped before it shipped", wrap: true, cell: (d) => (!d.gate || !d.gate.dropped_n ? "Nothing" : (
      // every dropped item, scrolling in the cell past three (SCROLL, owner 21 Nov; it was three and "and N more")
      <><ScrollList label="Dropped before it shipped"><span className="k-stack k-tight">
        {d.gate.dropped.map((x, k) => <span key={k} className="k-note">{itemLabel(d.gate as Gate, x.rule)}{x.slide ? ` (${x.slide})` : ""}: {x.text}</span>)}
      </span></ScrollList>{d.gate.dropped_n > d.gate.dropped.length && <span className="k-note">{d.gate.dropped_n} in all; the first {d.gate.dropped.length} are kept with the run</span>}</>)) },
    // admin90: a deck nobody gets any more (an earlier day's, older code) can be removed here; the current ones are what people download
    { key: "x", header: "", action: true, cell: (d) => (d.stale
      ? <button type="button" className="btn quiet sm" disabled={busy === d.id} onClick={() => { void act("remove", "deck:theme", d.id); }} aria-label={`Remove ${d.label}`}>Remove</button>
      : <span className="k-note">Served now</span>) },
  ];
  const prefixCols: Column<Stored>[] = [
    { key: "l", header: "What", rowHeader: true, wrap: true, cell: (s) => s.label },
    { key: "n", header: "Kept", numeric: true, cell: (s) => (s.entries == null ? "–" : s.entries.toLocaleString("en-IN")) },
    { key: "b", header: "Size", numeric: true, cell: (s) => bytesText(s.bytes) },
    { key: "o", header: "Kept between", wrap: true, cell: (s) => span(s.oldest, s.newest) },
  ];
  return (
    <>
      {part === "results" && (
      <Card label="Kept for everyone">
        <CardHead title="Kept for everyone" info="Results worked out once and served to every user until someone presses Refresh (or you refresh or remove them here), and the builds behind the theme and company decks. Work saved is an estimate: each time one was served instead of worked out again, the time and AI calls that read usually takes." />
        {!view || !total ? <Skeleton label="Reading the library" lines={4} /> : (
          <>
            <p className="k-small k-muted" data-testid="library-total">Served {total.hits.toLocaleString("en-IN")} times from the library: about {hoursText(total.sec)} of work and {total.calls.toLocaleString("en-IN")} AI calls saved. {bytesText(total.bytes)} kept.</p>
            <DataTable label="Shared stores" rows={[...view.stores].sort((a, b) => Number(!!b.retired) - Number(!!a.retired))} rowKey={(s) => s.kind} columns={storeCols} stack />
          </>
        )}
      </Card>
      )}
      {part === "themes" && (
      <Card label="Theme library">
        <CardHead title={`Theme library${view ? ` (${view.themes.length})` : ""}`} info="Every theme read kept for everyone: the AI map, its checked companies and descriptions. A search for the same theme, however it's written, is served from here at once." />
        <div className="k-toolbar">
          <Field label="Search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Theme or alias" />
          <Select label="Market" value={region} onChange={setRegion} options={[{ value: "", label: "Both markets" }, { value: "IN", label: "India" }, { value: "US", label: "US" }]} />
        </div>
        {!view ? <Skeleton label="Reading the themes" lines={3} />
          : !view.themes.length ? <EmptyState title={q || region ? "No theme matches" : "No theme kept yet"}>A theme is kept here once its read is finished: its map written and every company checked.</EmptyState>
            : <DataTable label="Themes in the library" rows={view.themes} rowKey={(t) => t.id} columns={themeCols} stack />}
      </Card>
      )}
      {/* admin209: how each theme and company is served (the engines' switches, grades and roll-up) are pages of their own */}
      {part === "themes" && !!view?.flagged?.length && (
        <Card label="Flagged placements">
          <CardHead title={`Flagged placements (${view.flagged.length})`} info="Companies the AI map placed in a layer whose name the company's own business words don't match (a navigation-device maker as a space launch company). Each is kept out of its layer's figures until the theme is re-mapped. Re-map writes the theme's map again, the same as Refresh now on its row above. Nothing has to be done here: the figures already leave them out." />
          <DataTable label="Placements flagged as not fitting their layer" rows={view.flagged} rowKey={(f) => `${f.theme_id}-${f.symbol}`} columns={flagCols} stack />
        </Card>
      )}
      {part === "themes" && !!view?.missing?.length && (
        <Card label="Missing must-consider companies">
          <CardHead title={`Missing must-consider companies (${view.missing.length})`} info="Companies an index or ETF list names for the theme, or that earn a quarter of their revenue in it, that the theme's map does not hold. The theme's next run adds each as a candidate and reads its own words like any other; a company leaves this list once it has been read." />
          <DataTable label="Must-consider companies missing from a theme's map" rows={view.missing} rowKey={(f) => `${f.theme_id}-${f.symbol}`} columns={missCols} stack />
        </Card>
      )}
      {part === "strangers" && (
      <Card label="Description strangers">
        <CardHead title={`Descriptions of another company${strangers ? ` (${strangers.n})` : ""}`} info="Companies whose stored description opens on a differently named company, with no change of name said (Jupiter Wagons described as CEBBCO). It reads every stored description, so it runs when you press Check, for the market chosen above. A company listed here is read again on its theme's next refresh, and shows no description of its own until then." actions={<button type="button" className="btn quiet sm" disabled={busy === "strangers"} onClick={() => { void checkStrangers(); }} data-testid="check-strangers">{busy === "strangers" ? "Checking…" : strangers ? "Check again" : "Check now"}</button>} />
        {!strangers ? <p className="k-small k-muted">Not checked yet in this visit.</p>
          : !strangers.rows.length ? <EmptyState title="No stored description names another company">Every stored description opens on the company itself.</EmptyState>
            : <DataTable label="Companies whose stored description names another company" rows={strangers.rows} rowKey={(f) => `${f.region}-${f.symbol}`} columns={strangerCols} stack />}
      </Card>
      )}
      {part === "decks" && (
      <Card label="Theme decks">
        <CardHead title={`Theme decks${view?.decks ? ` (${view.decks_total != null && view.decks_total > view.decks.length ? `newest ${view.decks.length} of ${view.decks_total}` : view.decks.length})` : ""}`}
          info="Every kept theme deck with its publication check: figures sourced, headlines that reproduce, counts that reconcile, comparable peers, headline samples, clear marks and plain facts. A sentence or figure that fails is dropped before the deck is kept; this shows what was. A deck is kept for the day it was made, so each day's stays behind once the next is made: those, and decks made by older code, are never downloaded again and the storage cleaner removes them at night."
          actions={view?.decks_old ? <button type="button" className="btn quiet sm" disabled={busy === "old-decks"} onClick={() => setClearing(true)} data-testid="remove-old-decks">Remove {view.decks_old} old deck{view.decks_old === 1 ? "" : "s"}</button> : undefined} />
        {!view ? <Skeleton label="Reading the decks" lines={3} />
          : !view.decks?.length ? <EmptyState title={q || region ? "No deck matches" : "No deck kept yet"}>A theme's deck is kept here once someone downloads it.</EmptyState>
            : <DataTable label="Theme decks and their publication check" rows={view.decks} rowKey={(d) => d.id} columns={deckCols} stack />}
      </Card>
      )}
      {part === "results" && (
      <Card label="Other shared data">
        <CardHead title="Other shared data" info="What the app already keeps in the database for every user: company pages, analyses, results and the rest, worked out by its own jobs." />
        {!view ? <Skeleton label="Counting" lines={3} /> : <DataTable label="Other shared data" rows={view.stored} rowKey={(s) => s.prefix} columns={prefixCols} stack />}
      </Card>
      )}
      {part === "results" && (
      <Card label="Saved searches">
        <CardHead title="Saved searches" info="How many searches people have saved, by kind. Counts only: nobody's saved searches are listed." />
        {!view ? <Skeleton label="Counting" lines={2} />
          : !view.saved ? <p className="k-small k-muted">No saved searches are counted yet.</p>
            : <DataTable label="Saved searches by kind" rows={view.saved} rowKey={(s) => s.kind} columns={[
              { key: "k", header: "Kind", rowHeader: true, cell: (s: { kind: string; count: number }) => s.kind[0].toUpperCase() + s.kind.slice(1) },
              { key: "n", header: "Saved", numeric: true, cell: (s) => s.count.toLocaleString("en-IN") }]} />}
      </Card>
      )}
      {clearing && view?.decks_old ? (
        <ConfirmDialog title={`Remove ${view.decks_old} old deck${view.decks_old === 1 ? "" : "s"}?`} confirmLabel="Remove" busy={busy === "old-decks"} onClose={() => setClearing(false)} onConfirm={() => { void clearOld(); }}>
          Only decks nobody is served any more go: an earlier day's, or one made by older code. Today's decks stay.
        </ConfirmDialog>
      ) : null}
      {retiring && (
        <ConfirmDialog title={`Remove all ${retiring.entries.toLocaleString("en-IN")} from ${retiring.label}?`} confirmLabel="Remove all" onClose={() => setRetiring(null)} onConfirm={() => { void removeKind(retiring); }}>
          Nothing in StratLab reads these any more, so no page or deck changes; {bytesText(retiring.bytes)} is freed. They go in batches: keep this page open until it says it is done. If you leave, what is left stays and can be removed later.
        </ConfirmDialog>
      )}
      {removing && (
        <ConfirmDialog title={`Remove ${removing.label}?`} confirmLabel="Remove" onClose={() => setRemoving(null)}
          onConfirm={() => { const t = removing; setRemoving(null); void act("remove", "theme", t.id); }}>
          The next person who searches for it gets it worked out afresh, and it is kept again.
        </ConfirmDialog>
      )}
    </>
  );
}

export const KeptThemes = () => <Library part="themes" />;
export const KeptFiles = () => <Library part="decks" />;
export const Strangers = () => <Library part="strangers" />;
export const KeptResults = () => <Library part="results" />;
