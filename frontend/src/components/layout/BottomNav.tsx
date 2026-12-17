import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { MoreHorizontal, Settings, ShieldCheck } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/hooks/useAuth";
import { NAV_ITEMS } from "./navItems";

/** Schede fisse, nell'ordine usato anche da useSwipeNavigation */
export const NAV_ROUTES: string[] = ["/", "/performance", "/allocazione", "/transazioni"];

/* In portrait: icona + label. In landscape: solo icona (py ridotto, label nascosta) */
const TAB = "flex-1 flex flex-col items-center justify-center py-2 landscape:py-1 gap-0.5 text-[10px] font-medium transition-colors";
const ON = "text-brand-600 dark:text-brand-400";
const OFF = "text-gray-400 dark:text-slate-500";

export function BottomNav() {
  const { t } = useTranslation();
  const { isSuperAdmin } = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);

  const tabs = NAV_ROUTES.map((to) => NAV_ITEMS.find((i) => i.to === to)!);
  // Tutto ciò che non ha una scheda fissa sta nel pannello «Altro»
  const more = [
    ...NAV_ITEMS.filter((i) => !NAV_ROUTES.includes(i.to)),
    { to: "/impostazioni", label: "nav.settings", icon: Settings },
    ...(isSuperAdmin ? [{ to: "/admin", label: "nav.admin", icon: ShieldCheck }] : []),
  ];
  const inMore = more.some((i) => pathname.startsWith(i.to));

  useEffect(() => setOpen(false), [pathname]);

  return (
    <>
      {open && (
        <div className="fixed inset-0 z-50 flex flex-col justify-end md:hidden">
          <button type="button" aria-label={t("common.close")} className="flex-1 bg-black/40" onClick={() => setOpen(false)} />
          <div
            className="max-h-[75vh] overflow-y-auto rounded-t-2xl bg-white dark:bg-slate-900 border-t border-gray-200 dark:border-slate-700 p-3"
            style={{ paddingBottom: "calc(0.75rem + env(safe-area-inset-bottom))" }}
          >
            <div className="grid grid-cols-3 landscape:grid-cols-6 gap-2">
              {more.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    `flex flex-col items-center justify-center gap-1.5 rounded-xl px-1 py-3 text-center text-xs font-medium ${
                      isActive
                        ? "bg-brand-50 text-brand-600 dark:bg-brand-900/20 dark:text-brand-400"
                        : "text-gray-600 dark:text-slate-300 active:bg-gray-100 dark:active:bg-slate-800"
                    }`
                  }
                >
                  <Icon className="w-6 h-6" />
                  {t(label)}
                </NavLink>
              ))}
            </div>
          </div>
        </div>
      )}
      <nav
        className="fixed bottom-0 left-0 right-0 z-40 flex md:hidden bg-white dark:bg-slate-900 border-t border-gray-200 dark:border-slate-700"
        style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        {tabs.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) => `${TAB} ${isActive ? ON : OFF}`}
          >
            <Icon className="w-5 h-5" />
            <span className="landscape:hidden">{t(label)}</span>
          </NavLink>
        ))}
        <button type="button" aria-expanded={open} onClick={() => setOpen(true)} className={`${TAB} ${inMore ? ON : OFF}`}>
          <MoreHorizontal className="w-5 h-5" />
          <span className="landscape:hidden">{t("nav.more")}</span>
        </button>
      </nav>
    </>
  );
}
