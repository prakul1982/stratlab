import type { ReactNode } from "react";
import { FigureTiles, type FigureTile, type IconName, type Tint } from "../kit/blocks";
import { figIcon } from "../../lib/figIcon";
import { iconFor } from "../kit/blocks/iconFor";
import type { StripFigure } from "../viz";
import "./invest.css";

export type InvestFigure = Omit<StripFigure, "value" | "note" | "tone"> & { value: ReactNode; tone?: StripFigure["tone"] | "due" | "gold"; note?: ReactNode; icon?: IconName; tint?: Tint; under?: ReactNode; to?: string };
/** "147 up" over "35 down": two lines to the eye, "147 up, 35 down" to a screen reader and a copy (they ran together as "147 up35 down"). */
export const upDown = (c: { label: string; value: string; note?: string }): InvestFigure => ({ ...c, value: <>{c.value}<span className="sr-only">, </span></> });
/** The few figures of an Invest page, each in its own outlined tile with the drawing of what it is (lib/figIcon). `wait`: how many it will have, held blank at their size until
 * every read they come from is in, so no figure is drawn in one place and moved to another. */
export function Figures({ figures, label, wait = 0, cols, testId = "figure-strip" }: { figures: InvestFigure[]; label: string; wait?: number; cols?: number; testId?: string }) {
  if (wait) return <div className="inv-figs" aria-hidden="true"><FigureTiles label="" cols={cols} tiles={Array.from({ length: wait }, (_, i): FigureTile => ({ label: "\u00a0".repeat(i + 1), value: "\u00a0", note: "\u00a0" }))} /></div>;
  if (!figures.length) return null;
  return <div className="inv-figs" data-testid={testId} data-n={figures.length}><FigureTiles label={label} cols={cols} tiles={figures.map((f): FigureTile => { const at = f.icon ? [f.icon, f.tint] as const : figIcon(f.label, f.tone) ?? iconFor(f.label); return { ...f, icon: at?.[0], tint: at?.[1] ?? undefined }; })} /></div>;
}
