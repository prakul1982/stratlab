import { DownloadCard, DownloadShelf } from "./kit";
import { CompanyDeckButton } from "./CompanyDeckButton";
import { CompanyWorkbookButton } from "./CompanyWorkbookButton";

/** A company's files in the same small boxes as a theme's (Release 231): its deck as a PDF or PowerPoint, and its Excel model. */
export function CompanyDownloads({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  return (
    <DownloadShelf label={`Download ${name}`} testId="company-downloads">
      <div className="dl-row">
        <DownloadCard icon="slides" title="Company slides" about="The whole company, with sources.">
          <CompanyDeckButton region={region} symbol={symbol} name={name} format="pdf" />
          <CompanyDeckButton region={region} symbol={symbol} name={name} format="pptx" />
        </DownloadCard>
        <DownloadCard icon="sheet" title="Excel model" about="Statements, ratios and a DCF to change yourself.">
          <CompanyWorkbookButton region={region} symbol={symbol} name={name} />
        </DownloadCard>
      </div>
    </DownloadShelf>
  );
}
