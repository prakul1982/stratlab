import { BoxIcon, type IconName } from "../kit/blocks";

/** A row's drawing on the About, Contact and policy pages (LegalPage.tsx), inside the square the page's HTML already draws. */
export const RowIcon = ({ icon }: { icon: string }) => <BoxIcon name={icon as IconName} size={19} />;
