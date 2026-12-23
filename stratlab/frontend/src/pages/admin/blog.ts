/* Admin → Data and jobs → Blog: the types the panel reads and how the research run is told. No React here, so the unit tests read it as it is. */
import { ago } from "../../lib/format";

/** One post as the list gives it (no words): `published` false is hidden by an admin; `indexable` false is a day with too little to say. */
export type BlogPost = { slug: string; kind: "brief" | "research"; market: string | null; title: string; summary: string; published_at: string; updated_at: string;
  indexable: boolean; published: boolean;
  /** a theme post whose figures were worked out under older theme rules (brought up to date at the theme's next read), and a published post
   * the public site answers "not found" for (a theme post with no layers to chart); older servers send neither */
  stale_figures?: boolean; not_shown?: boolean };
export type BlogRun = { at?: string; made?: { post: string; slug: string | null; result: string }[]; problems?: string[] };
export type Blog = { posts: BlogPost[]; run: BlogRun; running: boolean; site: string; /** the daily tidy-up in a line (R210; older servers don't send it) */ tidy?: string; counts: { posts: number; shown: number; hidden: number; not_indexed: number } };

const RESULT: Record<string, string> = { new: "written", updated: "updated", same: "unchanged", "nothing to say": "not enough data" };

/** The last research run in a line: when, what each post came to, and any problem (a post the data was too thin for is said, not hidden). */
export const runLine = (r: BlogRun): string => {
  if (!r.at) return "The research posts have not been written yet.";
  // the same post and result once, with how many (admin90: twenty theme posts read "theme unchanged, theme unchanged, ..." over six lines)
  const seen = new Map<string, number>();
  for (const m of r.made ?? []) { const k = `${m.post} ${RESULT[m.result] ?? m.result}`; seen.set(k, (seen.get(k) ?? 0) + 1); }
  const done = [...seen].map(([k, n]) => (n > 1 ? `${k} (${n} posts)` : k)).join(", ");
  const bad = r.problems?.length ? ` ${r.problems.length === 1 ? "A problem" : `${r.problems.length} problems`}: ${r.problems.join("; ")}` : "";
  return `Research last written ${ago(r.at)}${done ? `: ${done}.` : "."}${bad}`;
};

/** Where a post is a market brief or research, and for which market, in words. */
export const postKind = (p: Pick<BlogPost, "kind" | "market">): string =>
  p.kind === "brief" ? `Market brief${p.market ? ` · ${p.market === "IN" ? "India" : "US"}` : ""}` : "Research";
