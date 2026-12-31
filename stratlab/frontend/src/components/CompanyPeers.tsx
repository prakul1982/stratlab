import { useEffect, useState } from "react";
import { useKept } from "../lib/kept";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { unread, type Unread } from "../lib/http";
import { useApp } from "../lib/app";
import { download as saveFile } from "../lib/share";
import { pct, pctPlain } from "../lib/format";
import { capText, closesText, downloadPath, peText, sortPeers, wholeOnly, type PeerKey, type PeerRow, type Peers, type Region } from "../lib/companyTables";
import { Card, CardHead, CardNote, CsvIcon, DataTable, EmptyState, ReadFailed, PlanNote, Select, Signed, Skeleton, usePhone, type Column } from "./kit";
import "./companyTables.css";

/* Peers (lane c-f2): the companies of the same industry nearest in market value, with the company's own row in bold and the median of the
 * peers shown under them. Free: the three nearest; Basic: up to ten, sortable; Pro: CSV. The server trims what a plan doesn't include. */

export function PeersCard({ region, symbol }: { region: Region; symbol: string }) {
  const { fail } = useApp();
  const [v, setV] = useState<Peers | null>(null);
  const [error, setError] = useState<Unread | null>(null);
  const [tries, setTries] = useState(0);
  const [sort, setSort] = useKept<{ key: PeerKey; desc: boolean } | null>("sort peers", null);
  const [getting, setGetting] = useState(false);
  const phone = usePhone();

  useEffect(() => {
    let live = true;
    setV(null); setError(null);
    api<Peers>(`/research/company/${region}/${encodeURIComponent(symbol)}/peers`)
      .then((x) => { if (live) setV(x); })
      .catch((e) => { if (live) setError(unread(e, "The peers couldn't be read.")); });
    return () => { live = false; };
  }, [region, symbol, tries]);

  const csv = async () => {
    setGetting(true);
    try {
      const r = await api<Response>(downloadPath(region, symbol, "peers.csv"), { raw: true });
      saveFile(await r.blob(), `stratlab-${symbol}-peers.csv`);
    } catch (e) { fail(e); } finally { setGetting(false); }
  };

  const head = (actions?: React.ReactNode) => <CardHead title="Peers" actions={actions}
    info="Listed companies of the same industry (its sector when the industry has too few) with a market value between 1/20 of the company's own and 20 times it, nearest first. Sales growth is compounded over 3 years; EBITDA margin, net margin and the return are of the latest reported year; P/E at the last close. A lender is compared on return on equity." />;

  if (error) return <Card>{head()}<ReadFailed title="The peers couldn't be read" none="No peers are stored for this company" why={error} again={() => setTries((n) => n + 1)} /></Card>;
  if (!v) return <Card>{head()}<Skeleton label="Reading the peers" lines={4} /></Card>;
  if (!v.total) return <Card>{head()}<EmptyState title="No peers to compare yet">{`${v.basis_words[0].toUpperCase()}${v.basis_words.slice(1)}.`}</EmptyState></Card>;

  const peers = sort ? sortPeers(v.rows, sort.key, sort.desc) : v.rows;
  const rows: PeerRow[] = v.own ? [v.own, ...peers] : peers;
  // a column the index gives in whole numbers (an EBITDA margin of 27) is written whole, as Key numbers writes it, never "27.0%" (LIVE9B-003)
  const whole = (k: "ebitda" | "net" | "ret") => wholeOnly(rows.map((r) => r[k]));
  const pctCell = (x: number | null, k?: "ebitda" | "net" | "ret") => pctPlain(x, k && whole(k) && (x == null || Number.isInteger(x)) ? 0 : 1).replace("-", "−");
  const cols: Column<PeerRow>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, cell: (r) => (r.own
      ? <b>{r.name}<span className="sr-only"> (this company)</span></b>
      : <Link className="link" to={`/research/${region}/${encodeURIComponent(r.symbol)}`}>{r.name}</Link>) },
    { key: "market_cap", header: "Market value", numeric: true, sortable: true, cell: (r) => capText(r.market_cap, region) },
    // the header says the span: the 3-year compounded rate, not the latest year's (LIVE8B-017)
    { key: "sales_growth", header: "Sales growth, 3 yrs", info: "Compounded a year over the last 3 years.", numeric: true, sortable: true,
      cell: (r) => (r.sales_growth == null ? "–" : <Signed value={r.sales_growth}>{pct(r.sales_growth, 1)}</Signed>) },
    ...(v.lender ? [] : [{ key: "ebitda", header: "EBITDA margin", numeric: true, sortable: true, cell: (r: PeerRow) => pctCell(r.ebitda, "ebitda") } as Column<PeerRow>]),
    { key: "net", header: "Net margin", numeric: true, sortable: true, cell: (r) => pctCell(r.net, "net") },
    { key: "ret", header: v.return_label, info: v.lender ? "Return on equity: the shareholders' part of the year's net profit over their average equity." : "Return on capital employed: operating profit over equity and debt.",
      numeric: true, sortable: true, cell: (r) => pctCell(r.ret, "ret") },
    { key: "pe", header: "P/E", numeric: true, sortable: true, cell: (r) => <>{peText(r.pe)}{r.pe_check && <span className="k-down" title={r.pe_check} aria-label={r.pe_check}> ⚑ check</span>}</> },
  ];
  const m = v.median;
  const foot = m ? { name: `Median of ${v.rows.length} peer${v.rows.length === 1 ? "" : "s"}`, market_cap: capText(m.market_cap, region),
    sales_growth: m.sales_growth == null ? "–" : pct(m.sales_growth, 1), ebitda: pctCell(m.ebitda, "ebitda"), net: pctCell(m.net, "net"), ret: pctCell(m.ret, "ret"), pe: peText(m.pe) } : undefined;
  const onSort = (k: string) => setSort((s) => ({ key: k as PeerKey, desc: s?.key === k ? !s.desc : true }));
  // on a phone the rows are cards with no header to press: the sort is picked here instead (Basic)
  const phoneSort = phone && v.can_sort ? <>
    <Select label="Sort by" small value={sort?.key ?? ""} onChange={(k) => setSort(k ? { key: k as PeerKey, desc: true } : null)}
      options={[{ value: "", label: "Nearest in value" }, ...cols.filter((c) => c.sortable).map((c) => ({ value: c.key, label: typeof c.header === "string" ? c.header : c.key }))]} />
    {sort && <button type="button" className="btn quiet sm" onClick={() => setSort((x) => (x ? { ...x, desc: !x.desc } : x))}>{sort.desc ? "High to low" : "Low to high"}</button>}
  </> : null;
  const download = v.can_export ? <CsvIcon says={getting ? "Preparing the CSV" : "Download CSV: the companies compared"} busy={getting} onClick={() => void csv()} /> : null;
  return (
    <Card>
      {head(phoneSort || download ? <>{phoneSort}{download}</> : undefined)}
      <div className="ct-peers">
        {/* on a phone the company and its five nearest, then "Show more" (LIVE8B-012: eleven stacked cards ran 2,400 px) */}
        <DataTable label={`${symbol} and its peers`} rows={rows} rowKey={(r) => r.symbol} columns={cols} foot={foot}
          rowAttrs={(r): Record<string, string> => (r.own ? { className: "ct-own", "data-own": "" } : { "data-peer": r.symbol })}
          sort={v.can_sort ? { key: sort?.key ?? "", desc: sort?.desc ?? true, onSort } : false} />
      </div>
      {!!v.closes?.length && <p className="k-note" data-testid="peers-closes">{closesText(v.closes)}.</p>}
      {v.locked && <PlanNote plan={v.locked.plan}>{v.locked.message}</PlanNote>}
      {v.export_locked && <p className="k-note">{v.export_locked.message}</p>}
      {/* the basis of the list, under it in the card's one fold (owner, 18 Nov), not a line between the head and the table */}
      <CardNote summary="About this list"><p data-testid="peers-basis">{v.basis_words[0].toUpperCase() + v.basis_words.slice(1)}{v.return_label === "ROE" ? "; compared on return on equity, as a lender" : ""}. Market value in {region === "IN" ? "rupees" : "dollars"}.</p></CardNote>
    </Card>
  );
}
