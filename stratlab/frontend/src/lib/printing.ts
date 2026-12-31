import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
/** True while the page is being printed or saved as a PDF, set before the browser takes its copy: what is closed on the screen is then on the paper too. */
export function usePrinting(): boolean {
  const [on, set] = useState(false);
  useEffect(() => {
    const start = () => flushSync(() => set(true)), end = () => set(false);
    window.addEventListener("beforeprint", start); window.addEventListener("afterprint", end);
    return () => { window.removeEventListener("beforeprint", start); window.removeEventListener("afterprint", end); };
  }, []);
  return on;
}
