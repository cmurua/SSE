// Catalogo de senales (GET /reactor-data/variables). Es estatico: cambia con
// un deploy, asi que se pide una vez y se reutiliza entre navegaciones (y
// entre Tiempo Real y el historico, que comparten la key). El backend lo
// marca con Cache-Control de una hora; aca se usa el mismo plazo.
//
// Los nombres llegan en espanol y se entregan en el idioma de la interfaz
// (tarea 7.4): `select` los traduce sin volver a pedir el catalogo, y se
// recalcula al cambiar de idioma.
import { useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { localizeCatalog } from "@/i18n/variableNames";
import { reactorDataApi } from "@/services/api/reactorDataApi";
import type { ReactorVariable } from "@/types/reactor";

export const VARIABLE_CATALOG_KEY = ["reactor-data", "variables"] as const;

const ONE_HOUR_MS = 60 * 60 * 1000;

export function useVariableCatalog() {
  const { i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? i18n.language;
  const select = useCallback(
    (catalog: ReactorVariable[]) => localizeCatalog(catalog, language),
    [language],
  );
  return useQuery({
    queryKey: VARIABLE_CATALOG_KEY,
    queryFn: ({ signal }) => reactorDataApi.getVariables({ signal }),
    staleTime: ONE_HOUR_MS,
    select,
  });
}
