import { useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { deckFileName } from "../lib/deckName";
import { deckWhenReady, DeckNotReady } from "../lib/deckReady";
import { companyDeckLock } from "../lib/account";
import { download } from "../lib/share";
import { Working } from "./kit";
import { Download } from "./Icons";

/** cdeck2b (company plan 6.1 and 6.3): "Company deck" on a company's page: one click gives the whole deck for the company. The server may
 * answer 202 {"preparing", "retry_after"} while it reads the company's documents and builds the deck; the kit's bar shows and the button
 * asks again (lib/deckReady's waits), never an error at once. The reads the deck needs start with the click: nothing else to do first.
 * On a plan with no company decks the button says where they are. */
export function CompanyDeckButton({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  const { me, refreshMe } = useApp();
  const [making, setMaking] = useState(false);
  const [preparing, setPreparing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const kinds = me?.plan_info?.deck_kinds ?? ["company", "theme"];
  const locked = !kinds.includes("company");
  const run = async () => {
    if (locked) { setError(companyDeckLock()); return; }
    setMaking(true); setError(null);
    try {
      const path = `/research/deep/${encodeURIComponent(symbol)}/deck?format=pdf${region === "US" ? "&region=US" : ""}`;
      const blob = await deckWhenReady(() => api<Response>(path, { raw: true }),
        { onWait: () => setPreparing(`Preparing ${name}'s deck: reading its filings`) });
      download(blob, deckFileName(`${name} company deck`, "pdf"));
      void refreshMe();
    } catch (e) {
      setError(e instanceof DeckNotReady ? `${name}'s deck is still being prepared from its filings. Try again in a few minutes.`
        : (e as Error)?.message || "The deck could not be made just now. Try again in a minute.");
    } finally { setMaking(false); setPreparing(null); }
  };
  return (
    <>
      <button type="button" className="btn quiet sm" disabled={making} onClick={() => { void run(); }} data-testid="company-deck"
        title={locked ? companyDeckLock() : "The whole deck for this company, as a PDF: its figures over the years, its industry's own measures, valuation, management and filings, with sources"}>
        <Download size={16} />{making ? "Making the deck…" : "Company deck"}
      </button>
      {preparing && <Working small label={preparing} />}
      {error && <span className="k-small k-muted" role="status">{error}</span>}
    </>
  );
}
