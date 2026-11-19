import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = { title: "Кабинет работника · Цифровой улей", description: "Рабочий кабинет пасеки" };

export default function WorkerLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ru"><body>{children}</body></html>;
}
