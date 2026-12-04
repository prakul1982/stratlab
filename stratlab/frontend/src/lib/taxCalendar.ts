/* conv133 (LIVE23C-002): "Add 15 Mar to my calendar" on the advance-tax landing. A small .ics file made in the browser and handed to the
 * visitor as a download: nothing is sent to a server and nothing is stored. An all-day event on the last instalment's day, with a reminder
 * the day before. Its own file, loaded with the tax landing only. */
import { download } from "./share";
const pad = (n: number) => String(n).padStart(2, "0");

/** The calendar file's text for the last instalment. `iso` is the due date (YYYY-MM-DD, from the result), else 15 March of the coming spring. */
export function calendarText(amount: number | null, iso?: string | null, now = new Date()): string {
  let y = now.getFullYear() + (now.getMonth() >= 3 ? 1 : 0);          // the 15 March after today: spring of the financial year's end
  let m = 3, d = 15;
  const t = iso ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso) : null;
  if (t) { y = Number(t[1]); m = Number(t[2]); d = Number(t[3]); }
  const day = `${y}${pad(m)}${pad(d)}`;
  const next = new Date(Date.UTC(y, m - 1, d + 1));
  const end = `${next.getUTCFullYear()}${pad(next.getUTCMonth() + 1)}${pad(next.getUTCDate())}`;
  const note = (amount != null ? `Advance tax cumulative due by this date: about Rs ${Math.round(amount).toLocaleString("en-IN")} (an estimate from the file you tried). ` : "")
    + "Last advance-tax instalment of the year (section 207). Estimates only; check with your CA. Made by StratLab.";
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StratLab//Advance tax//EN", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
    `UID:advance-tax-${day}@stratlab.studio`, `DTSTAMP:${now.toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "")}`,
    `DTSTART;VALUE=DATE:${day}`, `DTEND;VALUE=DATE:${end}`, "SUMMARY:Advance tax: last instalment due", `DESCRIPTION:${note}`,
    "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Advance tax is due tomorrow", "TRIGGER:-P1D", "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""].join("\r\n");
}

export function downloadCalendar(amount: number | null, iso?: string | null): void {
  download(new Blob([calendarText(amount, iso)], { type: "text/calendar;charset=utf-8" }), "advance-tax-15-march.ics");
}
