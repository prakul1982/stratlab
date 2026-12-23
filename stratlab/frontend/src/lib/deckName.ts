/* A deck's file name people can read in their Downloads (owner, 5 Nov: "the naming of the pdf can you fix that"):
 * "StratLab - India Defence theme (India) - 5 Nov 2026.pdf", "StratLab - Reliance Industries deep dive - 5 Nov 2026.pptx".
 * Plain ASCII only: Chrome saves a name with a dash like "–" as "download" (and some file systems refuse such characters too); accents
 * lose their marks, characters no file system takes are dropped, and the day is India's. Its own small file: the share helper rides in
 * the landing page. */
const BAD = /[\\/:*?"<>|\u0000-\u001f]+/g;

// r60b (LIVE9A-005): a US theme's deck is named by New York's day, the day the deck itself says
export function deckDay(now: Date = new Date(), timeZone = "Asia/Kolkata"): string {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone }).format(now).replace(/\bSept\b/, "Sep");
}

// feat207xls: a company's Excel model is named the same way ("StratLab - Maruti Suzuki India Ltd model - 23 Dec 2026.xlsx")
export function deckFileName(title: string, format: "pdf" | "pptx" | "xlsx", now: Date = new Date(), timeZone?: string): string {
  const clean = title.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[–—]/g, "-").replace(/[^\x20-\x7e]+/g, " ")
    .replace(BAD, " ").replace(/\s+/g, " ").trim().slice(0, 120) || "StratLab deck";
  return `StratLab - ${clean} - ${deckDay(now, timeZone)}.${format}`;
}
