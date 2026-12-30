/** The most letters a title has that stands level with its page's buttons. */
const SHORT = 30;
/** A page's own short name leaves room for its buttons on its line, a sentence under it or not. A finding ("15 ex-dates ahead, 2 just gone, …") is a sentence of its
 * own: its buttons stand by the line under it. */
export const shortTitle = (title: unknown): boolean => typeof title === "string" && title.length <= SHORT;
