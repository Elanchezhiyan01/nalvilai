import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { LoadingState } from "../components/LoadingState.jsx";
import { Dashboard } from "../pages/farmer/Dashboard.jsx";
import { Prices } from "../pages/farmer/Prices.jsx";
import { Compare } from "../pages/farmer/Compare.jsx";
import { Calculator } from "../pages/farmer/Calculator.jsx";

const Overview = lazy(() =>
  import("../pages/analyst/Overview.jsx").then((m) => ({
    default: m.Overview,
  }))
);
const Commodity = lazy(() =>
  import("../pages/analyst/Commodity.jsx").then((m) => ({
    default: m.Commodity,
  }))
);
const District = lazy(() =>
  import("../pages/analyst/District.jsx").then((m) => ({
    default: m.District,
  }))
);
const Trends = lazy(() =>
  import("../pages/analyst/Trends.jsx").then((m) => ({ default: m.Trends }))
);
const Quality = lazy(() =>
  import("../pages/analyst/Quality.jsx").then((m) => ({
    default: m.Quality,
  }))
);

const About = lazy(() =>
  import("../pages/info/About.jsx").then((m) => ({ default: m.About }))
);
const Privacy = lazy(() =>
  import("../pages/info/Privacy.jsx").then((m) => ({ default: m.Privacy }))
);
const Terms = lazy(() =>
  import("../pages/info/Terms.jsx").then((m) => ({ default: m.Terms }))
);
const Methodology = lazy(() =>
  import("../pages/info/Methodology.jsx").then((m) => ({
    default: m.Methodology,
  }))
);
const Help = lazy(() =>
  import("../pages/info/Help.jsx").then((m) => ({ default: m.Help }))
);
const Contact = lazy(() =>
  import("../pages/info/Contact.jsx").then((m) => ({ default: m.Contact }))
);
const NotFound = lazy(() =>
  import("../pages/info/NotFound.jsx").then((m) => ({ default: m.NotFound }))
);

export function AppRoutes() {
  return (
    <Suspense fallback={<LoadingState />}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/prices" element={<Prices />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/calculator" element={<Calculator />} />

        <Route path="/analyst" element={<Overview />} />
        <Route path="/analyst/commodity" element={<Commodity />} />
        <Route path="/analyst/district" element={<District />} />
        <Route path="/analyst/trends" element={<Trends />} />
        <Route path="/analyst/quality" element={<Quality />} />

        <Route path="/about" element={<About />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/methodology" element={<Methodology />} />
        <Route path="/help" element={<Help />} />
        <Route path="/contact" element={<Contact />} />

        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}
