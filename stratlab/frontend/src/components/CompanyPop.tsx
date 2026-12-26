import { Field, StockPicker } from "./kit";
import { PopButton } from "./viz";

/** The company (or companies) a list is about, as one of the drop-downs in a page's filter row: a press opens the box that finds one. */
export function CompanyPop({ label, said, on, market, hint, onPick, testId }: { label: string; /** what it stands at: "All 481", "TCS" */ said: string; on: boolean; market: "IN" | "US"; hint?: string; onPick: (symbol: string) => void; testId?: string }) {
  return (
    <div className="co-pop"><PopButton label={`${label} to search`} testId={testId} on={on} text={<><span className="viz-pick-k">{label}</span><span className="viz-pick-v">{said}</span>
      <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg></>}>
      <Field label={label} hint={hint}>{(id) => <StockPicker id={id} market={market} clearOnPick listedOnly autoFocus placeholder={market === "US" ? "Like AAPL or Apple" : "Like RELIANCE or Infosys"} onPick={(s) => onPick(s)} />}</Field>
    </PopButton></div>
  );
}
