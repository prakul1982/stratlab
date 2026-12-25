/** The name of an income-tax form for a financial year (Release 236): new numbers from FY 2026-27 (the Income-tax Rules, 2026). The server's copy
 *  is app/tax_forms.py; unit/r236.test.mjs holds the two together. */
export const NEW_FROM = 2026;
export const FORMS = { ftc: ["Form 67", "Form 44"], no_tds: ["Form 15G or 15H", "Form 121"] } as const;
export const form = (which: keyof typeof FORMS, fy: number): string => FORMS[which][fy >= NEW_FROM ? 1 : 0];
/** For a note of no one year. */
export const bothForms = (which: keyof typeof FORMS): string => `${FORMS[which][1]} (${FORMS[which][0]} for years before FY 2026-27)`;
