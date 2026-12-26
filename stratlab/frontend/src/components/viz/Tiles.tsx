import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import "./tiles.css";

export interface Tile { id: string; name: string; /** a line under the name */ sub: ReactNode; /** what the figure is made of */ line?: ReactNode; figure: ReactNode; onOpen?: () => void; /** the page it opens, in place of onOpen */ to?: string }

/** The few names worth reading first under a picture: a name, what it is, the figure in the site's own numerals. Four across a computer, two across a phone; a press
 * opens that name's own view. Every tile of a row keeps its lines level, however long a name is. */
export function Tiles({ tiles, testId }: { tiles: Tile[]; testId?: string }) {
  const words = (t: Tile) => <><b>{t.name}</b><span>{t.sub}</span>{t.line && <span>{t.line}</span>}<b className="viz-tile-g">{t.figure}</b></>;
  return (
    <ul className="viz-tiles" data-n={tiles.length} data-testid={testId}>{tiles.map((t) => (
      <li key={t.id} data-id={t.id}>{t.to ? <Link to={t.to}>{words(t)}</Link> : <button type="button" onClick={t.onOpen}>{words(t)}</button>}</li>))}
    </ul>
  );
}
