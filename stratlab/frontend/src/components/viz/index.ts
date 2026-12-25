/* The site's shared pictures (Release 241). Each takes plain figures and draws them in the page's own colours, light and dark, at any width; the sums are
 * in lib/viz.ts. A page keeps its tables, filters and downloads under its picture: a picture never takes a figure away. */
import "./viz.css";
export { FilterBar, Pick, ViewControls, type PickOption } from "./FilterBar";
export { FigureStrip } from "./FigureStrip";
export { MadeOf } from "./MadeOf";
export { Returns, ReturnsBeside } from "./Returns";
export { Swarm } from "./Swarm";
export { YearLine } from "./YearLine";
export { useSize } from "./useSize";
export { Lines, type LineOf } from "./Lines";
export { Scatter, type Axis, type Dot } from "./Scatter";
export { SpreadSlider } from "./SpreadSlider";
export { PickMenu } from "./PickMenu";
