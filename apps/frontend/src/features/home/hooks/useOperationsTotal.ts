// Cantidad de operaciones registradas, para el recuadro del Inicio. Sale del
// `total` del listado de historicos (tarea 5.1): se pide una pagina de una
// fila y se usa solo el total. Cuenta lo mismo que muestra Historicos (las
// operaciones cerradas).
import { useQuery } from "@tanstack/react-query";
import { HISTORICALS_KEY } from "@/features/historicals/hooks/useOperationsList";
import { retryUnlessClientError } from "@/features/historicals/hooks/retry";
import { historicalsApi } from "@/features/historicals/services/historicalsApi";

// Bajo el prefijo de historicos, para que se invalide junto con el listado.
export const OPERATIONS_TOTAL_KEY = [...HISTORICALS_KEY, "total"] as const;

export function useOperationsTotal() {
  return useQuery({
    queryKey: OPERATIONS_TOTAL_KEY,
    queryFn: ({ signal }) =>
      historicalsApi.listOperations({ page: 1, page_size: 1 }, { signal }),
    select: (page) => page.total,
    retry: retryUnlessClientError,
  });
}
