import { DownloadCard, DownloadMenu } from "./kit";
import { CompanyDeckButton } from "./CompanyDeckButton";
import { CompanyWorkbookButton } from "./CompanyWorkbookButton";

/** rel219: a company's files in one menu, as a theme's are: its deck as a PDF or PowerPoint, and its Excel model. */
export function CompanyDownloads({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  return (
    <DownloadMenu label={`Download ${name}`} testId="company-downloads">
      <DownloadCard icon="slides" title="Company slides" about="The whole company to read or present: its business, years of figures, valuation, management and filings, with a source for each.">
        <CompanyDeckButton region={region} symbol={symbol} name={name} format="pdf" />
        <CompanyDeckButton region={region} symbol={symbol} name={name} format="pptx" />
      </DownloadCard>
      <DownloadCard icon="sheet" title="Excel model" about="The company's figures to work on yourself: statements, ratios and a basic and a full DCF, all live formulas.">
        <CompanyWorkbookButton region={region} symbol={symbol} name={name} />
      </DownloadCard>
    </DownloadMenu>
  );
}
