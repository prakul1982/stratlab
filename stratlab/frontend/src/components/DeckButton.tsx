import { Download } from "./Icons";

/** The one download button for a slide deck (a theme's and a company's deep dive): the icon, then "Slides (PDF)" or "Slides (PowerPoint)",
 * and "Making the …" while it is being made (LIVE20B-014: the deep dive's had no icon, the theme's had). */
export function DeckButton({ format, making, disabled, onClick, title, what = "Slides" }: { format: "pdf" | "pptx"; making: boolean; disabled: boolean; onClick: () => void; title: string; what?: string }) {
  // guide164: `what` names the deck ("Industry guide (PDF)"); the analysis deck keeps "Slides"
  const slides = format === "pdf" ? "Slides (PDF)" : "Slides (PowerPoint)";
  const label = what === "Slides" ? slides : `${what} (${format === "pdf" ? "PDF" : "PowerPoint"})`;
  return (
    <button type="button" className="btn quiet sm" disabled={disabled} onClick={onClick} title={title}>
      <Download size={16} />{making ? (format === "pdf" ? "Making the PDF…" : "Making the deck…") : label}
    </button>
  );
}
