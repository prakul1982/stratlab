import { useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { deckFileName } from "../lib/deckName";
import { deckWhenReady, DeckNotReady } from "../lib/deckReady";
import { companyWorkbookLock } from "../lib/account";
import { companyDeckOpen, passAnswers } from "../lib/deckPass";
import { download } from "../lib/share";
import { ownFigures, workbookPath, type OwnFigures } from "../lib/workbookPath";
import { DownloadNote, Working } from "./kit";
import { DeckPassDialog, useDeckPass } from "./DeckPass";
import { Download } from "./Icons";

/** feat207xls: "Excel model" beside a company's deck downloads: the company's statements a year, the quarters, every ratio as a live formula
 * over the statement cells, the industry's own measures, valuation, a basic and a full DCF you can change and the source of every figure, as one .xlsx (GET
 * /research/deep/{symbol}/workbook). Built from the version the deck is drawn from; while that version is being built the server answers 202
 * {"preparing", "retry_after"} and the kit's bar shows while the button asks again (lib/deckReady's waits), never an error at once. A
 * company deck's plan rules: on a plan without company decks the button says where it is; it counts as that company's deck of the month. */
export function CompanyWorkbookButton({ region, symbol, name, lead, typed }: { region: "IN" | "US"; symbol: string; name: string;
  /** the calculator's own, by name, first in its row over the inputs (Release 229; web246: at the top right, as every page button) */ lead?: boolean;
  /** the reader's own figures of "Value it yourself", as its address holds them; a button elsewhere on the company's page reads them from the address */ typed?: OwnFigures }) {
  const { me, refreshMe } = useApp();
  const [making, setMaking] = useState(false);
  const [preparing, setPreparing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // follow211: a company bought for one payment is open whatever the plan; locked or used up, the button offers this one beside the plans
  const locked = !companyDeckOpen(me, region, symbol);
  const pass = useDeckPass(region, symbol);
  const [offer, setOffer] = useState<string | null>(null);
  const run = async () => {
    if (locked) { if (pass) setOffer(companyWorkbookLock()); else setError(companyWorkbookLock()); return; }
    setMaking(true); setError(null);
    try {
      const path = workbookPath(region, symbol, typed ?? ownFigures(window.location.search));
      const blob = await deckWhenReady(() => api<Response>(path, { raw: true }),
        { onWait: () => setPreparing(`Preparing ${name}'s Excel model: building its figures`) });
      download(blob, deckFileName(`${name} model`, "xlsx"));
      void refreshMe();                               // the deck count in Account
    } catch (e) {
      if (pass && passAnswers(e)) setOffer((e as Error).message);
      else setError(e instanceof DeckNotReady ? `${name}'s Excel model is still being prepared from its filings. Try again in a few minutes.`
        : (e as Error)?.message || "The Excel model could not be made just now. Try again in a minute.");
    } finally { setMaking(false); setPreparing(null); }
  };
  return (
    <>
      <button type="button" className="btn quiet sm" disabled={making} onClick={() => { void run(); }} data-testid={lead ? "dcf-workbook" : "company-workbook"}
        aria-label={making ? "Making the model…" : lead ? undefined : "Excel model"}
        aria-describedby={error ? `wb-note-${symbol}` : undefined}
        title={locked ? companyWorkbookLock() : "The company's model in Excel: its statements over the years, the quarters, every ratio as a live formula, the industry's own measures, valuation, a basic and a full DCF you can change and the source of every figure"}>
        <Download size={16} />{lead ? (making ? "Making the model…" : "Excel model") : making ? "Making…" : "Excel"}
      </button>
      {offer && <DeckPassDialog region={region} symbol={symbol} name={name} source="company_workbook" why={offer} onClose={() => setOffer(null)} />}
      {(preparing || error) && <DownloadNote words={preparing || error || ""}>{preparing && <Working small label={preparing} />}
      {error && <span id={`wb-note-${symbol}`} className="k-small k-muted" role="status" data-testid="company-workbook-note">{error}</span>}</DownloadNote>}
    </>
  );
}
