import { DownloadMenu } from "./kit";
import { CompanyDeckButton } from "./CompanyDeckButton";
import { CompanyWorkbookButton } from "./CompanyWorkbookButton";

/** rel219: a company's files in one menu, as a theme's are: its deck as a PDF or PowerPoint, and its Excel model. */
export function CompanyDownloads({ region, symbol, name }: { region: "IN" | "US"; symbol: string; name: string }) {
  return (
    <DownloadMenu label={`Download ${name}`} testId="company-downloads">
      <CompanyDeckButton region={region} symbol={symbol} name={name} format="pdf" />
      <CompanyDeckButton region={region} symbol={symbol} name={name} format="pptx" />
      <CompanyWorkbookButton region={region} symbol={symbol} name={name} />
    </DownloadMenu>
  );
}
