import { useId, useState } from "react";
import { InfoIcon } from "./Icons.jsx";

/**
 * Tap-to-open "ⓘ" helper for moving verbose hints off compact mobile cards.
 */
export function InfoTip({ label, children, className = "" }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <span className={`info-tip ${className}`}>
      <button
        type="button"
        className={`info-tip-btn ${open ? "is-open" : ""}`}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-label={label}
        title={label}
        onClick={() => setOpen((prev) => !prev)}
      >
        <InfoIcon size={15} />
      </button>
      {open ? (
        <span id={panelId} className="info-tip-popover" role="note">
          {children}
        </span>
      ) : null}
    </span>
  );
}
