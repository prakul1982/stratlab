/* The blocks every page is built from since the overhaul (the owner, 29 Dec: "some blocks here are same in other places too so keep everything consistent"). One part each: a
 * page never draws one of these by hand (unit/blocks.test.mjs). Read DESIGN.md, "Boxes", and look at /dev/kit before adding to it. */
import "./blocks.css";
export { BoxIcon, IconSquare, Turn, type IconName, type Tint } from "./icons";
export { DATED, DATED_ICON, OWNED, PARTS, SPACE_TINT, type DatedKind } from "./colours";
export { KeptBox } from "./KeptBox";
export { OpenBoxes, type OpenBox } from "./OpenBoxes";
export { Swap } from "./Swap";
export { Box, BoxRow, EmptyBox, FactBoxes, NoteBoxes, FigureLine, FillBar, FigureTiles, Rows, ShareBoxes, SlimRow, SplitBar, SumRow, Tag, type FigureTile, type SharePart, type SumPart } from "./parts";
export { FallBars, GainBars, IndexBars, RangeBar, type FallBar, type GainBar, type PlainBar } from "./Bars";
export { DateList, DateTile, dateTint, FilingRow, type DatedRow, type Filing } from "./DateList";
export { DividendBlock, MonthBars, type MonthPaid } from "./DividendBlock";
export { evenRows } from "./even";
export { byGroup, dateGroup, daysTo, inDays, shareText, sharesOf, sides, spread, topAndOthers } from "./sums";
