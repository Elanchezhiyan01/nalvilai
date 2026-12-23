import { useEffect } from "react";
import { useLocation } from "react-router-dom";

const STACK_SELECTOR =
  ".card, .filter-panel, .ledger-strip, .trends-insufficient";
const BASE_TOP_PX = 64;
const STEP_PX = 10;
const MAX_INDEX = 8;

function getStackGroups(root) {
  const stacks = root.querySelectorAll(".page-stack");
  const groups = [];

  for (const stack of stacks) {
    // Skip sidebars inside workbench-grid so sticky <aside> isn't double-pinned.
    if (stack.tagName === "ASIDE") continue;

    const cards = Array.from(stack.children).filter((child) => {
      if (!child.matches?.(STACK_SELECTOR)) return false;
      return true;
    });

    if (cards.length >= 2) {
      groups.push(cards);
    }
  }

  return groups;
}

/**
 * Applies staggered CSS sticky offsets and subtle top-anchored scale shrink
 * as each opaque card rides up over the pinned card beneath it across all routes.
 */
export function useStackingCards(enabled = true) {
  const location = useLocation();

  useEffect(() => {
    if (!enabled || typeof document === "undefined" || typeof window === "undefined") {
      return undefined;
    }

    const root = document.getElementById("main-content");
    if (!root) return undefined;

    const reducedMotion = window.matchMedia?.(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    let groups = [];
    let rafId = 0;
    let indexRafId = 0;

    const clearAll = () => {
      root.querySelectorAll(".is-stack-card").forEach((el) => {
        el.classList.remove("is-stack-card");
        el.style.removeProperty("--stack-idx");
        el.style.removeProperty("--stack-z");
        el.style.removeProperty("--stack-scale");
      });
    };

    const updateScales = () => {
      rafId = 0;
      if (reducedMotion) return;

      for (const cards of groups) {
        for (let i = 0; i < cards.length; i += 1) {
          const card = cards[i];
          const next = cards[i + 1];
          if (!next) {
            card.style.setProperty("--stack-scale", "1");
            continue;
          }

          const idx = Math.min(i, MAX_INDEX);
          const pinnedTop = BASE_TOP_PX + idx * STEP_PX;
          const nextTop = next.getBoundingClientRect().top;
          const cardHeight = Math.max(card.getBoundingClientRect().height, 1);
          const coverStart = pinnedTop + Math.min(cardHeight, 260);
          const rawProgress = (coverStart - nextTop) / Math.min(cardHeight, 260);
          const progress = Math.max(0, Math.min(1, rawProgress));
          const scale = 1 - progress * 0.045;
          card.style.setProperty("--stack-scale", scale.toFixed(4));
        }
      }
    };

    const scheduleScaleUpdate = () => {
      if (rafId) return;
      rafId = window.requestAnimationFrame(updateScales);
    };

    const indexCards = () => {
      clearAll();
      groups = getStackGroups(root);
      for (const cards of groups) {
        cards.forEach((card, i) => {
          const idx = Math.min(i, MAX_INDEX);
          card.classList.add("is-stack-card");
          card.style.setProperty("--stack-idx", String(idx));
          card.style.setProperty("--stack-z", String(i + 1));
          card.style.setProperty("--stack-scale", "1");
        });
      }
      scheduleScaleUpdate();
    };

    indexCards();

    const scheduleIndex = () => {
      if (indexRafId) return;
      indexRafId = window.requestAnimationFrame(() => {
        indexRafId = 0;
        indexCards();
      });
    };

    const mo = new MutationObserver((mutations) => {
      const hasRelevantChange = mutations.some((m) => {
        const target = m.target;
        if (target?.nodeType !== 1) return true;
        return !target.closest?.(".recharts-wrapper");
      });
      if (hasRelevantChange) {
        scheduleIndex();
      }
    });
    mo.observe(root, { childList: true, subtree: true });

    window.addEventListener("scroll", scheduleScaleUpdate, { passive: true });
    window.addEventListener("resize", scheduleScaleUpdate, { passive: true });

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      if (indexRafId) window.cancelAnimationFrame(indexRafId);
      mo.disconnect();
      window.removeEventListener("scroll", scheduleScaleUpdate);
      window.removeEventListener("resize", scheduleScaleUpdate);
      clearAll();
    };
  }, [enabled, location.pathname]);
}
