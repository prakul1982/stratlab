import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useKept } from "../../lib/kept";
import { Link } from "react-router-dom";
import { bigMoney, pct, price } from "../../lib/format";
import type { Tile } from "../../lib/heatmap";
import { OWN, periodNames } from "../../lib/periods";
import { tileSector } from "../../lib/tiles";
import { DataTable, Signed, usePhone, type Column } from "../kit";
import type { BehindRow } from "./Behind";
import { BehindPart } from "./BehindPart";
import { Pick } from "./FilterBar";
import { PickMany } from "./PickMany";

/** The companies a picture draws, as its table (Release 241): the same rows its filters leave, sorted by any column, with the columns the reader picks, drawn as
 * the block is scrolled, and a CSV of all of them. By the calm rule it is under the picture of "The figures behind it": this gives the row, with the CSV as the open table stands. */

const SHOWN = ["sec", "px", "d0", "d1", "d2", "d3", "d5", "vx", "cap"];
type Col = Column<Tile> & { get: (t: Tile) => number | string | null };

export function useCompaniesRow({ id = "companies", testId, title, name, tiles, market, unit, cols, onCols, info, note, index, first, names = periodNames("") }: { id?: string; testId?: string; title: string; /** the CSV's name */ name: string; /** null: not read yet, so no row */ tiles: Tile[] | null; market: "IN" | "US"; /** the market values' unit */ unit: string;
  /** the columns picked, "" for the usual ones */ cols: string; onCols: (v: string) => void; info?: string; note?: ReactNode; /** the periods each row carries, by name: the six, and the reader's own when one is typed */ names?: string[]; /** the index's moves over them, for the columns against it */ index?: (number | null)[] | null;
  /** the column it opens sorted by */ first?: string }): BehindRow | null {
  const phone = usePhone(), step = phone ? 40 : 120, ccy = market === "IN" ? "INR" : "USD", one = market === "IN" ? 1e7 : 1e6;
  const change = (i: number): Col => ({ key: `d${i}`, header: names[i], numeric: true, brief: `d${i}` === (first ?? "d0"), cell: (t) => <Signed value={t.r[i]} fmt={(x) => pct(x, i ? 1 : 2)} />, get: (t) => t.r[i], csv: (t) => t.r[i], csvHeader: `${names[i]} (%)` });
  const vs = (i: number): Col => { const get = (t: Tile) => (t.r[i] == null || index?.[i] == null ? null : Math.round((t.r[i]! - index[i]!) * 100) / 100);
    return { key: `v${i}`, header: `${names[i]} against the index`, numeric: true, cell: (t) => <Signed value={get(t)} fmt={(x) => pct(x, 1).replace("%", " pts")} />, get, csv: get, csvHeader: `${names[i]} against the index (pts)` }; };
  const all: Col[] = [
    { key: "sec", header: "Sector", wrap: true, phone: false, cell: tileSector, get: tileSector, csv: tileSector },
    { key: "ind", header: "Industry", wrap: true, phone: false, cell: (t) => t.ind ?? "–", get: (t) => t.ind, csv: (t) => t.ind },
    { key: "px", header: "Price", numeric: true, cell: (t) => (t.px == null ? "–" : price(t.px, ccy)), get: (t) => t.px, csv: (t) => t.px, csvHeader: `Price (${ccy})` },
    ...names.map((_, i) => change(i)), ...(index ? [vs(1), vs(2), vs(5), ...(names[OWN] ? [vs(OWN)] : [])] : []),
    { key: "vx", header: "Volume vs average", numeric: true, cell: (t) => (t.vx == null ? "–" : `${t.vx.toFixed(1)}×`), get: (t) => t.vx, csv: (t) => t.vx, csvHeader: "Volume vs 20-session average (×)" },
    { key: "tv", header: "Value traded", numeric: true, cell: (t) => (t.tv == null ? "–" : bigMoney(t.tv, ccy)), get: (t) => t.tv, csv: (t) => t.tv, csvHeader: `Value traded (${ccy})` },
    { key: "cap", header: "Market value", numeric: true, cell: (t) => (t.cap == null ? "–" : bigMoney(t.cap * one, ccy)), get: (t) => t.cap, csv: (t) => t.cap, csvHeader: `Market value (${unit})` },
  ];
  const on = all.filter((c) => (cols ? cols.split(".") : SHOWN).includes(c.key) || (c.key === `d${OWN}` && first === c.key)).map((c) => c.key);         // the period typed is always in it
  const columns: Col[] = [
    { key: "n", header: "Company", rowHeader: true, wrap: true, cell: (t) => <Link className="link" to={`/research/${market}/${encodeURIComponent(t.s)}`}><b>{t.s}</b>{t.n && t.n.replace(/\s/g, "").toUpperCase() !== t.s.toUpperCase() && <span className="k-sub-line k-muted">{t.n}</span>}</Link>, get: (t) => t.s, csv: (t) => t.n } as Col,
    { key: "sym", header: "Symbol", csvOnly: true, cell: (t) => t.s, get: (t) => t.s, csv: (t) => t.s } as Col,
    ...all.filter((c) => on.includes(c.key)),
  ].map((c) => ({ ...c, sortable: true }));
  const [sort, setSort] = useKept<{ key: string; desc: boolean } | null>("sort companies", null);
  const by = sort && columns.some((c) => c.key === sort.key) ? sort : { key: first && on.includes(first) ? first : "cap", desc: true };
  const rows = useMemo(() => {
    const get = (columns.find((c) => c.key === by.key) ?? all[all.length - 1]).get;
    return [...(tiles ?? [])].sort((a, b) => { const x = get(a), y = get(b); if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1; return (by.desc ? -1 : 1) * (typeof x === "string" ? x.localeCompare(String(y)) : x - (y as number)); });
  }, [tiles, by.key, by.desc]); // eslint-disable-line react-hooks/exhaustive-deps
  const [drawn, setDrawn] = useState(step);
  useEffect(() => setDrawn(step), [rows, step]);
  const picks = <PickMany whole label="Columns" options={all.map((c) => ({ value: c.key, label: String(c.header) }))} on={on} onChange={(k) => onCols(k.join("."))} testId="co-cols" />;
  if (!tiles) return null;
  return { id, testId, name: title, count: rows.length, what: "price, move over each period, volume and market value; sorted by any column", csv: { name, label: title, columns, rows },
    body: () => (
      <BehindPart label={title} info={info} tools={phone ? undefined : picks}>
        {note}
        {phone && rows.length > 0 && <div className="viz-filters"><Pick label="Sort by" value={`${by.key}:${by.desc ? "d" : "a"}`} onChange={(x) => { const [key, d] = x.split(":"); setSort({ key, desc: d === "d" }); }}
          options={columns.filter((c) => !c.csvOnly).flatMap((c) => [true, false].map((d) => ({ value: `${c.key}:${d ? "d" : "a"}`, label: `${c.header}, ${c.numeric ? (d ? "high to low" : "low to high") : d ? "Z to A" : "A to Z"}` })))} />{picks}</div>}
        <DataTable label={title} columns={columns} rows={rows.slice(0, drawn)} rowKey={(t) => t.s} stack compact empty="No company matches these filters."
          sort={{ key: by.key, desc: by.desc, onSort: (key) => setSort(by.key === key ? { key, desc: !by.desc } : { key, desc: !!columns.find((c) => c.key === key)?.numeric }) }}
          more={rows.length > step ? { total: rows.length, load: () => setDrawn((n) => n + step), noun: "companies" } : undefined} />
      </BehindPart>) };
}
