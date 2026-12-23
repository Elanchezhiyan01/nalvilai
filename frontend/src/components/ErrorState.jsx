import { useTranslation } from "react-i18next";
import {
  Alert,
  AlertDescription,
  AlertTitle,
  Button,
} from "@tamildesignsystem/react";
import { AlertTriangleIcon, RefreshIcon } from "./Icons.jsx";
import { useCompactViewport } from "../hooks/useMobileViewport.js";

export function ErrorState({ error, message, onRetry }) {
  const { t, i18n } = useTranslation();
  const isTamil = i18n.language !== "en";
  const isCompact = useCompactViewport();
  const detail =
    message ||
    error?.message ||
    t(isCompact ? "status.errorDescriptionShort" : "status.errorDescription");

  return (
    <div className="state-box banner-error" role="alert">
      <Alert variant="destructive" className="max-w-lg text-left">
        <AlertTriangleIcon size={16} />
        <AlertTitle className={isTamil ? "font-tamil tamil-heading" : ""}>
          {t("status.errorTitle")}
        </AlertTitle>
        <AlertDescription className={isTamil ? "font-tamil tamil-body" : ""}>
          {detail}
        </AlertDescription>
      </Alert>
      {onRetry && (
        <Button onClick={onRetry}>
          <RefreshIcon size={16} />
          <span className={isTamil ? "font-tamil tamil-label" : ""}>
            {t("retry")}
          </span>
        </Button>
      )}
    </div>
  );
}
