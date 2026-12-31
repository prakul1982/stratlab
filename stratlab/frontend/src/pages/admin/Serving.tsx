import { useState, type ReactNode } from "react";
import { Info } from "../../components/ui";
import { Notice, Skeleton } from "../../components/kit";
import { Box, OpenBoxes, Tag, type OpenBox } from "../../components/kit/blocks";
import { FindBox, Pick } from "../../components/viz";

export type Worst = { name: string; region: string; served: string; grade?: string | null; known_issues: number };
const COUNT = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
const SAYS: Record<string, string> = { good: "Its newest build failed a check, so people still get the older copy.", none: "No build of it passes, so people are told it is not ready." };

/** What people get now, in a word: the newest build, an older copy, or nothing yet. */
export function ServedTag({ serve, mode }: { serve?: { served?: string } | null; mode: string }) {
  const now = serve?.served ?? (mode === "last_good" ? "good" : "");
  if (!now) return null;
  return <span><Tag tint={now === "new" ? "green" : now === "none" ? "grey" : "orange"}>{now === "new" ? "Newest" : now === "none" ? "Not ready" : "Older copy"}</Tag></span>;
}

/** How the decks of the themes, or of the companies, are served (30 Dec 2026, the approved picture 33): what needs a look first; every deck in one table with its market and a search; and
 * in boxes under it, the way back to the last good ones, what the checks found and what was changed. Both pages are drawn here, so they can't come to differ. */
export function Serving<R extends { region: string }>({ one, many, title, list, info, line, lineTestId, testId, ready, waiting, rows, nameOf, table, all, issues, changes, more = [] }: { one: string; many: string; title: string; /** the table's own name */ list: string; info: string;
  /** how all of them are served, in a line */ line: string; lineTestId: string; testId: string; ready: boolean; waiting: string; rows: R[]; nameOf: (r: R) => string; table: (rows: R[]) => ReactNode;
  /** the choice for every one of them, and the way back */ all: ReactNode; issues: { worst: Worst[]; table: ReactNode } | null; changes: { n: number; table: ReactNode }; more?: OpenBox[] }) {
  const [open, setOpen] = useState<string | null>(null), [market, setMarket] = useState("all"), [q, setQ] = useState("");
  if (!ready) return <Box title={list} testId={testId}><Skeleton label={waiting} lines={3} /></Box>;
  const worst = issues?.worst ?? [], held = worst.filter((w) => w.served !== "new"), look = held.length ? held : worst, markets = new Set(rows.map((r) => r.region));
  const shown = rows.filter((r) => (market === "all" || r.region === market) && nameOf(r).toLowerCase().includes(q.trim().toLowerCase()));
  const first = look[0], where = (r: string) => (r === "IN" ? "India" : r);
  return (
    <div className="adm-serving" data-testid={testId}>
      {first && (
        <Notice tone="warn" role="status" label={`${title}: what needs a look`} action={{ label: "See what failed", onClick: () => { setOpen("serving-found"); requestAnimationFrame(() => document.getElementById("adm-serving-more")?.scrollIntoView({ block: "center" })); } }}>
          <b>{look.length === 1 ? `One ${one} needs a look: ${first.name}, ${where(first.region)}.` : `${COUNT[look.length] ?? look.length} ${many} need a look: ${look.slice(0, 2).map((w) => `${w.name}, ${where(w.region)}`).join("; ")}${look.length > 2 ? ` and ${look.length - 2} more` : ""}.`}</b>{" "}
          {held.length ? (held.length === 1 ? SAYS[first.served] : "Their newest builds failed a check, so people still get an older copy or are told it is not ready.") : "People get the newest build, with known issues."}</Notice>)}
      <Box title={list} note={rows.length ? `${rows.length} made` : undefined} tools={<>
        {markets.size > 1 && <Pick label="Market" value={market} fallback="all" options={[{ value: "all", label: "Both" }, { value: "IN", label: "India" }, { value: "US", label: "US" }]} onChange={setMarket} />}
        {rows.length > 8 && <FindBox label={`Find a ${one}`} value={q} onChange={setQ} />}</>}>
        <p className="k-small"><span data-testid={lineTestId}>{line}</span> <Info label={`About ${title.toLowerCase()}`}>{info}</Info></p>
        {rows.length ? shown.length ? table(shown) : <p className="k-small k-muted">No {one} fits these choices.</p> : <p className="k-small k-muted">None is made yet. Each is listed here once its deck has been made.</p>}
      </Box>
      <div id="adm-serving-more"><OpenBoxes label={`More about ${title.toLowerCase()}`} open={open} onOpen={setOpen} boxes={[
        { id: "serving-back", icon: "upload", tint: "grey", name: "Go back to the last good ones", what: `If new ones look wrong, for one ${one} or all`, testId: `${testId}-back`, body: () => <><p className="k-small">For one {one}, press Roll back on its row above. For all of them at once:</p>{all}</> },
        { id: "serving-found", icon: "list", tint: "orange", name: "What the checks found", what: "Every one served with known issues, worst first", count: worst.length, testId: `${testId}-found`, body: () => (worst.length ? issues!.table : <p className="k-small k-muted">{issues ? `No ${one} is served with a known issue.` : "This list couldn't be read. Press Refresh to ask again."}</p>) },
        { id: "serving-changes", icon: "clock", tint: "blue", name: "What was changed here", what: "Who, when and why, newest first", count: changes.n, testId: `${testId}-changes`, body: () => (changes.n ? changes.table : <p className="k-small k-muted">Nothing has been changed here.</p>) },
        ...more]} /></div>
    </div>);
}
