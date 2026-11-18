"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function AlertsPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/?section=alerts");
  }, [router]);
  return <div className="workspace"><header className="page-heading"><div><p className="eyebrow">ПАСЕКА / СОБЫТИЯ</p><h1>Тревоги</h1></div></header><p className="analytics-message">Открываем ленту тревог…</p></div>;
}
