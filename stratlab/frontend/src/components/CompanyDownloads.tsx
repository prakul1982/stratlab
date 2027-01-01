import type { ReactNode } from "react";
import { DownloadShelf } from "./kit";
import { BoxRow } from "./kit/blocks";
import { CompanyDeckButton } from "./CompanyDeckButton";
import { CompanyWorkbookButton } from "./CompanyWorkbookButton";

/** A company's files, a row each beside its next results (`next`): its deck as a PDF or PowerPoint, and its Excel model. `none`: a company with no figures of its own to put in them yet (a business just
 *  combined with another): one row says so in their place. What a button has to say (being made, not on the plan) stands under them. */
export function CompanyDownloads({ region, symbol, name, next, none }: { region: "IN" | "US"; symbol: string; name: string; next?: ReactNode; none?: boolean }) {
  return (
    <DownloadShelf label={`Download ${name}`} testId="company-downloads">
      <div className="dl-files">
        {next}
        {none ? <BoxRow icon="news" tint="purple" name="Slides and Excel model" testId="co-no-files">not made yet: they come with the first annual report of the combined business</BoxRow> : <>
          <BoxRow icon="news" tint="purple" name="Company slides" actions={<><CompanyDeckButton region={region} symbol={symbol} name={name} format="pdf" /><CompanyDeckButton region={region} symbol={symbol} name={name} format="pptx" /></>}>the whole company, with sources</BoxRow>
          <BoxRow icon="bars" tint="green" name="Excel model" actions={<CompanyWorkbookButton region={region} symbol={symbol} name={name} />}>statements, a DCF, analysts' models</BoxRow>
        </>}
      </div>
    </DownloadShelf>
  );
}
