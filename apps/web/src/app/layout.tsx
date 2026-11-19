import type { Metadata } from "next";
import "./globals.css";
import { Sidebar } from "@/components/sidebar";
import { AuthProvider } from "@/components/auth-provider";
import { ApiaryProvider } from "@/components/apiary-provider";
import { BeekeepingAssistant } from "@/components/beekeeping-assistant";

export const metadata: Metadata = {
  title: "Цифровой улей",
  description: "Рабочее пространство мониторинга пасеки",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru">
      <body>
        <AuthProvider><ApiaryProvider><div className="app-shell">
          <Sidebar />
          <main className="main-content">{children}</main>
          <BeekeepingAssistant />
        </div></ApiaryProvider></AuthProvider>
      </body>
    </html>
  );
}
