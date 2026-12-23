import { api } from "../lib/api";
import { clearQuestion } from "../lib/exitSurvey";
import { Close } from "./IconsLite";
import { ExitSurvey } from "./ExitSurvey";

/* feat207cal: the card after leaving Plans: fixed at the bottom of the screen (it never moves the page), one question, Skip or × to close. */
export function ExitSurveyCard({ where }: { where: "plans" }) {
  return (
    <aside className="xs-card" aria-label="A question about the plans" data-testid="exit-survey-card">
      <div className="xs-card-top">
        <ExitSurvey headingLevel={2} lede="You looked at the plans: one tap, optional."
          send={(reason, text) => api("/me/exit-survey", { method: "POST", body: { reason, text, where } })} onDone={clearQuestion} />
        <button type="button" className="xs-x" aria-label="Close" onClick={clearQuestion}><Close size={18} /></button>
      </div>
    </aside>
  );
}
