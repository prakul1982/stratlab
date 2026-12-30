import { PhoneCard } from "../components/PhoneCard";
import { PageHeader } from "../components/kit";

/** /app (Get the app): put StratLab on the home screen and get alerts and the daily report as phone notifications. */
export function AppPage() {
  return (
    <div className="k-page">
      <PageHeader title="Get the app" lede="StratLab on your home screen, with your alerts as notifications." />
      <PhoneCard />
    </div>
  );
}
