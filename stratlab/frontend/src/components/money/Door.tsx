import type { ReactNode } from "react";
import "./door.css";

/** What an opened box of a Money page holds when it is a table: its name and its own controls (the CSV) on one line, the table under them. */
export function Door({ title, note, tools, children }: { title: string; note?: string; tools?: ReactNode; children: ReactNode }) {
  return <div className="mdoor"><div className="mdoor-head"><h3 className="k-sub">{title}{note && <> <span className="k-title-note">{note}</span></>}</h3>{tools}</div>{children}</div>;
}
