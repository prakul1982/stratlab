import { useState } from "react";
import { companyDeckLock } from "../../lib/account";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { deckPath, deckTitle } from "../../lib/compareDeck";
import { deckFileName } from "../../lib/deckName";
import { DeckNotReady, deckWhenReady } from "../../lib/deckReady";
import { download } from "../../lib/share";

/** The comparison as a file, a PDF or a PowerPoint: made by the server from each company's own figures, saved when it is ready. One way for the deck's page and the two-company page. */
export function useDeckFile(region: "IN" | "US", syms: string[]) {
  const { me, refreshMe } = useApp();
  const [making, setMaking] = useState<"pdf" | "pptx" | null>(null), [note, setNote] = useState<string | null>(null);
  const locked = !(me?.plan_info?.deck_kinds ?? ["company", "theme"]).includes("company");
  const file = async (format: "pdf" | "pptx") => {
    if (locked) { setNote(companyDeckLock()); return; }
    setMaking(format); setNote(null);
    try {
      const blob = await deckWhenReady(() => api<Response>(deckPath(region, syms, format), { raw: true }),
        { onWait: () => setNote("Preparing the comparison: building each company's figures from its filings") });
      download(blob, deckFileName(deckTitle(syms), format));
      setNote(null);
      void refreshMe();
    } catch (e) {
      setNote(e instanceof DeckNotReady ? "The comparison is still being prepared from the companies' filings. Try again in a few minutes."
        : (e as Error)?.message || "The deck could not be made just now. Try again in a minute.");
    } finally { setMaking(null); }
  };
  return { making, note, setNote, locked, file };
}
