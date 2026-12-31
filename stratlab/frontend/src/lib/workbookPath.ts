/* The address of a company's Excel model. With what the reader typed in "Value it yourself" (lib/viewState.ts writeInputs: `dcf` for the basic sum, `dcffull` for the full
 * one) the file's DCF sheets hold those figures and its first sheet says so; without, it is the file every reader gets. */
export type OwnFigures = { dcf: string; dcffull: string };

export function ownFigures(search: string): OwnFigures {
  const q = new URLSearchParams(search);
  return { dcf: q.get("dcf") ?? "", dcffull: q.get("dcffull") ?? "" };
}

export function workbookPath(region: "IN" | "US", symbol: string, own: OwnFigures = { dcf: "", dcffull: "" }): string {
  const q = new URLSearchParams();
  if (region === "US") q.set("region", "US");
  for (const k of ["dcf", "dcffull"] as const) if (own[k]) q.set(k, own[k]);
  const said = q.toString();
  return `/research/deep/${encodeURIComponent(symbol)}/workbook${said ? `?${said}` : ""}`;
}
