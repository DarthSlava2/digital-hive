import { Suspense } from "react";
import { TelemetryPage } from "@/components/telemetry/telemetry-page";

export default function AlertsPage() {
  return (
    <Suspense fallback={<p className="analytics-message">Загружаем тревоги...</p>}>
      <TelemetryPage mode="alerts" />
    </Suspense>
  );
}
