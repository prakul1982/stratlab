import type { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { boxOf, openIds, picked } from "../../lib/behind";
import { usePersisted } from "../../lib/persist";
import { bizFor, type Business, type Dive } from "../../lib/theme";
import { partShares } from "../../lib/themeCard";
import { amount, emptyLayerLines } from "../../lib/themeFormat";
import { partBoxId } from "../../lib/themePage";
import { Box, OpenBoxes, sharesOf, shareText, SplitBar, type OpenBox } from "../kit/blocks";
import { themeIcon } from "../../lib/themeBoxes";
import { LayerCard } from "../ThemeDive";
import { DocSpecView } from "./DocSpecView";
import type { DocSection } from "./docspec";
import "./theme.css";

/** What the theme is made of: each part's share of its market value in one bar, and a box a part that opens on the deck's own section about it (or, where the deck has none, on the
 * part's own table). A part with companies but no market value has a box too; one with none is named in a line. `PAGE`: the box opened is in the address with the page's others. */
export function ThemeMade({ page, dive, sections, biz }: { page: string; dive: Dive; /** each part's section of the deck */ sections: Map<string, DocSection | null>; biz: Business | null }) {
  const [params, setParams] = useSearchParams(), [kept, setKept] = usePersisted<string>(`stratlab.open.${page}`, ""), open = openIds(params.get("open"), kept), every = open.has("all");
  const parts = partShares(dive).filter((p) => p.listed > 0), total = dive.sections?.size?.total_cap, ids = parts.map((p) => partBoxId(p.id)), none = emptyLayerLines(dive.layers);
  if (!parts.length && !none.length) return null;
  const write = (id: string | null) => { const next = picked(open, id, ids); setKept(next); setParams((p) => { const q = new URLSearchParams(p); if (next) q.set("open", next); else q.delete("open"); return q; }, { replace: true, preventScrollReset: true }); };
  const inside = (name: string): ReactNode => {
    const s = sections.get(name), i = dive.layers.findIndex((l) => l.layer === name), layer = dive.layers[i];
    return s && dive.docspec_web ? <DocSpecView key={s.id} spec={dive.docspec_web} scenes={dive.scenes} region={dive.region} only={s.id} /> : <LayerCard layer={layer} i={i} region={dive.region} business={bizFor(biz, layer)} />;
  };
  const shares = parts.filter((p) => p.value > 0), pc = sharesOf(shares.map((p) => p.value)), said = new Map(shares.map((p, i) => [p.id, shareText(pc[i], p.value)]));
  const boxes: OpenBox[] = parts.map((p) => ({ id: partBoxId(p.id), name: p.name, icon: themeIcon(p.name), tint: p.tint, body: () => inside(p.name), testId: "theme-part",
    what: `${p.count || p.listed} ${(p.count || p.listed) === 1 ? "company" : "companies"}${said.has(p.id) ? `, ${said.get(p.id)} of the value` : ""}` }));
  return (
    <Box title="What it's made of" testId="theme-made-of" note={total && shares.length > 1 ? `Share of its ${amount(total, dive.region)} market value. Press a part to open it` : "Press a part to open it"}>
      <div className="theme-made">
        {shares.length > 1 && <SplitBar label="Share of its market value" parts={shares.map((p) => ({ id: p.id, name: p.name, value: p.value, tint: p.tint }))} />}
        {every ? parts.map((p) => <section key={p.id} id={partBoxId(p.id)} className="theme-section" aria-label={p.name} data-open="" data-testid="theme-part">{inside(p.name)}</section>)
          : <OpenBoxes label="The parts of the theme" boxes={boxes} open={boxOf(open, ids) ?? null} onOpen={write} />}
        {none.map((t) => <p key={t} className="k-note" data-testid="layers-empty">{t}</p>)}
      </div>
    </Box>);
}
