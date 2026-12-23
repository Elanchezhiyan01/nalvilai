import { useEffect, useState } from "react";

const MOBILE_MEDIA_QUERY = "(max-width: 767px)";
const COMPACT_MEDIA_QUERY = "(max-width: 640px)";

function checkQueryOrPreview(query) {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  const hasPreviewAttr =
    document.documentElement.getAttribute("data-viewport") === "mobile";
  const matchesWidth =
    typeof window.matchMedia === "function" &&
    window.matchMedia(query).matches;
  return hasPreviewAttr || matchesWidth;
}

function useViewportMatch(query) {
  const [matches, setMatches] = useState(() => checkQueryOrPreview(query));

  useEffect(() => {
    if (typeof window === "undefined" || typeof document === "undefined") {
      return undefined;
    }

    const sync = () => setMatches(checkQueryOrPreview(query));
    sync();

    const mql =
      typeof window.matchMedia === "function"
        ? window.matchMedia(query)
        : null;

    if (mql) {
      if (typeof mql.addEventListener === "function") {
        mql.addEventListener("change", sync);
      } else if (typeof mql.addListener === "function") {
        mql.addListener(sync);
      }
    }

    let observer = null;
    if (typeof MutationObserver === "function") {
      observer = new MutationObserver(sync);
      observer.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-viewport"],
      });
    }

    return () => {
      if (mql) {
        if (typeof mql.removeEventListener === "function") {
          mql.removeEventListener("change", sync);
        } else if (typeof mql.removeListener === "function") {
          mql.removeListener(sync);
        }
      }
      if (observer) {
        observer.disconnect();
      }
    };
  }, [query]);

  return matches;
}

/**
 * Reactively tracks whether the app is in card/mobile layout (<= 767px)
 * or temporary mobile dev preview (`data-viewport="mobile"`).
 */
export function useMobileViewport() {
  return useViewportMatch(MOBILE_MEDIA_QUERY);
}

/**
 * Reactively tracks compact mobile screens (<= 640px) or mobile dev preview
 * for short Tamil labels.
 */
export function useCompactViewport() {
  return useViewportMatch(COMPACT_MEDIA_QUERY);
}
