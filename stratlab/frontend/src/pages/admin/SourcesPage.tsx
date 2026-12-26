import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { IST, ago, fmtDateTime } from "../../lib/format";
import { useViewState } from "../../lib/viewState";
import { Card, CsvButton, EmptyState, Light, Skeleton, type Column } from "../../components/kit";
import { CalmHead, FilterBar, FindBox, Pick, filterChips } from "../../components/viz";
import { useAdmin, type SourceRow } from "./AdminContext";
import { RefreshButton } from "./AdminMenu";
import { answering } from "./attention";
import "./jobs.css";

const at = (iso: string | null) => (iso ? fmtDateTime(iso, { tz: IST, zone: true }) : "");
const CSV: Column<SourceRow>[] = [
  { key: "s", header: "Source", cell: (r) => r.label }, { key: "w", header: "What it gives", cell: (r) => r.what }, { key: "l", header: "State", cell: (r) => r.word }, { key: "ok", header: "Last good answer", cell: (r) => at(r.last_ok) },
  { key: "f", header: "Last failure", cell: (r) => at(r.last_fail) }, { key: "n", header: "Failures in a row", numeric: true, cell: (r) => r.fails }, { key: "e", header: "Error", cell: (r) => r.error ?? "" }, { key: "d", header: "In words", cell: (r) => r.detail }];
const RANK = { bad: 0, warn: 1, ok: 2 };
/** Admin → Data → Sources: every outside place the data comes from, with its last good answer, its last failure and what is being done about it. */
export function SourcesPage() {
  const { ov } = useAdmin();
  const [params] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const { view, set, reset } = useViewState("admin-sources", { state: "all", sort: "trouble" }, { state: ["all", "look", "ok"], sort: ["trouble", "recent", "name"] });
  const all = ov?.server.sources ?? [];
  const rows = all.filter((r) => (view.state === "all" || (view.state === "ok") === answering(r)) && `${r.label} ${r.what}`.toLowerCase().includes(q.trim().toLowerCase()))
    .sort((a, b) => (view.sort === "name" ? a.label.localeCompare(b.label) : view.sort === "recent" ? (b.last_ok ?? "").localeCompare(a.last_ok ?? "") : Number(answering(a)) - Number(answering(b)) || RANK[a.state] - RANK[b.state]));
  const fine = all.filter(answering).length, states = [{ value: "all", label: "All" }, { value: "look", label: "Needs a look" }, { value: "ok", label: "Answering" }];
  return (
    <>
      <CalmHead title="Sources" lede={!ov ? "Reading the sources…" : fine === all.length ? `All ${all.length} places the data comes from are answering.` : `${fine} of ${all.length} places the data comes from are answering. StratLab keeps asking the others by itself.`}><RefreshButton /></CalmHead>
      <FilterBar onReset={() => { setQ(""); reset(); }} chips={filterChips([{ label: "State", value: view.state, fallback: "all", options: states, onRemove: () => set({ state: "all" }) }])}
        end={rows.length > 0 && <CsvButton name="data-sources" label="Data sources" columns={CSV} rows={rows} text="CSV" />}>
        <Pick label="State" value={view.state} fallback="all" options={states} onChange={(state) => set({ state })} />
        <Pick label="Sort" value={view.sort} fallback="trouble" options={[{ value: "trouble", label: "Trouble first" }, { value: "recent", label: "Last answer" }, { value: "name", label: "By name" }]} onChange={(sort) => set({ sort })} />
        <FindBox label="Find a source" value={q} onChange={setQ} />
      </FilterBar>
      <Card label="Data sources" testId="data-sources">
        {!ov ? <Skeleton label="Loading the sources" lines={8} /> : !rows.length ? <EmptyState title="No source fits">Clear the filters to see all {all.length}.</EmptyState> : (
          <ul className="src-list">{rows.map((r) => (
            <li key={r.key}><i className={`jobs-dot ${answering(r) ? "ok" : r.state === "ok" ? "warn" : r.state}`} aria-hidden="true" />
              <div><b>{r.label}</b>{r.what && <span className="k-muted"> {r.what}</span>}<p>{r.detail}</p>{r.owner && r.action && <p><b>What to do:</b> {r.action}</p>}</div>
              <dl><div><dt>Last good answer</dt><dd title={at(r.last_ok)}>{r.last_ok ? ago(r.last_ok) : "Not since the restart"}</dd></div>
                <div><dt>Last failure</dt><dd title={at(r.last_fail)}>{r.last_fail ? ago(r.last_fail) : "None kept"}</dd></div>
                <div><dt>Failures in a row</dt><dd>{r.fails}</dd></div></dl><Light state={r.state} word={r.word} /></li>))}</ul>)}
      </Card>
      <p className="k-note k-muted">A good answer clears a source at once. A failed read is tried again by itself; failures for over half an hour are "Not answering", a day with none is "Down". Only the email service and payments can need you: the rest is the source's own side.</p>
    </>
  );
}
