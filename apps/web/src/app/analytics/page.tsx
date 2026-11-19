import { Suspense } from "react";
import { TelemetryPage } from "@/components/telemetry/telemetry-page";

export default function AnalyticsPage() {
  return (
    <Suspense fallback={<p className="analytics-message">Загружаем аналитику...</p>}>
      <TelemetryPage mode="analytics" />
    </Suspense>
  );
}
