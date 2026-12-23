import { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  ArrowLeftRight,
  BarChart3,
  BookOpen,
  Calculator,
  FileText,
  HelpCircle,
  Home,
  Info,
  Layers,
  LayoutGrid,
  Mail,
  Shield,
  ShieldCheck,
  Table,
  TrendingUp,
} from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@tamildesignsystem/react";
import { BrandMark, MenuIcon } from "./Icons.jsx";
import { LanguageSwitcher } from "./LanguageSwitcher.jsx";
import { MeniscusTabBar } from "./MeniscusTabBar.jsx";
import { ModeToggle } from "./ModeToggle.jsx";
import { ThemeToggle } from "./ThemeToggle.jsx";

const FARMER_NAV = [
  { to: "/", labelKey: "nav.dashboard", icon: Home, end: true },
  { to: "/prices", labelKey: "nav.prices", icon: Table },
  { to: "/compare", labelKey: "nav.compare", icon: ArrowLeftRight },
  { to: "/calculator", labelKey: "nav.calculator", icon: Calculator },
];

const ANALYST_NAV = [
  { to: "/analyst", labelKey: "nav.overview", icon: BarChart3, end: true },
  { to: "/analyst/commodity", labelKey: "nav.commodity", icon: Layers },
  { to: "/analyst/district", labelKey: "nav.district", icon: LayoutGrid },
  { to: "/analyst/trends", labelKey: "nav.trends", icon: TrendingUp },
  { to: "/analyst/quality", labelKey: "nav.quality", icon: ShieldCheck },
];

const INFO_NAV = [
  { to: "/about", labelKey: "nav.about", icon: Info },
  { to: "/methodology", labelKey: "nav.methodology", icon: BookOpen },
  { to: "/help", labelKey: "nav.help", icon: HelpCircle },
  { to: "/privacy", labelKey: "nav.privacy", icon: Shield },
  { to: "/terms", labelKey: "nav.terms", icon: FileText },
  { to: "/contact", labelKey: "nav.contact", icon: Mail },
];

export function Header() {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";
  const location = useLocation();
  const navigate = useNavigate();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const isAnalyst = location.pathname.startsWith("/analyst");
  const rawItems = isAnalyst ? ANALYST_NAV : FARMER_NAV;
  const navItems = rawItems.map((item) => ({
    name: t(item.labelKey),
    url: item.to,
    icon: item.icon,
    end: item.end,
  }));
  const activeNavIndex = Math.max(
    0,
    navItems.findIndex((item) =>
      item.end
        ? location.pathname === item.url
        : location.pathname.startsWith(item.url)
    )
  );
  const sectionKey = isAnalyst ? "nav.analystSection" : "nav.farmerSection";

  return (
    <>
      <header className={`site-header${scrolled ? " is-scrolled" : ""}`}>
        <div className="header-inner">
          <div className="header-left">
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label={t("app.menuToggle")}
              aria-expanded={drawerOpen}
              onClick={() => setDrawerOpen(true)}
            >
              <MenuIcon size={18} />
            </button>
            <NavLink to={isAnalyst ? "/analyst" : "/"} className="brand-link">
              <span className="brand-mark">
                <BrandMark size={18} />
              </span>
              <span className="brand-text-group">
                <span className={`brand-title ${isTamil ? "font-tamil" : ""}`}>
                  {t("app.title")}
                </span>
                <span className={`brand-subtitle ${isTamil ? "font-tamil" : ""}`}>
                  {t("app.subtitle")}
                </span>
              </span>
            </NavLink>
          </div>

          <div className="header-right">
            <div className="desktop-only-control">
              <ModeToggle />
            </div>
            <ThemeToggle />
            <LanguageSwitcher compact />
          </div>
        </div>
      </header>

      <nav
        className="meniscus-dock"
        aria-label={t("app.primaryNavLabel")}
      >
        <MeniscusTabBar
          items={navItems}
          value={activeNavIndex}
          onChange={(idx) => {
            const target = navItems[idx];
            if (target && target.url !== location.pathname) {
              navigate(target.url);
            }
          }}
          isTamil={isTamil}
          ariaLabel={t("app.primaryNavLabel")}
        />
      </nav>

      <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
        <SheetContent
          side="left"
          className="bg-[var(--bg-sidebar)] border-[var(--border-hairline)] p-4 flex flex-col gap-5"
        >
          <SheetHeader className="text-left pr-8">
            <SheetTitle className={isTamil ? "font-tamil tamil-heading" : ""}>
              {t("app.title")}
            </SheetTitle>
          </SheetHeader>

          <ModeToggle fullWidth onNavigate={() => setDrawerOpen(false)} />

          <nav aria-label={t("app.primaryNavLabel")}>
            <p className={`sidebar-section-label ${isTamil ? "font-tamil tamil-label" : ""}`}>
              {t(sectionKey)}
            </p>
            <ul className="nav-list">
              {rawItems.map((item) => {
                const IconComponent = item.icon;
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.end}
                      className="nav-link"
                      onClick={() => setDrawerOpen(false)}
                    >
                      <span className="nav-link-icon">
                        <IconComponent size={16} />
                      </span>
                      <span className={isTamil ? "font-tamil tamil-body" : ""}>
                        {t(item.labelKey)}
                      </span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </nav>

          <nav aria-label={t("nav.infoSection")}>
            <p className={`sidebar-section-label ${isTamil ? "font-tamil tamil-label" : ""}`}>
              {t("nav.infoSection")}
            </p>
            <ul className="nav-list">
              {INFO_NAV.map((item) => {
                const IconComponent = item.icon;
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      className="nav-link"
                      onClick={() => setDrawerOpen(false)}
                    >
                      <span className="nav-link-icon">
                        <IconComponent size={16} />
                      </span>
                      <span className={isTamil ? "font-tamil tamil-body" : ""}>
                        {t(item.labelKey)}
                      </span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </nav>

          <div className="mt-auto">
            <LanguageSwitcher />
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
