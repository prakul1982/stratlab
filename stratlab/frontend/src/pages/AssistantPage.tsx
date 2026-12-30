import { AssistantCards, AssistantNotice } from "../components/AssistantCard";
import { PageHeader } from "../components/kit";

/** /assistant: keys for Claude or ChatGPT, how to set them up, and every tool call they made. A feature of the Mine space. */
export function AssistantPage() {
  return (
    <div className="k-page">
      <PageHeader title="Connect an AI assistant"
        lede="Let Claude or ChatGPT use your StratLab." />
      <AssistantNotice />
      <AssistantCards />
    </div>
  );
}
