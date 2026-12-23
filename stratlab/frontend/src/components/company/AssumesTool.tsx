import { useState } from "react";
import { InputRow } from "./InputRow";
import { bounds, growthText, neededGrowth, type Assumes, type Inputs } from "../../lib/priceAssumes";

/* R211: "Try other inputs" under "What the price assumes": every input of the arithmetic is the reader's to change, by its slider or by typing
 * the number, with the growth the price needs beside what the company delivered. It opens at the page's own inputs. */
export function AssumesTool({ of: a }: { of: Assumes }) {
  const [x, setX] = useState<Inputs>(a.base);
  const lim = bounds(a.base);
  const changed = (Object.keys(x) as (keyof Inputs)[]).some((k) => x[k] !== a.base[k]);
  const growth = growthText(neededGrowth(x));
  const field = (k: keyof Inputs, name: string, unit: string) => <InputRow key={k} name={name} unit={unit} value={x[k]} {...lim[k]} onChange={(v) => setX((o) => ({ ...o, [k]: v }))} />;
  return (
    <div className="te-block" data-testid="assumes-tool">
      <div className="cw-tool-head">
        <h3 className="te-block-title">Try other inputs</h3>
        <button type="button" className="btn quiet sm" disabled={!changed} onClick={() => setX(a.base)}>Reset</button>
      </div>
      <div className="cw-tool">
        <div className="cw-tool-inputs">
          {field("start", a.metric === "multiple" ? "Multiple paid today" : `${a.metric} paid today`, "x")}
          {field("exit", a.metric === "multiple" ? "Multiple at the end" : `${a.metric} at the end`, "x")}
          {field("rate", "Return wanted a year", "%")}
          {field("years", "Years held", "yrs")}
          {field("dividend", "Dividends a year, put back in", "%")}
        </div>
        <div className="cw-pick" role="status" data-testid="assumes-pick">
          {growth ? <>
            <span className="cw-pick-k">Growth in {a.grows} a year the price needs for {x.years} {x.years === 1 ? "year" : "years"}</span>
            <strong className="te-num cw-pick-v">{growth}</strong>
          </> : <span className="cw-pick-k">No figure for these inputs.</span>}
          {a.delivered.length > 0 && <dl className="cw-tool-was">{a.delivered.map((d) => <div key={d.label}><dt>{d.label}</dt><dd className="te-num">{d.text}</dd></div>)}</dl>}
        </div>
      </div>
      <p className="k-note">Arithmetic on the inputs you set, not a forecast or a fair price: the growth a year that would give the return you want at that ending multiple.</p>
    </div>
  );
}
