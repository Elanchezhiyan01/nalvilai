import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { formatDateDisplay, formatPricePerQuintal } from "../utils/format.js";

function useSpringNumber(target) {
  const numTarget = Number(target);
  const valid = Number.isFinite(numTarget) && numTarget >= 0;
  const [display, setDisplay] = useState(valid ? numTarget : null);
  const currentRef = useRef(valid ? numTarget : 0);

  useEffect(() => {
    if (!valid) {
      setDisplay(null);
      return undefined;
    }

    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      currentRef.current = numTarget;
      setDisplay(numTarget);
      return undefined;
    }

    let raf = 0;
    let x = currentRef.current;
    let v = 0;
    let last = performance.now();
    const K = 240;
    const C = 22;

    const tick = (now) => {
      const dt = Math.min((now - last) / 1000, 0.04);
      last = now;
      v += (-K * (x - numTarget) - C * v) * dt;
      x += v * dt;

      if (Math.abs(x - numTarget) < 0.04 && Math.abs(v) < 0.08) {
        currentRef.current = numTarget;
        setDisplay(numTarget);
        return;
      }

      currentRef.current = x;
      setDisplay(x);
      raf = requestAnimationFrame(tick);
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [numTarget, valid]);

  return display;
}

const REST_ANGLE = -4;

export function PriceTag({
  cropKey,
  cropNameTa,
  cropNameEn,
  latestDate,
  bestMarketShort,
  pricePerKgText,
  pricePerQuintal,
  swingKey,
  headingId,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "en" ? "en" : "ta";
  const tagRef = useRef(null);
  const physRef = useRef({
    angle: REST_ANGLE,
    vel: 0,
    dragging: false,
    startX: 0,
    lastX: 0,
    lastT: 0,
    raf: 0,
  });

  const isReduced = () =>
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  const applyAngle = (deg) => {
    if (tagRef.current) {
      tagRef.current.style.setProperty("--tag-angle", `${deg.toFixed(2)}deg`);
    }
  };

  const startPendulum = () => {
    const p = physRef.current;
    if (p.raf || isReduced()) return;
    p.lastT = performance.now();
    const tick = (now) => {
      const dt = Math.min((now - p.lastT) / 1000, 0.04);
      p.lastT = now;
      // Damped harmonic pendulum returning to REST_ANGLE (-4deg)
      const acc = -95 * (p.angle - REST_ANGLE) - 4.2 * p.vel;
      p.vel += acc * dt;
      p.angle += p.vel * dt;

      if (Math.abs(p.angle - REST_ANGLE) < 0.05 && Math.abs(p.vel) < 0.1) {
        p.angle = REST_ANGLE;
        p.vel = 0;
        p.raf = 0;
        applyAngle(REST_ANGLE);
        return;
      }
      applyAngle(p.angle);
      p.raf = requestAnimationFrame(tick);
    };
    p.raf = requestAnimationFrame(tick);
  };

  useEffect(() => {
    return () => {
      if (physRef.current.raf) cancelAnimationFrame(physRef.current.raf);
    };
  }, []);

  // Gentle kick when crop changes
  useEffect(() => {
    if (isReduced()) return;
    const p = physRef.current;
    p.vel = -58;
    startPendulum();
  }, [swingKey]);

  const handlePointerDown = (event) => {
    if (isReduced()) return;
    const p = physRef.current;
    if (p.raf) {
      cancelAnimationFrame(p.raf);
      p.raf = 0;
    }
    p.dragging = true;
    p.startX = event.clientX;
    p.lastX = event.clientX;
    p.lastT = performance.now();
    p.vel = 0;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    event.currentTarget.classList.add("is-dragging");
  };

  const handlePointerMove = (event) => {
    const p = physRef.current;
    if (!p.dragging) return;
    const now = performance.now();
    const dt = Math.max((now - p.lastT) / 1000, 0.008);
    const dx = event.clientX - p.startX;
    const stepX = event.clientX - p.lastX;
    p.lastX = event.clientX;
    p.lastT = now;

    // Pull opposite slightly so dragging right tilts the bottom right
    const clamped = Math.max(-24, Math.min(20, REST_ANGLE - dx * 0.14));
    p.vel = Math.max(-180, Math.min(180, -(stepX / dt) * 0.16));
    p.angle = clamped;
    applyAngle(clamped);
  };

  const handlePointerUp = (event) => {
    const p = physRef.current;
    if (!p.dragging) return;
    p.dragging = false;
    event.currentTarget.classList.remove("is-dragging");
    // Tiny nudge if user just tapped the tag without dragging
    if (Math.abs(event.clientX - p.startX) < 6) {
      p.vel = p.angle <= REST_ANGLE ? 75 : -75;
    }
    startPendulum();
  };

  const formattedDate = latestDate
    ? formatDateDisplay(latestDate, lang)
    : "—";
  const quintalText = formatPricePerQuintal(pricePerQuintal, lang);
  const kgDisplay = pricePerKgText === "—" ? "—" : `₹${pricePerKgText}`;
  const targetKg =
    Number.isFinite(Number(pricePerQuintal)) && Number(pricePerQuintal) > 0
      ? Number(pricePerQuintal) / 100
      : null;
  const animatedKg = useSpringNumber(targetKg);
  const animatedKgText =
    animatedKg === null
      ? "—"
      : Number.isInteger(Math.round(animatedKg * 10) / 10)
        ? String(Math.round(animatedKg))
        : (Math.round(animatedKg * 10) / 10).toFixed(1);

  const primaryCropName = lang === "en" ? cropNameEn : cropNameTa;
  const secondaryCropName = lang === "en" ? cropNameTa : cropNameEn;

  const ariaLabel = t("hero.tagAriaLabel", {
    crop: primaryCropName,
    priceKg: kgDisplay,
    market: bestMarketShort,
    date: formattedDate,
  });

  return (
    <div className="hero-tag-rig">
      <div className="hero-nail" aria-hidden="true" />
      <svg
        className="hero-string"
        viewBox="0 0 80 56"
        width="80"
        height="56"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M40 4 C24 20, 26 42, 40 54 C54 42, 56 20, 40 4 Z"
          stroke="var(--crate-wood)"
          strokeWidth="2.6"
          strokeLinecap="round"
        />
      </svg>

      <article
        ref={tagRef}
        className="price-tag"
        aria-label={ariaLabel}
        data-crop={cropKey}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <div className="price-tag-hole" aria-hidden="true" />

        <div className="price-tag-body">
          <div className="price-tag-stamp" aria-label={t("hero.dateStampLabel")}>
            <span className="price-tag-stamp-kicker">
              {t("hero.dateStampLabel")}
            </span>
            <span className="price-tag-stamp-date tabular-nums">
              {formattedDate}
            </span>
          </div>

          <h1
            id={headingId}
            className={`price-tag-crop ${lang === "ta" ? "font-tamil" : ""}`}
          >
            {primaryCropName}
          </h1>
          {secondaryCropName && secondaryCropName !== primaryCropName ? (
            <p className="price-tag-crop-sub">{secondaryCropName}</p>
          ) : null}

          <div className="price-tag-kg-wrap">
            <span className="price-tag-kg-value tabular-nums">
              {pricePerKgText === "—" ? (
                "—"
              ) : (
                <>
                  <span className="price-tag-rupee" aria-hidden="true">₹</span>
                  <span>{animatedKgText}</span>
                </>
              )}
            </span>
            <span className="price-tag-kg-unit">{t("hero.perKgUnit")}</span>
          </div>

          <p className="price-tag-quintal tabular-nums">{quintalText}</p>
        </div>

        <div className="price-tag-kolam kolam-border" aria-hidden="true" />
      </article>
    </div>
  );
}
