import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDate, IST } from "../../lib/format";
import { Card, CardHead, EmptyState, ErrorState, Skeleton, Stat, StatRow } from "../../components/kit";
import { ThemeRollupPanel } from "./ThemeRollupPanel";
import type { Switches } from "./engines";

type ThemeRef = { id: string; label: string; q: string; region: string };
type Month = { since: string; theme: number; company: number; compare: number };

/** admin209: how many theme decks, company decks and comparisons people opened or downloaded this month (GET /admin/decks): counts only. */
export function DecksMonth() {
  const [m, setM] = useState<Month | null>(null);
  const [bad, setBad] = useState(false);
  const load = useCallback(() => { setBad(false); api<Month>("/admin/decks").then(setM, () => setBad(true)); }, []);
  useEffect(() => { load(); }, [load]);
  return (
    <Card label="Decks this month" testId="decks-month">
      <CardHead title="Decks this month" info="Theme decks, company decks and comparisons people opened as a page or downloaded, all plans together, your own included. A person's deck counts once a month, whichever formats they take, so this is decks, not downloads. Decks bought one at a time are under Money." />
      {!m ? (bad ? <ErrorState title="The decks couldn't be counted" action={{ label: "Try again", onClick: load }} /> : <Skeleton label="Counting the decks" lines={2} />) : (
        <StatRow label="Decks this month">
          <Stat label="Theme decks" value={m.theme.toLocaleString("en-IN")} note={`since ${fmtDate(m.since, { tz: IST, year: false })}`} testId="decks-theme" />
          <Stat label="Company decks" value={m.company.toLocaleString("en-IN")} note="one company each" testId="decks-company" />
          <Stat label="Comparisons" value={m.compare.toLocaleString("en-IN")} note="two to four companies each" testId="decks-compare" />
        </StatRow>
      )}
    </Card>
  );
}

/** Admin → Decks and library → A theme's companies: a theme's roll-up of its companies' checks. It needs a built model, so the themes offered are the ones the engine
 * has built, from the switches' own read. */
export function RollupPage() {
  const { fail } = useApp();
  const [themes, setThemes] = useState<ThemeRef[] | null>(null);
  useEffect(() => {
    api<Switches>("/admin/theme-engine/modes").then((s) => setThemes(s.themes.map((t) => ({ id: `${t.region}:${t.theme_id}`, label: t.theme, q: t.theme, region: t.region }))))
      .catch((e) => { setThemes([]); fail(e); });
  }, [fail]);
  if (!themes) return <Card label="Loading the themes"><Skeleton label="Loading the themes" lines={3} /></Card>;
  return themes.length ? <ThemeRollupPanel themes={themes} /> : <Card label="Themes"><EmptyState title="No theme is built yet">A theme is listed here once its deck has been made.</EmptyState></Card>;
}
