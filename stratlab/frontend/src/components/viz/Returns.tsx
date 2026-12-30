import { fmtDate, pct, signCls } from "../../lib/format";
import type { ReturnRow } from "../../lib/viz";

/** A share's returns, a row a period, held in place while they are read. */
export function Returns({ rows, waiting, from }: { rows: ReturnRow[]; waiting?: boolean; /** the share's first candle, said on a row older than it */ from?: string | null }) {
  return (
    <table className="viz-returns" aria-label="Share price returns" data-testid="returns" aria-busy={waiting || undefined}>
      <tbody>
        {rows.map((r) => (
          <tr key={r.period} title={r.since ? `From the close of ${fmtDate(r.since)}` : undefined}>
            <th scope="row">{r.label}</th>
            <td className={signCls(r.value)}>{waiting ? <span className="viz-dash" aria-hidden="true" /> : r.value == null
              ? <span className="k-muted" title={from ? `Its prices start on ${fmtDate(from)}` : undefined}>Not listed yet</span> : pct(r.value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** A set's middle returns beside its index's, a row a period. */
export function ReturnsBeside({ rows, a, b, label, at, onPick }: { rows: { id: string; label: string; a: number | null; b: number | null }[]; a: string; b: string; label: string; /** the period the picture beside it draws */ at?: string; /** a press on a row draws that period */ onPick?: (id: string) => void }) {
  return (
    <table className="viz-returns two" data-pick={onPick ? "" : undefined} aria-label={label} data-testid="returns-beside">
      <thead><tr><td /><th scope="col">{a}</th><th scope="col">{b}</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.id}><th scope="row">{onPick ? <button type="button" aria-pressed={r.id === at} onClick={() => onPick(r.id)}>{r.label}</button> : r.label}</th><td className={signCls(r.a)}>{pct(r.a)}</td><td className={signCls(r.b)}>{pct(r.b)}</td></tr>)}</tbody>
    </table>
  );
}
