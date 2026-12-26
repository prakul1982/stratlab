import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { Card, CardHead, DataTable, Skeleton, type Column } from "../../components/kit";
import { Behind, FilterBar, FindBox, Pick } from "../../components/viz";
import { BizCoveragePanel } from "./BizCoveragePanel";

type Sector = { sector: string; label: string; companies: number; companies_read: number; reliable: number; filings_read: number; with_figures: number; share: number | null };
type Co = { symbol: string; name: string; sector: string; filings_read: number; with_figures: number; share: number | null; verdict: string; problems: string[] };
type Reliability = { sectors: Sector[]; companies: Co[]; rule: string };
const SECTORS: Column<Sector>[] = [
  { key: "s", header: "Kind of update", rowHeader: true, wrap: true, cell: (r) => r.label }, { key: "c", header: "Companies read", numeric: true, sortValue: (r) => r.companies_read, cell: (r) => `${r.companies_read} of ${r.companies}` },
  { key: "r", header: "Read reliably", numeric: true, cell: (r) => r.reliable }, { key: "f", header: "Filings read", numeric: true, cell: (r) => r.filings_read }, { key: "w", header: "With figures", numeric: true, cell: (r) => r.with_figures },
  { key: "p", header: "Share", numeric: true, sortValue: (r) => r.share, cell: (r) => (r.share == null ? "–" : `${r.share}%`) }];
const COS: Column<Co>[] = [
  { key: "s", header: "Company", rowHeader: true, wrap: true, cell: (r) => <><b>{r.symbol}</b> <span className="k-muted">{r.name}</span></> }, { key: "v", header: "Reads", cell: (r) => r.verdict }, { key: "f", header: "Filings read", numeric: true, cell: (r) => r.filings_read },
  { key: "w", header: "With figures", numeric: true, cell: (r) => r.with_figures }, { key: "p", header: "Share", numeric: true, sortValue: (r) => r.share, cell: (r) => (r.share == null ? "–" : `${r.share}%`) }, { key: "x", header: "Problems", wrap: true, cell: (r) => (r.problems.length ? r.problems.join("; ") : "None") }];

/** Admin → Data → Business updates: the NIFTY 100's coverage, then how reliably each kind of update and each company's filings are read. */
export function UpdatesPage() {
  const { fail } = useApp();
  const [r, setR] = useState<Reliability | null>(null);
  const [q, setQ] = useState(""), [sector, setSector] = useState("all");
  useEffect(() => { api<Reliability>("/admin/business-updates/reliability").then(setR).catch(fail); }, [fail]);
  const cos = (r?.companies ?? []).filter((c) => (sector === "all" || c.sector === sector) && `${c.symbol} ${c.name}`.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <>
      <BizCoveragePanel />
      <Card label="How reliably they are read"><CardHead title="How reliably they are read" info={r?.rule} />
        {!r ? <Skeleton label="Loading" lines={6} /> : <DataTable label="How reliably they are read" rows={r.sectors} rowKey={(x) => x.sector} columns={SECTORS} csv="business-updates-kinds" stack />}</Card>
      {r && <Behind page="admin-updates" rows={[{ id: "companies", name: "Every company", count: cos.length, what: "filings read, how many gave figures, and what went wrong", csv: { name: "business-updates-companies", columns: COS, rows: cos }, body: () => <>
        <FilterBar changed={Number(sector !== "all") + Number(!!q)} onReset={() => { setSector("all"); setQ(""); }}><Pick label="Kind" value={sector} fallback="all" options={[{ value: "all", label: "All" }, ...r.sectors.map((s) => ({ value: s.sector, label: s.label }))]} onChange={setSector} /><FindBox value={q} onChange={setQ} /></FilterBar>
        <DataTable label="Every company" rows={cos} rowKey={(x) => x.sector + x.symbol} columns={COS} empty="No company fits." stack /></> }]} />}
    </>
  );
}
