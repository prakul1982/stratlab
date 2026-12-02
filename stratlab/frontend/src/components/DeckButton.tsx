import { Download } from "./Icons";

/** The one download button for a slide deck (a theme's and a company's deep dive): the icon, then "Slides (PDF)" or "Slides (PowerPoint)",
 * and "Making the …" while it is being made (LIVE20B-014: the deep dive's had no icon, the theme's had). */
export function DeckButton({ format, making, disabled, onClick, title }: { format: "pdf" | "pptx"; making: boolean; disabled: boolean; onClick: () => void; title: string }) {
  return (
    <button type="button" className="btn quiet sm" disabled={disabled} onClick={onClick} title={title}>
      <Download size={16} />{making ? (format === "pdf" ? "Making the PDF…" : "Making the deck…") : format === "pdf" ? "Slides (PDF)" : "Slides (PowerPoint)"}
    </button>
  );
}
