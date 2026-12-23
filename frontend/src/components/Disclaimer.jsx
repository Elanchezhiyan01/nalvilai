import { useTranslation } from "react-i18next";
import { Alert, AlertDescription, AlertTitle } from "@tamildesignsystem/react";
import { AlertTriangleIcon } from "./Icons.jsx";

export function Disclaimer() {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";

  return (
    <Alert
      variant="warning"
      className="bg-[var(--warning-bg)] border-[var(--warning-border)] text-[var(--warning-ink)] rounded-[var(--radius-md)]"
      aria-label={t("farmer.calculator.disclaimerHeading")}
    >
      <AlertTriangleIcon size={16} />
      <AlertTitle className={isTamil ? "font-tamil tamil-heading" : ""}>
        {t("farmer.calculator.disclaimerHeading")}
      </AlertTitle>
      <AlertDescription
        className={`text-[var(--warning-ink)] ${isTamil ? "font-tamil tamil-body" : ""}`}
      >
        {t("farmer.calculator.disclaimer")}
      </AlertDescription>
    </Alert>
  );
}
