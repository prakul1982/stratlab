import { useCallback, useState } from "react";
import { CompanyDeckPanel } from "./CompanyDeckPanel";
import { EngineSwitchPanel } from "./EngineSwitchPanel";
import { ThemeRollupPanel } from "./ThemeRollupPanel";
import type { Switches } from "./engines";

type ThemeRef = { id: string; label: string; q: string; region: string };

/** Admin → Decks and engines (admin209; was the second half of Library): how the theme engine serves each theme and the company engine
 * each company's deck, with the owner's switches, grades, known issues and rollback; and a kept theme's roll-up of its companies' checks.
 * A panel about decks or the engines goes here: one more card below. */
export function EnginesSection() {
  const [themes, setThemes] = useState<ThemeRef[]>([]);
  // the themes the engine has built, from the switches' read: the roll-up needs a built engine model, so these are the ones it can read
  const onLoad = useCallback((s: Switches) => {
    setThemes(s.themes.map((t) => ({ id: `${t.region}:${t.theme_id}`, label: t.theme, q: t.theme, region: t.region })));
  }, []);
  return (
    <>
      <EngineSwitchPanel onLoad={onLoad} />
      <CompanyDeckPanel />
      {themes.length > 0 && <ThemeRollupPanel themes={themes} />}
    </>
  );
}
