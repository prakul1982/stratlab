import { useState, type ReactNode } from "react";
import { Dialog } from "./Dialog";

/** LIVE20B-009: a page's filters on a phone (the page draws this where `usePhone()`, under 641px; a laptop keeps its row of choices): one
 * "Filters (n)" button, n the number in use, that opens a sheet from the bottom of the screen with the choices and a button to show the
 * results, so the result count and the first results are on the first screen instead of 6 rows of chips. */
export function FilterSheet({ count, children, title = "Filters" }: { count: number; children: ReactNode; title?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn outline sm filter-sheet-btn" aria-haspopup="dialog" aria-expanded={open} data-testid="filters-button" onClick={() => setOpen(true)}>
        {title}{count > 0 ? ` (${count})` : ""}
      </button>
      {open && (
        <Dialog title={title} sheet onClose={() => setOpen(false)}>
          <div className="filter-sheet-body" data-testid="filters-sheet">
            {children}
            <button type="button" className="btn" onClick={() => setOpen(false)}>Show results</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
