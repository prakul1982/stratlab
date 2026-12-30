import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { track } from "../lib/analytics";
import { openBasket, type BasketOrder } from "../lib/zerodhaBasket";

type Setup = { api_key: string | null; basket_url: string; max_orders: number };
let setup: Promise<Setup | null> | null = null;

/** broker148: "Place on Zerodha" for orders the person's own strategy or structure gives. Zerodha shows each order for them to review and
 * place; StratLab places nothing. Hidden until the Kite Publisher key is set (Admin), for a viewer in "View as", and with no orders. */
export function SendToZerodha({ orders, source, label = "Place on Zerodha" }: { orders: BasketOrder[]; source: string; label?: string }) {
  const { notify } = useApp(), s = useZerodha();
  if (!s || !orders.length) return null;
  const send = () => {
    try {
      track("zerodha_basket_opened", { source, orders: orders.length });
      openBasket(s.basket_url, s.api_key!, orders);
    } catch (e) { notify((e as Error).message); }
  };
  return (
    <div className="zerodha-send" data-testid="zerodha-send">
      <button type="button" className="btn outline sm" onClick={send} data-testid="zerodha-send-btn">{label}</button>
      <span className="small muted">Opens Kite with {orders.length === 1 ? "this order" : `these ${orders.length} orders`} filled in. You review and place
        {orders.length === 1 ? " it" : " them"} in your own Zerodha account; StratLab places nothing. Your decision, not advice.</span>
    </div>
  );
}

/** The set-up that button needs, or null while it can't be offered: a page that gives it a box of its own shows the box only then. */
export function useZerodha(): Setup | null {
  const { me, viewAs } = useApp();
  const [s, setS] = useState<Setup | null>(null);
  useEffect(() => {
    if (!me) return;
    setup ??= api<Setup>("/broker/zerodha").catch(() => { setup = null; return null; });
    let live = true;
    void setup.then((v) => { if (live) setS(v); });
    return () => { live = false; };
  }, [!!me]);       // eslint-disable-line react-hooks/exhaustive-deps
  return s?.api_key && !viewAs ? s : null;
}
