import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { unread, type Unread } from "../lib/http";
import { grouped, pctPlain } from "../lib/format";
import { changeOver, HOLDER_NAME, type HolderKey, type HoldingQuarter, type Region, type Shareholding } from "../lib/companyTables";
import { OWNER_TINT } from "../lib/companyView";
import { Bands } from "./viz";
import { Card, CardNote, CardHead, DataTable, ReadFailed, PlanNote, Signed, Skeleton, usePhone, type Column } from "./kit";
import "./companyTables.css";

/* Shareholding by quarter (lane c-f2): promoters, FIIs, DIIs, government and public, and the number of shareholders, from the quarterly
 * shareholding pattern. Free: the latest quarter; Basic: the last 12 quarters and a small stacked chart. US companies file no such
 * pattern: a note says so and where the holders above 5% are. */

/** Each quarter as a column of 100%, as the Overview draws it, each owner in its one colour (lib/companyView). */
export function HoldingBars({ quarters, keys }: { quarters: HoldingQuarter[]; keys: HolderKey[] }) {
  return <Bands bars label="Who owns it, quarter by quarter" cols={quarters.map((q) => q.quarter)} say={(v) => pctPlain(v, 2)} testId="ct-bars"
    bands={keys.map((k) => ({ id: k, name: HOLDER_NAME[k], values: quarters.map((q) => q[k] ?? null), tint: OWNER_TINT[k] }))} />;
}

/** `drawn`: the deck's own picture of these quarters stands beside it, so they are not drawn a second time. */
export function ShareholdingCard({ region, symbol, drawn }: { region: Region; symbol: string; drawn?: boolean }) {
  const [v, setV] = useState<Shareholding | null>(null);
  const [error, setError] = useState<Unread | null>(null);
  const [tries, setTries] = useState(0);
  const phone = usePhone();

  useEffect(() => {
    let live = true;
    setV(null); setError(null);
    api<Shareholding>(`/research/company/${region}/${encodeURIComponent(symbol)}/shareholding`)
      .then((x) => { if (live) setV(x); })
      .catch((e) => { if (live) setError(unread(e, "The shareholding couldn't be read.")); });
    return () => { live = false; };
  }, [region, symbol, tries]);

  const head = <CardHead title="Shareholding history" info="Each group's share of all shares at the quarter's end, from the company's quarterly shareholding pattern, and the number of shareholders." />;
  if (error) return <Card>{head}<ReadFailed title="The shareholding couldn't be read" none="No shareholding is stored for this company" why={error} again={() => setTries((n) => n + 1)} /></Card>;
  if (!v) return <Card>{head}<Skeleton label="Reading the shareholding" lines={3} /></Card>;
  if (!v.available) return <Card>{head}<p className="k-small k-muted" data-testid="holding-note">{v.note}</p></Card>;

  const keys = v.keys ?? [];
  const rows = [...v.quarters].reverse();         // the newest quarter first
  const share = (x: number | null | undefined) => (x == null ? "–" : pctPlain(x, 2));
  const columns: Column<HoldingQuarter>[] = [
    { key: "q", header: "Quarter", rowHeader: true, cell: (q) => q.quarter },
    ...keys.map((k): Column<HoldingQuarter> => ({ key: k, header: HOLDER_NAME[k], numeric: true, cell: (q) => share(q[k]) })),
    { key: "n", header: "Shareholders", numeric: true, cell: (q) => grouped(q.shareholders, 0, region) },
  ];
  const moves = v.quarters.length > 1 ? keys.map((k) => ({ k, d: changeOver(v.quarters, k) })).filter((x) => x.d != null) : [];
  return (
    <Card>
      {head}
      {v.chart && !drawn && <HoldingBars quarters={v.quarters} keys={keys} />}
      {moves.length > 0 && (
        <p className="k-small">Since {v.quarters[0].quarter}: {moves.map((x, i) => <span key={x.k}>{i > 0 && " · "}{HOLDER_NAME[x.k]} <Signed value={x.d}>{`${x.d! > 0 ? "+" : x.d! < 0 ? "−" : ""}${Math.abs(x.d!).toFixed(2)} pts`}</Signed></span>)}</p>
      )}
      {/* LIVE11B: on a phone each quarter is a card of its groups' shares, not a 660px table scrolled sideways in a 322px card */}
      <DataTable label={`${symbol} shareholding by quarter`} rows={rows} rowKey={(q) => q.quarter} columns={columns} grid={!phone} stack={phone} />
      {v.move_note && <p className="k-note" data-testid="holding-move">{v.move_note}</p>}
      {v.pledge_note && <CardNote summary="About pledged shares"><p>{v.pledge_note}</p></CardNote>}
      {v.locked && <PlanNote plan={v.locked.plan}>{v.locked.message}</PlanNote>}
    </Card>
  );
}
