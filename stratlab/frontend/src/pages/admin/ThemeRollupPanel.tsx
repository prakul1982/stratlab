import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { download } from "../../lib/share";
import { Card, CardHead, DataTable, Select, Working, type Column } from "../../components/kit";

/* Admin → Decks and library → A theme's companies (cdeck4a, company plan 5.4): a kept theme's "which companies in this theme carry these" and its hidden
 * trends, read from its counted members' stored company flag sets (never a filing), with the admin variant's gate grade and its deck
 * (GET /admin/theme-engine/rollup, /rollup/deck). For COMPANY_FLAGS_AUDIENCE only: users' theme decks and pages do not change. */

type ThemeRef = { id: string; label: string; q: string; region: string };
type Co = { symbol: string; name: string; url: string; layer: string; layer_name: string };
type CheckRow = { id: string; name: string; count: number; of: number; companies: Co[] };
type CoRow = Co & { built_at: string; checks_run: number; stand_out: { id: string; name: string; period: string }[]; positives: { id: string; name: string }[] };
type LayerRow = { id: string; name: string; decks: number; counted: number; carry: number };
type Trend = { id: string; text: string; companies: Co[] };
type Finding = { code: string; severity: string; subject: string; message: string };
type Rollup = { state: "built" | "no_model" | "not_allowed"; kept?: string; grade?: string | null; counted?: number; decks?: number; carry?: number;
  checks?: CheckRow[]; companies?: CoRow[]; layers?: LayerRow[]; trends?: Trend[]; omitted?: { kind: string; why: string }[];
  gate?: { grade?: string; score?: number; counts?: Record<string, number>; findings?: Finding[]; error?: string } };

const names = (cs: Co[]) => cs.map((c, i) => <span key={c.symbol}>{i ? ", " : ""}<Link to={c.url}>{c.name}</Link></span>);

export function ThemeRollupPanel({ themes }: { themes: ThemeRef[] }) {
  const { fail } = useApp();
  const [pick, setPick] = useState("");
  const [busy, setBusy] = useState(false);
  const [got, setGot] = useState<Rollup | null>(null);
  const t = themes.find((x) => x.id === pick);
  const qs = t ? new URLSearchParams({ region: t.region, q: t.q }).toString() : "";
  const run = async () => {
    if (!t) return;
    setBusy(true);
    try { setGot(await api<Rollup>(`/admin/theme-engine/rollup?${qs}`)); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const deck = async () => {
    if (!t) return;
    setBusy(true);
    try {
      const res = await api<Response>(`/admin/theme-engine/rollup/deck?${qs}&format=pdf`, { raw: true });
      download(await res.blob(), `${t.label} theme deck, with the companies' checks.pdf`);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const checkCols: Column<CheckRow>[] = [
    { key: "n", header: "Check", rowHeader: true, wrap: true, cell: (x) => x.name },
    { key: "c", header: "Companies", numeric: true, cell: (x) => `${x.count} of ${x.of}` },
    { key: "w", header: "Which", wrap: true, cell: (x) => names(x.companies) },
  ];
  const coCols: Column<CoRow>[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (x) => <Link to={x.url}>{x.name}</Link> },
    { key: "l", header: "Part", wrap: true, cell: (x) => x.layer_name },
    { key: "s", header: "Checks that stand out", wrap: true, cell: (x) => (x.stand_out.length ? x.stand_out.map((f) => f.name).join("; ") : "No check stands out") },
    { key: "b", header: "Deck built", cell: (x) => x.built_at.slice(0, 10) || "–" },
  ];
  const layerCols: Column<LayerRow>[] = [
    { key: "n", header: "Part", rowHeader: true, wrap: true, cell: (x) => x.name },
    { key: "d", header: "Decks built", numeric: true, cell: (x) => `${x.decks} of ${x.counted}` },
    { key: "c", header: "Carrying one", numeric: true, cell: (x) => String(x.carry) },
  ];
  const findCols: Column<Finding>[] = [
    { key: "s", header: "Where", rowHeader: true, wrap: true, cell: (f) => f.subject },
    { key: "c", header: "Serious", cell: (f) => (f.severity === "P0" ? "Yes" : "No") },
    { key: "m", header: "What", wrap: true, cell: (f) => f.message },
  ];
  return (
    <Card label="Theme roll-up" testId="theme-rollup">
      <CardHead title="Theme roll-up: the companies' checks" info="Which companies of a kept theme carry a check of the filings that stands out, by check and by part, and the trends their own figures show together, read from each company's last built deck. Admin only: users' theme decks are unchanged." />
      <div className="k-toolbar">
        <Select label="Theme" value={pick} onChange={setPick} options={[{ value: "", label: "Choose a theme" }, ...themes.map((x) => ({ value: x.id, label: `${x.label} (${x.region})` }))]} />
        <button type="button" className="btn quiet sm" disabled={!pick || busy} onClick={() => void run()} data-testid="theme-rollup-run">Read</button>
        <button type="button" className="btn quiet sm" disabled={!pick || busy} onClick={() => void deck()} data-testid="theme-rollup-deck">Deck with the roll-up (PDF)</button>
      </div>
      {busy && <Working small label="Reading the companies' checks…" />}
      {got && !busy && (got.state !== "built" ? <p className="k-note">{got.state === "no_model" ? "This theme has no build kept yet: open its page once." : "Not open to this reader."}</p> : (
        <>
          <p className="k-small" data-testid="theme-rollup-head">{got.carry} of the {got.decks} companies with a company deck built carry a check that stands out, of the {got.counted} counted. The theme's own build has grade {got.grade ?? "–"}. {got.gate?.grade ? `With the roll-up added, the deck's grade is ${got.gate.grade} (${got.gate.score}).` : got.gate?.error ?? ""}</p>
          {(got.trends ?? []).map((x) => <p key={x.id} className="k-small">{x.text}</p>)}
          {(got.omitted ?? []).map((o) => <p key={o.kind} className="k-note">Not drawn: {o.why}.</p>)}
          {(got.checks ?? []).length > 0 && <DataTable label="By check" columns={checkCols} rows={got.checks ?? []} rowKey={(x) => x.id} />}
          {(got.layers ?? []).length > 0 && <DataTable label="By part" columns={layerCols} rows={got.layers ?? []} rowKey={(x) => x.id} />}
          {(got.companies ?? []).length > 0 && <DataTable label="The companies with a deck built" columns={coCols} rows={got.companies ?? []} rowKey={(x) => x.symbol} />}
          {(got.gate?.findings ?? []).length > 0 && <DataTable label="What the checks found in the deck with the roll-up" columns={findCols} rows={got.gate?.findings ?? []} rowKey={(f, i) => `${f.code}-${i}`} />}
        </>
      ))}
    </Card>
  );
}
