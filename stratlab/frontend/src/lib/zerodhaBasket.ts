/* broker148: "Place on Zerodha". The person's own browser posts a basket to Kite (Zerodha's Kite Publisher, offsite orders), where they
 * log in if needed, review every order and press Place themselves. StratLab never places an order and never sees their broker login. */

export type BasketOrder = {
  exchange: "NSE" | "BSE" | "NFO" | "BFO";
  tradingsymbol: string;
  transaction_type: "BUY" | "SELL";
  quantity: number;
  order_type: "MARKET" | "LIMIT";
  product: "CNC" | "MIS" | "NRML";
  price?: number;
};

export const MAX_ORDERS = 10;
const EXCHANGES = new Set(["NSE", "BSE", "NFO", "BFO"]);

/** The basket as Kite reads it: every order editable by the person (readonly false), tagged so they can find it in Kite's order book.
 * Throws with plain words when an order can't be sent (none, too many, a bad quantity or exchange). */
export function basketJson(orders: BasketOrder[]): string {
  if (!orders.length) throw new Error("There is no order to send.");
  if (orders.length > MAX_ORDERS) throw new Error(`Zerodha takes up to ${MAX_ORDERS} orders in one basket.`);
  return JSON.stringify(orders.map((o) => {
    if (!EXCHANGES.has(o.exchange)) throw new Error(`Orders on ${o.exchange} can't go to Zerodha from here.`);
    if (!o.tradingsymbol) throw new Error("An order has no contract.");
    if (o.order_type === "LIMIT" && !(Number(o.price) > 0)) throw new Error("A limit order needs a price above zero.");
    if (!Number.isInteger(o.quantity) || o.quantity <= 0) throw new Error("Each order needs a whole quantity above zero.");
    return {
      variety: "regular", exchange: o.exchange, tradingsymbol: o.tradingsymbol, transaction_type: o.transaction_type,
      order_type: o.order_type, quantity: o.quantity, product: o.product, readonly: false, tag: "stratlab",
      ...(o.order_type === "LIMIT" && o.price != null ? { price: Number(o.price.toFixed(2)) } : {}),
    };
  }));
}

/** Posts the basket to Kite in a new tab, from the person's own browser (Zerodha requires that). */
export function openBasket(url: string, apiKey: string, orders: BasketOrder[]): void {
  const form = document.createElement("form");
  form.method = "post";
  form.action = url;
  form.target = "_blank";
  form.rel = "noopener";
  for (const [name, value] of [["api_key", apiKey], ["data", basketJson(orders)]]) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.appendChild(input);
  }
  document.body.appendChild(form);
  form.submit();
  form.remove();
}
