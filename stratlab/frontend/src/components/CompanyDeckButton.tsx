import { useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { deckFileName } from "../lib/deckName";
import { deckWhenReady, DeckNotReady } from "../lib/deckReady";
import { companyDeckLock } from "../lib/account";
import { companyDeckOpen, passAnswers } from "../lib/deckPass";
import { download } from "../lib/share";
import { DownloadNote, Working } from "./kit";
import { DeckPassDialog, DeckPassRecovery, useDeckPass } from "./DeckPass";
import { Download } from "./Icons";

/** cdeck2b (company plan 6.1 and 6.3): a company's slides on its page (rel219: in its Download menu, as a PDF or PowerPoint): one click gives the whole deck for the company. The server may
 * answer 202 {"preparing", "retry_after"} while it reads the company's documents and builds the deck; the kit's bar shows and the button
 * asks again (lib/deckReady's waits), never an error at once. The reads the deck needs start with the click: nothing else to do first.
 * On a plan with no company decks the button says where they are. */
export function CompanyDeckButton({ region, symbol, name, format = "pdf" }: { region: "IN" | "US"; symbol: string; name: string; format?: "pdf" | "pptx" }) {
  const { me, refreshMe } = useApp();
  const [making, setMaking] = useState(false);
  const [preparing, setPreparing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // follow211: a company bought for one payment is open whatever the plan; locked or used up, the button offers this one beside the plans
  const locked = !companyDeckOpen(me, region, symbol);
  const pass = useDeckPass(region, symbol);
  const [offer, setOffer] = useState<string | null>(null);
  const run = async () => {
    if (locked) { if (pass) setOffer(companyDeckLock()); else setError(companyDeckLock()); return; }
    setMaking(true); setError(null);
    try {
      const path = `/research/deep/${encodeURIComponent(symbol)}/deck?format=${format}${region === "US" ? "&region=US" : ""}`;
      const blob = await deckWhenReady(() => api<Response>(path, { raw: true }),
        { onWait: () => setPreparing(`Preparing ${name}'s deck: reading its filings`) });
      download(blob, deckFileName(`${name} company deck`, format));
      void refreshMe();
    } catch (e) {
      if (pass && passAnswers(e)) setOffer((e as Error).message);
      else setError(e instanceof DeckNotReady ? `${name}'s deck is still being prepared from its filings. Try again in a few minutes.`
        : (e as Error)?.message || "The deck could not be made just now. Try again in a minute.");
    } finally { setMaking(false); setPreparing(null); }
  };
  return (
    <>
      <button type="button" className="btn quiet sm" disabled={making} onClick={() => { void run(); }} data-testid={format === "pdf" ? "company-deck" : "company-deck-pptx"}
        aria-label={making ? (format === "pdf" ? "Making the PDF…" : "Making the deck…") : format === "pdf" ? "Slides (PDF)" : "Slides (PowerPoint)"}
        title={locked ? companyDeckLock() : `The whole deck for this company, as ${format === "pdf" ? "a PDF" : "PowerPoint"}: its figures over the years, its industry's own measures, valuation, management and filings, with sources`}>
        <Download size={16} />{making ? "Making…" : format === "pdf" ? "PDF" : "PowerPoint"}
      </button>
      {format === "pdf" && <DeckPassRecovery region={region} symbol={symbol} />}
      {offer && <DeckPassDialog region={region} symbol={symbol} name={name} source="company_deck" why={offer} onClose={() => setOffer(null)} />}
      {(preparing || error) && <DownloadNote words={preparing || error || ""}>{preparing && <Working small label={preparing} />}{error && <span className="k-small k-muted" role="status">{error}</span>}</DownloadNote>}
    </>
  );
}
