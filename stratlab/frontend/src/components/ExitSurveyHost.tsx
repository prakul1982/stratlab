import { lazy, Suspense } from "react";
import { useQueuedQuestion } from "../lib/exitSurvey";
import { importWithRetry } from "../lib/lazyRetry";

/* feat207cal: where the app shows "What stopped you?" after a signed-in Free account leaves Plans (lib/exitSurvey.ts queues it). Drawn once in
 * the app's frame (Shell); the card's code is fetched only when there is a question to show. */
const ExitSurveyCard = lazy(() => importWithRetry(() => import("./ExitSurveyCard")).then((m) => ({ default: m.ExitSurveyCard })));

export function ExitSurveyHost() {
  const q = useQueuedQuestion();
  if (!q) return null;
  return <Suspense fallback={null}><ExitSurveyCard where={q.where} /></Suspense>;
}
