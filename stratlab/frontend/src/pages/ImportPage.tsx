import { ImportStrategy } from "../components/ImportStrategy";
import { BoxRow, KeptBox, type IconName, type Tint } from "../components/kit/blocks";
import { Info } from "../components/ui";
import { CalmHead } from "../components/viz";
import { useCreateNotebook } from "./Home";
import "./trade/trade.css";

/* /import: bring a strategy in from a file or text (the overhaul, 30 Dec: drop or paste side by side, then the three places it can end up). */

const ENDS: { icon: IconName; tint: Tint; name: string; on: string; then: string }[] = [
  { icon: "pulse", tint: "blue", name: "Rules on one thing", on: "A stock, index, coin or pair", then: "Opens as a notebook. Test it, check it for luck, then paper trade it." },
  { icon: "list", tint: "green", name: "Rules that scan a list", on: "NIFTY 50, F&O, your list", then: "Opens as a notebook for the whole group, sharing one pot of money, and paper trades as a group." },
  { icon: "percent", tint: "orange", name: "An options trade", on: "Straddles, condors, any legs", then: "Straddles, strangles and the rest open in the options builder, for live paper trading, same-day only." },
];

export function ImportPage() {
  const create = useCreateNotebook(null);
  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Strategies" title="Bring in a strategy you already use" label="Import a strategy" lede="We work out what it is and set it up in the right place"
        info="Paste a strategy you already use, or give its file. It becomes rules you can read, test and change here." infoLabel="About this page" />
      <KeptBox id="bring" name="Bring it in" note="one file, or paste it"><ImportStrategy onBuilt={create} /></KeptBox>
      <KeptBox id="ends" name="Where it ends up" note="we work out which one it is"
        tools={<Info label="About where it ends up">StratLab reads what you bring and puts it in the place that fits. Anything that can't be carried over, such as order types, spread filters or broker logins, is listed on the notebook so nothing is silently dropped.</Info>}>
        <ul className="imp-ends">{ENDS.map((e) => <li key={e.name}><BoxRow icon={e.icon} tint={e.tint} name={e.name} below={e.then}>{e.on}</BoxRow></li>)}</ul>
      </KeptBox>
    </div>
  );
}
