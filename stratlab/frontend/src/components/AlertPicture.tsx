import { AxisBars, Pick, PictureWait, ViewControls } from "./viz";
import { usePhone } from "./kit";
import { fmtDate, pct, price } from "../lib/format";
import { ALERT_BY, ALERT_DRAW, ALERT_GROUPS, ALERT_NEAR, daysText, drawnAlerts, edgeOf, goText, isNear, levelText, most, type AlertLine, type AlertView } from "../lib/alertPage";

const PRICED = new Set(["price", "ma", "move", "high52", "low52"]);
const short = (what: string | null) => (what ? what.replace(" average", "").replace(" on the day", "") : "");

/** How far each price has to move before its alert fires, closest first (Release 246): the price now is the line, a dot where the level stands. */
export function AlertPicture({ rows, view: f, set, wait }: { rows: AlertLine[]; view: AlertView; set: (p: Partial<AlertView>) => void; wait: boolean }) {
  const phone = usePhone(), days = f.by === "days", val = (r: AlertLine) => (days ? r.days! : r.go!);
  const { groups, of, none } = drawnAlerts(rows, f), drawn = groups.flatMap((g) => g.rows), scale = drawn.map(val), edge = edgeOf(scale), n = drawn.length, near = f.near === "way" ? null : f.near;
  const past = drawn.filter((r) => r.past).length, cut = edge ? scale.filter((v) => Math.abs(v) > edge).length : 0;
  // the room the marks take while they are read
  const room = Math.max(1, Math.min(rows.filter((r) => PRICED.has(r.a.kind)).length, most(f.draw) ?? 100)) * (phone ? 32 : 30) + 23 + (f.group ? 60 : 0);
  const text = (r: AlertLine) => { const how = days ? `${r.days! < 0 ? "−" : "+"}${Math.abs(r.days!).toFixed(1)}` : goText(r); return <>{!phone && r.what && <span className="alert-what">{short(r.what)} </span>}<span className="alert-at">{levelText(r)}</span> <b>{how}</b></>; };
  const tip = (id: string) => {
    const r = drawn.find((x) => x.id === id)!, cur = r.a.region === "IN" ? "INR" : "USD";
    return <><b>{r.name}</b><span>{r.a.text}</span><span>Price now <strong>{price(r.price!, cur)}</strong></span><span>{r.what ? r.what[0].toUpperCase() + r.what.slice(1) : "Its level"} <strong>{levelText(r)}</strong></span>
      <span>To go <strong>{pct(r.go!, 1)}</strong>{r.days != null && <> · {daysText(r)!.toLowerCase()}</>}</span>{r.past && <span>Past it now: it has to come back and cross again</span>}<span>Set {fmtDate(r.a.created_at, { year: false })}</span></>;
  };
  const notes = [none > 0 && `${none} ${none === 1 ? "has" : "have"} no price level to draw: ${none === 1 ? "it is" : "they are"} in the list below.`, of > n && `${of - n} more further away.`, cut > 0 && `${cut} ${cut === 1 ? "mark stops" : "marks stop"} at the edge.`, past > 0 && `${past} ${past === 1 ? "is" : "are"} past the level and ${past === 1 ? "waits" : "wait"} for the next crossing.`].filter(Boolean).join(" ");
  return (
    <div className="viz-part alert-pic" data-testid="alert-picture">
      <div className="viz-headline"><h2>How far each price has to move</h2>
        <ViewControls>
          <Pick label="Measure" value={f.by} fallback="pct" options={ALERT_BY} onChange={(by) => set({ by })} testId="alert-by" />
          <Pick label="Group by" value={f.group} fallback="" options={ALERT_GROUPS} onChange={(group) => set({ group })} testId="alert-group" />
          <Pick label="Colour by" value={f.near} fallback="3" options={ALERT_NEAR} custom={{ kind: "number", unit: "%", min: 0.1, max: 100, step: 0.1 }} onChange={(v) => set({ near: v })} testId="alert-near" />
          <Pick label="Draw" value={f.draw} fallback="12" options={ALERT_DRAW} custom={{ kind: "number", unit: "alerts", min: 1, max: 100, step: 1 }} onChange={(draw) => set({ draw })} testId="alert-draw" />
        </ViewControls></div>
      {wait ? <PictureWait high={room} label="Reading each price and its level" />
        : n === 0 ? <p className="k-note alert-none" data-testid="alert-undrawn">{rows.length === 1 ? "This alert waits" : "These alerts wait"} for something other than a price, or no price is stored for {rows.length === 1 ? "it" : "them"}. {rows.length === 1 ? "It is" : "They are"} in the list below.</p>
        : groups.map((g, i) => (
          <div key={g.key} className="alert-group">{g.name && <h3 className="k-sub">{g.name}</h3>}
            <AxisBars dot label={g.name ? `${g.name}: how far each price has to move` : "How far each price has to move, closest first"} scale={scale} most={edge} zero={i === 0 ? "Price now" : undefined} tip={tip} testId="alert-bars"
              rows={g.rows.map((r) => ({ id: r.id, name: phone ? r.a.symbol : r.name, value: val(r), text: text(r), said: "", tone: near ? (isNear(r, near) ? "near" : "flat") : r.past ? "flat" : undefined }))} /></div>))}
      {!wait && notes && <p className="k-note" data-testid="alert-note">{notes}</p>}
    </div>
  );
}
