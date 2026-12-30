import { useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { Pick } from "../../components/viz";
import { useAdmin } from "./AdminContext";
import { attention } from "./attention";
import { IconSquare } from "../../components/kit/blocks";
import { find, GROUPS, groupLabel, pageOf, PAGES, pagesOf, placeAt, placePath, PLACES, type GroupId, type Hit } from "./places";

/** How many things need the owner in each group, and in all. */
export function useNeeds(): { all: number; by: Partial<Record<GroupId, number>> } {
  const { ov, reported, jobs } = useAdmin();
  return useMemo(() => {
    const items = attention(ov, reported, jobs), by: Partial<Record<GroupId, number>> = {};
    for (const x of items) { const p = placeAt(x.to.split("?")[0]), g = p && pageOf(p).group; if (g) by[g] = (by[g] ?? 0) + 1; }
    return { all: items.length, by };
  }, [ov, reported, jobs]);
}

/** "Find in Admin": the pages by name or by what they show, then the jobs and the sources. "/" puts the cursor in it from anywhere. */
function Search() {
  const { ov, jobs } = useAdmin();
  const [q, setQ] = useState(""), [at, setAt] = useState(0);
  const input = useRef<HTMLInputElement>(null), root = useRef<HTMLDivElement>(null);
  const go = useNavigate(), { key } = useLocation();
  const extra = useMemo<Hit[]>(() => [
    ...(jobs ?? []).map((j) => ({ key: `job:${j.id}`, label: j.name, where: "Job", to: `/admin/data/jobs?job=${j.id}` })),
    ...(ov?.server.sources ?? []).map((s) => ({ key: `source:${s.key}`, label: s.label, where: "Source", to: `/admin/data/sources?q=${encodeURIComponent(s.label)}` }))], [jobs, ov]);
  const hits = useMemo(() => find(q, extra).slice(0, 12), [q, extra]);
  useEffect(() => setQ(""), [key]);
  useEffect(() => setAt(0), [q]);
  useEffect(() => {
    const slash = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey || t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      e.preventDefault(); input.current?.focus();
    };
    const out = (e: Event) => { if (!root.current?.contains(e.target as Node)) setQ(""); };
    document.addEventListener("keydown", slash, true); document.addEventListener("pointerdown", out);      // before the site's own search, which leaves a key already taken
    return () => { document.removeEventListener("keydown", slash, true); document.removeEventListener("pointerdown", out); };
  }, []);
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { setQ(""); return; }
    if (!hits.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => (i + (e.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length); }
    if (e.key === "Enter") { e.preventDefault(); go(hits[at].to); }
  };
  return (
    <div className="adm-find" ref={root}>
      <label className="viz-find">
        <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></svg>
        <input ref={input} type="search" role="combobox" aria-label="Find in Admin" placeholder="Find in Admin" value={q} maxLength={40} autoComplete="off" aria-expanded={!!q} aria-controls="adm-hits"
          aria-activedescendant={q && hits.length ? `adm-hit-${at}` : undefined} onChange={(e) => setQ(e.target.value)} onKeyDown={keys} data-testid="admin-find" />
        <kbd aria-hidden="true">/</kbd>
      </label>
      {q.trim() && (
        <ul id="adm-hits" className="adm-hits" role="listbox" aria-label="Found in Admin">
          {hits.map((h, i) => <li key={h.key} id={`adm-hit-${i}`} role="option" aria-selected={i === at}><Link to={h.to} tabIndex={-1}><b>{h.label}</b><span>{h.where}</span></Link></li>)}
          {!hits.length && <li role="option" aria-selected="false" aria-disabled="true"><span className="adm-nohit">Nothing in Admin has that name.</span></li>}
        </ul>)}
    </div>
  );
}

/** The menu: the search box, Home, and the seven groups, each with its drawing. The group you are in stands in a box of its own with its pages; a group with something waiting
 * says how many. A phone has the groups as buttons and the pages of the group you are in as one drop-down. */
export function AdminMenu() {
  const { pathname } = useLocation(), go = useNavigate();
  const here = placeAt(pathname), page = here && pageOf(here), needs = useNeeds();
  const dot = (n: number | undefined) => (n ? <span className="adm-need" aria-label={`${n} need${n === 1 ? "s" : ""} attention`}>{n}</span> : null);
  const first = (g: GroupId) => `/admin/${pagesOf(g)[0].parts[0].at}`;
  return (
    <nav className="adm-menu" aria-label="Admin pages">
      <Search />
      <div className="adm-groups">
        <NavLink to="/admin" end className="adm-link"><IconSquare icon="home" tint="blue" size={34} /><span>Home</span>{!here ? null : dot(needs.all)}</NavLink>
        {GROUPS.map((g) => (
          <div key={g.id} className="adm-group" data-open={page?.group === g.id ? "" : undefined}>
            <Link to={first(g.id)} className="adm-link" aria-current={page?.group === g.id ? "true" : undefined}><IconSquare icon={g.icon} tint={g.tint} size={34} /><span>{g.label}</span>{dot(needs.by[g.id])}</Link>
            {page?.group === g.id && (
              <div className="adm-pages">{pagesOf(g.id).map((p) => <Link key={p.label} to={`/admin/${p.parts[0].at}`} className="adm-page" aria-current={p === page ? "page" : undefined}>{p.label}</Link>)}</div>)}
          </div>))}
      </div>
      <div className="adm-phone-pages">
        {page ? <Pick label={groupLabel(page.group)} value={page.parts[0].at} options={pagesOf(page.group).map((p) => ({ value: p.parts[0].at, label: p.label }))} onChange={(to) => go(`/admin/${to}`)} testId="admin-pages" />
          : <Pick label="Go to" value="/admin" options={[{ value: "/admin", label: "any page" }, ...PAGES.flatMap((x) => x.parts.map((t) => PLACES.find((p) => `${p.group}/${p.path}` === t.at)!).map((p) => ({ value: placePath(p), label: p.label, group: groupLabel(x.group) })))]} onChange={(to) => go(to)} testId="admin-pages" />}
      </div>
    </nav>
  );
}

/** Reads the server's status, the jobs and the reports again: on every page of Admin, at the end of its title. */
export function RefreshButton() {
  const { reload, loading } = useAdmin();
  return <button type="button" className="btn outline sm" disabled={loading} onClick={() => { void reload(); }}>{loading ? "Refreshing…" : "Refresh"}</button>;
}
