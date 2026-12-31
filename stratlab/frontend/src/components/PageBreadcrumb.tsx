import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Breadcrumb, usePhone } from "./kit";
import { MINE_HOME, MINE_NAME, type SpaceView } from "../lib/spaces";
import { NAV, groupPath, locate, locateGroup } from "../lib/nav";
import { usePins } from "../lib/pins";
import { knownName } from "../lib/title";
import { useAdminCrumb } from "../lib/adminCrumb";

/** The personal pages that are not in a space: "My space › Settings". Plans, Help and All features too, so every page of
 * the account menu has the same trail (DI-019: /plans and /help had none, /features said "StratLab › All features"). */
const PERSONAL: Record<string, string> = { "/account": "Account", "/settings": "Settings", "/assistant": "Connect an AI assistant", "/app": "Get the app", "/invite": "Invite friends",
  "/plans": "Plans", "/help": "Help", "/features": "All features" };
/** The menu entries My space's own menu links to (Shell's MINE_LINKS and MINE_GROUPS): opened from My space, their trail says so. */
const MINE_LINKED = ["/news"];
const MINE_ENTRIES = ["watch", "calendar"];

/** The breadcrumb for the page showing, drawn from the one map of pages (lib/nav.ts): "Space › Entry › Tab ▾" (IA-1), or
 * "Space › Page ▾" for an entry that is one page. On a laptop the tabs are the row beside it (HubTabs), so its menu is the
 * pin only; on a phone, where that row would push every title down (ui-lint R17), its menu lists the entry's tabs, as it
 * listed a group's pages before. The Calendar every space shares takes the space whose menu is showing. */
export function PageBreadcrumb({ mine = false, space: showing }: { mine?: boolean; space?: SpaceView }) {
  const { pathname, search } = useLocation();
  const pins = usePins();
  const phone = usePhone();
  const admin = useAdminCrumb();
  const [, again] = useState(0);
  useEffect(() => { const f = () => again((n) => n + 1); window.addEventListener("stratlab:company-name", f); return () => window.removeEventListener("stratlab:company-name", f); }, []);
  // LIVE20B-012: a company's page and its deep dive name the company, not the entry's "Look up a company": "Invest › Look up a company › Infosys",
  // and "… › Infosys › Deep dive"
  const co = /^\/research\/(IN|US)\/([^/]+?)(\/deep)?\/?$/i.exec(pathname);
  if (co) {
    const region = co[1].toUpperCase(), sym = decodeURIComponent(co[2]), name = knownName(region, sym) ?? sym.toUpperCase();
    const home = locate("/research");
    // a phone's row holds one line: "Invest › Infosys › Deep dive" (the longer trail broke onto a second line and pushed the title 43px down, ui-lint R17)
    const short = [{ label: NAV.invest.label, to: NAV.invest.home }, ...(co[3] ? [{ label: name, to: `/research/${region}/${co[2]}` }] : [])];
    const trail = phone ? short : [{ label: NAV.invest.label, to: NAV.invest.home }, ...(home ? [{ label: home.group.label, to: groupPath(home.space, home.group) }] : []), { label: "Look up a company", to: "/research" }, ...(co[3] ? [{ label: name, to: `/research/${region}/${co[2]}` }] : [])];
    return <Breadcrumb trail={trail} page={co[3] ? "Full analysis" : name} />;
  }
  // a company's chart is a page of the company: "Invest › Companies › Look up a company › Infosys › Chart" (picture 105); any other chart is Invest's
  const ch = /^\/chart\/([A-Z]+)\/([^/]+?)\/?$/i.exec(pathname);
  if (ch) {
    const region = ch[1].toUpperCase(), sym = decodeURIComponent(ch[2]).toUpperCase(), own = /^(IN|US)$/.test(region) && !sym.startsWith("^"), home = locate("/research"), start = { label: NAV.invest.label, to: NAV.invest.home };
    if (!own) return <Breadcrumb trail={[start]} page="Chart" />;
    const it = { label: knownName(region, sym) ?? sym, to: `/research/${region}/${ch[2]}` };
    return <Breadcrumb trail={phone ? [start, it] : [start, ...(home ? [{ label: home.group.label, to: groupPath(home.space, home.group) }] : []), { label: "Look up a company", to: "/research" }, it]} page="Chart" />;
  }
  // a theme that is open is a page of Themes: "Invest › Themes › Private banks" (the approved page, 30 Dec 2026)
  const theme = pathname === "/research/themes" ? new URLSearchParams(search).get("q")?.trim() : "";
  if (theme) return <Breadcrumb trail={[{ label: NAV.invest.label, to: NAV.invest.home }, { label: "Themes", to: "/research/themes" }]} page={theme} />;
  if (pathname === MINE_HOME) return <Breadcrumb trail={[{ label: MINE_NAME, to: MINE_HOME }]} />;
  // every space's home starts the same way as My space: its one-word name (R1-028)
  const home = (Object.keys(NAV) as (keyof typeof NAV)[]).find((k) => NAV[k].home === pathname);
  if (home) return <Breadcrumb trail={[{ label: NAV[home].label, to: NAV[home].home }]} />;
  // a page of Admin says its group and its name (30 Dec 2026, picture 33): "Admin › Decks and library › Themes"; a phone's row holds the last two
  if (pathname.startsWith("/admin/") && admin) return <Breadcrumb trail={[{ label: "Admin", to: "/admin" }, ...(phone ? [] : [{ label: admin.group, to: admin.to }])]} page={admin.page} />;
  if (pathname === "/admin" || pathname.startsWith("/admin/")) return <Breadcrumb trail={[{ label: MINE_NAME, to: MINE_HOME }]} page="Admin" />;
  if (PERSONAL[pathname]) return <Breadcrumb trail={[{ label: MINE_NAME, to: MINE_HOME }]} page={PERSONAL[pathname]} />;
  const g = locateGroup(pathname);
  // on a phone the row of the space's entries (HubTabs, GroupTabs) is this name's menu, as a page's tabs are
  if (g) return <Breadcrumb trail={[{ label: NAV[g.space].label, to: NAV[g.space].home }]} page={g.group.label} siblings={phone && !g.group.fixed ? NAV[g.space].groups.map((x) => ({ to: groupPath(g.space, x), label: x.label, current: x.id === g.group.id })) : []} />;
  const at = locate(pathname);
  if (!at) return null;
  const { group, page } = at;
  const pin = { pinned: pins.has(page.to), onTogglePin: () => pins.toggle(page.to) };
  // the Calendar is one page whatever filter it is on (cal94: its old addresses are two of its filters): "Trade › Calendar"
  const one = group.pages.length === 1 || !!group.fixed;
  const label = group.fixed ? group.label : page.label;
  const tabs = !one && phone ? group.pages.map((p) => ({ to: p.to, label: p.label, current: p.to === page.to })) : [];
  // opened from My space's own menu (Briefs, Watchlist, Calendar), the trail is My space's, as the menu beside it is
  // (DI-017: Briefs showed My space in the menu and "Invest › Company news" above the page)
  if (mine && (MINE_LINKED.includes(page.to) || MINE_ENTRIES.includes(group.id)))
    return <Breadcrumb trail={[{ label: MINE_NAME, to: MINE_HOME }, ...(one || MINE_LINKED.includes(page.to) ? [] : [{ label: group.label, to: group.pages[0].to }])]} page={label} siblings={tabs} {...pin} />;
  const space = group.start && showing && showing !== "mine" ? showing : at.space;
  return (
    <Breadcrumb
      trail={[{ label: NAV[space].label, to: NAV[space].home }, ...(one ? [] : [{ label: group.label, to: groupPath(space, group) }])]}
      page={label} siblings={tabs} {...pin}
    />
  );
}
