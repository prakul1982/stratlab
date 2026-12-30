import { Link, useLocation } from "react-router-dom";
import { isPlansPath } from "../lib/deepLinks";
import { PAUSED_LABEL, PAUSED_WORDS } from "../lib/payPause";
import { Dialog } from "./kit/Dialog";

/** The notice a "Payments paused" button opens (components/PaymentsPaused.tsx). */
export default function PaymentsPausedDialog({ onClose }: { onClose: () => void }) {
  const { pathname } = useLocation();
  return (
    <Dialog title={PAUSED_LABEL} onClose={onClose}>
      <div className="k-stack" data-testid="payments-paused-dialog">
        <p>{PAUSED_WORDS}</p>
        <div className="k-row">
          <button type="button" className="btn" onClick={onClose} data-autofocus>OK</button>
          {!isPlansPath(pathname) && <Link className="btn outline" to="/plans" onClick={onClose}>See plans</Link>}
        </div>
      </div>
    </Dialog>
  );
}
