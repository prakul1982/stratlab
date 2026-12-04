/** The nearest ancestor of an event's target that matches a selector. An event's target is not always an element (a focus or key event can
 * come from the document or the window, e.g. in phone in-app browsers), and those have no `closest`: this returns null for them
 * instead of throwing "t.closest is not a function". */
export function closestSafe(target: unknown, selector: string): Element | null {
  return typeof Element !== "undefined" && target instanceof Element ? target.closest(selector) : null;
}
export function isElement(target: unknown): target is Element {
  return typeof Element !== "undefined" && target instanceof Element;
}
