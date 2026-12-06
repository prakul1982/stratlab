// broker148: "Place on Zerodha": the basket Kite reads, and the button's words. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { basketJson, MAX_ORDERS } from "../src/lib/zerodhaBasket.ts";

const one = { exchange: "NSE", tradingsymbol: "INFY", transaction_type: "BUY", quantity: 5, order_type: "MARKET", product: "CNC" };

test("each order is editable in Kite, tagged, and priced only when it is a limit order", () => {
  const [m] = JSON.parse(basketJson([one]));
  assert.deepEqual(m, { variety: "regular", exchange: "NSE", tradingsymbol: "INFY", transaction_type: "BUY", order_type: "MARKET",
    quantity: 5, product: "CNC", readonly: false, tag: "stratlab" });
  const [l] = JSON.parse(basketJson([{ ...one, exchange: "NFO", tradingsymbol: "NIFTY26DEC24000CE", order_type: "LIMIT", product: "NRML", price: 101.35, quantity: 75 }]));
  assert.equal(l.price, 101.35);
  assert.equal(JSON.parse(basketJson([{ ...one, price: 9 }]))[0].price, undefined);
});

test("baskets Kite would refuse are stopped with plain words", () => {
  assert.throws(() => basketJson([]), /no order/);
  assert.throws(() => basketJson(Array(MAX_ORDERS + 1).fill(one)), /up to 10/);
  assert.throws(() => basketJson([{ ...one, quantity: 0 }]), /whole quantity/);
  assert.throws(() => basketJson([{ ...one, quantity: 1.5 }]), /whole quantity/);
  assert.throws(() => basketJson([{ ...one, exchange: "NASDAQ" }]), /NASDAQ/);
  assert.throws(() => basketJson([{ ...one, tradingsymbol: "" }]), /no contract/);
  assert.throws(() => basketJson([{ ...one, order_type: "LIMIT" }]), /needs a price/);
  assert.equal(JSON.parse(basketJson([{ ...one, order_type: "LIMIT", price: 101.35000000000001 }]))[0].price, 101.35);
});

test("the button says the person places the order and that it is not advice", () => {
  const src = readFileSync(new URL("../src/components/SendToZerodha.tsx", import.meta.url), "utf8");
  assert.match(src, /StratLab places nothing/);
  assert.match(src, /not advice/);
  assert.match(src, /viewAs/);          // hidden in the owner's "View as"
});
