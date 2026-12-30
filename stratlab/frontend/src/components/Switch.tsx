import type { ReactNode } from "react";
import { IconSquare, type IconName, type Tint } from "./kit/blocks";
import "./switch.css";

/* On or off (the owner's pictures of 29 Dec 2026): the slide, alone at the end of a line that names it, or a whole outlined box that is the switch. The word is on the button for a
 * screen reader; what it does is saved as it is pressed. */
const Slide = () => <span className="sw" aria-hidden="true"><i /></span>;

export function Switch({ label, on, onChange, disabled, testId }: { label: string; on: boolean; onChange: (on: boolean) => void; disabled?: boolean; testId?: string }) {
  return <button type="button" role="switch" className="sw-btn" aria-checked={on} aria-label={label} disabled={disabled} data-testid={testId} onClick={() => onChange(!on)}><Slide /></button>;
}
export function SwitchBox({ name, line, icon, tint, on, onChange, disabled, testId }: { name: string; line?: ReactNode; icon?: IconName; tint?: Tint; on: boolean; onChange: (on: boolean) => void; disabled?: boolean; testId?: string }) {
  return (
    <button type="button" role="switch" className="sw-box" aria-checked={on} aria-label={name} disabled={disabled} data-testid={testId} onClick={() => onChange(!on)}>
      {icon && <IconSquare icon={icon} tint={tint} size={34} />}<span className="sw-words"><b>{name}</b>{line && <span>{line}</span>}</span><Slide />
    </button>);
}
