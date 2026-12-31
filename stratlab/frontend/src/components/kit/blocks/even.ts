/** Rows of boxes with no hole at the end: `n` boxes, at most `cols` a row, the rows as even as can be with the longer ones first (5 as 3 and 2, 7 as 4 and 3), every row the full
 * width. `tracks` is the grid's columns, `span` how many each box takes, `end` the box that ends each box's row (its panel opens right after that one). */
export function evenRows(n: number, cols: number): { tracks: number; span: number[]; end: number[] } {
  const c = Math.max(1, Math.min(cols, n)), rows = Math.ceil(n / c), big = Math.ceil(n / Math.max(1, rows)), short = big * rows - n;
  const tracks = short ? big * (big - 1) || 1 : big, span: number[] = [], end: number[] = [];
  for (let r = 0, i = 0; r < rows; r += 1) { const size = r >= rows - short ? big - 1 : big; for (let k = 0; k < size; k += 1) { span.push(tracks / size); end.push(i + size - 1); } i += size; }
  return { tracks, span, end };
}
