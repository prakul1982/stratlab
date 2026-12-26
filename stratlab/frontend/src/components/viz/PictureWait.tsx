import { Skeleton } from "../kit";
import "./spread.css";

/** A picture's place, held at its height while its figures are read, so nothing under it moves when it arrives. */
export function PictureWait({ high, label, lines = 4 }: { high: number; label: string; lines?: number }) {
  return <div className="viz-card-wait" style={{ ["--wait" as string]: `${high}px` }}><Skeleton label={label} lines={lines} /></div>;
}
