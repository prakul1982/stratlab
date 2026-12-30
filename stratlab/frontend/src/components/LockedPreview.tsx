import type { ReactNode } from "react";
import { Box, BoxRow, Rows } from "./kit/blocks";
import { PlanActions } from "./PlanInterest";

/** What a locked page holds, under its lock note, so the page isn't blank below the banner (DP1-019: Business updates, Named
 * holders, Chart replay and Forward test showed nothing but the lock). Plain facts about the page, no sample figures. */
export function LockedPreview({ title, points, free, actions = true }: {
  title: string; points: string[];
  /** where the free part of it is, when there is one */
  free?: ReactNode;
  /** offer the plans here too (off when the lock note above already does) */
  actions?: boolean;
}) {
  return (
    <Box title={`What ${title} shows`} testId="locked-preview">
      {/* a row each, not a bulleted list (the overhaul, 30 Dec) */}
      <Rows label={`What ${title} shows`}>{points.map((p) => <BoxRow key={p} icon="check" tint="green" name={p} />)}</Rows>
      {free && <p className="k-note">{free}</p>}
      {actions && <div className="k-row"><PlanActions source="lock" /></div>}
    </Box>
  );
}
