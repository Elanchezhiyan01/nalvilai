export function MetricsStrip({ items = [], ariaLabel, columns }) {
  const colCount = columns || Math.min(Math.max(items.length, 1), 4);

  return (
    <section
      className={`ledger-strip ledger-strip--cols-${colCount}`}
      aria-label={ariaLabel}
    >
      {items.map((item) => {
        const toneClass =
          item.tone === "primary"
            ? "ledger-cell--accent"
            : item.tone === "warning"
              ? "ledger-cell--warning"
              : "";

        return (
          <div key={item.id || item.label} className={`ledger-cell ${toneClass}`}>
            <span className="ledger-label">{item.label}</span>
            <div className="ledger-value tabular-nums">{item.value}</div>
            {item.subtitle ? (
              <div className="ledger-meta">{item.subtitle}</div>
            ) : null}
          </div>
        );
      })}
    </section>
  );
}
