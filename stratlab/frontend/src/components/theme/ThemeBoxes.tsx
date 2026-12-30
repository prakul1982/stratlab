import type { ReactNode } from "react";
import { fmtDate, pct, signCls } from "../../lib/format";
import { showPicks, showThemes, sortThemes, THEME_SORTS, themeIcon, yearScale, type ThemeRow } from "../../lib/themeBoxes";
import { useViewState } from "../../lib/viewState";
import { ErrorState, Skeleton } from "../kit";
import { Box, BoxRow, EmptyBox, type IconName, type Tint } from "../kit/blocks";
import { EvenGrid } from "../invest/EvenGrid";
import { Pick, VsBar } from "../viz";
import "./themeBoxes.css";

const VIEW = { sort: "name", show: "all" };
/** Every ready theme of the market as a box: its name, its companies and what its middle company did over a year, on one scale. A press opens the theme. */
export function ThemeBoxes({ rows, day, typed, failed, onPick, onAgain }: { rows: ThemeRow[] | null; /** the day of the closes the bars are worked out from */ day: string | null; typed: string; failed: boolean; onPick: (full: string) => void; onAgain: () => void }) {
  const { view, set } = useViewState("theme-boxes", VIEW, { sort: THEME_SORTS.map((s) => s.value), show: ["all", "up", "down"] });
  const all = rows ?? [], shown = sortThemes(showThemes(all, view.show), view.sort), most = yearScale(all), moved = all.some((r) => r.year != null);
  if (failed) return <ErrorState title="The ready themes couldn't be loaded" action={{ label: "Try again", onClick: onAgain }}>Mapping a theme by its name still works.</ErrorState>;
  const said = `${typed ? `${all.length} ${all.length === 1 ? "matches" : "match"} “${typed}”` : `${all.length} ${all.length === 1 ? "theme" : "themes"}`}${moved ? `; the bar is what the middle company's share did over a year${day ? `, to ${fmtDate(day)}` : ""}` : ""}`;
  return (
    <Box title="Ready to open" note={rows ? said : "Loading the themes"} testId="theme-already"
      tools={all.length > 5 ? <><Pick label="Sort" value={view.sort} options={THEME_SORTS} fallback={VIEW.sort} onChange={(sort) => set({ sort })} /><Pick label="Show" value={view.show} options={showPicks(all)} fallback={VIEW.show} onChange={(show) => set({ show })} /></> : undefined}>
      {!rows ? <div className="theme-wait"><Skeleton label="Loading the ready themes" lines={8} onRetry={onAgain} /></div>
        : !shown.length ? <EmptyBox icon="layers" name={typed ? "No ready theme has that name" : all.length ? "No theme here moved that way" : "No theme is ready yet"}>{typed ? "Press Map it to have this one read: its companies, its parts and their numbers." : !all.length ? "Type an industry and press Map it to have it read: its companies, its parts and their numbers." : "Choose All under Show to see every theme."}</EmptyBox>
          : <div className="theme-grid"><EvenGrid cols={5} label="Ready themes">{shown.map((r) => (
            <BoxRow key={r.q} icon={themeIcon(r.name)} tint="green" name={r.full === r.name ? r.name : <><span aria-hidden="true">{r.name}</span><span className="sr-only">{`${r.name}, ${r.full}`}</span></>} onOpen={() => onPick(r.full)} testId="theme-open"
              below={r.year == null ? undefined : <span className="theme-year"><VsBar value={r.year} against={0} lo={-most} hi={most} /><b className={signCls(r.year, pct(r.year, 0))}>{pct(r.year, 0)}</b></span>}>
              {r.companies != null ? `${r.companies.toLocaleString("en-IN")} ${r.companies === 1 ? "company" : "companies"}` : null}</BoxRow>))}</EvenGrid></div>}
    </Box>);
}

const GET: [string, string, IconName, Tint][] = [["Its parts", "Who does what, from raw material to the customer", "layers", "blue"], ["Its numbers", "The middle company, and where the money is made", "compass", "purple"], ["Its slides", "An analysis and an industry guide, as files", "doc", "orange"]];
/** What a theme's page holds, for somebody who has not opened one. */
export const ThemeHolds = (): ReactNode => <Box title="What you get in every theme" testId="theme-holds"><EvenGrid cols={3} label="What you get in every theme">{GET.map(([name, what, icon, tint]) => <BoxRow key={name} icon={icon} tint={tint} name={name}>{what}</BoxRow>)}</EvenGrid></Box>;
