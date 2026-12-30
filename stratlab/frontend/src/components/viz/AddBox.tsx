import { StockPicker, usePhone } from "../kit";
import "./addbox.css";

/** A company added from the row of filters: the search box every page has, as low as the drop-downs beside it, its matches under it. */
export function AddBox({ market, onAdd, label = "Add a company", placeholder = "Add a company, like RELIANCE", testId }: { market: "IN" | "US"; onAdd: (symbol: string, region: "IN" | "US", name?: string) => void; label?: string; placeholder?: string; testId?: string }) {
  const phone = usePhone();
  return <label className="viz-add" data-testid={testId}><span className="sr-only">{label}</span><StockPicker market={market} clearOnPick listedOnly onPick={onAdd} placeholder={phone ? "Add a company" : placeholder} /></label>;
}
