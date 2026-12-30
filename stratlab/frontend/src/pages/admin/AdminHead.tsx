import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { BoxRow } from "../../components/kit/blocks";
import { CalmHead } from "../../components/viz";
import { RefreshButton } from "./AdminMenu";
import { pageOf, placeAt } from "./places";

/** The top of every page of Admin (30 Dec 2026, the approved picture 33): the page's name and Refresh; on a page made of several, a box for each of them, the open one lit; then
 * the open one's own name, what it is for and its own buttons. A page that is one thing has its name and words alone. `lede` is what the page found, when it says that itself. */
export function AdminHead({ lede, children }: { lede?: ReactNode; children?: ReactNode }) {
  const { pathname } = useLocation(), here = placeAt(pathname);
  if (!here) return null;
  const page = pageOf(here), at = `${here.group}/${here.path}`, words = lede ?? here.lede;
  if (page.parts.length === 1) return <CalmHead title={here.label} lede={words}>{children}<RefreshButton /></CalmHead>;
  return (
    <>
      <CalmHead title={page.label} lede={page.lede}><RefreshButton /></CalmHead>
      <nav className="adm-parts" aria-label={`${page.label}: its parts`} data-n={page.parts.length}>
        <ul>{page.parts.map((t) => <li key={t.at} aria-current={t.at === at ? "page" : undefined}><BoxRow icon={t.icon} tint={t.tint} name={t.name} to={`/admin/${t.at}`} on={t.at === at}>{t.what}</BoxRow></li>)}</ul>
      </nav>
      <div className="adm-part-head"><div><h2>{here.label}</h2><p>{words}</p></div>{children && <div className="adm-part-acts">{children}</div>}</div>
    </>);
}
