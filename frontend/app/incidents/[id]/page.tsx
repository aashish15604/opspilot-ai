import { Suspense } from "react";
import IncidentView from "./IncidentView";

export default function Page() {
  return (
    <Suspense fallback={<p className="entry-note">Loading the incident</p>}>
      <IncidentView />
    </Suspense>
  );
}