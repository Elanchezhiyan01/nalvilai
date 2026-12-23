import { useTranslation } from "react-i18next";
import { Button } from "@tamildesignsystem/react";
import { ChevronLeftIcon, ChevronRightIcon } from "./Icons.jsx";
import { useCompactViewport } from "../hooks/useMobileViewport.js";

export function Pagination({
  page,
  totalPages,
  totalItems,
  pageSize,
  onPageChange,
}) {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";
  const isCompact = useCompactViewport();

  if (totalItems === 0) return null;

  const start = (page - 1) * pageSize + 1;
  const end = Math.min(totalItems, page * pageSize);

  return (
    <div
      className="pagination"
      role="navigation"
      aria-label={t("table.pageOf", { page, totalPages })}
    >
      <span
        className={`pagination-info tabular-nums ${isTamil ? "font-tamil tamil-label" : ""}`}
      >
        {t(isCompact ? "table.showingRangeShort" : "table.showingRange", {
          start,
          end,
          total: totalItems,
        })}
      </span>

      {totalPages > 1 && (
        <div className="pagination-controls">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            <ChevronLeftIcon size={16} />
            <span className={isTamil ? "font-tamil tamil-label" : ""}>
              {t(isCompact ? "table.previousPageShort" : "table.previousPage")}
            </span>
          </Button>

          <span
            className={`pagination-info tabular-nums ${isTamil ? "font-tamil tamil-label" : ""}`}
          >
            {t("table.pageOf", { page, totalPages })}
          </span>

          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
          >
            <span className={isTamil ? "font-tamil tamil-label" : ""}>
              {t(isCompact ? "table.nextPageShort" : "table.nextPage")}
            </span>
            <ChevronRightIcon size={16} />
          </Button>
        </div>
      )}
    </div>
  );
}
