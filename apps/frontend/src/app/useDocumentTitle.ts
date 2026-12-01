// Mantiene document.title al dia con la pantalla y el idioma (documentTitle.ts).
import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { documentTitle } from "./documentTitle";

export function useDocumentTitle(): void {
  const { pathname } = useLocation();
  const { t, i18n } = useTranslation("common");

  useEffect(() => {
    document.title = documentTitle(pathname, t);
  }, [pathname, t, i18n.language]);
}
