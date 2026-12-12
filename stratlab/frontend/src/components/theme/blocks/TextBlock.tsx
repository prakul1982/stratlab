import { listLines, paragraphs, type Block } from "../docspec";
import { Spans } from "./Spans";

/** Paragraphs of the server's words, each a list of spans. */
export function TextBlock({ block, region }: { block: Block; region?: string }) {
  return <>{paragraphs(block).map((p, i) => <p key={i} className="k-small"><Spans spans={p} region={region} /></p>)}</>;
}

/** A block the page has no richer reading of: its rows as lines. */
export function ListBlock({ block }: { block: Block }) {
  const lines = listLines(block);
  if (lines.length === 0) return null;
  return <ul className="te-list k-small">{lines.map((t, i) => <li key={i}>{t}</li>)}</ul>;
}
