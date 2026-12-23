import { HashRouter, Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { DataProvider, useData } from "../context/DataContext.jsx";
import { CropSelectionProvider } from "../context/CropSelectionContext.jsx";
import { Header } from "../components/Header.jsx";
import { FreshnessBanner } from "../components/FreshnessBanner.jsx";
import { GlobalSearchBar } from "../components/GlobalSearchBar.jsx";
import { MarketTicker } from "../components/MarketTicker.jsx";
import { LoadingState } from "../components/LoadingState.jsx";
import { ErrorState } from "../components/ErrorState.jsx";
import { useStackingCards } from "../hooks/useStackingCards.js";
import { AppRoutes } from "./routes.jsx";

function ShellContent() {
  const { t } = useTranslation();
  const { data, status, error, retry } = useData();
  useStackingCards(status === "ready");

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        {t("app.skipToContent")}
      </a>

      <Header />

      <main id="main-content" className="main-content">
        {status === "loading" && <LoadingState />}

        {status === "error" && (
          <ErrorState message={error?.message} onRetry={retry} />
        )}

        {status === "ready" && data && (
          <div className="page-stack">
            <FreshnessBanner
              metadata={data.metadata}
              unresolvedMarketRowsCount={data.unresolvedMarketRowsCount}
            />
            <GlobalSearchBar />
            <MarketTicker />
            <p className="top-unit-note">{t("app.footerNote")}</p>
            <AppRoutes />
          </div>
        )}
      </main>

      <footer className="site-footer">
        <div className="site-footer-inner">
          <nav className="footer-links" aria-label={t("nav.infoSection")}>
            <Link to="/about" className="footer-link">{t("nav.about")}</Link>
            <Link to="/methodology" className="footer-link">{t("nav.methodology")}</Link>
            <Link to="/help" className="footer-link">{t("nav.help")}</Link>
            <Link to="/privacy" className="footer-link">{t("nav.privacy")}</Link>
            <Link to="/terms" className="footer-link">{t("nav.terms")}</Link>
            <Link to="/contact" className="footer-link">{t("nav.contact")}</Link>
          </nav>
          <p className="footer-credit">{t("app.sourceCredit")}</p>
          {data?.metadata?.source_batch_id ? (
            <span className="mono-meta">{data.metadata.source_batch_id}</span>
          ) : null}
        </div>
      </footer>
    </div>
  );
}

export function App() {
  return (
    <DataProvider>
      <CropSelectionProvider>
        <HashRouter>
          <ShellContent />
        </HashRouter>
      </CropSelectionProvider>
    </DataProvider>
  );
}

export default App;
