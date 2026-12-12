import { useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Badge, Card, CardHead, DataTable, Select, Working, type Column } from "../../components/kit";
import { diffLine, figureText, gradeText, switchLine, webLine, type Compare, type CompareFinding, type CompareLayer, type CompareRow } from "./engineCompare";

/* Admin → Library → Engine comparison (theme engine release 2): one kept theme's v1 figures beside the engine's, its layers in both, and the
 * documents' gates on its v2 page, read from what is kept (GET /admin/theme-engine/compare). Nothing is built, published or switched here. */

type ThemeRef = { id: string; label: string; q: string; region: string };

export function ThemeComparePanel({ themes }: { themes: ThemeRef[] }) {
  const { fail } = useApp();
  const [pick, setPick] = useState("");
  const [busy, setBusy] = useState(false);
  const [got, setGot] = useState<Compare | null>(null);
  const run = async () => {
    const t = themes.find((x) => x.id === pick);
    if (!t) return;
    setBusy(true);
    try { setGot(await api<Compare>(`/admin/theme-engine/compare?${new URLSearchParams({ region: t.region, q: t.q, label: t.label })}`)); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  const rowCols: Column<CompareRow>[] = [
    { key: "l", header: "Figure", rowHeader: true, cell: (x) => x.label },
    { key: "a", header: "v1", numeric: true, cell: (x) => figureText(x.key, x.v1) },
    { key: "b", header: "Engine", numeric: true, cell: (x) => figureText(x.key, x.v2) },
    { key: "s", header: "", cell: (x) => (x.same ? null : <Badge tone="plain" dot={false}>Differs</Badge>) },
  ];
  const layerCols: Column<CompareLayer>[] = [
    { key: "l", header: "Layer", rowHeader: true, wrap: true, cell: (x) => <>{x.layer}{x.only && <> <Badge tone="plain" dot={false}>{x.only === "v1" ? "v1 only" : "Engine only"}</Badge></>}</> },
    { key: "a", header: "v1 companies", numeric: true, cell: (x) => figureText("n", x.v1_n) },
    { key: "b", header: "Engine companies", numeric: true, cell: (x) => figureText("n", x.v2_n) },
    { key: "c", header: "v1 revenue", numeric: true, cell: (x) => figureText("revenue", x.v1_revenue) },
    { key: "d", header: "Engine revenue", numeric: true, cell: (x) => figureText("revenue", x.v2_revenue) },
  ];
  const findCols: Column<CompareFinding>[] = [
    { key: "c", header: "Check", rowHeader: true, cell: (f) => `${f.code} (${f.severity})` },
    { key: "s", header: "Where", wrap: true, cell: (f) => f.subject },
    { key: "m", header: "What", wrap: true, cell: (f) => f.message },
  ];
  return (
    <Card label="Engine comparison" testId="engine-compare">
      <CardHead title="Engine comparison" info="A kept theme's figures as v1 works them out beside the theme engine's, its layers in both, and the checks on the engine's v2 page. Read from what is kept: nothing is built or switched here." />
      <div className="k-toolbar">
        <Select label="Theme" value={pick} onChange={setPick} options={[{ value: "", label: "Choose a theme" }, ...themes.map((t) => ({ value: t.id, label: `${t.label} (${t.region})` }))]} />
        <button type="button" className="btn quiet sm" disabled={!pick || busy} onClick={() => void run()} data-testid="engine-compare-run">Compare</button>
      </div>
      {busy && <Working small label="Reading the kept dive and the engine's model…" />}
      {got && !busy && (
        <>
          <p className="k-small" data-testid="engine-compare-head">Mode {got.mode}. {got.v2 ? `Engine model ${got.v2.kept}, grade ${got.v2.grade ?? "–"}, version ${got.v2.engine_version}.` : "No engine model kept."} {got.v1 ? "" : "No v1 dive kept. "}{diffLine(got.rows)}</p>
          <DataTable label="Figures, v1 beside the engine" columns={rowCols} rows={got.rows} rowKey={(x) => x.key} />
          {got.layers.length > 0 && <DataTable label="Layers, v1 beside the engine" columns={layerCols} rows={got.layers} rowKey={(x) => x.layer} />}
          {/* r3c: the theme's switch-over line (its mode, v1's and v2's grades and their last findings); switched from Engine switch-over */}
          {got.switch && <p className="k-small" data-testid="engine-compare-switch">{switchLine(got.switch)}</p>}
          {(got.switch?.v1?.findings ?? []).length > 0 && <DataTable label={`v1's deck findings (grade ${gradeText(got.switch?.v1)})`} columns={findCols} rows={got.switch?.v1?.findings ?? []} rowKey={(f, i) => `v1-${f.code}-${i}`} />}
          {(got.switch?.v2?.findings ?? []).length > 0 && <DataTable label={`The v2 build's findings, the whole gate (grade ${gradeText(got.switch?.v2)})`} columns={findCols} rows={got.switch?.v2?.findings ?? []} rowKey={(f, i) => `v2-${f.code}-${i}`} />}
          <p className="k-small" data-testid="engine-compare-web">{webLine(got.web)}</p>
          {(got.web.incomplete ?? []).map((t) => <p key={t} className="k-note">{t}</p>)}
          {(got.web.findings ?? []).length > 0 && <DataTable label="The v2 page's findings" columns={findCols} rows={got.web.findings ?? []} rowKey={(f, i) => `${f.code}-${i}`} />}
        </>
      )}
    </Card>
  );
}
