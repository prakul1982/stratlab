import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { SwitchBox } from "./Switch";

type Prefs = { tips: boolean; email: string | null };

/** Settings → Notifications → What to send: tips and reminders (a welcome, trial and offer reminders, what's new)
 *  can be turned off; receipts always go. Saves on each change. */
export function TipsSwitch() {
  const { notify, fail } = useApp();
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api<Prefs>("/me/emails").then((p) => { if (live && p && typeof p.tips === "boolean") setPrefs(p); }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  if (!prefs) return null;

  const set = async (tips: boolean) => {
    const before = prefs;
    setPrefs({ ...prefs, tips });
    setBusy(true);
    try {
      const p = await api<Prefs>("/me/emails", { method: "PUT", body: { tips } });
      if (p && typeof p.tips === "boolean") setPrefs(p);
      notify(tips ? "Tips and reminders are on." : "Tips and reminders are off. Receipts still come.");
    } catch (e) { setPrefs(before); fail(e); } finally { setBusy(false); }
  };

  return <SwitchBox name="Tips and reminders" line={<>Each comes once{prefs.email ? <>, to <b>{prefs.email}</b></> : ""}</>} icon="mail" tint="gold" on={prefs.tips} disabled={busy} onChange={(on) => void set(on)} />;
}
