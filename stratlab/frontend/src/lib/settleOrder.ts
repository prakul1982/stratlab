import { useEffect, useRef } from "react";
import { api } from "./api";
import { useApp } from "./app";

/** Release 266: an order the person may have paid without the page hearing of it (Cashfree sent the whole page away and back, or the tab was closed):
 * asked about once when Account or Plans opens, and what it bought is turned on. Nothing is said about one that wasn't paid. */
export function useSettleOrder(): void {
  const { me, refreshMe, notify } = useApp();
  const asked = useRef(new Set<string>());
  const back = new URLSearchParams(location.search).get("order");
  const id = back?.startsWith("sl_") ? back : me?.billing?.pending_order ?? null;
  const ready = !!me && !me.view_as;
  useEffect(() => {
    if (!ready || !id || asked.current.has(id)) return;
    asked.current.add(id);
    void api<{ paid: boolean }>("/billing/order/settle", { method: "POST", body: { order_id: id } })
      .then(async (r) => { if (r.paid) { await refreshMe(); notify("Your payment went through. What you bought is on."); } else if (back) notify("No payment went through for that order."); })
      .catch(() => undefined);
  }, [ready, id]);     // eslint-disable-line react-hooks/exhaustive-deps
}
