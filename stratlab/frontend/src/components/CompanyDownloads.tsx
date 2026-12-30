import type { ReactNode } from "react";
import { DownloadShelf } from "./kit";
import { BoxRow } from "./kit/blocks";
import { CompanyDeckButton } from "./CompanyDeckButton";
import { CompanyWorkbookButton } from "./CompanyWorkbookButton";

/** A company's files, a row each beside its next results (`next`): its deck as a PDF or PowerPoint, and its Excel model. What a button has to say (being made, not on the plan) stands under them. */
export function CompanyDownloads({ region, symbol, name, next }: { region: "IN" | "US"; symbol: string; name: string; next?: ReactNode }) {
  return (
    <div className="co-files"><DownloadShelf label={`Download ${name}`} testId="company-downloads">
      <div className="dl-files">
        {next}
        <BoxRow icon="news" tint="purple" name="Company slides" actions={<><CompanyDeckButton region={region} symbol={symbol} name={name} format="pdf" /><CompanyDeckButton region={region} symbol={symbol} name={name} format="pptx" /></>}>the whole company, with sources</BoxRow>
        <BoxRow icon="bars" tint="green" name="Excel model" actions={<CompanyWorkbookButton region={region} symbol={symbol} name={name} />}>statements, a DCF, analysts' models</BoxRow>
      </div>
    </DownloadShelf></div>
  );
}
