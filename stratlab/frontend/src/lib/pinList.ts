export const PINS_KEY = "stratlab.pins";
const NONE: string[] = [];

const strings = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : NONE);

/** The account's pins once it has saved any (an empty list too: the last one taken off), else the ones this device kept from before
 * they were on the account; and the list with a page put on or taken off. */
export const pinsOf = (account: unknown, device: unknown): string[] => (Array.isArray(account) ? strings(account) : strings(device));
export const withPin = (list: string[], to: string): string[] => (list.includes(to) ? list.filter((x) => x !== to) : [...list, to]);
