import type { ReactNode } from "react";
import { BoxRow, Turn, type IconName, type Tint } from "../kit/blocks";
import "./pickboxes.css";

/** One of a few kinds, picked by pressing its box: its icon, its name and how many there are ("Joining 14"). The picked one has the blue outline. */
export interface PickBox { value: string; name: string; icon: IconName; tint?: Tint; count?: ReactNode; /** a few plain words under the name */ line?: ReactNode; testId?: string }
export function PickBoxes({ label, options, value, onChange, testId }: { label: string; options: (PickBox | null | false | undefined)[]; value: string; onChange: (v: string) => void; testId?: string }) {
  const list = options.filter(Boolean) as PickBox[];
  return (
    <div className="pick-boxes" role="group" aria-label={label} data-testid={testId}><div className="pick-list">
      {list.map((o) => <BoxRow key={o.value} testId={o.testId ?? `pick-${o.value || "all"}`} icon={o.icon} tint={o.tint} on={o.value === value} value={o.count} onOpen={() => onChange(o.value)}
        name={<>{o.name}{o.value === value && <span className="sr-only">, picked</span>}</>}>{o.line}</BoxRow>)}
    </div></div>);
}

/** A row that opens in place, its arrow at its end: what it says shut, and the rest under it once pressed. */
export function OpenRow({ open, onOpen, lead, icon, tint, name, tags, children, value, under, tone, below, detail, actions, testId, id }: { open: boolean; onOpen: () => void; lead?: ReactNode; icon?: IconName; tint?: Tint; name: ReactNode; tags?: ReactNode; children?: ReactNode;
  value?: ReactNode; under?: ReactNode; tone?: "up" | "down" | "due"; /** always there */ below?: ReactNode; /** its own buttons, before the arrow */ actions?: ReactNode; /** once open */ detail: () => ReactNode; testId?: string; id?: string }) {
  return (
    <BoxRow id={id} testId={testId} lead={lead} icon={icon} tint={tint} name={name} tags={tags} value={value} under={under} tone={tone} open={open} onOpen={onOpen}
      actions={<>{actions}<span className="open-turn" data-open={open ? "" : undefined} aria-hidden="true"><Turn /></span></>} below={below || open ? <>{below}{open && <div className="open-detail">{detail()}</div>}</> : undefined}>{children}</BoxRow>);
}

/** The number of a step: the one to do now is filled, one that is done has a tick. */
export const StepNo = ({ n, now, done }: { n: number; now?: boolean; done?: boolean }) => <span className="step-no" data-now={now ? "" : undefined} data-done={done ? "" : undefined}>{done ? <><span className="sr-only">Step {n}, done</span><svg width="15" height="12" viewBox="0 0 15 12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M1.5 6.500L5.500 10.500L13.500 1.500" /></svg></> : n}</span>;

/** A few names with their figures under each other, a line between them (inside a box). */
export function PairLines({ rows, testId }: { rows: ([ReactNode, ReactNode] | null | false | undefined)[]; testId?: string }) {
  return <dl className="pair-lines" data-testid={testId}>{(rows.filter(Boolean) as [ReactNode, ReactNode][]).map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
