/* The site's shared pictures (Release 241). Each takes plain figures and draws them in the page's own colours, light and dark, at any width; the sums are
 * in lib/viz.ts. A page keeps its tables, filters and downloads under its picture: a picture never takes a figure away. */
import "./viz.css";
export { Behind, useOpenRow, type BehindRow } from "./Behind";
export { AlertPop, CalmHead, PopButton } from "./Calm";
export { FilterBar, Lead, Pick, ViewControls, type PickOption } from "./FilterBar";
export { FigureStrip } from "./FigureStrip";
export { MadeOf } from "./MadeOf";
export type { MoreGroup } from "./FilterBar";
export { customLabel, filterChips, inCustom, moreFiltersLabel, parseCustom, withUnit, type CustomSpec, type CustomValue, type FilterChip, type FilterSpec, fits, holdsOf } from "./chips";
export { Returns, ReturnsBeside } from "./Returns";
export { Swarm, swarmHint } from "./Swarm";
export { YearLine } from "./YearLine";
export { useSize } from "./useSize";
export { Lines, type LineOf } from "./Lines";
export { Scatter, type Axis, type Dot } from "./Scatter";
export { SpreadSlider } from "./SpreadSlider";
export { PickMenu } from "./PickMenu";
export { Plot, Facts, circleName, nameFits, type Mark, type Drawn, type Tone } from "./Plot";
export { PickMany, FindBox } from "./PickMany";
export { MoveBars } from "./MoveBars";
export { DayPlot, type DayLine, type DayBar } from "./Days";
export { useCompaniesRow } from "./CompaniesTable";
export { AxisBars, type AxisRow } from "./AxisBars";
export { DayCounts } from "./DayCounts";
export { SideBars } from "./SideBars";
export { BehindPart, HowMade } from "./BehindPart";
export { cutSpan, isSpan, SpanPick, spanName } from "./Span";
