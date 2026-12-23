import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";
import { fmtDate, IST } from "../../lib/format";
import { Card, CardHead, ErrorState, Skeleton, Stat, StatRow } from "../../components/kit";
import { AskDeckPanel } from "./AskDeckPanel";
import { CompanyDeckPanel } from "./CompanyDeckPanel";
import { EngineSwitchPanel } from "./EngineSwitchPanel";
import { ThemeRollupPanel } from "./ThemeRollupPanel";
import type { Switches } from "./engines";

type ThemeRef = { id: string; label: string; q: string; region: string };
type Month = { since: string; theme: number; company: number; compare: number };

/** admin209: how many theme decks, company decks and comparisons people opened or downloaded this month (GET /admin/decks): counts only. */
function DecksMonth() {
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

/** Admin → Decks and engines (admin209; was the second half of Library): the decks people opened, how the theme engine serves each theme and
 * the company engine each company's deck, with the owner's switches, grades, known issues and rollback; Ask this analysis; and a kept
 * theme's roll-up of its companies' checks. A panel about decks or the engines goes here: one more card below. */
export function EnginesSection() {
  const [themes, setThemes] = useState<ThemeRef[]>([]);
  // the themes the engine has built, from the switches' read: the roll-up needs a built engine model, so these are the ones it can read
  const onLoad = useCallback((s: Switches) => {
    setThemes(s.themes.map((t) => ({ id: `${t.region}:${t.theme_id}`, label: t.theme, q: t.theme, region: t.region })));
  }, []);
  return (
    <>
      <DecksMonth />
      <EngineSwitchPanel onLoad={onLoad} />
      <CompanyDeckPanel />
      <AskDeckPanel />
      {themes.length > 0 && <ThemeRollupPanel themes={themes} />}
    </>
  );
}
