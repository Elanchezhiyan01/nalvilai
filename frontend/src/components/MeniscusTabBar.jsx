import {
  isValidElement,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

const PALETTE = {
  dark: {
    plateHi: "#101e29",
    plateLo: "#09131a",
    rim: "#2a3944",
    rimHi: 0.72,
    rimLo: 0.16,
    iconOff: "#85919a",
    iconOn: "#000408",
    labelOn: "#32c364",
    shadow: "rgba(0, 0, 0, .48)",
    cast: "rgba(0, 0, 0, .64)",
    accent: "#2fbc5b",
  },
  light: {
    plateHi: "#ffffff",
    plateLo: "#e9f3fc",
    rim: "#d3e0ea",
    rimHi: 0.95,
    rimLo: 0.45,
    iconOff: "#4c575f",
    iconOn: "#ffffff",
    labelOn: "#007a2e",
    shadow: "rgba(9, 19, 26, .14)",
    cast: "rgba(9, 19, 26, .20)",
    accent: "#00a33d",
  },
};

const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
const smooth = (t) => t * t * (3 - 2 * t);
const reach = (s, rb, by) =>
  Math.sqrt(Math.max((s + rb) ** 2 - (s - by) ** 2, 1));

function hexRgb(s) {
  const h = String(s || "#00a33d").trim().replace("#", "");
  const n = parseInt(h.length === 3 ? h.replace(/./g, "$&$&") : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function mixRgb(a, b, t) {
  return `${Math.round(a[0] + (b[0] - a[0]) * t)} ${Math.round(
    a[1] + (b[1] - a[1]) * t
  )} ${Math.round(a[2] + (b[2] - a[2]) * t)}`;
}

function socketPath(g, bx, rb, sL, sR) {
  const { W, H, R } = g;
  const by = 0;
  const wing = (s, side) => {
    const L = s + rb;
    const sx = bx + side * reach(s, rb, by);
    return { sx, tx: sx + ((bx - sx) / L) * s, ty: s + ((by - s) / L) * s };
  };
  const A = wing(sL, -1);
  const B = wing(sR, 1);
  const a0 = Math.atan2(A.ty - by, A.tx - bx);
  const a1 = Math.atan2(B.ty - by, B.tx - bx);
  let sweep = ((a0 - a1) * 180) / Math.PI;
  while (sweep < 0) sweep += 360;
  const large = sweep > 180 ? 1 : 0;
  const n = (v) => v.toFixed(2);
  return (
    `M0 ${n(R)}A${n(R)} ${n(R)} 0 0 1 ${n(R)} 0` +
    `L${n(clamp(A.sx, R, W - R))} 0` +
    `A${n(sL)} ${n(sL)} 0 0 1 ${n(A.tx)} ${n(A.ty)}` +
    `A${n(rb)} ${n(rb)} 0 ${large} 0 ${n(B.tx)} ${n(B.ty)}` +
    `A${n(sR)} ${n(sR)} 0 0 1 ${n(clamp(B.sx, R, W - R))} 0` +
    `L${n(W - R)} 0A${n(R)} ${n(R)} 0 0 1 ${n(W)} ${n(R)}` +
    `L${n(W)} ${n(H - R)}A${n(R)} ${n(R)} 0 0 1 ${n(W - R)} ${n(H)}` +
    `L${n(R)} ${n(H)}A${n(R)} ${n(R)} 0 0 1 0 ${n(H - R)}Z`
  );
}

function useDocumentDarkMode() {
  const [isDark, setIsDark] = useState(() =>
    typeof document !== "undefined"
      ? document.documentElement.classList.contains("dark")
      : false
  );

  useEffect(() => {
    if (typeof document === "undefined" || typeof MutationObserver !== "function") {
      return undefined;
    }
    const sync = () =>
      setIsDark(document.documentElement.classList.contains("dark"));
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => observer.disconnect();
  }, []);

  return isDark;
}

/**
 * Meniscus liquid bottom navigation bar adapted to the app's Light/Dark palette
 * with a subtle emerald fill glow (no loud outer neon aura) and drag support.
 */
export function MeniscusTabBar({
  items = [],
  value,
  defaultValue = 0,
  onChange,
  theme,
  stiffness = 140,
  liquid = 1,
  height = 60,
  isTamil = false,
  ariaLabel = "Sections",
  className = "",
}) {
  const docIsDark = useDocumentDarkMode();
  const activeTheme = theme || (docIsDark ? "dark" : "light");
  const pal = PALETTE[activeTheme];
  const uid = useId().replace(/:/g, "");
  const [inner, setInner] = useState(defaultValue);
  const current = clamp(value ?? inner, 0, Math.max(0, items.length - 1));
  const [ready, setReady] = useState(false);

  const dockRef = useRef(null);
  const pathRef = useRef(null);
  const svgRef = useRef(null);
  const beadRef = useRef(null);
  const tabRefs = useRef([]);

  const geo = useRef({
    W: 0,
    H: 0,
    R: 16,
    D: 48,
    RB: 30,
    S: 10,
    slots: [],
    span: 72,
  });
  const sim = useRef({ x: 0, v: 0, target: 0, dragging: false, raf: 0, last: 0 });
  const drag = useRef({ pid: -1, startX: 0, suppress: false });
  const accents = useRef([]);
  accents.current = items.map((it) => hexRgb(it.accent || pal.accent));
  const opts = useRef({ stiffness, liquid });
  opts.current = { stiffness, liquid };

  const reduced = () =>
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  const paint = useCallback(() => {
    const g = geo.current;
    const s = sim.current;
    const path = pathRef.current;
    const bead = beadRef.current;
    const dock = dockRef.current;
    if (!path || !bead || !dock || !g.slots.length) return;

    const q =
      clamp(s.v / 1100, -1, 1) *
      (s.dragging ? 0.5 : 1) *
      opts.current.liquid;
    const mag = Math.abs(q);
    const sL = clamp(g.S * (1 + 0.06 * mag + 0.4 * q), g.S * 0.55, g.S * 2.1);
    const sR = clamp(g.S * (1 + 0.06 * mag - 0.4 * q), g.S * 0.55, g.S * 2.1);
    path.setAttribute("d", socketPath(g, s.x, g.RB, sL, sR));

    const sx = 1 + 0.06 * Math.min(mag, 1);
    bead.style.transform = `translate3d(${s.x.toFixed(
      2
    )}px,0,0) scale(${sx.toFixed(3)},${(1 / sx).toFixed(3)})`;

    let near = 0;
    let nd = Infinity;
    g.slots.forEach((slot, i) => {
      const dx = Math.abs(s.x - slot);
      if (dx < nd) {
        nd = dx;
        near = i;
      }
      tabRefs.current[i]?.style.setProperty(
        "--mn-t",
        smooth(clamp(1 - dx / (g.span * 0.55), 0, 1)).toFixed(3)
      );
    });
    const side = s.x >= g.slots[near] ? 1 : -1;
    const other = clamp(near + side, 0, g.slots.length - 1);
    const t =
      other === near
        ? 0
        : clamp(Math.abs(s.x - g.slots[near]) / g.span, 0, 1);
    const ac = accents.current;
    if (ac[near] && ac[other]) {
      dock.style.setProperty("--mn-glow", mixRgb(ac[near], ac[other], t));
    }
  }, []);

  const loop = useCallback(
    (now) => {
      const s = sim.current;
      s.raf = 0;
      const dt = Math.min((now - s.last) / 1000, 1 / 30);
      s.last = now;
      const K = s.dragging ? 900 : opts.current.stiffness;
      const C = 2 * Math.sqrt(K);
      let step = dt;
      while (step > 0) {
        const h = Math.min(step, 1 / 240);
        s.v += (-K * (s.x - s.target) - C * s.v) * h;
        s.x += s.v * h;
        step -= h;
      }
      if (Math.abs(s.x - s.target) > 0.05 || Math.abs(s.v) > 0.6 || s.dragging) {
        paint();
        s.raf = requestAnimationFrame(loop);
      } else {
        s.x = s.target;
        s.v = 0;
        paint();
      }
    },
    [paint]
  );

  const run = useCallback(() => {
    const s = sim.current;
    if (s.raf) return;
    s.last = performance.now();
    s.raf = requestAnimationFrame(loop);
  }, [loop]);

  const jumpTo = useCallback(
    (to, animate) => {
      const s = sim.current;
      s.target = to;
      if (!animate || (reduced() && !s.dragging)) {
        s.x = to;
        s.v = 0;
        paint();
        return;
      }
      run();
    },
    [paint, run]
  );

  const measure = useCallback(() => {
    const dock = dockRef.current;
    if (!dock || items.length === 0) return false;
    const r = dock.getBoundingClientRect();
    const W = Math.round(r.width);
    const H = Math.round(r.height);
    if (W < 40 || H < 30) return false;
    const g = geo.current;
    g.slots = tabRefs.current.slice(0, items.length).map((tab) => {
      if (!tab) return 0;
      const b = tab.getBoundingClientRect();
      return b.left - r.left + b.width / 2;
    });
    g.span = g.slots.length > 1 ? g.slots[1] - g.slots[0] : W;
    g.W = W;
    g.H = H;
    g.R = clamp(H * 0.22, 14, 20);
    let D = Math.min(H * 0.66, g.span * 0.78);
    const room = g.slots[0] - g.R - 6;
    if (room > 10) {
      for (let i = 0; i < 3; i++) {
        const hw = reach(D * 0.22, D / 2 + 6, 0);
        if (hw <= room) break;
        D *= room / hw;
      }
    }
    g.D = Math.max(Math.round(D), 32);
    g.S = g.D * 0.22;
    g.RB = g.D / 2 + 6;
    svgRef.current?.setAttribute("viewBox", `0 0 ${W} ${H}`);
    dock.style.setProperty("--mn-bead", `${g.D}px`);
    dock.style.setProperty("--mn-rise", `${(H * 0.48).toFixed(1)}px`);
    dock.style.setProperty("--mn-r", `${g.R.toFixed(1)}px`);
    return true;
  }, [items.length]);

  const currentRef = useRef(current);
  currentRef.current = current;

  useLayoutEffect(() => {
    const dock = dockRef.current;
    if (!dock) return;
    const layout = () => {
      if (!measure()) return;
      const s = sim.current;
      if (s.raf) cancelAnimationFrame(s.raf);
      s.raf = 0;
      s.x = s.target = geo.current.slots[currentRef.current] ?? 0;
      s.v = 0;
      paint();
      setReady(true);
    };
    layout();
    const ro = new ResizeObserver(layout);
    ro.observe(dock);
    return () => {
      ro.disconnect();
      cancelAnimationFrame(sim.current.raf);
      sim.current.raf = 0;
    };
  }, [measure, paint, items.length]);

  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const slot = geo.current.slots[current];
    if (slot !== undefined) jumpTo(slot, true);
  }, [current, jumpTo]);

  useEffect(() => {
    paint();
  }, [activeTheme, paint]);

  const select = (i, focus = false) => {
    if (items.length === 0) return;
    const n = (i + items.length) % items.length;
    if (value === undefined) setInner(n);
    onChange?.(n);
    if (n === current) jumpTo(geo.current.slots[n], true);
    if (focus) tabRefs.current[n]?.focus();
  };

  const onKeyDown = (e) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[
      e.key
    ];
    let next = null;
    if (step) next = current + step;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = items.length - 1;
    if (next === null) return;
    e.preventDefault();
    select(next, true);
  };

  const onPointerDown = (e) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    drag.current = { pid: e.pointerId, startX: e.clientX, suppress: false };
  };

  const onPointerMove = (e) => {
    const d = drag.current;
    const s = sim.current;
    const dock = dockRef.current;
    if (e.pointerId !== d.pid || !dock || geo.current.slots.length === 0) return;
    if (!s.dragging && Math.abs(e.clientX - d.startX) < 7) return;
    if (!s.dragging) {
      s.dragging = true;
      d.suppress = true;
      dock.dataset.dragging = "";
      dock.setPointerCapture(d.pid);
    }
    e.preventDefault();
    const g = geo.current;
    s.target = clamp(
      e.clientX - dock.getBoundingClientRect().left,
      g.slots[0],
      g.slots[g.slots.length - 1]
    );
    run();
  };

  const release = (e) => {
    const d = drag.current;
    const s = sim.current;
    if (e.pointerId !== d.pid) return;
    d.pid = -1;
    if (!s.dragging) return;
    s.dragging = false;
    delete dockRef.current?.dataset.dragging;
    let near = 0;
    let nd = Infinity;
    geo.current.slots.forEach((slot, i) => {
      const dist = Math.abs(s.target - slot);
      if (dist < nd) {
        nd = dist;
        near = i;
      }
    });
    select(near);
    setTimeout(() => {
      drag.current.suppress = false;
    }, 0);
  };

  tabRefs.current = tabRefs.current.slice(0, items.length);

  return (
    <div
      ref={dockRef}
      className={`mn-dock relative w-full select-none ${className}`.trim()}
      style={{
        height,
        touchAction: "pan-y",
        WebkitTapHighlightColor: "transparent",
      }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={release}
      onPointerCancel={release}
    >
      <span
        aria-hidden
        className="mn-ground-shadow"
        style={{
          background: pal.plateLo,
          boxShadow: `0 8px 18px -6px ${pal.cast}, 0 22px 44px -16px ${pal.cast}`,
        }}
      />

      <svg
        ref={svgRef}
        aria-hidden
        focusable="false"
        preserveAspectRatio="none"
        className="mn-plate-svg"
        style={{ filter: `drop-shadow(0 6px 14px ${pal.shadow})` }}
      >
        <defs>
          <linearGradient id={`mn-plate-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={pal.plateHi} />
            <stop offset="1" stopColor={pal.plateLo} />
          </linearGradient>
          <linearGradient id={`mn-rim-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={pal.rim} stopOpacity={pal.rimHi} />
            <stop offset="1" stopColor={pal.rim} stopOpacity={pal.rimLo} />
          </linearGradient>
        </defs>
        <path
          ref={pathRef}
          fill={`url(#mn-plate-${uid})`}
          stroke={`url(#mn-rim-${uid})`}
          strokeWidth={1}
        />
      </svg>

      <span
        ref={beadRef}
        aria-hidden
        className="mn-bead"
        style={{
          opacity: ready ? 1 : 0,
        }}
      />

      <div
        role="tablist"
        aria-label={ariaLabel}
        onKeyDown={onKeyDown}
        className="mn-tablist"
      >
        {items.map((it, i) => {
          const IconComponent = it.icon;
          const accentColor = it.accent || pal.accent;
          const renderIcon = isValidElement(IconComponent) ? (
            <svg
              aria-hidden
              viewBox="0 0 24 24"
              className="mn-icon"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.85}
              strokeLinecap="round"
              strokeLinejoin="round"
              style={{
                color: `color-mix(in srgb, ${pal.iconOff} calc((1 - var(--mn-t)) * 100%), ${pal.iconOn})`,
              }}
            >
              {IconComponent}
            </svg>
          ) : (
            <IconComponent
              aria-hidden="true"
              className="mn-icon"
              size={19}
              strokeWidth={1.9}
              style={{
                color: `color-mix(in srgb, ${pal.iconOff} calc((1 - var(--mn-t)) * 100%), ${pal.iconOn})`,
              }}
            />
          );

          return (
            <button
              key={it.url || it.name || it.label}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              aria-selected={i === current}
              aria-label={it.name || it.label}
              title={it.name || it.label}
              tabIndex={i === current ? 0 : -1}
              onClick={() => {
                if (!drag.current.suppress) select(i);
              }}
              className="mn-tab"
              style={{ "--tw-ring-color": accentColor }}
            >
              {renderIcon}
              <span
                className={`mn-label ${isTamil ? "font-tamil tamil-label" : ""}`}
                style={{ color: pal.labelOn }}
              >
                {it.name || it.label}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export default MeniscusTabBar;
