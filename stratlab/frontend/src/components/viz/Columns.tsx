import "./columns.css";

export interface ColumnBar { id: string; name: string; value: number; text: string; title?: string }

/** A few columns either way from a line of nothing, each with its figure at its end and its name under it (Release 241). */
export function Columns({ bars, label, testId }: { bars: ColumnBar[]; label: string; testId?: string }) {
  const up = Math.max(0, ...bars.map((b) => b.value)), down = Math.max(0, ...bars.map((b) => -b.value)), span = up + down || 1, zero = up / span * 100;
  return (
    <ul className="viz-cols" aria-label={label} data-testid={testId}>
      {bars.map((b) => {
        const h = Math.abs(b.value) / span * 100, top = b.value > 0 ? zero - h : zero;
        return (
          <li key={b.id} title={b.title} data-id={b.id}>
            <span className="viz-cols-w"><i className="zero" style={{ top: `${zero}%` }} /><i className={b.value > 0 ? "up" : b.value < 0 ? "down" : "flat"} style={{ top: `${top}%`, height: `${h}%` }} />
              <b className={b.value > 0 ? "over" : "under"} style={{ top: `${b.value > 0 ? top : top + h}%` }}>{b.text}</b></span>
            <span className="viz-cols-n">{b.name}</span>
          </li>);
      })}
    </ul>
  );
}
