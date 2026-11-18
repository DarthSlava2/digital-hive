"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const navigation = [
  { label: "Мониторинг", href: "/", icon: "◉" },
  { label: "Аналитика", href: "/analytics", icon: "⌁", section: "analytics" },
  { label: "Тревоги", href: "/alerts", icon: "△", section: "alerts" },
  { label: "Задачи", href: "/tasks", icon: "▤" },
  { label: "Журнал", href: "/journal", icon: "≡" },
  { label: "Схема пасеки", href: "/apiary", icon: "⌗" },
  { label: "Внешние риски", href: "/risks", icon: "◇" },
  { label: "Объявления", href: "/rentals", icon: "⌂" },
  { label: "Мои аренды", href: "/rentals#renter-cabinet", icon: "▤" },
  { label: "Этикетки", href: "/label", icon: "▤" },
  { label: "ВСД Меркурий", href: "/mercury", icon: "▤" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="sidebar">
      <Link className="brand" href="/" aria-label="Цифровой улей — мониторинг">
        <span className="brand-icon" aria-hidden="true">У</span>
        <span className="brand-name">цифровой<span>улей</span></span>
      </Link>

      <div className="nav-caption">ПАСЕКА</div>
      <nav className="navigation" aria-label="Основная навигация">
        {navigation.map((item) => {
          const itemPath = item.href.split("#")[0];
          const active = pathname === itemPath || (itemPath !== "/" && pathname.startsWith(`${itemPath}/`));
          return (
            <Link
              className={`nav-link${active ? " nav-link-active" : ""}`}
              href={item.section ? `/?section=${item.section}` : item.href}
              key={item.href}
              aria-current={active ? "page" : undefined}
              title={item.label}
            >
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        <span className="footer-dot" />
        <span>Платформа готова</span>
      </div>
    </aside>
  );
}
