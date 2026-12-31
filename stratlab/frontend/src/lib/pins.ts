import { useApp } from "./app";
import { pageAt, type Located } from "./nav";
import { usePersisted } from "./persist";
import { PINS_KEY, pinsOf, withPin } from "./pinList";

const NONE: string[] = [];

/** The pages the person pinned to Mine's sidebar, in the order they pinned them, on their account: they were kept in the browser alone, so
 * a second device had none and signing out lost them. This device's copy only shows them until the account answers. Pins naming a page that
 * no longer exists are dropped. */
export function usePins() {
  const { me, savePrefs } = useApp();
  const [kept, setKept] = usePersisted<string[]>(PINS_KEY, NONE);
  const raw = pinsOf(me?.prefs?.pins, kept);
  const pins: Located[] = raw.map((to) => pageAt(to)).filter((l): l is Located => !!l);
  const has = (to: string) => pins.some((l) => l.page.to === to);
  const toggle = (to: string) => {
    const next = withPin(raw, to);
    setKept(next);
    if (me) void savePrefs({ pins: next });
  };
  return { pins, has, toggle };
}
