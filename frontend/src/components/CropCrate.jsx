import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

const CRATE_LOADERS = {
  Tomato: () => import("../assets/crates/tomato.svg"),
  Onion: () => import("../assets/crates/onion.svg"),
  Turmeric: () => import("../assets/crates/turmeric.svg"),
  Banana: () => import("../assets/crates/banana.svg"),
  Coconut: () => import("../assets/crates/coconut.svg"),
  "Green Chilli": () => import("../assets/crates/chilli.svg"),
  "Paddy(Dhan)(Common)": () => import("../assets/crates/paddy.svg"),
  Brinjal: () => import("../assets/crates/brinjal.svg"),
};

const PRODUCE_COUNT = 5;

export function CropCrate({ cropKey, bestMarketShort }) {
  const { t } = useTranslation();
  const [produceSrc, setProduceSrc] = useState(null);
  const wrapRef = useRef(null);

  const handlePointerMove = (event) => {
    const el = wrapRef.current;
    if (!el) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const nx = ((event.clientX - rect.left) / rect.width - 0.5) * 2;
    const ny = ((event.clientY - rect.top) / rect.height - 0.5) * 2;
    el.style.setProperty("--crate-px", `${(nx * 6).toFixed(2)}px`);
    el.style.setProperty("--crate-py", `${(ny * 4).toFixed(2)}px`);
    el.style.setProperty("--crate-rx", `${(-ny * 4).toFixed(2)}deg`);
    el.style.setProperty("--crate-ry", `${(nx * 5).toFixed(2)}deg`);
  };

  const handlePointerLeave = () => {
    const el = wrapRef.current;
    if (!el) return;
    el.style.setProperty("--crate-px", "0px");
    el.style.setProperty("--crate-py", "0px");
    el.style.setProperty("--crate-rx", "0deg");
    el.style.setProperty("--crate-ry", "0deg");
  };

  useEffect(() => {
    let active = true;
    const loader = CRATE_LOADERS[cropKey];
    if (!loader) {
      setProduceSrc(null);
      return undefined;
    }

    loader()
      .then((mod) => {
        if (active) {
          setProduceSrc(mod.default || null);
        }
      })
      .catch(() => {
        if (active) {
          setProduceSrc(null);
        }
      });

    return () => {
      active = false;
    };
  }, [cropKey]);

  return (
    <div
      ref={wrapRef}
      className="crop-crate-wrap"
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
    >
      <div
        key={produceSrc ? `${cropKey}-${produceSrc}` : "empty"}
        className="crop-crate-produce"
        aria-hidden="true"
      >
        {produceSrc
          ? Array.from({ length: PRODUCE_COUNT }, (_, idx) => (
              <img
                key={idx}
                src={produceSrc}
                alt=""
                width="54"
                height="54"
                className="crop-crate-item"
                style={{ "--drop-delay": `${idx * 45}ms` }}
              />
            ))
          : null}
      </div>

      <div className="crop-crate-box">
        <div className="crop-crate-slats" aria-hidden="true">
          <span className="crop-crate-slat" />
          <span className="crop-crate-slat" />
          <span className="crop-crate-slat" />
        </div>

        <span className="crop-crate-screw crop-crate-screw--tl" aria-hidden="true" />
        <span className="crop-crate-screw crop-crate-screw--tr" aria-hidden="true" />
        <span className="crop-crate-screw crop-crate-screw--bl" aria-hidden="true" />
        <span className="crop-crate-screw crop-crate-screw--br" aria-hidden="true" />

        <div className="crop-crate-label">
          <span>
            {t("hero.bestPriceLabel", { market: bestMarketShort })}
          </span>
        </div>
      </div>
    </div>
  );
}
