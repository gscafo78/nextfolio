import {
  BarChart2,
  ArrowLeftRight,
  TrendingUp,
  PieChart,
  Calculator,
  Bell,
  Upload,
  Coins,
  ScanSearch,
  Eye,
  Sparkles,
  Compass,
  PiggyBank,
  Building2,
} from "lucide-react";

/** Pagine principali: condivise da Sidebar (desktop) e BottomNav (mobile). */
export const NAV_ITEMS = [
  { to: "/",            label: "nav.dashboard",    icon: BarChart2 },
  { to: "/transazioni", label: "nav.transactions", icon: ArrowLeftRight },
  { to: "/performance", label: "nav.performance",  icon: TrendingUp },
  { to: "/allocazione", label: "nav.allocation",   icon: PieChart },
  { to: "/depositi",    label: "nav.deposits",     icon: PiggyBank },
  { to: "/previdenza",  label: "nav.pension",      icon: Building2 },
  { to: "/fiscale",     label: "nav.tax",          icon: Calculator },
  { to: "/dividendi",   label: "nav.dividends",    icon: Coins },
  { to: "/xray",        label: "nav.xray",         icon: ScanSearch },
  { to: "/watchlist",   label: "nav.watchlist",    icon: Eye },
  { to: "/pianifica",   label: "nav.planning",     icon: Compass },
  { to: "/ai",          label: "nav.ai",           icon: Sparkles },
  { to: "/alert",       label: "nav.alerts",       icon: Bell },
  { to: "/import",      label: "nav.import",       icon: Upload },
] as const;
