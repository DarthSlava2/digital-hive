"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function AnalyticsPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/?section=analytics");
  }, [router]);
  return <div className="workspace"><header className="page-heading"><div><p className="eyebrow">ПАСЕКА / ПОКАЗАТЕЛИ</p><h1>Аналитика</h1></div></header><p className="analytics-message">Открываем аналитику телеметрии…</p></div>;
}
