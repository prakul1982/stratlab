import { tiles, type Block } from "../docspec";

/** KPI tiles: a label, the server's display value (with its model id) and a line under it. */
export function TilesBlock({ block }: { block: Block }) {
  const ts = tiles(block);
  if (ts.length === 0) return null;
  return (
    <ul className="te-tiles" aria-label={block.title || "Key figures"}>
      {ts.map((t, i) => (
        <li key={`${t.label}-${i}`} className="te-tile">
          <span className="te-tile-label">{t.label}</span>
          {/* web205 (ui-lint R10 on a narrow tile: "Not applicable" at the figure's size ran into its neighbour): a value in words, not a
              figure, wraps at the label's weight */}
          <span className={`te-tile-value te-num${/\d/.test(String(t.value ?? "")) ? "" : " is-words"}`} data-ref={t.ref}>{t.value}</span>
          {t.sub && <span className="te-tile-sub">{t.sub}</span>}
        </li>
      ))}
    </ul>
  );
}
