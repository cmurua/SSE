// Estado del punto marcado (tarea 8.4) para una pagina con el visor. Las
// reglas estan en services/chartMarker.ts; aca solo se guarda el punto y se
// actualiza lo guardado cuando las reglas lo borran o lo reubican, para que
// no reaparezca (un punto que salio de la ventana no vuelve al volver
// atras).
import { useCallback, useState } from "react";
import type { ChartMarker } from "@/components/charts/types";
import { resolveMarker, type MarkerContext, type ScopedMarker } from "../services/chartMarker";

export function useChartMarker(context: MarkerContext) {
  const [saved, setSaved] = useState<ScopedMarker | null>(null);
  const { stored, shown } = resolveMarker(saved, context);

  // Ajuste durante el render, no en un efecto (ver "Adjusting some state
  // when a prop changes" en la documentacion de React): React repite el
  // render con lo nuevo antes de pintar. `stored` es `saved` mismo mientras
  // no cambie, asi que no hay bucle.
  if (stored !== saved) setSaved(stored);

  const { scope } = context;
  const onMarkerChange = useCallback(
    (marker: ChartMarker | null) => setSaved(marker === null ? null : { scope, marker }),
    [scope],
  );

  return { marker: shown, onMarkerChange };
}
