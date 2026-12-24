import { useId, useState, type ReactNode } from "react";

/** A word that explains itself where it stands: pressed, its meaning opens under it, pressed again it closes (Release 225: a reader new to shares
 * pressed "P/E" and nothing happened; its meaning was 2,000 px below, in a fold). `means`: one or two plain sentences; without one, the word alone. */
export function Term({ children, means }: { children: ReactNode; means?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!means) return <>{children}</>;
  return (
    <>
      <button type="button" className="k-term" aria-expanded={open} aria-controls={open ? id : undefined} title="What this means" onClick={() => setOpen((v) => !v)}>{children}</button>
      {open && <span id={id} className="k-term-means">{means}</span>}
    </>
  );
}
